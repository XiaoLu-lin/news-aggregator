"""首页投影和独立采集状态。"""
from __future__ import annotations

import asyncio
import hashlib
import time
from typing import Any

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..ingestion.adapters.base import RawNews
from .models import RelayBinding, RelayDelivery, RelayEntry, RelaySeen, RelaySource, RelayTarget

WRITE_LOCK = asyncio.Lock()
PREFIX = "relay-"


def source_key(ident: str) -> str:
    return PREFIX + ident


def item_dict(entry: RelayEntry, name: str) -> dict[str, Any]:
    return {
        "id": entry.id, "source": source_key(entry.source_id), "source_name": name,
        "title": entry.title, "content": entry.content, "ctime": entry.ctime,
        "url": entry.url, "important": False, "tags": [], "reading": 0,
        "stocks": [], "verified": 1,
    }


async def home_sources(session: AsyncSession) -> list[dict[str, str]]:
    rows = await session.execute(
        select(RelaySource.id, RelaySource.name).where(RelaySource.show_on_home.is_(True))
        .order_by(RelaySource.name, RelaySource.id)
    )
    return [{"key": source_key(ident), "name": name} for ident, name in rows]


async def home_entries(
    session: AsyncSession, limit: int, sources: list[str] | None,
    keyword: str | None, cursor: tuple[int, str] | None,
) -> list[dict[str, Any]]:
    stmt = (
        select(RelayEntry, RelaySource.name)
        .join(RelaySource, RelayEntry.source_id == RelaySource.id)
        .where(RelaySource.show_on_home.is_(True), RelayEntry.ctime >= int(time.time()) - RelaySource.retention_days * 86400)
    )
    if sources:
        keys = [source[len(PREFIX):] for source in sources if source.startswith(PREFIX)]
        if not keys:
            return []
        stmt = stmt.where(RelayEntry.source_id.in_(keys))
    if keyword and (word := keyword.strip()):
        stmt = stmt.where(or_(
            RelayEntry.title.contains(word, autoescape=True), RelayEntry.content.contains(word, autoescape=True),
        ))
    if cursor:
        ctime, ident = cursor
        stmt = stmt.where(or_(RelayEntry.ctime < ctime, and_(RelayEntry.ctime == ctime, RelayEntry.id < ident)))
    result = await session.execute(stmt.order_by(RelayEntry.ctime.desc(), RelayEntry.id.desc()).limit(limit))
    return [item_dict(entry, name) for entry, name in result]


async def record_items(
    session: AsyncSession, source: RelaySource, items: list[RawNews], now: int,
) -> list[dict[str, Any]]:
    entries = {}
    for item in items:
        digest = hashlib.sha256(f"{source.url}\n{item.raw_id}".encode()).hexdigest()[:32]
        ident = f"{source_key(source.id)}:{digest}"
        entries[ident] = item

    seen = set((await session.scalars(select(RelaySeen.entry_id).where(RelaySeen.entry_id.in_(entries)))).all())
    fresh = []
    for ident, item in entries.items():
        if ident in seen:
            continue
        session.add(RelaySeen(entry_id=ident))
        if item.ctime < now - source.retention_days * 86400:
            continue
        entry = RelayEntry(
            id=ident, source_id=source.id, title=item.title, content=item.content[:12000],
            url=item.url, ctime=min(item.ctime, now),
        )
        session.add(entry)
        fresh.append(item_dict(entry, source.name))

    # 初次拉取写入可读历史，建立发送基线。之后的新增才发送到群。
    initial = not source.last_ok
    source.last_ok = now
    source.last_error = ""
    if fresh and not initial:
        targets = (await session.scalars(
            select(RelayTarget.id).join(RelayBinding, RelayBinding.target_id == RelayTarget.id).where(
                RelayBinding.source_id == source.id, RelayTarget.enabled.is_(True),
            )
        )).all()
        session.add_all(
            RelayDelivery(target_id=target, entry_id=item["id"], next_attempt=now)
            for target in targets for item in fresh
        )
    await session.commit()
    return sorted(fresh, key=lambda item: (item["ctime"], item["id"]))


async def purge_entries(session: AsyncSession, now: int) -> None:
    cutoff = select(RelaySource.retention_days).where(RelaySource.id == RelayEntry.source_id).scalar_subquery()
    expired = RelayEntry.ctime < now - cutoff * 86400
    await session.execute(delete(RelayDelivery).where(
        RelayDelivery.entry_id.in_(select(RelayEntry.id).where(expired))
    ))
    await session.execute(delete(RelayEntry).where(expired))
    await session.commit()
