"""ETF 分时累计成交额：聚合口径（HH:MM + 真实交易日）+ 定时任务配置。"""
from __future__ import annotations

import asyncio
from datetime import datetime

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.modules.etf_breadth import scheduler, service


def _universe(*pairs: tuple[str, str]) -> list[dict]:
    return [{"code": c, "category": cat} for c, cat in pairs]


def test_aggregate_keeps_hhmm_and_derives_trade_date():
    """时间轴只留 HH:MM，日期取自分时时间戳而不是 today()。"""
    universe = _universe(("510300", "沪深300"), ("588000", "科创50"))
    trends = [
        (universe[0], {"2026-12-10 09:30": 1e8, "2026-12-10 09:31": 2e8}),
        (universe[1], {"2026-12-10 09:30": 0.5e8, "2026-12-10 09:31": 0.5e8}),
    ]

    trade_date, payload = service.aggregate(universe, trends)

    assert trade_date == "2026-12-10"
    assert payload["times"] == ["09:30", "09:31"]
    # 累计：09:30 -> 1.0，09:31 -> 1.0+2.5 = 3.5（亿元）
    assert payload["series"]["沪深300"] == [1.0, 3.0]
    assert payload["series"]["科创50"] == [0.5, 1.0]
    # 没数据的类别补 0，保证 11 条线长度一致
    assert payload["series"]["上证50"] == [0.0, 0.0]
    assert payload["etf_count"] == 2


def test_aggregate_prefers_latest_timestamp_day():
    """跨零点残留数据时取较晚的交易日，不按出现顺序。"""
    universe = _universe(("510300", "沪深300"))
    trends = [
        (universe[0], {"2026-12-09 15:00": 1e8, "2026-12-10 09:30": 1e8}),
    ]

    trade_date, payload = service.aggregate(universe, trends)

    assert trade_date == "2026-12-10"
    assert payload["times"] == ["09:30", "15:00"]


def test_aggregate_falls_back_to_today_when_no_timestamps():
    """源只给 HH:MM 或完全无数据时，回退北京时间当天。"""
    universe = _universe(("510300", "沪深300"))

    trade_date, payload = service.aggregate(universe, [(universe[0], {})])

    assert trade_date == datetime.now(service.CST).date().isoformat()
    assert payload["times"] == []


def test_run_once_skips_non_trading_day(monkeypatch: pytest.MonkeyPatch):
    """非交易日不抓取。"""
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


def test_run_once_saves_on_trading_day(monkeypatch: pytest.MonkeyPatch):
    """交易日抓取并把交易日写进日志路径（返回值透传）。"""
    calls: list[object] = []

    async def fake_is_trading_day(client):
        return True

    async def fake_fetch_and_save(client, factory):
        calls.append(factory)
        return "2026-12-10"

    monkeypatch.setattr(scheduler, "is_trading_day", fake_is_trading_day)
    monkeypatch.setattr(scheduler, "fetch_and_save", fake_fetch_and_save)
    factory = async_sessionmaker()

    async def scenario():
        async with httpx.AsyncClient() as client:
            await scheduler.run_once(client, factory)

    asyncio.run(scenario())
    assert calls == [factory]


def test_run_hour_and_window():
    """确认配置是 15:05、窗口 5 分钟、检查间隔 60 秒。"""
    assert scheduler.RUN_HOUR == 15
    assert scheduler.RUN_MINUTE == 5
    assert scheduler.WINDOW_MINUTES == 5
    assert scheduler.CHECK_INTERVAL <= 60
