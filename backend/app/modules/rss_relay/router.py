"""RSS 转发的后台配置与只读解析预览。"""
from __future__ import annotations

import asyncio
import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.exception import BadRequestError, ConflictError, ok
from ...core.url_guard import validate_public_url
from ...infra.database import SessionLocal
from ..admin.dependencies import require_admin
from ..admin.runtime import WEBHOOK_PATTERN
from ..admin.service import write_audit
from ..auth.models import User
from ..ingestion.adapters.rss import RssSource
from ..notification.feishu import FeishuNotifier
from .feed import fetch_feed
from .models import RelayBinding, RelayDelivery, RelayEntry, RelaySource, RelayTarget
from .service import WRITE_LOCK, item_dict

router = APIRouter(prefix="/api/admin/rss-relay", dependencies=[Depends(require_admin)])

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-f0-9-]{36}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
FeedUrl = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=1000)]


class PreviewInput(BaseModel):
    url: FeedUrl


class SourceInput(PreviewInput):
    id: Identifier
    name: Name
    interval: int = Field(default=RssSource.interval, ge=RssSource.min_interval, le=86400)
    retention_days: int = Field(default=7, ge=1, le=365)
    enabled: bool = True
    show_on_home: bool = False


class TargetInput(BaseModel):
    id: Identifier
    name: Name
    webhook: str | None = Field(default=None, max_length=500)
    secret: str | None = Field(default=None, max_length=200)
    enabled: bool = True
    source_ids: list[Identifier] = Field(min_length=1, max_length=200)


async def view(session: AsyncSession) -> dict[str, Any]:
    sources = (await session.scalars(select(RelaySource).order_by(RelaySource.created_at.desc(), RelaySource.id.desc()))).all()
    targets = (await session.scalars(select(RelayTarget).order_by(RelayTarget.created_at.desc(), RelayTarget.id.desc()))).all()
    bindings = (await session.execute(select(RelayBinding.target_id, RelayBinding.source_id))).all()
    by_target: dict[str, list[str]] = {}
    for target, source in bindings:
        by_target.setdefault(target, []).append(source)
    return {
        "sources": [{
            "id": row.id, "name": row.name, "url": row.url, "interval": row.interval,
            "retention_days": row.retention_days, "enabled": row.enabled, "show_on_home": row.show_on_home,
            "last_ok": row.last_ok, "last_error": row.last_error, "created_at": row.created_at,
        } for row in sources],
        "targets": [{
            "id": row.id, "name": row.name, "enabled": row.enabled,
            "webhook_masked": "****" + row.webhook[-4:], "has_secret": bool(row.secret),
            "source_ids": by_target.get(row.id, []), "last_sent": row.last_sent, "last_send_ok": row.last_send_ok, "created_at": row.created_at,
        } for row in targets],
    }


@router.get("")
async def list_config() -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await view(session))


@router.post("/preview")
async def preview(body: PreviewInput) -> dict[str, Any]:
    items = await fetch_feed(body.url)
    return ok([{"title": item.title, "ctime": item.ctime} for item in items[:5]])


@router.put("/source")
async def save_source(body: SourceInput, current: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        saved = await session.get(RelaySource, body.id)
        saved_url = saved.url if saved else None
    url = body.url
    if url != saved_url:
        url = await asyncio.to_thread(validate_public_url, url)
    async with WRITE_LOCK, SessionLocal() as session:
        row = await session.get(RelaySource, body.id)
        # URL 未改的请求不得把并发保存的新地址覆盖回旧值。
        if url == saved_url and (row is None or row.url != saved_url):
            raise ConflictError("RSS 地址已变更，请刷新后再保存")
        duplicate = await session.scalar(select(RelaySource.id).where(RelaySource.url == url, RelaySource.id != body.id))
        if duplicate:
            raise ConflictError("这个 RSS 地址已经添加过了")
        if row is None:
            row = RelaySource(id=body.id, url=url)
            session.add(row)
        elif row.url != url:
            row.last_ok = 0
            row.last_error = ""
            await session.execute(delete(RelayDelivery).where(
                RelayDelivery.entry_id.in_(select(RelayEntry.id).where(RelayEntry.source_id == row.id))
            ))
        row.name, row.url = body.name, url
        row.interval, row.retention_days = body.interval, body.retention_days
        row.enabled, row.show_on_home = body.enabled, body.show_on_home
        await session.commit()
        await write_audit(session, current, "rss_relay_source", row.name)
        return ok(await view(session))


@router.post("/target/{target_id}/test")
async def test_target(target_id: str, request: Request, _: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        target = await session.get(RelayTarget, target_id)
        latest = list((await session.execute(
            select(RelayEntry, RelaySource.name, RelayBinding.source_id)
            .join(RelayBinding, RelayBinding.source_id == RelayEntry.source_id)
            .join(RelaySource, RelaySource.id == RelayEntry.source_id)
            .where(RelayBinding.target_id == target_id)
            .order_by(RelayEntry.source_id, RelayEntry.ctime.desc(), RelayEntry.id.desc())
        )).all()) if target else []
    if target is None:
        raise BadRequestError("飞书目标不存在")
    if not target.enabled:
        raise BadRequestError("请先启用这个飞书目标")
    latest_by_source = {}
    for entry, source_name, source_id in latest:
        latest_by_source.setdefault(source_id, (entry, source_name))
    missing = []
    notifier = FeishuNotifier(
        target.webhook,
        target.secret,
        client=request.app.state.rss_relay.delivery.client,
        retries=1,
    )
    source_ids = sorted({source_id for _, _, source_id in latest})
    async with SessionLocal() as session:
        bound_sources = (await session.scalars(
            select(RelaySource).join(RelayBinding, RelayBinding.source_id == RelaySource.id)
            .where(RelayBinding.target_id == target_id)
        )).all()
    for source in bound_sources:
        sample = latest_by_source.get(source.id)
        if sample is None:
            missing.append(source.name)
            continue
        entry, source_name = sample
        sent, error = await notifier.deliver(item_dict(entry, source_name))
        if not sent:
            raise BadRequestError(f"「{source.name}」测试发送失败：{error}")
    if not bound_sources:
        raise BadRequestError("这个目标没有绑定 RSS 源")
    return ok({"sent": len(bound_sources) - len(missing), "missing": missing})


@router.put("/target")
async def save_target(body: TargetInput, request: Request, current: User = Depends(require_admin)) -> dict[str, Any]:
    ids = set(body.source_ids)
    async with WRITE_LOCK, SessionLocal() as session:
        existing = set((await session.scalars(select(RelaySource.id).where(RelaySource.id.in_(ids)))).all())
        if existing != ids:
            raise BadRequestError("选中的 RSS 源已不存在，请刷新后重新选择")
        row = await session.get(RelayTarget, body.id)
        webhook = (body.webhook or "").strip() or (row.webhook if row else "")
        if not WEBHOOK_PATTERN.fullmatch(webhook):
            raise BadRequestError("请填写飞书或 Lark 群自定义机器人的 Webhook 地址")
        duplicate = await session.scalar(select(RelayTarget.id).where(RelayTarget.webhook == webhook, RelayTarget.id != body.id))
        if duplicate:
            raise ConflictError("此 Webhook 已用于另一个 RSS 飞书目标")
        changed_webhook = row is not None and row.webhook != webhook
        changed_options = row is not None and (
            changed_webhook or row.enabled != body.enabled
            or (body.secret is not None and row.secret != body.secret.strip())
        )
        if row is None:
            row = RelayTarget(
                id=body.id,
                name=body.name,
                webhook=webhook,
                secret=body.secret.strip() if body.secret is not None else "",
                enabled=body.enabled,
            )
            session.add(row)
            await session.flush()
        else:
            if changed_webhook:
                row.last_sent = 0
            row.name, row.webhook, row.enabled = body.name, webhook, body.enabled
            if body.secret is not None:
                row.secret = body.secret.strip()
        canceled = delete(RelayDelivery).where(RelayDelivery.target_id == row.id)
        if not changed_webhook:
            canceled = canceled.where(RelayDelivery.entry_id.in_(
                select(RelayEntry.id).where(RelayEntry.source_id.not_in(ids))
            ))
        removed = await session.execute(canceled)
        await session.execute(delete(RelayBinding).where(RelayBinding.target_id == row.id))
        session.add_all(RelayBinding(target_id=row.id, source_id=ident) for ident in sorted(ids))
        await session.commit()
        if changed_options or removed.rowcount > 0:
            request.app.state.rss_relay.delivery.cancel(row.id)
        await write_audit(session, current, "rss_relay_target", row.name)
        return ok(await view(session))
