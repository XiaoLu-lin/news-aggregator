"""回填「市场情绪表」：12-01 至今，按交易日统计涨跌比/涨停跌停/涨跌分布/连板股。

数据源：全部东方财富公开 HTTP 接口（无第三方 SDK、无登录态）：
1. push2/qt/clist/get        全市场代码表（pz=100，60 页）
2. push2his/qt/stock/kline/get  逐股日 K（f59=涨跌幅，fqt=0 不复权，lmt=15）
3. push2ex/getTopicZTPool    涨停池 + 连板数（lbc>=2）
4. push2ex/getTopicDTPool    跌停池

股票池：沪深 A 股（深主板/创业板/沪主板/科创板），去掉 ST/*ST 与北交所。

本脚本只打印结果，不写库——口径经确认后再接入 models/落库。

用法：
    cd backend && uv run python scripts/fetch_market_sentiment.py
"""
from __future__ import annotations

import asyncio
from collections import Counter
from datetime import date, timedelta

import httpx

EM_UT = "bd1d9ddb04089700cf9c27f6f7426281"
ZT_UT = "7eea3edcaed734bea9cbfc24409ed989"
CLIST_URL = "https://push2.eastmoney.com/api/qt/clist/get"
KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
ZT_URL = "https://push2ex.eastmoney.com/getTopicZTPool"
DT_URL = "https://push2ex.eastmoney.com/getTopicDTPool"
START, END = "20261201", "20261210"


def is_kept(code: str, name: str) -> bool:
    """去掉 ST/*ST 与北交所（4/8 开头），只保留 6 位沪深 A 股。"""
    if len(code) != 6 or not code.isdigit():
        return False
    if code.startswith(("4", "8")):
        return False
    if "ST" in name.upper():
        return False
    return True


async def get_universe(client: httpx.AsyncClient) -> dict[str, tuple[str, int]]:
    """全市场代码 -> (名称, 市场标识 f13: 0=深/1=沪)。pz 上限 100。"""
    probe = {
        "pn": 1, "pz": 100, "po": 1, "np": 1, "ut": EM_UT,
        "fltt": 2, "invt": 2, "fid": "f12",
        "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048",
        "fields": "f12,f13,f14",
    }
    r = await client.get(CLIST_URL, params=probe, timeout=20)
    r.raise_for_status()
    total = int((r.json().get("data") or {}).get("total") or 0)
    print(f"   全市场 total={total}", flush=True)

    pages = (total + 99) // 100
    sem = asyncio.Semaphore(12)

    async def fetch(pn: int) -> list[tuple[str, str, int]]:
        params = {**probe, "pn": pn}
        async with sem:
            for attempt in range(3):
                try:
                    rr = await client.get(CLIST_URL, params=params, timeout=20)
                    rr.raise_for_status()
                    diff = (rr.json().get("data") or {}).get("diff") or []
                    return [(d["f12"], d["f14"], int(d["f13"])) for d in diff]
                except Exception:
                    if attempt == 2:
                        return []
                    await asyncio.sleep(0.5 * (attempt + 1))
        return []

    results = await asyncio.gather(*(fetch(pn) for pn in range(1, pages + 1)))
    out: dict[str, tuple[str, int]] = {}
    for batch in results:
        for code, name, market in batch:
            if is_kept(code, name):
                out[code] = (name, market)
    return out


async def get_pool(client: httpx.AsyncClient, url: str, day: str, sort: str) -> tuple[int, int]:
    """返回 (数量, 连板股数)。"""
    params = {
        "ut": ZT_UT, "dpt": "wz.ztzt", "Pageindex": 0,
        "pagesize": 600, "sort": sort, "date": day,
    }
    r = await client.get(url, params=params, timeout=20)
    r.raise_for_status()
    data = r.json().get("data") or {}
    pool = data.get("pool") or []
    lianban = sum(1 for p in pool if (p.get("lbc") or 0) >= 2)
    return int(data.get("tc") or len(pool)), lianban


async def get_changes(
    client: httpx.AsyncClient,
    universe: dict[str, tuple[str, int]],
) -> dict[str, dict[str, float]]:
    """并发拉逐股日 K，返回 code -> {date: 涨跌幅%}。fqt=0 不复权。"""
    sem = asyncio.Semaphore(32)

    async def one(code: str) -> tuple[str, dict[str, float]]:
        market = universe[code][1]
        params = {
            "secid": f"{market}.{code}",
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f53,f59",  # 日期/收盘/涨跌幅
            "klt": 101, "fqt": 0, "end": 20991231, "lmt": 15, "ut": EM_UT,
        }
        async with sem:
            for attempt in range(3):
                try:
                    r = await client.get(KLINE_URL, params=params, timeout=20)
                    r.raise_for_status()
                    klines = (r.json().get("data") or {}).get("klines") or []
                    changes: dict[str, float] = {}
                    for line in klines:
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

    results = await asyncio.gather(*(one(c) for c in universe))
    return dict(results)


async def main():
    async with httpx.AsyncClient() as client:
        print("1/4 拉取全市场股票列表...", flush=True)
        universe = await get_universe(client)
        print(f"   保留 {len(universe)} 只（已剔除 ST/北交所）", flush=True)

        print("2/4 拉取涨停池/跌停池...", flush=True)
        days = [(date(2026, 12, 1) + timedelta(days=i)).strftime("%Y%m%d") for i in range(10)]
        zt, dt = {}, {}
        for day in days:
            key = f"{day[:4]}-{day[4:6]}-{day[6:]}"
            try:
                zt[key] = await get_pool(client, ZT_URL, day, "fbt:asc")
                dt[key] = await get_pool(client, DT_URL, day, "fund:asc")
            except Exception as exc:
                print(f"   {day} 池失败：{exc}", flush=True)
        print(f"   涨停池 {len(zt)} 天，跌停池 {len(dt)} 天", flush=True)

        print("3/4 拉取逐股日 K（32 并发）...", flush=True)
        changes = await get_changes(client, universe)
        ok = sum(1 for v in changes.values() if v)
        print(f"   {ok}/{len(universe)} 只拿到日 K", flush=True)

        # 交易日并集（只保留回填区间）
        all_dates = {d for m in changes.values() for d in m}
        dates = sorted(d for d in all_dates if START[:4] + "-" + START[4:6] + "-" + START[6:] <= d <= END[:4] + "-" + END[4:6] + "-" + END[6:])

        # 计算每日聚合值
        rows = []
        for d in dates:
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
            zt_n, lb_n = zt.get(d, (0, 0))
            dt_n = dt.get(d, (0, 0))[0]
            rows.append({
                "date": d, "up": up, "down": down,
                "limit_up": zt_n, "limit_down": dt_n,
                "up_over_5": big_up, "down_over_5": big_down,
                "consecutive": lb_n, "universe": len(universe),
            })

        # 落库（--dry-run 时跳过）
        import sys
        import time

        dry = "--dry-run" in sys.argv
        if not dry:
            # 脚本在 scripts/ 下运行，需要把 backend 根目录加进 sys.path
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from app.infra.database import SessionLocal, init_db
            from app.modules.market_sentiment.models import MarketSentiment
            from sqlalchemy import select

            await init_db()
            async with SessionLocal() as session:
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
            print(f"\n已落库 {len(rows)} 行（market_sentiment 表）", flush=True)
        else:
            print("\n[--dry-run] 未写库", flush=True)

        print("\n4/4 结果：")
        header = ["日期", "涨跌比", "涨停:跌停", "涨幅>5%:跌幅<-5%", "连板股"]
        print(" | ".join(f"{h:<20}" for h in header))
        for r in rows:
            vals = [
                r["date"], f"{r['up']}:{r['down']}",
                f"{r['limit_up']}:{r['limit_down']}",
                f"{r['up_over_5']}:{r['down_over_5']}", r["consecutive"],
            ]
            print(" | ".join(f"{str(v):<20}" for v in vals))


if __name__ == "__main__":
    asyncio.run(main())
