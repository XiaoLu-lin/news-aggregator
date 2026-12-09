"""连板天梯：单数据源拉取、归一化、快照落盘与读取。

设计取舍：
- 只用断线侠一个源；它已经把「连板梯队 + 晋级率 + 概念板块 + 一字/T字」都算好了，
  别的源需要自己推导连板数，反而对不上。
- 源站的 date 参数是无效的（实测 day / trade_date 等一律返回当天），所以历史只能靠
  每次抓取自己存。落盘日期必须用源站返回的 date：休市日源给的是上一交易日。
- 归一化时重算 probaby（= 成 / 总数），不信任源站字段，规则已用 5 组数据校验过。
- 排序留给前端：一次返回 160 行，7 种排序在浏览器里切无需再打后端。
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import date as date_cls
from typing import Any, TypedDict

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from ...core.exception import NotFoundError

logger = logging.getLogger(__name__)

API = "https://api.duanxianxia.com/vendor/stockdata/lianban_day.json"
SOURCE = "断线侠"
#: 盘中重复点刷新不重复打源站；refresh=true 绕过
TTL = 60.0
#: 单梯队股票数上限，源站异常膨胀时宁可截断也不要把响应撑爆
MAX_STOCKS = 500


class LianbanError(RuntimeError):
    """源站不可用或返回结构异常。"""


class LianbanStock(TypedDict):
    code: str
    name: str
    market: str
    status: str
    zf: float | None
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    pre_close: float | None
    ftime: str | None
    etime: str | None
    fund: int | None
    amount: int | None
    realsz: int | None
    realhs: float | None
    plate: str
    tag: str


class LianbanGroup(TypedDict):
    bannum: int
    title: str
    total: int
    jinji: int
    probaby: int
    stocks: list[LianbanStock]


class LianbanStats(TypedDict):
    sealed: int
    broken: int
    failed: int
    board_max: int


class LianbanData(TypedDict):
    date: str
    prev_date: str | None
    next_date: str | None
    source: str
    updated_at: int
    stats: LianbanStats
    groups: list[LianbanGroup]


def _num(value: Any) -> float | None:
    """源站价格字段是字符串、空值可能是 null；统一转成 float | None。"""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_payload(payload: Any) -> tuple[str, list[dict[str, Any]]]:
    """校验顶层结构，返回 (源站交易日, 原始梯队数组)。"""
    if not isinstance(payload, dict):
        raise LianbanError("连板天梯返回结构异常：顶层不是对象")

    day = str(payload.get("date") or "").strip()
    try:
        date_cls.fromisoformat(day)
    except ValueError as exc:
        raise LianbanError(f"连板天梯返回了无效日期：{day!r}") from exc

    groups = payload.get("data")
    if not isinstance(groups, list) or not groups:
        raise LianbanError("连板天梯返回结构异常：data 为空")
    return day, groups


def normalize(
    day: str, raw_groups: list[dict[str, Any]], captured_at: int
) -> LianbanData:
    """把源站梯队转成前端契约，重算晋级率与统计。

    保留源站给出的股票顺序（大致按首封时间），具体排序由前端按用户所选规则做。
    """
    groups: list[LianbanGroup] = []
    broken = failed = 0

    for raw in raw_groups:
        if not isinstance(raw, dict):
            continue
        bannum = _int(raw.get("bannum")) or 0
        if bannum <= 0:
            continue

        stocks: list[LianbanStock] = []
        for item in (raw.get("stocks") or [])[:MAX_STOCKS]:
            if not isinstance(item, dict):
                continue
            status = str(item.get("status") or "").strip()
            if status == "炸":
                broken += 1
            elif status == "败":
                failed += 1
            stocks.append(
                LianbanStock(
                    code=str(item.get("code") or "").strip(),
                    name=str(item.get("name") or "").strip(),
                    market=str(item.get("market") or "").strip(),
                    status=status,
                    zf=_num(item.get("zf")),
                    open=_num(item.get("open")),
                    high=_num(item.get("high")),
                    low=_num(item.get("low")),
                    close=_num(item.get("close")),
                    pre_close=_num(item.get("pre_close")),
                    ftime=str(item.get("ftime") or "") or None,
                    etime=str(item.get("etime") or "") or None,
                    fund=_int(item.get("fund")),
                    amount=_int(item.get("amount")),
                    realsz=_int(item.get("realsz")),
                    realhs=_num(item.get("realhs")),
                    plate=str(item.get("plate") or "").strip(),
                    tag=str(item.get("tag") or "").strip(),
                )
            )

        total = _int(raw.get("total"))
        if total is None:
            total = len(stocks)
        jinji = _int(raw.get("jinjiCount"))
        if jinji is None:
            jinji = sum(1 for s in stocks if s["status"] == "成")
        # 源站 probaby 只是展示值，自己按同一口径算，避免源站改算法后前后不一致
        probaby = round(jinji / total * 100) if total > 0 else 0

        groups.append(
            LianbanGroup(
                bannum=bannum,
                title=str(raw.get("title") or f"{bannum - 1}进{bannum}"),
                total=total,
                jinji=jinji,
                probaby=probaby,
                stocks=stocks,
            )
        )

    if not groups:
        raise LianbanError("连板天梯返回结构异常：没有可用梯队")

    groups.sort(key=lambda g: g["bannum"], reverse=True)
    sealed = sum(g["jinji"] for g in groups)
    board_max = max(
        (g["bannum"] for g in groups if any(s["status"] == "成" for s in g["stocks"])),
        default=0,
    )
    return LianbanData(
        date=day,
        prev_date=None,
        next_date=None,
        source=SOURCE,
        updated_at=captured_at,
        stats=LianbanStats(
            sealed=sealed, broken=broken, failed=failed, board_max=board_max
        ),
        groups=groups,
    )


async def fetch_live(client: httpx.AsyncClient) -> tuple[str, list[dict[str, Any]]]:
    """拉一次源站，结构异常统一转成 LianbanError。"""
    try:
        resp = await client.get(API)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001 - 源站故障带给上层转成可读错误
        raise LianbanError(f"{type(exc).__name__}: {exc}") from exc
    return parse_payload(payload)


#: 落盘用这 5 个键；prev_date / next_date 是读的时候按库里快照算出来的
_PERSISTED_KEYS = ("date", "source", "updated_at", "stats", "groups")


async def save_snapshot(
    factory: async_sessionmaker, data: LianbanData
) -> None:
    """同一交易日 upsert：盘中刷新会覆盖当天早先的快照。"""
    payload = json.dumps(
        {key: data[key] for key in _PERSISTED_KEYS},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    async with factory() as session:
        await session.execute(
            text(
                "INSERT INTO lianban_snapshots "
                "(date, payload, board_max, sealed_count, captured_at) "
                "VALUES (:date, :payload, :board_max, :sealed_count, :captured_at) "
                "ON CONFLICT(date) DO UPDATE SET "
                "payload = excluded.payload, "
                "board_max = excluded.board_max, "
                "sealed_count = excluded.sealed_count, "
                "captured_at = excluded.captured_at"
            ),
            {
                "date": data["date"],
                "payload": payload,
                "board_max": data["stats"]["board_max"],
                "sealed_count": data["stats"]["sealed"],
                "captured_at": data["updated_at"],
            },
        )
        await session.commit()


async def read_snapshot(factory: async_sessionmaker, day: str) -> LianbanData | None:
    """读历史快照；没有就是没有，不悄悄回落到当天。"""
    async with factory() as session:
        row = (
            await session.execute(
                text("SELECT payload FROM lianban_snapshots WHERE date = :day"),
                {"day": day},
            )
        ).mappings().first()
    if row is None:
        return None
    try:
        raw = json.loads(row["payload"])
        return LianbanData(
            date=raw["date"],
            prev_date=None,
            next_date=None,
            source=raw.get("source", SOURCE),
            updated_at=int(raw.get("updated_at") or 0),
            stats=raw["stats"],
            groups=raw["groups"],
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise LianbanError(f"快照 {day} 已损坏：{exc}") from exc


async def snapshot_dates(factory: async_sessionmaker) -> list[str]:
    """已积累的交易日，升序。"""
    async with factory() as session:
        rows = await session.execute(
            text("SELECT date FROM lianban_snapshots ORDER BY date")
        )
        return [row[0] for row in rows]


async def with_neighbors(
    factory: async_sessionmaker, data: LianbanData
) -> LianbanData:
    """给日期箭头补上前一天 / 后一天；没有快照的一侧返回 None。

    复制一份再改：latest 的返回值来自进程内缓存，原地写会污染缓存里的邻居，
    库里新增快照后缓存命中就再也更新不了箭头了。
    """
    data = dict(data)
    dates = await snapshot_dates(factory)
    if data["date"] in dates:
        i = dates.index(data["date"])
        data["prev_date"] = dates[i - 1] if i > 0 else None
        data["next_date"] = dates[i + 1] if i + 1 < len(dates) else None
    return data


class LadderCache:
    """当日快照的进程内 TTL 缓存（双检锁）。

    锁按事件循环延迟创建：测试里多次 asyncio.run 会换循环，复用旧锁会报
    "bound to a different event loop"。
    """

    def __init__(self, ttl: float = TTL) -> None:
        self.ttl = ttl
        self._data: tuple[float, LianbanData] | None = None
        self._lock: asyncio.Lock | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def _lock_for_loop(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._loop is not loop:
            self._lock = asyncio.Lock()
            self._loop = loop
        return self._lock

    async def latest(
        self,
        client: httpx.AsyncClient,
        factory: async_sessionmaker,
        *,
        refresh: bool = False,
    ) -> LianbanData:
        if not refresh and self._data and time.monotonic() - self._data[0] < self.ttl:
            return self._data[1]

        async with self._lock_for_loop():
            if not refresh and self._data and time.monotonic() - self._data[0] < self.ttl:
                return self._data[1]

            day, raw = await fetch_live(client)
            data = normalize(day, raw, int(time.time()))
            await save_snapshot(factory, data)
            self._data = (time.monotonic(), data)
            logger.info("连板天梯 %s：%d 梯队 / %d 只封板", day, len(data["groups"]), data["stats"]["sealed"])
            return data


#: API 层共用实例；不依赖启动期资源，测试可直接建独立的
ladder_cache = LadderCache()


async def get_ladder(
    client: httpx.AsyncClient,
    factory: async_sessionmaker,
    *,
    day: str | None = None,
    refresh: bool = False,
) -> LianbanData:
    """带 date 读快照；不带 date 拉最新并落盘。"""
    if day:
        data = await read_snapshot(factory, day)
        if data is None:
            raise NotFoundError(f"{day} 暂无连板天梯快照")
        return await with_neighbors(factory, data)

    latest = await ladder_cache.latest(client, factory, refresh=refresh)
    return await with_neighbors(factory, latest)


# ---------------------------------------------------------------------------
# 多日矩阵 / 列表 K 线：同源的两个只读接口，不落表。
# getLianbanRangeData 只有封板成功的股票、没有炸/败与晋级率分母，
# 因此不能拿来回补单日快照，只服务「多日」视图。
# ---------------------------------------------------------------------------

RANGE_API = "https://api.duanxianxia.com/req/getLianbanRangeData"
KLINE_API = "https://api.duanxianxia.com/req/getKlineByCodes"
#: 边界校验：防止一个请求把源站拉爆
MAX_RANGE_DAYS = 60
MAX_CODES = 200
SITE_HEADERS = {
    "Origin": "https://duanxianxia.com",
    "Referer": "https://duanxianxia.com/",
    "Content-Type": "application/x-www-form-urlencoded",
}


class RangeStock(TypedDict):
    code: str
    name: str
    zf: float | None
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    pre_close: float | None
    fund: int | None
    lianban: int
    reason: str
    ftime: str | None
    etime: str | None
    realsz: int | None
    realhs: float | None
    amount: int | None
    isup: bool
    bantype: str
    showHeightTag: bool


class RangeRow(TypedDict):
    height: int
    cells: dict[str, list[RangeStock]]


class LadderRange(TypedDict):
    start: str
    end: str
    dates: list[str]
    max_height: int
    rows: list[RangeRow]


class KlinePoint(TypedDict):
    date: str
    open: float | None
    close: float | None
    high: float | None
    low: float | None
    volume: float | None


class KlineStock(TypedDict):
    code: str
    date: str
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    pre_close: float | None
    ulimit: float | None
    dlimit: float | None
    amount: int | None
    fund: int | None
    kline: list[KlinePoint]


def _int_num(value: Any) -> int | None:
    """源站金额既可能是 int 也可能是 '4093350144.00' 字符串。"""
    num = _num(value)
    return int(num) if num is not None else None


async def fetch_range(
    client: httpx.AsyncClient, start: str, end: str
) -> dict[str, Any]:
    """拉多日矩阵。源站要求 form 里的日期是「起 - 止」，空格编码成 +。"""
    try:
        resp = await client.post(
            RANGE_API,
            data={"date": f"{start} - {end}"},
            headers=SITE_HEADERS,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001 - 源站故障统一转成可读错误
        raise LianbanError(f"{type(exc).__name__}: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("result") != "success":
        raise LianbanError(f"多日连板返回失败：{payload.get('result')!r}")
    return payload


def normalize_range(payload: dict[str, Any]) -> LadderRange:
    """把「高度 × 日期」矩阵转成前端契约；日期保持源站的降序。"""
    dates = [str(d) for d in (payload.get("dateList") or []) if isinstance(d, str)]
    raw_rows = payload.get("rows") or []
    if not dates or not isinstance(raw_rows, list) or not raw_rows:
        raise LianbanError("该区间没有交易日数据")

    rows: list[RangeRow] = []
    for raw in raw_rows:
        if not isinstance(raw, dict):
            continue
        height = _int(raw.get("height")) or 0
        if height <= 0:
            continue
        cells: dict[str, list[RangeStock]] = {}
        for day, items in (raw.get("cells") or {}).items():
            if not isinstance(items, list):
                continue
            stocks: list[RangeStock] = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                stocks.append(
                    RangeStock(
                        code=str(item.get("code") or "").strip(),
                        name=str(item.get("name") or "").strip(),
                        zf=_num(item.get("zf")),
                        open=_num(item.get("open")),
                        high=_num(item.get("high")),
                        low=_num(item.get("low")),
                        close=_num(item.get("close")),
                        pre_close=_num(item.get("pre_close")),
                        fund=_int_num(item.get("fund")),
                        lianban=_int(item.get("lianban")) or height,
                        reason=str(item.get("reason") or "").strip(),
                        ftime=str(item.get("ftime") or "") or None,
                        etime=str(item.get("etime") or "") or None,
                        realsz=_int_num(item.get("realsz")),
                        realhs=_num(item.get("realhs")),
                        amount=_int_num(item.get("amount")),
                        isup=bool(item.get("isup")),
                        bantype=str(item.get("bantype") or "").strip(),
                        showHeightTag=bool(item.get("showHeightTag")),
                    )
                )
            cells[str(day)] = stocks
        rows.append(RangeRow(height=height, cells=cells))

    if not rows:
        raise LianbanError("多日连板返回结构异常：没有可用梯队")
    rows.sort(key=lambda row: row["height"], reverse=True)
    return LadderRange(
        start=dates[-1],
        end=dates[0],
        dates=dates,
        max_height=_int(payload.get("maxHeight")) or rows[0]["height"],
        rows=rows,
    )


async def fetch_kline(
    client: httpx.AsyncClient, codes: list[str]
) -> list[dict[str, Any]]:
    """拉批量 K 线；gethis=1 才会带近 20 个交易日历史。"""
    try:
        resp = await client.post(
            KLINE_API,
            data={"codes": ",".join(codes), "gethis": "1"},
            headers=SITE_HEADERS,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        raise LianbanError(f"{type(exc).__name__}: {exc}") from exc
    if not isinstance(payload, list):
        raise LianbanError("K 线返回结构异常：顶层不是数组")
    return payload


def normalize_kline(payload: list[dict[str, Any]]) -> list[KlineStock]:
    """his_kline 每行是 [date, open, close, high, low, volume(手)]。"""
    out: list[KlineStock] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        points: list[KlinePoint] = []
        for row in item.get("his_kline") or []:
            if not isinstance(row, list) or len(row) < 6:
                continue
            points.append(
                KlinePoint(
                    date=str(row[0]),
                    open=_num(row[1]),
                    close=_num(row[2]),
                    high=_num(row[3]),
                    low=_num(row[4]),
                    volume=_num(row[5]),
                )
            )
        out.append(
            KlineStock(
                code=str(item.get("code") or "").strip(),
                date=str(item.get("date") or "").strip(),
                open=_num(item.get("open")),
                high=_num(item.get("high")),
                low=_num(item.get("low")),
                close=_num(item.get("close")),
                pre_close=_num(item.get("pre_close")),
                ulimit=_num(item.get("ulimit")),
                dlimit=_num(item.get("dlimit")),
                amount=_int_num(item.get("amount")),
                fund=_int_num(item.get("fund")),
                kline=points,
            )
        )
    return out


class TTLCache:
    """range / kline 用的通用只读缓存，按 key 存、按事件循环建锁。"""

    def __init__(self, ttl: float) -> None:
        self.ttl = ttl
        self._data: dict[Any, tuple[float, Any]] = {}
        self._locks: dict[Any, asyncio.Lock] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def _lock_for(self, key: Any) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._loop is not loop:
            self._locks.clear()
            self._loop = loop
        return self._locks.setdefault(key, asyncio.Lock())

    async def get(self, key: Any, loader: Any, *, refresh: bool = False) -> Any:
        if not refresh:
            hit = self._data.get(key)
            if hit and time.monotonic() - hit[0] < self.ttl:
                return hit[1]
        async with self._lock_for(key):
            if not refresh:
                hit = self._data.get(key)
                if hit and time.monotonic() - hit[0] < self.ttl:
                    return hit[1]
            value = await loader()
            self._data[key] = (time.monotonic(), value)
            return value


range_cache = TTLCache(30.0)
kline_cache = TTLCache(60.0)


async def get_range(
    client: httpx.AsyncClient, start: str, end: str, *, refresh: bool = False
) -> LadderRange:
    async def loader() -> LadderRange:
        return normalize_range(await fetch_range(client, start, end))

    return await range_cache.get((start, end), loader, refresh=refresh)


async def get_kline(
    client: httpx.AsyncClient, codes: list[str], *, refresh: bool = False
) -> list[KlineStock]:
    key = tuple(codes)

    async def loader() -> list[KlineStock]:
        return normalize_kline(await fetch_kline(client, codes))

    return await kline_cache.get(key, loader, refresh=refresh)


__all__ = [
    "API",
    "KLINE_API",
    "MAX_CODES",
    "MAX_RANGE_DAYS",
    "RANGE_API",
    "SOURCE",
    "KlinePoint",
    "KlineStock",
    "LadderCache",
    "LadderData",
    "LadderRange",
    "LianbanError",
    "RangeRow",
    "RangeStock",
    "TTLCache",
    "fetch_kline",
    "fetch_live",
    "fetch_range",
    "get_kline",
    "get_ladder",
    "get_range",
    "kline_cache",
    "ladder_cache",
    "normalize",
    "normalize_kline",
    "normalize_range",
    "parse_payload",
    "range_cache",
    "read_snapshot",
    "save_snapshot",
    "snapshot_dates",
    "with_neighbors",
]
