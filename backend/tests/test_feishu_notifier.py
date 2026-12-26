"""飞书群机器人推送的回归测试。

覆盖：签名算法、卡片组装（重要标红 / 正文截断 / 按钮链接）、
未配置 webhook 不推送、发送失败重试、以及 ingest 只推真正新增的条目。
不访问真实飞书接口，也不碰真实数据库。
"""
from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infra.database import Base
from app.infra.hub import Hub
from app.modules.ingestion.adapters.base import RawNews
from app.modules.ingestion.scheduler import ingest
from app.modules.notification.feishu import (
    MAX_CONTENT,
    FeishuNotifier,
    build_card,
    build_payload,
    sign_request,
)

WEBHOOK = "https://open.feishu.cn/open-apis/bot/v2/hook/fake-token"


def _item(**overrides: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": "cls:1",
        "source": "cls",
        "source_name": "财联社",
        "title": "测试标题",
        "content": "测试正文",
        "ctime": 1700000000,
        "important": False,
        "tags": ["A股"],
        "stocks": [{"name": "测试股", "code": "sh600000", "change": 3.2}],
        "url": "https://www.cls.cn/detail/1",
    }
    item.update(overrides)
    return item


def test_sign_request_matches_known_vector() -> None:
    """固定向量锁住签名算法：key = "timestamp\\nsecret"，对空串做 HmacSHA256 再 Base64。"""
    assert (
        sign_request(1599360473, "demo-secret")
        == "3/MaVZ8JLIy4TUG+7KSFJqvUkTKd+HWY8g+56DZWq8s="
    )


def test_build_card_marks_important_and_links_original() -> None:
    card = build_card(_item(important=True))
    assert card["schema"] == "2.0"
    assert card["header"]["template"] == "red"
    # 标题用新闻标题，副标题放来源与北京时间，不再带“加红”字样
    assert card["header"]["title"]["content"] == "测试标题"
    assert card["header"]["subtitle"]["content"] == "财联社 · 06:13"
    flat = json.dumps(card, ensure_ascii=False)
    assert "加红" not in flat
    assert "标签" not in flat
    assert "测试正文" in flat
    assert "测试股" in flat and "+3.20%" in flat
    assert "查看原文" in flat and "https://www.cls.cn/detail/1" in flat
    button = [e for e in card["body"]["elements"] if e.get("tag") == "button"][0]
    assert button["behaviors"][0]["type"] == "open_url"


def test_build_card_extracts_headline_and_strips_duplicate_prefix() -> None:
    """金十这类无 title 源：从正文开头【】提取标题，正文不再重复【标题】。"""
    card = build_card(
        _item(
            source="jin10",
            source_name="金十数据",
            title="",
            content="【英国通胀及PMI低于预期】金十数据12月16日讯，英国11月CPI同比上涨3.2%。",
            important=True,
        )
    )
    assert card["header"]["title"]["content"] == "英国通胀及PMI低于预期"
    assert card["header"]["subtitle"]["content"] == "金十数据 · 06:13"
    body = card["body"]["elements"][0]["content"]
    assert body.startswith("金十数据12月16日讯")
    assert "【" not in body


def test_build_card_truncates_headline() -> None:
    card = build_card(_item(title="很长" * 30))
    title = card["header"]["title"]["content"]
    assert len(title) == 41 and title.endswith("…")


def test_build_card_truncates_long_content() -> None:
    card = build_card(_item(content="长" * (MAX_CONTENT + 200)))
    text = card["body"]["elements"][0]["content"]
    assert len(text) == MAX_CONTENT + 1
    assert text.endswith("…")


def test_build_card_omits_button_for_unsafe_url() -> None:
    card = build_card(_item(url="javascript:alert(1)"))
    tags = [e.get("tag") for e in card["body"]["elements"]]
    assert "button" not in tags


def test_build_payload_adds_signature_only_with_secret() -> None:
    plain = build_payload(_item())
    assert plain["msg_type"] == "interactive"
    assert "sign" not in plain and "timestamp" not in plain

    signed = build_payload(_item(), "sec")
    assert signed["sign"] == sign_request(int(signed["timestamp"]), "sec")


def test_publish_noop_when_webhook_empty() -> None:
    async def scenario() -> None:
        async with httpx.AsyncClient() as client:
            notifier = FeishuNotifier("", client=client)
            assert not notifier.enabled
            notifier.publish([_item()])
            assert notifier.pending == 0

    asyncio.run(scenario())


def test_publish_filters_by_source_and_important() -> None:
    """财联社全部推送；其余允许源只推加红；源范围之外的源一律跳过。"""

    async def scenario() -> None:
        async with httpx.AsyncClient() as client:
            notifier = FeishuNotifier(
                WEBHOOK,
                client=client,
                sources={
                    "eastmoney",
                    "cls",
                    "jin10",
                    "ths",
                    "wscn",
                },
                only_important=True,
                all_sources={"cls"},
            )
            notifier.publish(
                [
                    _item(id="cls:1", source="cls", important=True),
                    _item(id="cls:2", source="cls", important=False),
                    _item(id="em:1", source="eastmoney", important=True),
                    _item(id="em:2", source="eastmoney", important=False),
                    _item(id="jin10:1", source="jin10", important=True),
                    _item(id="ths:1", source="ths", important=True),
                    _item(id="ths:2", source="ths", important=False),
                    _item(id="jiuyan:1", source="jiuyan", important=True),
                    _item(id="gelonghui:1", source="gelonghui", important=True),
                    _item(id="gelonghui:2", source="gelonghui", important=False),
                    _item(id="wscn:1", source="wscn", important=True),
                    _item(id="wscn:2", source="wscn", important=False),
                    _item(id="sina:1", source="sina", important=True),
                    _item(id="rss:1", source="rss:abc", important=True),
                ]
            )
            pending: list[str] = []
            while notifier.pending:
                pending.append(notifier.queue.get_nowait()["id"])
            assert pending == [
                "cls:1",
                "cls:2",
                "em:1",
                "jin10:1",
                "ths:1",
                "wscn:1",
            ]

    asyncio.run(scenario())


def test_worker_sends_card_with_signature() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"code": 0, "msg": "success"})

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        ) as client:
            notifier = FeishuNotifier(
                WEBHOOK, "secret-x", client=client, min_interval=0, retry_delay=0
            )
            notifier.start()
            notifier.publish([_item()])
            for _ in range(100):
                if seen:
                    break
                await asyncio.sleep(0.01)
            await notifier.stop()

    asyncio.run(scenario())
    assert len(seen) == 1
    body = seen[0]
    assert body["msg_type"] == "interactive"
    assert body["sign"] == sign_request(int(body["timestamp"]), "secret-x")
    assert body["card"]["header"]["title"]["content"] == "测试标题"


def test_worker_retries_then_succeeds() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(200, json={"code": 11232, "msg": "rate limited"})
        return httpx.Response(200, json={"code": 0, "msg": "success"})

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        ) as client:
            notifier = FeishuNotifier(
                WEBHOOK, client=client, min_interval=0, retry_delay=0, retries=3
            )
            ok, _err = await notifier.deliver(_item())
            assert ok is True

    asyncio.run(scenario())
    assert len(calls) == 2


def test_worker_gives_up_after_retries() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json={"code": 19021, "msg": "sign match fail"})

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        ) as client:
            notifier = FeishuNotifier(
                WEBHOOK, client=client, min_interval=0, retry_delay=0, retries=3
            )
            ok, err = await notifier.deliver(_item())
            assert ok is False
            assert '19021' in err

    asyncio.run(scenario())
    assert len(calls) == 3


def test_ingest_publishes_only_new_items() -> None:
    pushed: list[dict[str, Any]] = []

    class Recorder:
        def publish(self, items: list[dict[str, Any]]) -> None:
            pushed.extend(items)

    async def scenario() -> None:
        with tempfile.TemporaryDirectory() as td:
            engine = create_async_engine(
                f"sqlite+aiosqlite:///{Path(td) / 'n.db'}"
            )
            factory = async_sessionmaker(
                engine, class_=AsyncSession, expire_on_commit=False
            )
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            source = SimpleNamespace(key="cls", name="财联社", aliases=frozenset())
            hub = Hub()
            raws = [
                RawNews(raw_id="1", title="a", content="aa", ctime=1700000000),
                RawNews(raw_id="2", title="b", content="bb", ctime=1700000001),
            ]
            assert await ingest(factory, hub, source, raws, Recorder()) == 2
            assert len(pushed) == 2

            pushed.clear()
            raws2 = raws + [
                RawNews(raw_id="3", title="c", content="cc", ctime=1700000002)
            ]
            assert await ingest(factory, hub, source, raws2, Recorder()) == 1
            assert [item["id"] for item in pushed] == ["cls:3"]
            await engine.dispose()

    asyncio.run(scenario())


def test_webhook_is_redacted_in_http_logs(caplog):
    import logging

    from app.modules.notification.feishu import WebhookLogFilter

    async def scenario():
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"code": 0}))
        async with httpx.AsyncClient(transport=transport) as client:
            notifier = FeishuNotifier(WEBHOOK, client=client)
            assert (await notifier.deliver(_item()))[0]
            await client.get("https://example.org/ordinary-request")

    http_logger = logging.getLogger("httpx")
    redactor = WebhookLogFilter()
    http_logger.addFilter(redactor)
    try:
        with caplog.at_level(logging.INFO, logger="httpx"):
            asyncio.run(scenario())
        assert "fake-token" not in caplog.text
        assert "飞书 Webhook" in caplog.text
        assert "ordinary-request" in caplog.text
    finally:
        http_logger.removeFilter(redactor)
