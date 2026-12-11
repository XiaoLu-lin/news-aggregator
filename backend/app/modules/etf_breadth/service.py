"""ETF 分时累计成交额：抓取 → 聚合 → 落库。

数据源：东方财富两个公开接口（无需登录/加密参数）：
1. push2/clist/get      ETF 全集清单（fs=b:MK0021..24，pz=100，17 页）
2. push2/trends2/get    单只 ETF 分时（241 点，f57=每分钟成交额）

分类：接口不提供「跟踪指数」字段，靠 f14 名称前缀匹配 11 个类别。

两个坑（都在这里兜住）：
- trends2 走 push2 域名：push2his 会被源站拒连（curl 52 / UND_ERR_SOCKET），同路径数据一致。
- 交易日取自分时时间戳（"2026-12-10 09:30" -> 2026-12-10），取不到才回退北京时间当天。
  凌晨/盘前抓到的是**上一交易日**的完整曲线，用 today() 会把 12-10 的数据记成 12-11。
"""
from __future__ import annotations

import asyncio
import json
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker

from .models import EtfBreadthSnapshot

CST = timezone(timedelta(hours=8))

UA = {"User-Agent": "Mozilla/5.0 Chrome/138", "Referer": "https://quote.eastmoney.com/"}
EM_UT = "bd1d9ddb04089700cf9c27f6f7426281"
CLIST_URL = "https://push2.eastmoney.com/api/qt/clist/get"
TRENDS_URL = "https://push2.eastmoney.com/api/qt/stock/trends2/get"
SINA_LIST = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"

# 11 类：类别名 -> 名称前缀（按顺序匹配，先长后短避免「创业板50」被「创业板」吃掉）
CATEGORIES: list[tuple[str, tuple[str, ...]]] = [
    ("创业板50", ("创业板50",)),
    ("创业板", ("创业板",)),
    ("中证1000", ("中证1000",)),
    ("中证2000", ("中证2000",)),
    ("中证500", ("中证500",)),
    ("沪深300", ("沪深300",)),
    ("上证50", ("上证50",)),
    ("上证指数", ("上证指数", "上证综指")),
    ("科创50", ("科创50",)),
    ("科创半导体", ("科创半导体", "科创芯片")),
    ("中证A500", ("A500",)),
]

FETCH_CONCURRENCY = 2  # 拉 300 只分时，2 并发够快也不会被源站限流


def classify(name: str) -> str | None:
    """按 ETF 名称前缀归类；返回 None 表示不属于 11 类（含货币基金）。"""
    for category, prefixes in CATEGORIES:
        for prefix in prefixes:
            if name.startswith(prefix):
                return category
    return None


async def get_universe_from_sina(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    """降级：东财清单被限流时用新浪 ETF 列表（每页 100，约 17 页）。"""
    items: list[dict[str, Any]] = []
    for page_no in range(1, 20):
        try:
            r = await client.get(
                SINA_LIST,
                params={"page": page_no, "num": 100, "sort": "symbol", "node": "etf_hq_fund"},
                headers={"User-Agent": "Mozilla/5.0"},  # 不带东财 Referer，新浪会拒绝
                timeout=12,
            )
            r.raise_for_status()
            batch = r.json()
        except Exception:
            break
        if not batch:
            break
        items.extend(batch)
        await asyncio.sleep(0.1)
    # 新浪字段 -> 东财形态；市场从代码首位推断（5/6 沪=1，1/3 深=0）
    out: list[dict[str, Any]] = []
    for d in items:
        code = str(d.get("code") or "")
        if len(code) != 6 or not code.isdigit():
            continue
        out.append({
            "f12": code,
            "f13": 1 if code.startswith(("5", "6")) else 0,
            "f14": str(d.get("name") or ""),
            "f6": float(d.get("amount") or 0),
        })
    return out


async def get_universe(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    """ETF 全集，返回已按 11 类过滤的候选。东财清单失败时降级到新浪。"""
    base = {
        "pn": 1, "pz": 100, "po": 1, "np": 1, "ut": EM_UT,
        "fltt": 2, "invt": 2, "fid": "f6",
        "fs": "b:MK0021,b:MK0022,b:MK0023,b:MK0024",
        "fields": "f12,f13,f14,f6",
    }

    async def page(pn: int) -> list[dict[str, Any]]:
        for attempt in range(4):
            try:
                r = await client.get(CLIST_URL, params={**base, "pn": pn}, timeout=15)
                r.raise_for_status()
                return (r.json().get("data") or {}).get("diff") or []
            except Exception:
                if attempt == 3:
                    return []
                await asyncio.sleep(0.12 * (attempt + 1))
        return []

    pages = await asyncio.gather(*(page(pn) for pn in range(1, 18)))
    all_items = [d for batch in pages for d in batch]
    if not all_items:
        all_items = await get_universe_from_sina(client)

    picked: list[dict[str, Any]] = []
    for d in all_items:
        category = classify(d.get("f14", ""))
        if category:
            picked.append({
                "code": d["f12"], "market": int(d["f13"]),
                "name": d["f14"], "category": category,
                "amount": float(d.get("f6") or 0),
            })
    return picked


async def get_trends(
    client: httpx.AsyncClient,
    item: dict[str, Any],
    sem: asyncio.Semaphore,
) -> dict[str, float]:
    """单只 ETF 分时：返回 {"YYYY-MM-DD HH:MM": 分钟成交额(元)}，保留日期用于定交易日。"""
    params = {
        "secid": f"{item['market']}.{item['code']}",
        "fields1": "f1,f2,f3,f4,f5,f6,f7,f8",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58",
        "iscr": 0, "ndays": 1, "ut": EM_UT,
    }
    async with sem:
        for attempt in range(4):
            try:
                r = await client.get(TRENDS_URL, params=params, timeout=15)
                r.raise_for_status()
                trends = (r.json().get("data") or {}).get("trends") or []
                out: dict[str, float] = {}
                for line in trends:
                    parts = line.split(",")
                    if len(parts) < 7:
                        continue
                    try:
                        out[parts[0]] = float(parts[6])  # f57 分钟成交额
                    except ValueError:
                        continue
                return out
            except Exception:
                if attempt == 3:
                    return {}
                await asyncio.sleep(0.12 * (attempt + 1))
    return {}


def aggregate(
    universe: list[dict[str, Any]],
    trends: list[tuple[dict[str, Any], dict[str, float]]],
) -> tuple[str, dict[str, Any]]:
    """按类别累加分钟成交额，返回 (真实交易日, payload)。

    times 只保留 HH:MM（前端直接当刻度标签用）；日期单独从时间戳里取出。
    """
    by_cat: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    days: set[str] = set()
    for item, minute_amount in trends:
        category = item["category"]
        for stamp, amount in minute_amount.items():
            day, _, hhmm = stamp.partition(" ")
            if not hhmm:  # 源只给 HH:MM 时取不到日期，走回退
                hhmm = day
            else:
                days.add(day)
            by_cat[category][hhmm] += amount

    all_times = sorted({t for minutes in by_cat.values() for t in minutes})
    series: dict[str, list[float]] = {}
    for category, _ in CATEGORIES:
        cumulative = 0.0
        values: list[float] = []
        for t in all_times:
            cumulative += by_cat[category].get(t, 0.0)
            values.append(round(cumulative / 1e8, 4))
        series[category] = values

    trade_date = max(days) if days else datetime.now(CST).date().isoformat()
    payload: dict[str, Any] = {
        "times": all_times,
        "series": series,
        "etf_count": len(universe),
        "category_counts": dict(Counter(i["category"] for i in universe)),
    }
    return trade_date, payload


async def build_snapshot(client: httpx.AsyncClient) -> tuple[str, dict[str, Any]]:
    """抓全量并聚合。空数据时 payload.times 为空，调用方自行判断。"""
    universe = await get_universe(client)
    if not universe:
        return datetime.now(CST).date().isoformat(), {
            "times": [], "series": {}, "etf_count": 0, "category_counts": {},
        }
    sem = asyncio.Semaphore(FETCH_CONCURRENCY)
    results = await asyncio.gather(*(get_trends(client, item, sem) for item in universe))
    return aggregate(universe, list(zip(universe, results)))


async def save_snapshot(
    factory: async_sessionmaker,
    trade_date: str,
    payload: dict[str, Any],
) -> None:
    """按交易日 upsert：同一天重跑覆盖，不新增行。"""
    async with factory() as session:
        row = await session.get(EtfBreadthSnapshot, trade_date)
        if row is None:
            session.add(EtfBreadthSnapshot(
                date=trade_date,
                payload=json.dumps(payload, ensure_ascii=False),
                captured_at=int(time.time()),
            ))
        else:
            row.payload = json.dumps(payload, ensure_ascii=False)
            row.captured_at = int(time.time())
        await session.commit()


async def fetch_and_save(
    client: httpx.AsyncClient,
    factory: async_sessionmaker,
) -> str | None:
    """抓取 + 落库，返回落库的交易日；没数据返回 None。定时任务与脚本共用。"""
    trade_date, payload = await build_snapshot(client)
    if not payload["times"]:
        return None
    await save_snapshot(factory, trade_date, payload)
    return trade_date


__all__ = [
    "CATEGORIES", "aggregate", "build_snapshot", "fetch_and_save",
    "get_trends", "get_universe", "save_snapshot",
]
