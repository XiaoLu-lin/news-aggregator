"""运行中补种源：ensure_all 只补缺失的协程，不打断已经在跑的。

注册 / 登录自愈会调 seed_builtin 写 sources 表，但进程不会重启；
这条路径此前漏了通知 manager，导致库里有 12 个源、running 却一直是空的。
"""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infra.database import Base
from app.modules.ingestion import manager as manager_module
from app.modules.ingestion.manager import SourceManager
from app.modules.ingestion.models import Source


def _row(ident: str, source_type: str, *, enabled: bool = True, sort: int = 0) -> Source:
    """构造一行 sources（不落库，由测试自己 add）。"""
    return Source(
        id=ident,
        user_id=ident.split(":", 1)[0],
        type=source_type,
        name=source_type,
        enabled=enabled,
        visible=True,
        interval=60.0,
        sort=sort,
        config="{}",
        builtin=True,
        last_ok=0,
        last_error=None,
        fail_count=0,
        fetched=0,
    )


def test_ensure_all_starts_only_missing_sources(monkeypatch: Any) -> None:
    """补种后只启新源；重复调用不会 cancel 或重起已经在跑的源。"""
    started: list[str] = []

    async def fake_run_source(
        source: Any, client: Any, hub: Any, factory: Any, notifier: Any = None
    ) -> None:
        started.append(source.key)
        await asyncio.sleep(0)  # 立即结束，task 仍留在 manager.tasks 里

    monkeypatch.setattr(manager_module, "run_source", fake_run_source)

    async def scenario() -> None:
        with tempfile.TemporaryDirectory() as td:
            engine = create_async_engine(f"sqlite+aiosqlite:///{Path(td) / 'm.db'}")
            factory = async_sessionmaker(
                engine, class_=AsyncSession, expire_on_commit=False
            )
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

            async with factory() as session:
                session.add(_row("u1:cls", "cls", sort=0))
                session.add(_row("u1:paused", "sina", enabled=False, sort=1))
                await session.commit()

            manager = SourceManager(client=None, hub=None, session_factory=factory)

            await manager.ensure_all()
            await asyncio.sleep(0)  # 让 create_task 调度到的协程真正跑起来
            assert manager.running == ["cls"]
            assert started == ["cls"]

            # 模拟另一个用户注册时 seed_builtin 补种了新源
            async with factory() as session:
                session.add(_row("u2:ths", "ths", sort=2))
                await session.commit()

            await manager.ensure_all()
            await asyncio.sleep(0)  # 让 create_task 调度到的协程真正跑起来
            assert manager.running == ["cls", "ths"]
            assert started == ["cls", "ths"]  # cls 没有被 cancel 后重起

            # 再调一次什么都不该发生
            await manager.ensure_all()
            await asyncio.sleep(0)  # 让 create_task 调度到的协程真正跑起来
            assert started == ["cls", "ths"]

            await manager.shutdown()
            await engine.dispose()

    asyncio.run(scenario())


def test_same_rss_url_collects_once_and_keeps_legacy_history(tmp_path, monkeypatch):
    import json
    from sqlalchemy import select

    from app.infra.hub import Hub
    from app.modules.ingestion import manager as manager_module
    from app.modules.ingestion.adapters.base import RawNews
    from app.modules.ingestion.scheduler import ingest
    from app.modules.news import service as news_service
    from app.modules.news.models import News

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'rss-aliases.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        monkeypatch.setattr(news_service, "SessionLocal", factory)
        old, new = "abc123", "rss:abc123"
        config = json.dumps({"url": "https://example.org/rss"})
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with factory() as db:
            db.add_all([
                Source(id=old, user_id="legacy", name="订阅", type="rss", config=config, enabled=True),
                Source(id=f"current:{new}", user_id="current", name="订阅", type="rss", config=config, enabled=True),
                News(id=f"{old}:seen-item", source=old, source_name="订阅", title="旧条目", ctime=100),
            ])
            await db.commit()

        async def idle(*args):
            await asyncio.Event().wait()

        class Outbound:
            def __init__(self):
                self.items = []

            def publish(self, items):
                self.items.extend(items)

        monkeypatch.setattr(manager_module, "run_source", idle)
        outbound = Outbound()
        hub = Hub()
        async with httpx.AsyncClient() as client:
            manager = manager_module.SourceManager(client, hub, factory, outbound)
            try:
                await manager.load()
                assert manager.running == [new]
                assert manager.running_keys == {old, new}
                await manager.sync(old)
                assert manager.running == [new]
                adapter = manager.sources[new]
                assert await ingest(factory, hub, adapter, [
                    RawNews("seen-item", "旧条目", "", 100), RawNews("fresh-item", "新条目", "", 101),
                ], outbound) == 1
                assert len(outbound.items) == 1
                assert set(outbound.items[0]["source_aliases"]) == {old, new}
                for user, label in (("legacy", old), ("current", new)):
                    scope = await news_service.user_source_scope(user)
                    filters, projection = news_service.filter_scope([label], scope)
                    items, _, _ = await news_service.query_news(10, sources=filters, allowed_sources=list(scope))
                    assert [item["title"] for item in items] == ["新条目", "旧条目"]
                    assert {news_service.project_source(item, projection)["source"] for item in items} == {label}
                async with factory() as db:
                    assert len((await db.scalars(select(News))).all()) == 2
            finally:
                await manager.shutdown()
                await engine.dispose()

    asyncio.run(scenario())
