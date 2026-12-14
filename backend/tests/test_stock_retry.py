"""股票接口的重试与错误分类：断连/5xx 重试，超时与 4xx 立即失败并给可读文案。"""
from __future__ import annotations

import asyncio

import httpx
import pytest

from app.modules.stock import service as st


@pytest.fixture(autouse=True)
def _instant_retry(monkeypatch: pytest.MonkeyPatch):
    """把退避等待归零，测试不睡真实时间（仍保留 2 次重试）。"""
    monkeypatch.setattr(st, "RETRY_DELAYS", (0, 0))


def _run_json(handler, url: str = "https://x.duanxianxia.cn/data/probe")-> object:
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await st._get_json(client, url)

    return asyncio.run(run())


def test_read_error_is_retried_then_succeeds():
    """ReadError（对端断连）可重试：第 3 次成功，说明重试生效。"""
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx.ReadError("")
        return httpx.Response(200, json={"ok": True})

    assert _run_json(handler) == {"ok": True}
    assert calls["n"] == 3


def test_read_error_exhausts_retries_with_readable_message():
    """重试用尽后抛可读中文，不再出现空的 `ReadError: `。"""
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ReadError("")

    with pytest.raises(st.StockError) as err:
        _run_json(handler)
    assert "源站连接被中断" in str(err.value)
    assert calls["n"] == 3  # 1 次 + 2 次重试


def test_timeout_is_not_retried():
    """超时不重试：重试只会叠加超时预算。"""
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ReadTimeout("timed out")

    with pytest.raises(st.StockError) as err:
        _run_json(handler)
    assert "源站响应超时" in str(err.value)
    assert calls["n"] == 1


def test_403_is_not_retried_and_explains_limit():
    """403 是风控/限流，重试无意义，直接说明原因。"""
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(403, content=b"")

    with pytest.raises(st.StockError) as err:
        _run_json(handler)
    assert "源站拒绝访问（HTTP 403" in str(err.value)
    assert calls["n"] == 1


def test_503_is_retried_then_succeeds():
    """5xx 属于可重试，第二次恢复即成功。"""
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503, content=b"")
        return httpx.Response(200, json={"ok": True})

    assert _run_json(handler) == {"ok": True}
    assert calls["n"] == 2


def test_429_exhausted_reports_rate_limit():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429, content=b"")

    with pytest.raises(st.StockError) as err:
        _run_json(handler)
    assert "源站限流（HTTP 429）" in str(err.value)
    assert calls["n"] == 3


def test_fetch_quotes_retries_and_keeps_client_headers():
    """腾讯行情同样走重试，且不被塞入站点的 Origin/Referer。"""
    payload = 'v_sh603360="1~百傲化学~603360~12.49~11.35~11.92~590182~300866~289316~12.49~57137~12.48~50~12.47~154~12.46~13~12.45~174~0.00~0~0.00~0~0.00~0~0.00~0~0.00~0~~20261210120547~1.14~10.04~12.49~11.51~12.49/590182/709518512~590182~70952~8.36~63.43~~12.49~11.51~8.63~88.21~88.21~6.32";\n'
    calls = {"n": 0}
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        seen.append(request)
        if calls["n"] == 1:
            raise httpx.ReadError("")
        return httpx.Response(200, content=payload.encode("gbk"))

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await st.fetch_quotes(client, ["sh603360"])

    quotes = asyncio.run(run())
    assert quotes["603360"]["name"] == "百傲化学"
    assert calls["n"] == 2
    assert seen[0].headers.get("referer") is None
