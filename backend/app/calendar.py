"""财经日历：东方财富 RPT_CPH_FECALENDAR（单数据源）。

和快讯刻意分开：
- 日历是「将发生」，快讯是「已发生」；不写进 news 表，也不进 20 秒采集调度。
- 第一版不落表：进程内 TTL 缓存即可，免得为「未来事件」再写一套过期清理。
- 只输出事件清单，不做多源聚合、不做统计。

时间口径：东财 START_DATE 是北京时间字符串且不带时区。容器常跑在 UTC，
若用 date.today()，北京时间 00:00-08:00 之间会取到「昨天」，所以这里统一
按 CST 取当天；事件时间只做字符串切分，不换算 unix 时间戳，避免二次偏移。
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal, TypedDict

import httpx

logger = logging.getLogger(__name__)

CST = timezone(timedelta(hours=8))
WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

API = "https://datacenter-web.eastmoney.com/api/data/v1/get"
REPORT = "RPT_CPH_FECALENDAR"
PAGE_SIZE = 100
#: 一周最多两页，留 10 页余量防源站把 pageSize 调小
MAX_PAGES = 10
#: 详情正文很长（历史事件有几百字），截断避免整个响应被 CONTENT 撑大
MAX_CONTENT = 400
#: 日历一天内不会变，缓存 1 小时足够，别跟着快讯一起高频打源站
TTL = 3600.0

CalendarRange = Literal["today", "week"]


class CalendarError(RuntimeError):
    """源站不可用或返回结构异常，用来给接口明确报错而不是静默给空清单。"""


class CalendarEvent(TypedDict):
    id: str
    date: str
    time: str
    name: str
    type: str
    content: str
    city: str


class CalendarDay(TypedDict):
    date: str
    weekday: str
    count: int
    events: list[CalendarEvent]


class CalendarData(TypedDict):
    range: CalendarRange
    start: str
    end: str
    source: str
    updated_at: int
    count: int
    days: list[CalendarDay]


def date_window(period: CalendarRange) -> tuple[date, date]:
    """按北京时间算查询区间。today=当天；week=含当天在内的未来 7 天。"""
    today = datetime.now(CST).date()
    if period == "today":
        return today, today
    return today, today + timedelta(days=6)


def parse_rows(
    rows: list[dict[str, Any]], start: date, end: date
) -> list[CalendarEvent]:
    """把东财原始行转成事件清单：过滤区间、去重、补默认类型。

    去重键是 (FE_CODE, 日期)，没有 FE_CODE 时回落到 (名称, 日期)。历史数据里
    同一事件会同时存 00:00 和 09:00 两条、FE_CODE 相同，只有按「天」而不是
    「完整时间戳」才能并掉。反过来 FE_TYPE 为空的行（央行逆回购到期、外储
    发布等）是重要事件，必须保留，只在展示上归到「其他」。
    """
    seen: set[tuple[str, str]] = set()
    out: list[CalendarEvent] = []

    for row in rows:
        raw = str(row.get("START_DATE") or "").strip()
        if len(raw) < 10:
            continue
        try:
            day = date.fromisoformat(raw[:10])
        except ValueError:
            continue
        if not (start <= day <= end):
            continue

        name = str(row.get("FE_NAME") or "").strip()
        if not name:
            continue
        code = str(row.get("FE_CODE") or "").strip()
        key = (code or name, day.isoformat())
        if key in seen:
            continue
        seen.add(key)

        hhmm = raw[11:16] if len(raw) >= 16 else ""
        # 00:00 在这份数据里表示「未给具体时刻」，标成全天而不是午夜
        label = "全天" if hhmm in ("", "00:00") else hhmm
        content = str(row.get("CONTENT") or "").strip()
        if len(content) > MAX_CONTENT:
            content = content[:MAX_CONTENT] + "…"

        out.append(
            CalendarEvent(
                id=f"{code or name}@{day.isoformat()}",
                date=day.isoformat(),
                time=label,
                name=name,
                type=str(row.get("FE_TYPE") or "").strip() or "其他",
                content=content,
                city=str(row.get("CITY") or "").strip(),
            )
        )

    # 全天排最前，其余按时分；同名再按名称兜底，保证顺序稳定
    out.sort(key=lambda e: (e["date"], "" if e["time"] == "全天" else e["time"], e["name"]))
    return out


def group_by_day(events: list[CalendarEvent]) -> list[CalendarDay]:
    """按日期分组，只输出有事件的日期。"""
    buckets: dict[str, list[CalendarEvent]] = {}
    for ev in events:
        buckets.setdefault(ev["date"], []).append(ev)

    days: list[CalendarDay] = []
    for d in sorted(buckets):
        day = date.fromisoformat(d)
        days.append(
            CalendarDay(
                date=d,
                weekday=WEEKDAYS[day.weekday()],
                count=len(buckets[d]),
                events=buckets[d],
            )
        )
    return days


async def fetch_events(
    client: httpx.AsyncClient, start: date, end: date
) -> list[CalendarEvent]:
    """分页拉取区间内全部事件。"""
    flt = f"(START_DATE>='{start.isoformat()}')(START_DATE<='{end.isoformat()}')"
    rows: list[dict[str, Any]] = []

    for page in range(1, MAX_PAGES + 1):
        try:
            resp = await client.get(
                API,
                params={
                    "reportName": REPORT,
                    "columns": "ALL",
                    "pageNumber": str(page),
                    "pageSize": str(PAGE_SIZE),
                    "sortColumns": "START_DATE",
                    "sortTypes": "1",
                    "filter": flt,
                },
                headers={"Referer": "https://data.eastmoney.com/"},
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:  # noqa: BLE001 - 源站异常统一转成可读错误
            raise CalendarError(f"{type(exc).__name__}: {exc}") from exc

        if payload.get("success") is False or payload.get("result") is None:
            raise CalendarError(
                f"东财日历返回失败：{payload.get('message') or 'result 为空'}"
            )

        result = payload["result"]
        batch = result.get("data") or []
        if not isinstance(batch, list):
            raise CalendarError("东财日历返回结构异常：result.data 不是数组")
        rows.extend(batch)

        try:
            pages = int(result.get("pages") or 1)
        except (TypeError, ValueError):
            pages = 1
        # 空结果属于「这天确实没安排」，不是故障，交给上层返回空清单
        if not batch or page >= pages:
            break
    else:
        logger.warning("财经日历超过 %d 页，只取前 %d 页", MAX_PAGES, MAX_PAGES)

    return parse_rows(rows, start, end)


async def load_calendar(
    client: httpx.AsyncClient, period: CalendarRange
) -> CalendarData:
    """拉一次源站并组装成前端要的形状。"""
    start, end = date_window(period)
    events = await fetch_events(client, start, end)
    return CalendarData(
        range=period,
        start=start.isoformat(),
        end=end.isoformat(),
        source="东方财富",
        updated_at=int(time.time()),
        count=len(events),
        days=group_by_day(events),
    )


class CalendarCache:
    """按视图分别缓存，TTL 内不重复打源站。

    锁按 key 延迟创建，避免模块级 asyncio.Lock 跨事件循环绑定；
    双检锁防止并发请求同时击穿到源站。
    """

    def __init__(self, ttl: float = TTL) -> None:
        self.ttl = ttl
        self._data: dict[CalendarRange, tuple[float, CalendarData]] = {}
        self._locks: dict[CalendarRange, asyncio.Lock] = {}

    async def get(
        self,
        client: httpx.AsyncClient,
        period: CalendarRange,
        *,
        refresh: bool = False,
    ) -> CalendarData:
        """取日历数据。

        Args:
            client: 共享 HTTP 客户端。
            period: today / week。
            refresh: True 时跳过缓存强制重拉，供界面上的「刷新」按钮使用。
        """
        if not refresh:
            hit = self._data.get(period)
            if hit and time.monotonic() - hit[0] < self.ttl:
                return hit[1]

        lock = self._locks.setdefault(period, asyncio.Lock())
        async with lock:
            if not refresh:
                hit = self._data.get(period)
                if hit and time.monotonic() - hit[0] < self.ttl:
                    return hit[1]
            data = await load_calendar(client, period)
            self._data[period] = (time.monotonic(), data)
            logger.info(
                "财经日历 %s：%d 条 / %d 天", period, data["count"], len(data["days"])
            )
            return data


#: API 层共用的实例。放在模块里而不是 app.state，是因为日历不依赖任何
#: 启动期资源，测试里也能直接换一个独立实例。
calendar_cache = CalendarCache()

__all__ = [
    "CalendarCache",
    "CalendarData",
    "CalendarError",
    "CalendarEvent",
    "CalendarRange",
    "calendar_cache",
    "date_window",
    "fetch_events",
    "group_by_day",
    "load_calendar",
    "parse_rows",
]
