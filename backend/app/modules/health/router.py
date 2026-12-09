"""健康检查接口。

刻意不挂登录依赖：容器探针与反向代理不会带 cookie，
这个端点必须保持公开才能正常工作。

也正因为公开，这里只能输出运维必需的事实：源的数量、正在采集的裸源键、
持续故障与本次失败的源。**带用户前缀的内部主键、或任何能反推用户身份的信息
都不能出现在这里**——统一走 ``source_key`` 转成裸键。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import select

from ...infra.database import SessionLocal
from ..ingestion.models import Source
from ..ingestion.registry import source_key
from ..ingestion.router import degraded_keys, failing_keys

router = APIRouter()


@router.get("/healthz")
async def healthz(request: Request) -> dict[str, Any]:
    """健康检查，供容器探针与反代使用。"""
    manager = request.app.state.manager
    degraded = degraded_keys(manager.sources)

    async with SessionLocal() as session:
        rows = list((await session.execute(select(Source))).scalars())

    return {
        "ok": not degraded,
        # 按裸键去重：多用户配置同一个源时，len(rows) 会把同一个源重复计数
        "sources": len({source_key(r) for r in rows}),
        "running": manager.running,
        "degraded": degraded,
        # 只是「这次失败、还在重试」，不算故障，单独列出便于排查
        "failing": failing_keys(rows),
        "subscribers": request.app.state.hub.subscriber_count,
    }
