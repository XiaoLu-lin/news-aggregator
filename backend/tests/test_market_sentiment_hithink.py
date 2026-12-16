"""市场情绪同花顺数据源：口径过滤、鉴权失败、快照涨跌幅解析。"""
from __future__ import annotations

import asyncio

import httpx
import pytest

from app.modules.market_sentiment import service


def test_is_kept_filters_st_and_bj():
    """剔除 ST/*ST 与北交所（exchange=BJ 或 4/8 开头），只留 6 位沪深 A 股。"""
    assert service.is_kept("600519", "贵州茅台", "SH") is True
    assert service.is_kept("000001", "平安银行", "SZ") is True
    assert service.is_kept("600123", "*ST某某", "SH") is False
    assert service.is_kept("000456", "某某ST", "SZ") is False
    assert service.is_kept("920001", "北交所股票", "BJ") is False
    assert service.is_kept("430001", "北交所股票", "") is False
    assert service.is_kept("60051", "代码不足六位", "SH") is False


def test_get_rejects_auth_error_without_retry(monkeypatch: pytest.MonkeyPatch):
    """code=2001/2003 鉴权失败不重试，直接抛 HithinkError。"""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, json={"code": 2001, "message": "invalid key"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(service.settings, "hithink_api_key", "test-key")
    try:
        with pytest.raises(service.HithinkError, match="鉴权失败"):
            asyncio.run(service._get(client, service.SNAPSHOT_URL, {}))
        assert len(calls) == 1, "鉴权失败不应重试"
    finally:
        asyncio.run(client.aclose())


def test_get_retries_business_error(monkeypatch: pytest.MonkeyPatch):
    """普通业务错误重试 MAX_RETRY 次后抛出。"""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json={"code": 9001, "message": "busy"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(service.settings, "hithink_api_key", "test-key")
    try:
        with pytest.raises(service.HithinkError):
            asyncio.run(service._get(client, service.SNAPSHOT_URL, {}))
        assert len(calls) == service.MAX_RETRY
    finally:
        asyncio.run(client.aclose())


def test_get_changes_parses_snapshot(monkeypatch: pytest.MonkeyPatch):
    """快照按 ticker 归集涨跌幅，非 universe 代码忽略。"""
    pages = [
        {
            "timestamp": 1797000000000,
            "total": 3,
            "item": [
                {"ticker": "600519", "price_change_ratio_pct": 1.5},
                {"ticker": "000001", "price_change_ratio_pct": -0.8},
                {"ticker": "920001", "price_change_ratio_pct": 9.9},
            ],
        },
        {"timestamp": 1797000000000, "total": 3, "item": []},
    ]
    seq = iter(pages)

    async def fake_get(client, url, params):
        return next(seq)

    monkeypatch.setattr(service, "_get", fake_get)
    universe = {"600519": ("贵州茅台", 1), "000001": ("平安银行", 0)}
    result = asyncio.run(service.get_changes(None, universe))
    assert "600519" in result and "000001" in result
    assert "920001" not in result
    day = next(iter(result["600519"]))
    assert result["600519"][day] == pytest.approx(1.5)
    assert result["000001"][day] == pytest.approx(-0.8)
