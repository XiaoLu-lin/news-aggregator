"""财经日历的回归测试。

不打真实网络：源站请求用 httpx.MockTransport 顶掉；异步统一用 asyncio.run
包一层，和现有测试保持一致（不引入 pytest-asyncio）。
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app.modules.calendar import service as cal


def row(
    start: str,
    name: str,
    code: str = "",
    typ: str = "经济数据",
    content: str = "",
    city: str = "",
) -> dict[str, str]:
    """造一行东财原始数据。"""
    return {
        "START_DATE": start,
        "FE_NAME": name,
        "FE_CODE": code,
        "FE_TYPE": typ,
        "CONTENT": content,
        "CITY": city,
    }


D0 = date(2026, 12, 8)


def mock_client(payload: dict, calls: list[int]) -> httpx.AsyncClient:
    """返回一个只回同一份 payload 的假客户端，并记录请求次数。"""

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json=payload)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


# ---------------- 纯函数：时间口径 ----------------


def test_date_window_today_is_single_day():
    start, end = cal.date_window("today")
    assert start == end
    # 必须按北京时间取「今天」，不能跟容器 UTC 时区走
    assert start == datetime.now(timezone(timedelta(hours=8))).date()


def test_date_window_week_covers_seven_days():
    start, end = cal.date_window("week")
    assert (end - start).days == 6
    assert start == cal.date_window("today")[0]


def test_date_window_uses_cst_across_utc_midnight(monkeypatch):
    """UTC 12/7 17:00 = 北京 12/8 01:00，今天必须是 12/8 而不是 12/7。"""

    class Frozen:
        @staticmethod
        def now(tz=None):
            base = datetime(2026, 12, 7, 17, 0, tzinfo=timezone.utc)
            return base.astimezone(tz) if tz else base

    monkeypatch.setattr(cal, "datetime", Frozen)
    assert cal.date_window("today") == (date(2026, 12, 8), date(2026, 12, 8))


# ---------------- 纯函数：解析与去重 ----------------


def test_parse_rows_dedups_same_code_same_day():
    """同一事件 00:00 / 09:00 两条、FE_CODE 相同，按「天」并成一条。"""
    rows = [
        row("2026-12-08 00:00:00", "中共一大", code="10845374"),
        row("2026-12-08 09:00:00", "中共一大", code="10845374"),
    ]
    out = cal.parse_rows(rows, D0, D0)
    assert len(out) == 1
    assert out[0]["id"] == "10845374@2026-12-08"
    assert out[0]["time"] == "全天"
    assert out[0]["date"] == "2026-12-08"


def test_parse_rows_keeps_untyped_events():
    """FE_TYPE 为空是央行操作/外储发布等重要事件，必须保留并归到「其他」。"""
    rows = [
        row("2026-12-08 00:00:00", "欧元集团会议", code="A", typ=""),
        row("2026-12-08 09:20:00", "5000亿逆回购到期", code="B", typ=""),
        row("2026-12-08 00:00:00", "", code="C"),  # 无名称，跳过
    ]
    out = cal.parse_rows(rows, D0, D0)
    assert len(out) == 2
    assert all(e["type"] == "其他" for e in out)
    # 全天排最前，再按时分
    assert [e["time"] for e in out] == ["全天", "09:20"]


def test_parse_rows_filters_out_of_range_and_truncates_content():
    rows = [
        row("2026-12-07 00:00:00", "昨天", code="X"),
        row("2026-12-09 00:00:00", "明天", code="Y"),
        row("2026-12-08 10:00:00", "今天", code="Z", content="字" * 500, city="上海市"),
        row("bad-date", "坏数据", code="W"),
    ]
    out = cal.parse_rows(rows, D0, D0)
    assert len(out) == 1
    assert out[0]["time"] == "10:00"
    assert out[0]["city"] == "上海市"
    assert len(out[0]["content"]) == cal.MAX_CONTENT + 1  # 含省略号
    assert out[0]["content"].endswith("…")


# ---------------- 分组 ----------------


def test_group_by_day_groups_and_counts():
    events = cal.parse_rows(
        [
            row("2026-12-08 09:00:00", "甲", code="1"),
            row("2026-12-08 10:00:00", "乙", code="2"),
            row("2026-12-09 00:00:00", "丙", code="3"),
        ],
        D0,
        date(2026, 12, 14),
    )
    days = cal.group_by_day(events)
    assert len(days) == 2
    assert days[0]["date"] == "2026-12-08"
    assert days[0]["count"] == 2
    assert days[0]["weekday"] == "周二"
    assert days[1]["date"] == "2026-12-09"
    assert days[1]["count"] == 1
    # 没有事件的日期不出现在清单里
    assert all(d["count"] > 0 for d in days)


# ---------------- 源站拉取 + 缓存 ----------------


def test_fetch_events_follows_pagination():
    """pages=2 时要翻到第 2 页，两页数据合并。"""
    seen_pages: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = request.url.params["pageNumber"]
        seen_pages.append(page)
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {
                    "pages": 2,
                    "data": [
                        row("2026-12-08 09:00:00", f"事件{page}", code=f"c{page}")
                    ],
                },
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await cal.fetch_events(client, D0, D0)

    events = asyncio.run(run())
    assert seen_pages == ["1", "2"]
    assert [e["name"] for e in events] == ["事件1", "事件2"]


def test_fetch_events_empty_result_is_not_an_error():
    """区间内确实没安排时返回空清单，不能误报成源站故障。"""
    payload = {"success": True, "result": {"pages": 0, "data": []}}
    calls: list[int] = []

    async def run():
        async with mock_client(payload, calls) as client:
            return await cal.fetch_events(client, D0, D0)

    assert asyncio.run(run()) == []
    assert len(calls) == 1


def test_fetch_events_reports_source_failure():
    payload = {"success": False, "result": None, "message": "参数错误"}
    calls: list[int] = []

    async def run():
        async with mock_client(payload, calls) as client:
            return await cal.fetch_events(client, D0, D0)

    with pytest.raises(cal.CalendarError, match="参数错误"):
        asyncio.run(run())


def _ok_payload() -> dict:
    """构造「今天就有一条事件」的成功响应。

    事件日期必须取当天：日历接口会按 date_window 过滤区间，写死某一天会让
    测试在第二天自动失败——这正是它之前潜伏的问题（12-08 写的，12-09 就挂了）。
    """
    today = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    return {
        "success": True,
        "result": {
            "pages": 1,
            "data": [row(f"{today} 09:00:00", "示例事件", code="c1")],
        },
    }


def test_cache_avoids_repeated_source_calls():
    calls: list[int] = []
    cache = cal.CalendarCache(ttl=60)

    async def run():
        async with mock_client(_ok_payload(), calls) as client:
            first = await cache.get(client, "today")
            second = await cache.get(client, "today")
            return first, second

    first, second = asyncio.run(run())
    assert len(calls) == 1, "TTL 内第二次应直接命中缓存"
    assert first is second
    assert first["count"] == 1
    assert first["source"] == "东方财富"


def test_cache_refetches_after_ttl_expires():
    calls: list[int] = []
    cache = cal.CalendarCache(ttl=0)  # 0 秒 = 每次都过期

    async def run():
        async with mock_client(_ok_payload(), calls) as client:
            await cache.get(client, "week")
            await cache.get(client, "week")

    asyncio.run(run())
    assert len(calls) == 2


def test_cache_coalesces_concurrent_requests():
    """并发首请求只放一个去打源站（双检锁）。"""
    calls: list[int] = []
    cache = cal.CalendarCache(ttl=60)

    async def run():
        async with mock_client(_ok_payload(), calls) as client:
            return await asyncio.gather(*[cache.get(client, "today") for _ in range(5)])

    results = asyncio.run(run())
    assert len(calls) == 1
    assert all(r is results[0] for r in results)


def test_cache_refresh_bypasses_ttl():
    """refresh=True 必须绕过 TTL，否则界面上的「刷新」按钮点了没反应。"""
    calls: list[int] = []
    cache = cal.CalendarCache(ttl=3600)

    async def run():
        async with mock_client(_ok_payload(), calls) as client:
            await cache.get(client, "today")
            await cache.get(client, "today")
            await cache.get(client, "today", refresh=True)

    asyncio.run(run())
    assert len(calls) == 2, "前两次命中缓存，第三次带 refresh 应重新拉取"
