"""市场情绪接口：只读当日/近期快照，不在此处触发抓取。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from ...core.exception import ok
from ...infra.database import SessionLocal
from ..auth.dependencies import get_current_user
from .models import MarketSentiment

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/api/market-sentiment")
async def api_market_sentiment(
    limit: int = Query(default=10, ge=1, le=60, description="返回最近 N 个交易日"),
) -> dict[str, Any]:
    """最近 N 个交易日的市场情绪快照，按日期升序返回。"""
    async with SessionLocal() as session:
        rows = list(
            (
                await session.execute(
                    select(MarketSentiment).order_by(MarketSentiment.date.desc()).limit(limit)
                )
            ).scalars()
        )
    items = [
        {
            "date": r.date,
            "up_count": r.up_count,
            "down_count": r.down_count,
            "limit_up": r.limit_up,
            "limit_down": r.limit_down,
            "up_over_5": r.up_over_5,
            "down_over_5": r.down_over_5,
            "consecutive": r.consecutive,
            "universe": r.universe,
        }
        for r in reversed(rows)
    ]
    return ok({"items": items})


__all__ = ["router"]
