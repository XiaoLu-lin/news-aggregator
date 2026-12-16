"""运行中补种源：ensure_all 只补缺失的协程，不打断已经在跑的。

注册 / 登录自愈会调 seed_builtin 写 sources 表，但进程不会重启；
这条路径此前漏了通知 manager，导致库里有 12 个源、running 却一直是空的。
"""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any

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
