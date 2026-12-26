"""源配置接口与健康检查。

它们读写的是「采集」这个域的配置与运行状态，所以放在 ingestion 下：
源的增删改查、RSS 试抓、以及 /healthz。

错误统一抛 core.exception 里的 ApplicationError 子类，不再各自拼 HTTPException。
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ...core.exception import BadRequestError, ConflictError, NotFoundError, ok
from ...core.url_guard import validate_public_url
from ...infra.database import SessionLocal
from ..auth.dependencies import get_current_user
from ..auth.models import User
from ..news.service import sync_source_name
from ..rss_relay.service import home_sources
from . import registry
from .adapters.rss import RssSource
from .models import Source

router = APIRouter(dependencies=[Depends(get_current_user)])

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
    interval: float = Field(default=RssSource.interval, gt=0)
    enabled: bool = True
    visible: bool = True


class SourceOrder(BaseModel):
    """拖拽排序后的完整键顺序。"""

    keys: list[str]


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
        # 对外一律用裸源键：news.source 存的是裸键，前端筛选/SSE 都靠它匹配。
        # row.id 带用户前缀（{user_id}:jin10），直接暴露会让过滤全落空。
        "key": registry.source_key(row),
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
        "running": registry.source_key(row) in running,
    }


@router.get("/api/sources")
async def api_sources(request: Request, current: User = Depends(get_current_user)) -> dict[str, Any]:
    """返回当前用户的数据源配置与运行状态。"""
    manager = request.app.state.manager
    running = set(getattr(manager, "running_keys", manager.running))
    async with SessionLocal() as session:
        rows = list(
            (
                await session.execute(
                    select(Source)
                    .where(Source.user_id == current.id)
                    .order_by(Source.sort, Source.id)
                )
            ).scalars()
        )
        relay = await home_sources(session)
    return ok(
        {
            "items": [_source_dict(r, running) for r in rows],
            "types": sorted(registry.ADAPTERS),
            "relay_sources": relay,
            "subscribers": request.app.state.hub.subscriber_count,
        }
    )


@router.patch("/api/sources/{key}")
async def patch_source(
    key: str,
    body: SourcePatch,
    request: Request,
    current: User = Depends(get_current_user),
) -> dict[str, Any]:
    """局部更新一个源的配置。

    只改 visible 时不重建采集协程，避免白抓一次；改 enabled / interval / name
    才让管理器对齐任务。
    """
    manager = request.app.state.manager
    rebuild = False

    async with SessionLocal() as session:
        owned = list(
            (
                await session.execute(
                    select(Source).where(Source.user_id == current.id)
                )
            ).scalars()
        )
        real_id = registry.resolve_source_id(current.id, key, owned)
        row = await session.get(Source, real_id) if real_id else None
        if row is None:
            raise NotFoundError(f"源不存在：{key}")

        if body.name is not None and body.name != row.name:
            row.name = body.name
            rebuild = True
            # 历史条目的源名跟着改，否则列表里新旧名字并存。
            # 走 news 域的 service，不在这里直接写 news 表。
            await sync_source_name(session, registry.source_key(row), body.name)
        if body.enabled is not None and body.enabled != row.enabled:
            row.enabled = body.enabled
            rebuild = True
        if body.visible is not None:
            row.visible = body.visible
        if body.interval is not None:
            seconds = registry.clamp_interval(row.type, body.interval)
            if seconds != row.interval:
                row.interval = seconds
                rebuild = True
        if body.sort is not None:
            row.sort = body.sort

        await session.commit()
        await session.refresh(row)
        snapshot = _source_dict(row, set(getattr(manager, "running_keys", manager.running)))

    if rebuild:
        await manager.sync(key)

    snapshot["running"] = registry.source_key(row) in set(getattr(manager, "running_keys", manager.running))
    return ok(snapshot)


@router.post("/api/sources")
async def create_source(
    body: RssCreate,
    request: Request,
    current: User = Depends(get_current_user),
) -> dict[str, Any]:
    """新增一个 RSS / Atom 订阅源。"""
    # 放线程里做：域名解析是阻塞调用，别卡住事件循环
    url = await asyncio.to_thread(validate_public_url, body.url)
    key = f"{current.id}:{registry.new_rss_id(url)}"
    manager = request.app.state.manager

    async with SessionLocal() as session:
        if await session.get(Source, key) is not None:
            raise ConflictError("这个订阅地址已经添加过了")
        max_sort = (
            await session.execute(
                select(func.max(Source.sort)).where(Source.user_id == current.id)
            )
        ).scalar() or 0
        row = Source(
            id=key,
            user_id=current.id,
            type="rss",
            name=body.name.strip(),
            interval=registry.clamp_interval("rss", body.interval),
            sort=int(max_sort) + 1,
            config=json.dumps({"url": url}, ensure_ascii=False),
            builtin=False,
            enabled=body.enabled,
            visible=body.visible,
        )
        session.add(row)
        await session.commit()
        await session.refresh(row)
        snapshot = _source_dict(row, set(getattr(manager, "running_keys", manager.running)))

    if row.enabled:
        await manager.sync(key)
        snapshot["running"] = registry.source_key(row) in set(getattr(manager, "running_keys", manager.running))
    return ok(snapshot)


@router.put("/api/sources/order")
async def reorder_sources(
    body: SourceOrder,
    current: User = Depends(get_current_user),
) -> dict[str, object]:
    """按拖拽后的顺序批量写 sort。

    只处理当前用户自己的源；传进来的陌生键直接忽略，不能越权改别人。
    """
    async with SessionLocal() as session:
        rows = list(
            (await session.execute(select(Source).where(Source.user_id == current.id))).scalars()
        )
        for index, key in enumerate(body.keys):
            # 前端传裸键，主键带用户前缀；两种都认，且只在本用户的行里找
            real_id = registry.resolve_source_id(current.id, key, rows)
            if real_id is not None:
                for row in rows:
                    if row.id == real_id:
                        row.sort = index
                        break
        await session.commit()
    return ok(None)


@router.delete("/api/sources/{key}")
async def delete_source(
    key: str,
    request: Request,
    current: User = Depends(get_current_user),
) -> dict[str, Any]:
    """删除一个自定义源。内置源不可删，历史快讯一律保留。"""
    manager = request.app.state.manager
    async with SessionLocal() as session:
        owned = list(
            (
                await session.execute(
                    select(Source).where(Source.user_id == current.id)
                )
            ).scalars()
        )
        real_id = registry.resolve_source_id(current.id, key, owned)
        row = await session.get(Source, real_id) if real_id else None
        if row is None:
            raise NotFoundError(f"源不存在：{key}")
        if row.builtin:
            raise BadRequestError("内置源不可删除，可以改成停用")
        await session.delete(row)
        await session.commit()

    await manager.sync(key)
    return ok({"deleted": key, "notice": "历史快讯已保留，重新添加同一地址可继续看到"})


@router.get("/api/rss/preview")
async def rss_preview(request: Request, url: str = Query(min_length=8)) -> dict[str, Any]:
    """试抓一个订阅地址，返回它能不能解析、以及前三条长什么样。

    用户在界面上填完地址点时调用，避免加进去了才发现是 404 或不是订阅格式。
    """
    url = await asyncio.to_thread(validate_public_url, url)

    probe = RssSource()
    probe.bind(key="rss:preview", name="预览", interval=RssSource.interval, config={"url": url})
    try:
        async with asyncio.timeout(20):
            items = await probe.fetch(request.app.state.manager.client)
    except Exception as exc:  # noqa: BLE001 - 预览失败要把原因原样给用户看
        # 试抓失败是正常的探测结果，不是系统错误，包在 data 里由界面判断
        return ok({"ok": False, "error": f"{type(exc).__name__}: {exc}", "items": []})

    return ok(
        {
            "ok": True,
            "count": len(items),
            "items": [
                {"title": it.title, "ctime": it.ctime, "url": it.url} for it in items[:3]
            ],
        }
    )


def failing_keys(rows: list[Source]) -> list[str]:
    """挑出「本次采集失败、还在重试」的源，对外一律输出裸源键。

    /healthz 是公开端点（容器探针与反向代理不会带 cookie），所以有两条硬约束：

    1. 不能暴露内部主键 ``{user_id}:jin10``——那会把用户 id 前缀带出去；
    2. 多个用户配置同一个源时按裸键去重，否则同一个源会在列表里重复出现。

    Args:
        rows: sources 表的全部行。

    Returns:
        已排序的裸源键列表。
    """
    return sorted({registry.source_key(r) for r in rows if r.enabled and r.fail_count > 0})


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
