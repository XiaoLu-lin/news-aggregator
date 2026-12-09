"""健康检查接口。

刻意不挂登录依赖：容器探针与反向代理不会带 cookie，
这个端点必须保持公开才能正常工作。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import select

from ...infra.database import SessionLocal
from ..ingestion.models import Source
from ..ingestion.router import degraded_keys

router = APIRouter()


@router.get("/healthz")
async def healthz(request: Request) -> dict[str, Any]:
    """健康检查，供容器探针与反代使用。"""
    manager = request.app.state.manager
    degraded = degraded_keys(manager.sources)

    async with SessionLocal() as session:
        rows = list((await session.execute(select(Source))).scalars())

    # 只是「这次失败、还在重试」，不算故障，单独列出便于排查
    failing = [r.id for r in rows if r.enabled and r.fail_count > 0]

    return {
        "ok": not degraded,
        "sources": len(rows),
        "running": manager.running,
        "degraded": degraded,
        "failing": failing,
        "subscribers": request.app.state.hub.subscriber_count,
    }
