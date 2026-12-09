"""HTTP 接口：快讯列表、源配置管理、SSE 事件流、健康检查。"""
from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select, update

from .calendar import calendar_cache
from .config import settings
from .db import News, SessionLocal, Source
from .scheduler import to_dict
from .sources import ADAPTERS, clamp_interval, new_rss_id

router = APIRouter()

#: 健康判定至少要攒够这么多次采样，否则刚启动就凭一两次失败误判
DEGRADE_MIN_SAMPLES = 5
#: 窗口内失败占比达到这个值才算「持续故障」
DEGRADE_FAIL_RATIO = 0.6


class SourcePatch(BaseModel):
    """可以局部更新的源字段，没传的保持不变。"""

    name: str | None = Field(default=None, min_length=1, max_length=32)
    enabled: bool | None = None
    visible: bool | None = None
    interval: float | None = Field(default=None, gt=0)
    sort: int | None = None


class RssCreate(BaseModel):
    """新增一个 RSS / Atom 订阅源。"""

    name: str = Field(min_length=1, max_length=32)
    url: str = Field(min_length=8, max_length=500)
    interval: float = Field(default=120.0, gt=0)
    enabled: bool = True
    visible: bool = True


def _parse_cursor(raw: str | None) -> tuple[int, str] | None:
    """把 "ctime:id" 形式的游标拆开。

    用复合游标而不是 offset：快讯是持续插入的，offset 分页会重复和漏条。
    """
    if not raw:
        return None
    ctime, _, ident = raw.partition(":")
    if not ident:
        return None
    try:
        return int(ctime), ident
    except ValueError:
        return None


async def query_news(
    limit: int,
    sources: list[str] | None = None,
    important: bool = False,
    keyword: str | None = None,
    before: str | None = None,
) -> tuple[list[dict[str, Any]], bool, str | None]:
    """按游标分页查询快讯，并一次性补上每条的多源互证数。

    Args:
        limit: 本页最多返回条数。
        sources: 源键过滤，None 表示全部。
        important: 是否只看重要（加红）条目。
        keyword: 标题/正文关键词，None 或空串表示不搜。
        before: 上一页最后一条的游标 "ctime:id"，用于取更旧的一页。

    Returns:
        (条目列表, 是否还有下一页, 下一页游标)
    """
    async with SessionLocal() as session:
        stmt = select(News).order_by(News.ctime.desc(), News.id.desc())
        if sources:
            stmt = stmt.where(News.source.in_(sources))
        if important:
            stmt = stmt.where(News.important.is_(True))
        if keyword and keyword.strip():
            kw = keyword.strip()
            stmt = stmt.where(
                or_(
                    News.title.contains(kw, autoescape=True),
                    News.content.contains(kw, autoescape=True),
                )
            )
        cursor = _parse_cursor(before)
        if cursor is not None:
            ctime, ident = cursor
            stmt = stmt.where(
                or_(News.ctime < ctime, and_(News.ctime == ctime, News.id < ident))
            )

        # 多取一条用来判断有没有下一页，省掉一次 count 查询
        rows = list((await session.execute(stmt.limit(limit + 1))).scalars())
        has_more = len(rows) > limit
        rows = rows[:limit]

        fps = {r.fingerprint for r in rows if r.fingerprint}
        counts: dict[str, int] = {}
        if fps:
            cstmt = (
                select(News.fingerprint, func.count(func.distinct(News.source)))
                .where(News.fingerprint.in_(fps))
                .group_by(News.fingerprint)
            )
            counts = {fp: int(n) for fp, n in (await session.execute(cstmt)).all()}

        items = [to_dict(r, counts.get(r.fingerprint, 1)) for r in rows]
        next_cursor = f"{rows[-1].ctime}:{rows[-1].id}" if rows and has_more else None
        return items, has_more, next_cursor


def _source_dict(row: Source, running: set[str]) -> dict[str, Any]:
    """把配置行转成前端需要的形状。"""
    try:
        config = json.loads(row.config or "{}")
    except json.JSONDecodeError:
        config = {}

    if not row.enabled:
        status = "paused"
    elif row.last_error:
        status = "error"
    elif row.last_ok:
        status = "ok"
    else:
        status = "idle"

    return {
        "key": row.id,
        "type": row.type,
        "name": row.name,
        "enabled": row.enabled,
        "visible": row.visible,
        "interval": row.interval,
        "sort": row.sort,
        "builtin": row.builtin,
        "url": config.get("url") if isinstance(config, dict) else None,
        "status": status,
        "last_ok": row.last_ok,
        "last_error": row.last_error,
        "fail_count": row.fail_count,
        "fetched": row.fetched,
        "running": row.id in running,
    }


@router.get("/api/news")
async def api_news(
    limit: int = Query(default=30, ge=1, le=200, description="返回条数"),
    source: str | None = Query(default=None, description="源键，逗号分隔"),
    important: bool = Query(default=False, description="只看重要条目"),
    q: str | None = Query(default=None, description="标题或正文关键词"),
    before: str | None = Query(default=None, description="上一页游标 ctime:id"),
) -> dict[str, Any]:
    """分页查询快讯：滚到底时带上 before 取下一页。"""
    srcs = [s.strip() for s in (source or "").split(",") if s.strip()]
    items, has_more, next_cursor = await query_news(limit, srcs or None, important, q, before)
    return {
        "items": items,
        "count": len(items),
        "has_more": has_more,
        "next": next_cursor,
    }


@router.get("/api/sources")
async def api_sources(request: Request) -> dict[str, Any]:
    """返回全部数据源的配置与运行状态。"""
    manager = request.app.state.manager
    running = set(manager.running)
    async with SessionLocal() as session:
        rows = list(
            (await session.execute(select(Source).order_by(Source.sort, Source.id))).scalars()
        )
    return {
        "items": [_source_dict(r, running) for r in rows],
        "types": sorted(ADAPTERS),
        "subscribers": request.app.state.hub.subscriber_count,
    }


@router.patch("/api/sources/{key}")
async def patch_source(key: str, body: SourcePatch, request: Request) -> dict[str, Any]:
    """局部更新一个源的配置。

    只改 visible 时不重建采集协程，避免白抓一次；改 enabled / interval / name
    才让管理器对齐任务。
    """
    manager = request.app.state.manager
    rebuild = False

    async with SessionLocal() as session:
        row = await session.get(Source, key)
        if row is None:
            raise HTTPException(status_code=404, detail=f"源不存在：{key}")

        if body.name is not None and body.name != row.name:
            row.name = body.name
            rebuild = True
            # 历史条目的源名跟着改，否则列表里新旧名字并存
            await session.execute(
                update(News).where(News.source == key).values(source_name=body.name)
            )
        if body.enabled is not None and body.enabled != row.enabled:
            row.enabled = body.enabled
            rebuild = True
        if body.visible is not None:
            row.visible = body.visible
        if body.interval is not None:
            seconds = clamp_interval(row.type, body.interval)
            if seconds != row.interval:
                row.interval = seconds
                rebuild = True
        if body.sort is not None:
            row.sort = body.sort

        await session.commit()
        await session.refresh(row)
        snapshot = _source_dict(row, set(manager.running))

    if rebuild:
        await manager.sync(key)

    snapshot["running"] = key in set(manager.running)
    return snapshot


@router.post("/api/sources")
async def create_source(body: RssCreate, request: Request) -> dict[str, Any]:
    """新增一个 RSS / Atom 订阅源。"""
    url = body.url.strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="订阅地址必须以 http:// 或 https:// 开头")

    key = new_rss_id(url)
    manager = request.app.state.manager

    async with SessionLocal() as session:
        if await session.get(Source, key) is not None:
            raise HTTPException(status_code=409, detail="这个订阅地址已经添加过了")
        max_sort = (await session.execute(select(func.max(Source.sort)))).scalar() or 0
        row = Source(
            id=key,
            type="rss",
            name=body.name.strip(),
            interval=clamp_interval("rss", body.interval),
            sort=int(max_sort) + 1,
            config=json.dumps({"url": url}, ensure_ascii=False),
            builtin=False,
            enabled=body.enabled,
            visible=body.visible,
        )
        session.add(row)
        await session.commit()
        await session.refresh(row)
        snapshot = _source_dict(row, set(manager.running))

    if row.enabled:
        await manager.sync(key)
        snapshot["running"] = key in set(manager.running)
    return snapshot


@router.delete("/api/sources/{key}")
async def delete_source(key: str, request: Request) -> dict[str, Any]:
    """删除一个自定义源。内置源不可删，历史快讯一律保留。"""
    manager = request.app.state.manager
    async with SessionLocal() as session:
        row = await session.get(Source, key)
        if row is None:
            raise HTTPException(status_code=404, detail=f"源不存在：{key}")
        if row.builtin:
            raise HTTPException(status_code=400, detail="内置源不可删除，可以改成停用")
        await session.delete(row)
        await session.commit()

    await manager.sync(key)
    return {"deleted": key, "notice": "历史快讯已保留，重新添加同一地址可继续看到"}


@router.get("/api/rss/preview")
async def rss_preview(request: Request, url: str = Query(min_length=8)) -> dict[str, Any]:
    """试抓一个订阅地址，返回它能不能解析、以及前三条长什么样。

    用户在界面上填完地址点时调用，避免加进去了才发现是 404 或不是订阅格式。
    """
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="订阅地址必须以 http:// 或 https:// 开头")

    from .sources.rss import RssSource

    probe = RssSource()
    probe.bind(key="rss:preview", name="预览", interval=120.0, config={"url": url})
    try:
        async with asyncio.timeout(20):
            items = await probe.fetch(request.app.state.manager.client)
    except Exception as exc:  # noqa: BLE001 - 预览失败要把原因原样给用户看
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "items": []}

    return {
        "ok": True,
        "count": len(items),
        "items": [
            {"title": it.title, "ctime": it.ctime, "url": it.url} for it in items[:3]
        ],
    }


@router.get("/api/calendar")
async def api_calendar(
    request: Request,
    period: Literal["today", "week"] = Query(default="today", alias="range"),
) -> dict[str, Any]:
    """财经日历事件清单（单数据源：东方财富）。

    和快讯接口刻意分开：日历按需拉取 + 进程内缓存，不落 news 表。
    源站挂了就明确报错，不返回空清单，免得被误读成「今天没安排」。
    """
    try:
        async with asyncio.timeout(25):
            return dict(await calendar_cache.get(request.app.state.manager.client, period))
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="财经日历源站响应超时，请稍后重试") from exc
    except Exception as exc:  # noqa: BLE001 - 源站故障要把原因原样带给前端
        raise HTTPException(
            status_code=502, detail=f"财经日历暂时不可用：{type(exc).__name__}: {exc}"
        ) from exc


@router.get("/events")
async def events(request: Request) -> StreamingResponse:
    """SSE 事件流：连接即推 snapshot，之后每条新快讯推一个 flash。"""
    hub = request.app.state.hub
    snapshot, _, _ = await query_news(settings.page_size)

    async def stream() -> AsyncIterator[str]:
        queue = hub.subscribe()
        try:
            yield _sse("snapshot", {"items": snapshot})
            while True:
                try:
                    async with asyncio.timeout(settings.keepalive):
                        item = await queue.get()
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield _sse("flash", item)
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


def degraded_keys(sources: dict[str, Any]) -> list[str]:
    """挑出「持续故障」的源。

    判据是滑动窗口里的失败占比，而不是累计失败次数：
    网络抖动常常一两轮就恢复，用累计次数会把正常源误报成故障。

    Args:
        sources: 源键 -> 适配器实例（实例上带 recent_results）。

    Returns:
        判定为持续故障的源键列表。
    """
    degraded: list[str] = []
    for key, source in sources.items():
        recent = getattr(source, "recent_results", None)
        if not recent or len(recent) < DEGRADE_MIN_SAMPLES:
            continue
        if recent.count(False) / len(recent) >= DEGRADE_FAIL_RATIO:
            degraded.append(key)
    return degraded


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


def _sse(event: str, data: Any) -> str:
    """按 SSE 协议格式化一条事件。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
