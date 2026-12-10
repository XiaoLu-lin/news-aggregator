"""抓取 ETF 当日分时累计成交额（按跟踪指数分类）。

数据源：东方财富两个公开接口（无需登录/加密参数）：
1. push2/clist/get      ETF 全集清单（fs=b:MK0021..24，pz=100，17 页）
2. push2his/trends2/get 单只 ETF 分时（241 点，f57=每分钟成交额）

分类：接口不提供「跟踪指数」字段，靠 f14 名称前缀匹配 11 个类别。
输出：每类别一条累计曲线（分钟 -> 累计成交额亿元）。

本脚本只打印汇总，不写库——核对后再接入落库。

用法：
    cd backend && uv run python scripts/fetch_etf_breadth.py [--dry-run]
"""
from __future__ import annotations

import asyncio
from collections import defaultdict

import httpx

UA = {"User-Agent": "Mozilla/5.0 Chrome/138", "Referer": "https://quote.eastmoney.com/"}
EM_UT = "bd1d9ddb04089700cf9c27f6f7426281"
CLIST_URL = "https://push2.eastmoney.com/api/qt/clist/get"
TRENDS_URL = "https://push2his.eastmoney.com/api/qt/stock/trends2/get"

# 11 类：类别名 -> 名称前缀（按顺序匹配，先长后短避免"创业板50"被"创业板"吃掉）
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


def classify(name: str) -> str | None:
    """按 ETF 名称前缀归类；返回 None 表示不属于 11 类（含货币基金）。"""
    for category, prefixes in CATEGORIES:
        for p in prefixes:
            if name.startswith(p):
                return category
    return None


SINA_LIST = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"


async def get_universe_from_sina(client: httpx.AsyncClient) -> list[dict]:
    """降级：东财清单被限流时用新浪 ETF 列表（每页 100，约 17 页）。"""
    items: list[dict] = []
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
        except Exception as exc:
            print(f"   新浪清单第 {page_no} 页失败：{type(exc).__name__}，停止", flush=True)
            break
        if not batch:
            if page_no == 1:
                print("   新浪清单返回空，停止", flush=True)
            break
        items.extend(batch)
        await asyncio.sleep(0.1)
    # 新浪字段 -> 东财形态；市场从代码首位推断（5/6 沪=1，1/3 深=0）
    out = []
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


async def get_universe(client: httpx.AsyncClient) -> list[dict]:
    """ETF 全集，返回候选（已按 11 类过滤）。东财清单失败时降级到新浪。"""
    base = {
        "pn": 1, "pz": 100, "po": 1, "np": 1, "ut": EM_UT,
        "fltt": 2, "invt": 2, "fid": "f6",
        "fs": "b:MK0021,b:MK0022,b:MK0023,b:MK0024",
        "fields": "f12,f13,f14,f6",
    }

    async def page(pn: int) -> list[dict]:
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
        print("   东财清单被限流，降级到新浪 ETF 列表...", flush=True)
        all_items = await get_universe_from_sina(client)
    # 只保留能归类的
    picked = []
    for d in all_items:
        cat = classify(d.get("f14", ""))
        if cat:
            picked.append({
                "code": d["f12"], "market": int(d["f13"]),
                "name": d["f14"], "category": cat,
                "amount": float(d.get("f6") or 0),
            })
    return picked


async def get_trends(client: httpx.AsyncClient, item: dict, sem: asyncio.Semaphore) -> dict[str, float]:
    """单只 ETF 分时：返回 {时间: 分钟成交额元}。"""
    secid = f"{item['market']}.{item['code']}"
    params = {
        "secid": secid,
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


async def main():
    async with httpx.AsyncClient() as client:
        print("1/3 拉取 ETF 清单并归类...", flush=True)
        universe = await get_universe(client)
        from collections import Counter
        counts = Counter(i["category"] for i in universe)
        print(f"   候选 {len(universe)} 只：", dict(counts), flush=True)

        print("2/3 拉取分时数据（2 并发，限速防封）...", flush=True)
        sem = asyncio.Semaphore(2)
        results = await asyncio.gather(*(get_trends(client, i, sem) for i in universe))
        ok = sum(1 for t in results if t)
        print(f"   {ok}/{len(universe)} 只拿到分时", flush=True)

        # 按类别聚合：时间点 -> 该时刻累计成交额
        print("\n3/3 各类别当日累计成交额（亿元）：")
        by_cat: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for item, trends in zip(universe, results):
            for t, amount in trends.items():
                # 取 HH:MM 作为统一时间轴（去掉日期）
                hhmm = t[-5:]
                by_cat[item["category"]][hhmm] += amount

        # 表头时间点：取所有类别时间点并集，排序
        all_times = sorted({t for m in by_cat.values() for t in m})
        print(f"   时间轴 {len(all_times)} 点：{all_times[0] if all_times else '-'} ~ {all_times[-1] if all_times else '-'}")

        # 生成 payload：时间轴 + 各类别累计数组（亿元）
        series: dict[str, list[float]] = {}
        for cat, _ in CATEGORIES:
            cum = 0.0
            values: list[float] = []
            for t in all_times:
                cum += by_cat[cat].get(t, 0.0)
                values.append(round(cum / 1e8, 4))
            series[cat] = values
        payload = {
            "times": all_times,
            "series": series,
            "etf_count": len(universe),
            "category_counts": dict(counts),
        }

        # 打印几个关键时点
        checkpoints = ["09:30", "10:30", "11:30", "14:00", "14:57", "15:00"]
        print("\n   类别            " + "  ".join(f"{c:>8}" for c in checkpoints))
        for cat, _ in CATEGORIES:
            idxs = [all_times.index(c) for c in checkpoints if c in all_times]
            print(f"   {cat:<14}" + "  ".join(f"{series[cat][i]:8.2f}" for i in idxs))

        # 落库（--no-save 时跳过）
        import json
        import sys
        import time

        if "--no-save" not in sys.argv and all_times:
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from app.infra.database import SessionLocal, init_db
            from app.modules.etf_breadth.models import EtfBreadthSnapshot

            # Node 脚本输出的 times 只有 HH:MM，交易日取当天（本地时间）
            from datetime import date as _date
            day = _date.today().isoformat()
            await init_db()
            async with SessionLocal() as session:
                row = await session.get(EtfBreadthSnapshot, day)
                if row is None:
                    session.add(EtfBreadthSnapshot(
                        date=day,
                        payload=json.dumps(payload, ensure_ascii=False),
                        captured_at=int(time.time()),
                    ))
                else:
                    row.payload = json.dumps(payload, ensure_ascii=False)
                    row.captured_at = int(time.time())
                await session.commit()
            print(f"\n已落库 {day}（etf_breadth_snapshots 表）", flush=True)
        else:
            print("\n[--no-save] 未写库", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
