"""股票详情的回归测试：归一化用样例数据，不依赖真实源站。"""
from __future__ import annotations

import asyncio

import httpx

from app.modules.stock import service as st


def test_normalize_base_splits_plates_by_pipe():
    raw = {
        "code": "603360",
        "name": "百傲化学",
        "base_describe": "双主业",
        "base_business": "杀菌剂",
        "gn": "光刻机|芯片概念|沪股通",
        "industry": "基础化工|农化制品",
        "compareType": "精细化工",
        "compareList": [{"code": "603004", "name": "鼎龙科技"}],
    }
    out = st.normalize_base(raw)
    assert out["gn"] == ["光刻机", "芯片概念", "沪股通"]
    assert out["industry"] == ["基础化工", "农化制品"]
    assert out["compare_type"] == "精细化工"
    assert out["compare_list"] == [{"code": "603004", "name": "鼎龙科技"}]


def test_normalize_kline_reads_oclh_order():
    """源站每行是 date/open/close/low/high/volume，不是常见 OHLC。"""
    rows = [
        ["2026-12-09", "10.320", "11.350", "10.210", "11.350", 421339],
        ["2026-12-10", "11.920", "12.49", "11.51", "12.49", 590183],
    ]
    bars = st.normalize_kline(rows)
    assert bars[0] == {
        "date": "2026-12-09",
        "open": 10.32,
        "close": 11.35,
        "low": 10.21,
        "high": 11.35,
        "volume": 421339.0,
    }


def test_normalize_kline_skips_malformed_rows():
    bars = st.normalize_kline([
        ["bad"],
        ["2026-12-10", "x", "12.49", "11.51", "12.49", 1],
        ["2026-12-10", "11.92", "12.49", "11.51", "12.49", 590183],
    ])
    assert len(bars) == 1


def test_normalize_weimai_handles_empty_last():
    out = st.normalize_weimai({"today": {"09:15:00": 0.07}, "last": [], "mtime": "09:16:10"})
    assert out["today"] == {"09:15:00": 0.07}
    assert out["last"] == {}
    assert out["mtime"] == "09:16:10"


def test_normalize_weimai_parses_last_records():
    """昨日封单是记录数组：取 addtime 时分秒 + fengdan 手数（1 手 = 100 股）。"""
    out = st.normalize_weimai(
        {
            "today": {"09:15:00": 0.92},
            "last": [
                {"addtime": "2026-12-09 09:15:06", "fengdan": "93450"},
            ],
            "mtime": "09:20:46",
        },
        price=10.0,
    )
    assert list(out["last"]) == ["09:15:06"]
    assert out["last"]["09:15:06"] == 93450 * 100 * 10.0 / 1e8


def test_normalize_weimai_parses_indexed_last_dict():
    """源站 last 也可能是 {"0": 记录, "1": 记录}，不能把序号当时间 key。"""
    out = st.normalize_weimai(
        {
            "today": {},
            "last": {
                "0": {"addtime": "2026-12-09 09:15:06", "fengdan": "93450"},
                "1": {"addtime": "2026-12-09 09:15:10", "fengdan": "100550"},
            },
        },
        price=10.0,
    )
    assert list(out["last"]) == ["09:15:06", "09:15:10"]
    assert out["last"]["09:15:10"] == 100550 * 100 * 10.0 / 1e8


def test_normalize_weimai_mixed_dict_prefers_summary():
    """源站 last 混合索引明细与 time->亿元 汇总：只留合法时间，汇总优先。"""
    out = st.normalize_weimai(
        {
            "today": {},
            "last": {
                "0": {"addtime": "2026-12-09 09:15:06", "fengdan": "1000"},
                "09:15:06": 1.7,
                "09:15:10": 1.8,
                "bad-key": 9.9,
            },
        },
        price=10.0,
    )
    assert out["last"] == {"09:15:06": 1.7, "09:15:10": 1.8}


def test_normalize_weimai_skips_invalid_addtime():
    """addtime 缺失时不能拿数组序号当 key，否则前端图表时间戳会倒序。"""
    out = st.normalize_weimai(
        {
            "today": {},
            "last": [
                {"fengdan": "100"},
                {"addtime": "", "fengdan": "200"},
                {"addtime": "09:15:06", "fengdan": "300"},
            ],
        },
        price=10.0,
    )
    assert list(out["last"]) == ["09:15:06"]


def test_fetch_quotes_parses_gbk_pipe_string():
    # 复制自真实腾讯行情串的关键字段位
    payload = 'v_sh603360="1~百傲化学~603360~12.49~11.35~11.92~590182~300866~289316~12.49~57137~12.48~50~12.47~154~12.46~13~12.45~174~0.00~0~0.00~0~0.00~0~0.00~0~0.00~0~~20261210120547~1.14~10.04~12.49~11.51~12.49/590182/709518512~590182~70952~8.36~63.43~~12.49~11.51~8.63~88.21~88.21~6.32";\n'

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == st.QT + "sh603360"
        return httpx.Response(200, content=payload.encode("gbk"))

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await st.fetch_quotes(client, ["sh603360"])

    quotes = asyncio.run(run())
    quote = quotes["603360"]
    assert quote["name"] == "百傲化学"
    assert quote["price"] == 12.49
    assert quote["change"] == 10.04
    assert quote["float_mv"] == 8.36


def test_market_prefix():
    assert st._market_prefix("603360") == "sh"
    assert st._market_prefix("000021") == "sz"
    assert st._market_prefix("301308") == "sz"


def test_invalid_code_rejected():
    for bad in ("abc", "6033601", ""):
        try:
            st._is_code(bad)
        except st.StockError:
            pass
        else:
            raise AssertionError(f"{bad!r} 应被拒绝")


def test_routes_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    for path in (
        "/api/stock/{code}/detail",
        "/api/stock/{code}/news",
        "/api/stock/{code}/announcements",
        "/api/stock/{code}/comments",
        "/api/stock/{code}/yidong",
        "/api/stock/{code}/concepts",
    ):
        assert path in paths, path
