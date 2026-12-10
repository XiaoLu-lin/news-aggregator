"""ETF 分时累计成交额接口：只读当日快照。"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select

from ...core.exception import ok
from ...infra.database import SessionLocal
from ..auth.dependencies import get_current_user
from .models import EtfBreadthSnapshot

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/api/etf-breadth")
async def api_etf_breadth() -> dict[str, Any]:
    """最新一个交易日的 ETF 分时累计成交额（按 11 类聚合）。"""
    async with SessionLocal() as session:
        row = (
            await session.execute(
                select(EtfBreadthSnapshot).order_by(EtfBreadthSnapshot.date.desc()).limit(1)
            )
        ).scalar_one_or_none()
    if row is None:
        return ok({"date": None, "times": [], "series": {}, "etf_count": 0})
    try:
        payload = json.loads(row.payload or "{}")
    except json.JSONDecodeError:
        payload = {}
    return ok({"date": row.date, **payload})


__all__ = ["router"]
