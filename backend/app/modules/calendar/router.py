"""财经日历接口。"""
from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request

from ...core.exception import UpstreamError, ok
from ..auth.dependencies import get_current_user
from .service import calendar_cache

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/api/calendar")
async def api_calendar(
    request: Request,
    period: Literal["today", "week"] = Query(default="today", alias="range"),
    refresh: bool = Query(default=False, description="绕过缓存强制重拉"),
) -> dict[str, Any]:
    """财经日历事件清单（单数据源：东方财富）。

    和快讯接口刻意分开：日历按需拉取 + 进程内缓存，不落 news 表。
    源站挂了就明确报错，不返回空清单，免得被误读成「今天没安排」。
    """
    try:
        async with asyncio.timeout(25):
            data = await calendar_cache.get(
                request.app.state.manager.client, period, refresh=refresh
            )
            return ok(dict(data))
    except TimeoutError as exc:
        raise UpstreamError("财经日历源站响应超时，请稍后重试") from exc
    except Exception as exc:  # noqa: BLE001 - 源站故障要把原因原样带给前端
        raise UpstreamError(f"财经日历暂时不可用：{type(exc).__name__}: {exc}") from exc
