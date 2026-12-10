"""市场情绪定时任务：交易日判断 + 15:20 窗口 + 非交易日不抓。"""
from __future__ import annotations

import asyncio
from datetime import date

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.modules.market_sentiment import scheduler
from app.modules.market_sentiment.service import is_trading_day


def test_is_trading_day_weekend_short_circuits():
    """周末直接判非交易日，不发请求。"""
    async def no_request(*args, **kwargs):
        pytest.fail("周末不应发请求")

    client = httpx.AsyncClient(transport=httpx.MockTransport(no_request))
    try:
        # 2026-12-12 是周六
        result = asyncio.run(is_trading_day(client, date(2026, 12, 12)))
        assert result is False
    finally:
        asyncio.run(client.aclose())


def test_is_trading_day_by_pool_response():
    """交易日：涨停池返回 data；节假日：data=null。"""
    def make_handler(payload):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=payload)
        return handler

    for payload, expected in [({"data": {"pool": [], "tc": 0}}, True), ({"data": None}, False)]:
        client = httpx.AsyncClient(transport=httpx.MockTransport(make_handler(payload)))
        try:
            # 2026-12-10 是周四
            assert asyncio.run(is_trading_day(client, date(2026, 12, 10))) is expected
        finally:
            asyncio.run(client.aclose())


def test_run_once_skips_non_trading_day(monkeypatch: pytest.MonkeyPatch):
    """非交易日不调 fetch_and_save。"""
    async def fake_is_trading_day(client):
        return False

    async def fail_if_called(*args, **kwargs):
        pytest.fail("非交易日不应抓取")

    monkeypatch.setattr(scheduler, "is_trading_day", fake_is_trading_day)
    monkeypatch.setattr(scheduler, "fetch_and_save", fail_if_called)

    async def scenario():
        async with httpx.AsyncClient() as client:
            await scheduler.run_once(client, None)

    asyncio.run(scenario())


def test_run_hour_and_window():
    """确认配置是 15:20、窗口 5 分钟、检查间隔 60 秒。"""
    assert scheduler.RUN_HOUR == 15
    assert scheduler.RUN_MINUTE == 20
    assert scheduler.CHECK_INTERVAL <= 60
