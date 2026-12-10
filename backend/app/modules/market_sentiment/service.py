"""市场情绪抓取与落库：东财公开接口，按交易日统计全市场涨跌家数。

时序：收盘后（15:20）由 retention 式常驻任务调用 fetch_and_save 抓当日；
手动回填也走同一入口（scripts/fetch_market_sentiment.py）。
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import date as date_cls, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker

from .models import MarketSentiment

logger = logging.getLogger(__name__)

EM_UT = "bd1d9ddb04089700cf9c27f6f7426281"
ZT_UT = "7eea3edcaed734bea9cbfc24409ed989"
CLIST_URL = "https://push2.eastmoney.com/api/qt/clist/get"
KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
ZT_URL = "https://push2ex.eastmoney.com/getTopicZTPool"
DT_URL = "https://push2ex.eastmoney.com/getTopicDTPool"

# 北京时间
CST = timezone(timedelta(hours=8))


def is_kept(code: str, name: str) -> bool:
    """只留 6 位沪深 A 股，去掉 ST/*ST 与北交所（4/8 开头）。"""
    if len(code) != 6 or not code.isdigit() or code.startswith(("4", "8")):
        return False
    return "ST" not in name.upper()


async def get_universe(client: httpx.AsyncClient) -> dict[str, tuple[str, int]]:
    """全市场代码 -> (名称, 市场 f13: 0深/1沪)。"""
    base = {
        "pn": 1, "pz": 100, "po": 1, "np": 1, "ut": EM_UT,
        "fltt": 2, "invt": 2, "fid": "f12",
        "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048",
        "fields": "f12,f13,f14",
    }
    r = await client.get(CLIST_URL, params=base, timeout=20)
    r.raise_for_status()
    total = int((r.json().get("data") or {}).get("total") or 0)
    if total == 0:
        return {}

    async def fetch(pn: int) -> list[tuple[str, str, int]]:
        for attempt in range(3):
            try:
                rr = await client.get(CLIST_URL, params={**base, "pn": pn}, timeout=20)
                rr.raise_for_status()
                diff = (rr.json().get("data") or {}).get("diff") or []
                return [(d["f12"], d["f14"], int(d["f13"])) for d in diff]
            except Exception:
                if attempt == 2:
                    return []
                await asyncio.sleep(0.5 * (attempt + 1))
        return []

    # 分页并发限 8，避免触发限流
    sem = asyncio.Semaphore(8)

    async def limited(pn: int):
        async with sem:
            return await fetch(pn)

    results = await asyncio.gather(*(limited(pn) for pn in range(1, (total + 99) // 100 + 1)))
    return {
        code: (name, market)
        for batch in results
        for code, name, market in batch
        if is_kept(code, name)
    }


async def get_pool(client: httpx.AsyncClient, day: str) -> tuple[int, int]:
    """涨停/跌停家数 + 连板股数。"""
    params = {
        "ut": ZT_UT, "dpt": "wz.ztzt", "Pageindex": 0,
        "pagesize": 600, "sort": "fbt:asc", "date": day,
    }
    r = await client.get(ZT_URL, params=params, timeout=20)
    r.raise_for_status()
    data = r.json().get("data") or {}
    pool = data.get("pool") or []
    return int(data.get("tc") or len(pool)), sum(1 for p in pool if (p.get("lbc") or 0) >= 2)


async def get_limit_down(client: httpx.AsyncClient, day: str) -> int:
    params = {
        "ut": ZT_UT, "dpt": "wz.ztzt", "Pageindex": 0,
        "pagesize": 600, "sort": "fund:asc", "date": day,
    }
    r = await client.get(DT_URL, params=params, timeout=20)
    r.raise_for_status()
    data = r.json().get("data") or {}
    return int(data.get("tc") or len(data.get("pool") or []))


async def is_trading_day(client: httpx.AsyncClient, day: date_cls | None = None) -> bool:
    """交易日判断：涨停池当天返回 data 即开盘；周末直接 False。

    day=None 时用北京时间今天。
    """
    d = day or datetime.now(CST).date()
    if d.weekday() >= 5:
        return False
    try:
        params = {
            "ut": ZT_UT, "dpt": "wz.ztzt", "Pageindex": 0,
            "pagesize": 1, "sort": "fbt:asc", "date": d.strftime("%Y%m%d"),
        }
        r = await client.get(ZT_URL, params=params, timeout=15)
        r.raise_for_status()
        # 非交易日源站返回 data:null
        return r.json().get("data") is not None
    except Exception as exc:
        logger.warning("交易日判断失败（按非交易日处理）：%s", exc)
        return False


async def get_changes(
    client: httpx.AsyncClient,
    universe: dict[str, tuple[str, int]],
) -> dict[str, dict[str, float]]:
    """逐股日 K -> {code: {date: 涨跌幅%}}，fqt=0 不复权。"""
    sem = asyncio.Semaphore(24)

    async def one(code: str, market: int) -> tuple[str, dict[str, float]]:
        params = {
            "secid": f"{market}.{code}",
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f53,f59",
            "klt": 101, "fqt": 0, "end": 20991231, "lmt": 15, "ut": EM_UT,
        }
        async with sem:
            for attempt in range(3):
                try:
                    r = await client.get(KLINE_URL, params=params, timeout=20)
                    r.raise_for_status()
                    changes: dict[str, float] = {}
                    for line in (r.json().get("data") or {}).get("klines") or []:
                        parts = line.split(",")
                        if len(parts) < 3:
                            continue
                        try:
                            changes[parts[0]] = float(parts[2])
                        except ValueError:
                            continue
                    return code, changes
                except Exception:
                    if attempt == 2:
                        return code, {}
                    await asyncio.sleep(0.3 * (attempt + 1))
        return code, {}

    results = await asyncio.gather(*(one(c, m) for c, (_, m) in universe.items()))
    return dict(results)


async def fetch_and_save(
    client: httpx.AsyncClient,
    factory: async_sessionmaker,
    *,
    start: str | None = None,
    end: str | None = None,
) -> list[dict[str, Any]]:
    """抓取并落库。默认抓最近一个交易日；传 start/end 回填区间（YYYYMMDD）。"""
    universe = await get_universe(client)
    if not universe:
        logger.warning("全市场清单为空，跳过抓取")
        return []
    logger.info("股票池 %d 只（已剔除 ST/北交所）", len(universe))

    if start and end:
        days = []
        cur = date_cls(int(start[:4]), int(start[4:6]), int(start[6:]))
        last = date_cls(int(end[:4]), int(end[4:6]), int(end[6:]))
        while cur <= last:
            days.append(cur.strftime("%Y%m%d"))
            cur += timedelta(days=1)
    else:
        days = [datetime.now(CST).strftime("%Y%m%d")]

    zt: dict[str, tuple[int, int]] = {}
    dt: dict[str, int] = {}
    for day in days:
        try:
            zt[day] = await get_pool(client, day)
            dt[day] = await get_limit_down(client, day)
        except Exception as exc:
            logger.warning("%s 涨跌停池抓取失败：%s", day, exc)

    changes = await get_changes(client, universe)
    all_dates = {d for m in changes.values() for d in m}
    if start and end:
        iso_start = f"{start[:4]}-{start[4:6]}-{start[6:]}"
        iso_end = f"{end[:4]}-{end[4:6]}-{end[6:]}"
        dates = sorted(d for d in all_dates if iso_start <= d <= iso_end)
    else:
        dates = sorted(all_dates)

    rows: list[dict[str, Any]] = []
    for d in dates:
        day_key = d.replace("-", "")
        up = down = big_up = big_down = 0
        for code in universe:
            chg = changes.get(code, {}).get(d)
            if chg is None:
                continue
            if chg > 0:
                up += 1
            elif chg < 0:
                down += 1
            if chg > 5:
                big_up += 1
            elif chg < -5:
                big_down += 1
        limit_up, consecutive = zt.get(day_key, (0, 0))
        rows.append({
            "date": d, "up": up, "down": down,
            "limit_up": limit_up, "limit_down": dt.get(day_key, 0),
            "up_over_5": big_up, "down_over_5": big_down,
            "consecutive": consecutive, "universe": len(universe),
        })

    async with factory() as session:
        for r in rows:
            existing = await session.get(MarketSentiment, r["date"])
            if existing is None:
                session.add(MarketSentiment(
                    date=r["date"], up_count=r["up"], down_count=r["down"],
                    limit_up=r["limit_up"], limit_down=r["limit_down"],
                    up_over_5=r["up_over_5"], down_over_5=r["down_over_5"],
                    consecutive=r["consecutive"], universe=r["universe"],
                    captured_at=int(time.time()),
                ))
            else:
                existing.up_count = r["up"]
                existing.down_count = r["down"]
                existing.limit_up = r["limit_up"]
                existing.limit_down = r["limit_down"]
                existing.up_over_5 = r["up_over_5"]
                existing.down_over_5 = r["down_over_5"]
                existing.consecutive = r["consecutive"]
                existing.universe = r["universe"]
                existing.captured_at = int(time.time())
        await session.commit()
    logger.info("市场情绪已落库 %d 行", len(rows))
    return rows


__all__ = ["fetch_and_save", "is_trading_day"]
