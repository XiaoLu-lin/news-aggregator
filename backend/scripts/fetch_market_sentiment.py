"""回填/更新市场情绪表（手动入口）。

抓取逻辑在 app.modules.market_sentiment.service，定时任务也复用同一入口，
两边口径永远一致。

用法：
    cd backend && uv run python scripts/fetch_market_sentiment.py            # 抓最近交易日
    cd backend && uv run python scripts/fetch_market_sentiment.py 20261201 20261210  # 回填区间
    cd backend && uv run python scripts/fetch_market_sentiment.py --dry-run  # 只算不写库
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# 脚本在 scripts/ 下运行，需把 backend 根目录加进 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx

from app.infra.database import SessionLocal, init_db
from app.modules.market_sentiment.service import fetch_and_save


async def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    start, end = (args[0], args[1]) if len(args) == 2 else (None, None)

    await init_db()
    async with httpx.AsyncClient() as client:
        if dry:
            from app.modules.market_sentiment.service import (
                get_universe, get_changes,
            )
            universe = await get_universe(client)
            print(f"[--dry-run] 股票池 {len(universe)} 只，不写库")
            return
        rows = await fetch_and_save(client, SessionLocal, start=start, end=end)

    print(f"\n已处理 {len(rows)} 行（market_sentiment 表）")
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
