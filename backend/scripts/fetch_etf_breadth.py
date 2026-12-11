"""抓取 ETF 当日分时累计成交额（按跟踪指数分类）——命令行封装。

逻辑全在 app/modules/etf_breadth/service.py（定时任务共用同一份），
这里只负责跑起来 + 打印可读的核对表。

用法：
    cd backend && uv run python scripts/fetch_etf_breadth.py            # 抓取并落库
    cd backend && uv run python scripts/fetch_etf_breadth.py --no-save  # 只看不写库
"""
from __future__ import annotations

import asyncio
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app.modules.etf_breadth import service  # noqa: E402

CHECKPOINTS = ["09:30", "10:30", "11:30", "14:00", "14:57", "15:00"]


async def main() -> None:
    async with httpx.AsyncClient(headers=service.UA) as client:
        print("1/3 拉取 ETF 清单并归类...", flush=True)
        universe = await service.get_universe(client)
        counts = Counter(i["category"] for i in universe)
        print(f"   候选 {len(universe)} 只 ETF，{len(counts)} 个类别", flush=True)
        if not universe:
            print("   清单为空（东财与新浪均失败），退出", flush=True)
            return

        print(f"2/3 拉取分时数据（{service.FETCH_CONCURRENCY} 并发，限速防封）...", flush=True)
        sem = asyncio.Semaphore(service.FETCH_CONCURRENCY)
        results = await asyncio.gather(*(service.get_trends(client, i, sem) for i in universe))
        print(f"   {sum(1 for r in results if r)}/{len(universe)} 只拿到分时", flush=True)

        trade_date, payload = service.aggregate(universe, list(zip(universe, results)))
        times = payload["times"]
        if not times:
            print("\n   无分时数据，未落库", flush=True)
            return
        print(f"\n   时间轴 {len(times)} 点：{times[0]} ~ {times[-1]}", flush=True)

        print("\n3/3 各类别累计成交额（亿元）：")
        print("   类别            " + "  ".join(f"{c:>8}" for c in CHECKPOINTS))
        for category, _ in service.CATEGORIES:
            idxs = [times.index(c) for c in CHECKPOINTS if c in times]
            row = payload["series"][category]
            print(f"   {category:<14}" + "  ".join(f"{row[i]:8.2f}" for i in idxs))
        print(f"\n   收盘累计：" + "、".join(
            f"{c} {payload['series'][c][-1]:.2f}" for c, _ in service.CATEGORIES
        ), flush=True)

        if "--no-save" in sys.argv:
            print("\n[--no-save] 未写库", flush=True)
            return

        from app.infra.database import SessionLocal, init_db

        await init_db()
        await service.save_snapshot(SessionLocal, trade_date, payload)
        print(f"\n已落库 {trade_date}（etf_breadth_snapshots 表）", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
