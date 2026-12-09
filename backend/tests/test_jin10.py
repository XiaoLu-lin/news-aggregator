"""金十电报源的回归测试（全部离线，用 MockTransport 顶掉网络）。"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.modules.ingestion.adapters.jin10 import Jin10Source, clean_content

CST = timezone(timedelta(hours=8))


def mock_client(payload: dict) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
    )


def ok_payload(rows: list[dict]) -> dict:
    return {"status": 200, "message": "success", "data": rows}


def row(
    ident: str,
    time_str: str,
    content: str = "正文",
    important: int = 0,
) -> dict:
    return {
        "id": ident,
        "time": time_str,
        "important": important,
        "type": 0,
        "data": {"content": content, "pic": "", "source": ""},
    }


def test_clean_content_strips_html():
    assert clean_content("<b>布伦特原油上涨0.34%。</b>") == "布伦特原油上涨0.34%。"
    assert clean_content("<b>中国</b>11月CPI<br>同比上涨") == "中国11月CPI同比上涨"
    assert clean_content("  纯文本  ") == "纯文本"
    assert clean_content("") == ""


def test_fetch_maps_fields():
    payload = ok_payload(
        [row("20261209125531188800", "2026-12-09 12:55:31", "<b>涨了</b>", important=1)]
    )

    async def run():
        async with mock_client(payload) as client:
            return await Jin10Source().fetch(client)

    items = asyncio.run(run())
    assert len(items) == 1
    item = items[0]
    assert item.raw_id == "20261209125531188800"
    assert item.content == "涨了"
    assert item.important is True
    assert item.title == ""
    assert item.url is None
    # 源站时间是北京时间字符串，必须按 +08:00 解析
    assert item.ctime == int(datetime(2026, 12, 9, 12, 55, 31, tzinfo=CST).timestamp())


def test_fetch_skips_rows_without_id_or_content():
    payload = ok_payload(
        [
            row("", "2026-12-09 12:00:00"),  # 缺 id
            row("a1", "2026-12-09 12:00:00", "   "),  # 正文为空
            row("a2", "2026-12-09 12:01:00", "有效内容"),  # 正常
        ]
    )

    async def run():
        async with mock_client(payload) as client:
            return await Jin10Source().fetch(client)

    items = asyncio.run(run())
    assert [i.raw_id for i in items] == ["a2"]


def test_fetch_raises_on_business_error():
    """status 不是 200 要显式报错，不能被当成「这一轮没新内容」。"""

    async def run():
        async with mock_client({"status": 500, "message": "busy", "data": []}) as client:
            return await Jin10Source().fetch(client)

    with pytest.raises(RuntimeError, match="金十 status=500"):
        asyncio.run(run())


def test_fetch_raises_on_http_error():
    """缺少三件套头时源站直接 502，适配器要把它抛出去让退避逻辑接管。"""

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda req: httpx.Response(502))
        ) as client:
            return await Jin10Source().fetch(client)

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(run())
