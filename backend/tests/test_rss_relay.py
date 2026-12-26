"""独立 RSS 转发与首页投影回归测试。"""
import asyncio
import json
import time

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infra.database import Base
from app.infra.hub import Hub
from app.modules.ingestion.adapters.base import RawNews
from app.modules.news import service as news
from app.modules.news.models import News
from app.modules.rss_relay import scheduler
from app.modules.rss_relay.delivery import RelayDeliveryWorker
from app.modules.rss_relay.models import RelayBinding, RelayDelivery, RelayEntry, RelaySeen, RelaySource, RelayTarget
from app.modules.rss_relay.service import purge_entries, source_key


def test_relay_baseline_expiry_and_home_visibility_are_independent_of_delivery(tmp_path, monkeypatch):
    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'relay.db'}")
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        now = int(time.time())
        readings = []
        outgoing = asyncio.Queue()

        async def fetch(_url):
            return readings[:]

        async def post(request):
            outgoing.put_nowait((request.url.path, json.loads(request.content)))
            return httpx.Response(200, json={"code": 0})

        monkeypatch.setattr(scheduler, "fetch_feed", fetch)
        monkeypatch.setattr(news, "SessionLocal", sessions)
        hub = Hub()
        subscriber = hub.subscribe({"cls"})
        try:
            async with sessions() as db:
                db.add_all([
                    RelaySource(id="tech", name="技术周报", url="https://example.org/rss",
                                interval=120, retention_days=7, enabled=True, show_on_home=True),
                    RelayTarget(id="group", name="技术群", webhook="https://open.feishu.cn/open-apis/bot/v2/hook/fake-group", enabled=True),
                    RelayTarget(id="other", name="无绑定群", webhook="https://open.feishu.cn/open-apis/bot/v2/hook/fake-other", enabled=True),
                    RelayBinding(target_id="group", source_id="tech"),
                    News(id="cls:1", source="cls", source_name="财联社", title="财经消息", ctime=now - 10),
                ])
                await db.commit()
            async with httpx.AsyncClient(transport=httpx.MockTransport(post)) as client:
                relay = scheduler.RelayScheduler(client, hub, sessions)
                readings.append(RawNews("old", "已有 RSS 内容", "摘要", now - 20))
                await relay._poll("tech", "https://example.org/rss")
                assert (await asyncio.wait_for(subscriber.get(), timeout=1))["title"] == "已有 RSS 内容"
                assert outgoing.empty()
                async with sessions() as db:
                    assert await db.scalar(select(func.count()).select_from(RelayDelivery)) == 0

                readings.append(RawNews("fresh", "新增 RSS 内容", "摘要", now - 1))
                await relay._poll("tech", "https://example.org/rss")
                # 由新的发送器恢复未处理记录，采集服务没有入内存队列。
                async with sessions() as db:
                    assert await db.scalar(select(func.count()).select_from(RelayDelivery)) == 1
                restarted = RelayDeliveryWorker(client, sessions)
                await restarted.drain("group")
                path, payload = await asyncio.wait_for(outgoing.get(), timeout=2)
                assert path.endswith("fake-group")
                assert payload["card"]["header"]["title"]["content"] == "新增 RSS 内容"
                assert (await asyncio.wait_for(subscriber.get(), timeout=1))["title"] == "新增 RSS 内容"

                page, more, cursor = await news.query_news(2, allowed_sources=["cls"], include_relay=True)
                assert [item["title"] for item in page] == ["新增 RSS 内容", "财经消息"]
                assert more and cursor
                tail, more, _ = await news.query_news(2, before=cursor, allowed_sources=["cls"], include_relay=True)
                assert [item["title"] for item in tail] == ["已有 RSS 内容"]
                assert not more
                scoped, _, _ = await news.query_news(5, sources=[source_key("tech")], allowed_sources=["cls"], include_relay=True)
                assert len(scoped) == 2
                important, _, _ = await news.query_news(5, important=True, include_relay=True)
                assert important == []

                async with sessions() as db:
                    source = await db.get(RelaySource, "tech")
                    source.show_on_home = False
                    await db.commit()
                readings.append(RawNews("private", "仅推送内容", "摘要", now))
                await relay._poll("tech", "https://example.org/rss")
                await restarted.drain("group")
                _, payload = await asyncio.wait_for(outgoing.get(), timeout=2)
                assert payload["card"]["header"]["title"]["content"] == "仅推送内容"
                assert subscriber.empty()
                page, _, _ = await news.query_news(5, allowed_sources=["cls"], include_relay=True)
                assert [item["title"] for item in page] == ["财经消息"]

                async with sessions() as db:
                    await purge_entries(db, now + 8 * 86400)
                    assert await db.scalar(select(func.count()).select_from(RelayEntry)) == 0
                    assert await db.scalar(select(func.count()).select_from(RelaySeen)) == 3
                await relay._poll("tech", "https://example.org/rss")
                async with sessions() as db:
                    assert await db.scalar(select(func.count()).select_from(RelayDelivery)) == 0
                assert outgoing.empty()
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_preview_reuses_feed_parser_with_public_http_transport(monkeypatch):
    from app.modules.rss_relay import feed

    async def scenario():
        client_class = httpx.AsyncClient
        requested = []

        def respond(request):
            requested.append((request.url.host, request.headers["host"]))
            return httpx.Response(200, content=b"""
                <rss version="2.0"><channel>
                  <item><title>Sample RSS</title><guid>sample-1</guid><link>/article</link></item>
                </channel></rss>
            """, headers={"content-type": "application/rss+xml"})

        monkeypatch.setattr(feed, "resolve_public_url", lambda url: (url, ["8.8.8.8"]))
        monkeypatch.setattr(feed.httpx, "AsyncClient", lambda **kwargs: client_class(transport=httpx.MockTransport(respond), **kwargs))
        items = await feed.fetch_feed("https://public.example/rss")
        assert requested == [("8.8.8.8", "public.example")]
        assert [(item.title, item.url) for item in items] == [("Sample RSS", "https://public.example/article")]

    asyncio.run(scenario())


def test_existing_source_can_be_disabled_during_dns_failure(tmp_path, monkeypatch):
    from app.core.exception import BadRequestError
    from app.modules.rss_relay import router

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'save-relay.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        monkeypatch.setattr(router, "SessionLocal", factory)
        calls = []
        source_id = "c202ea23-cb97-4bca-ada8-acbebd27d8c5"

        def cannot_resolve(url):
            calls.append(url)
            raise BadRequestError("域名不可用")

        async def ignore_audit(*args):
            pass

        monkeypatch.setattr(router, "validate_public_url", cannot_resolve)
        monkeypatch.setattr(router, "write_audit", ignore_audit)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            async with factory() as db:
                db.add(RelaySource(
                    id=source_id, name="订阅", url="https://example.org/rss",
                    interval=10, retention_days=7, enabled=True, show_on_home=False,
                ))
                await db.commit()
            body = router.SourceInput(id=source_id, name="订阅", url="https://example.org/rss", enabled=False)
            result = await router.save_source(body, current=None)
            assert not result["data"]["sources"][0]["enabled"]
            assert not calls
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_failed_delivery_stays_in_database_until_retry_succeeds(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.modules.notification.feishu import FeishuNotifier
    from app.modules.rss_relay import delivery, service

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'retry.db'}")
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        now = int(time.time())
        monkeypatch.setattr(delivery, "time", SimpleNamespace(time=lambda: now))
        successful = False

        def respond(request):
            return httpx.Response(200, json={"code": 0 if successful else 1})

        webhook = "https://open.feishu.cn/open-apis/bot/v2/hook/retry-test"
        try:
            async with sessions() as db:
                source = RelaySource(
                    id="rss", name="订阅", url="https://example.org/rss", interval=10,
                    retention_days=7, enabled=True, show_on_home=False, last_ok=now - 20,
                )
                db.add_all([
                    source,
                    RelayTarget(id="target", name="接收群", webhook=webhook, enabled=True),
                    RelayBinding(target_id="target", source_id="rss"),
                ])
                await service.record_items(db, source, [RawNews("fresh", "条目", "", now)], now)
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                sender = RelayDeliveryWorker(client, sessions)
                sender.senders["target"] = FeishuNotifier(webhook, client=client, retries=1)
                await sender.drain("target")
                async with sessions() as db:
                    pending = await db.scalar(select(RelayDelivery))
                    assert pending is not None and pending.failures == 1
                    assert pending.next_attempt == now + 15
                now += 15
                successful = True
                restarted = RelayDeliveryWorker(client, sessions)
                await restarted.drain("target")
                async with sessions() as db:
                    assert await db.scalar(select(RelayDelivery)) is None
                    assert (await db.get(RelayTarget, "target")).last_send_ok
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_save_target_sets_required_fields_before_flush(tmp_path, monkeypatch):
    from app.modules.rss_relay import router

    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'target-save.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        monkeypatch.setattr(router, "SessionLocal", factory)
        async def audit(*args):
            return None
        monkeypatch.setattr(router, "write_audit", audit)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        source_id = "6b1bc64e-2630-5fd4-ac5f-f5fc4f266ffa"
        target_id = "2c70703e-56d6-4d2c-af8f-e34057274e23"
        class Delivery:
            def cancel(self, _): pass
        class Relay:
            delivery = Delivery()
        class State:
            rss_relay = Relay()
        class App:
            state = State()
        class Request:
            app = App()
        try:
            async with factory() as db:
                db.add(RelaySource(
                    id=source_id, name="测试源", url="https://example.org/rss",
                    interval=10, retention_days=7, enabled=False, show_on_home=False,
                ))
                await db.commit()
            body = router.TargetInput(
                id=target_id, name="测试", source_ids=[source_id], enabled=True,
                webhook="https://open.feishu.cn/open-apis/bot/v2/hook/test-target",
            )
            result = await router.save_target(body, Request(), current=None)
            assert result["success"]
            async with factory() as db:
                target = await db.get(RelayTarget, target_id)
                assert target.name == "测试"
                assert target.enabled is True
        finally:
            await engine.dispose()

    asyncio.run(scenario())
