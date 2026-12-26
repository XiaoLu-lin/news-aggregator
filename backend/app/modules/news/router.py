"""快讯接口：列表分页 + SSE 事件流。"""
from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from ...core.config import settings
from ...core.exception import ok
from ..auth.dependencies import get_current_user
from ..auth.models import User
from .service import filter_scope, project_source, query_news, user_source_scope

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/api/news")
async def api_news(
    limit: int = Query(default=30, ge=1, le=200, description="返回条数"),
    source: str | None = Query(default=None, description="源键，逗号分隔"),
    important: bool = Query(default=False, description="只看重要条目"),
    q: str | None = Query(default=None, description="标题或正文关键词"),
    before: str | None = Query(default=None, description="上一页游标 ctime:id"),
    current: User = Depends(get_current_user),
) -> dict[str, Any]:
    """分页查询快讯：滚到底时带上 before 取下一页。"""
    srcs = [s.strip() for s in (source or "").split(",") if s.strip()]
    scope = await user_source_scope(current.id)
    filters, projection = filter_scope(srcs, scope)
    items, has_more, next_cursor = await query_news(
        limit, filters, important, q, before, allowed_sources=list(scope), include_relay=True
    )
    return ok(
        {
            "items": [project_source(item, projection) for item in items],
            "count": len(items),
            "has_more": has_more,
            "next": next_cursor,
        }
    )


@router.get("/events")
async def events(request: Request, current: User = Depends(get_current_user)) -> StreamingResponse:
    """SSE 事件流：连接即推 snapshot，之后按当前用户的源过滤 flash。"""
    hub = request.app.state.hub
    scope = await user_source_scope(current.id)
    snapshot, _, _ = await query_news(settings.page_size, allowed_sources=list(scope), include_relay=True)

    async def stream() -> AsyncIterator[str]:
        queue = hub.subscribe(set(scope))
        try:
            yield _sse("snapshot", {"items": [project_source(item, scope) for item in snapshot]})
            while True:
                try:
                    async with asyncio.timeout(settings.keepalive):
                        item = await queue.get()
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield _sse("flash", project_source(item, scope))
        except asyncio.CancelledError:
            raise
        finally:
            hub.unsubscribe(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _sse(event: str, data: Any) -> str:
    """按 SSE 协议格式化一条事件。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
