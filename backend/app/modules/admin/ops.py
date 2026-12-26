"""系统运维视图：源采集健康、后台任务心跳、运行统计。

只读聚合为主；写操作（重采/停用）由 router 调 ingestion 域完成。
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...infra import task_state
from ..auth.models import User
from ..ingestion.models import Source
from ..ingestion.registry import group_source_rows, source_key
from ..news.models import News
from ..notification.models import PushLog
from .models import Visit

#: 后台常驻任务展示元数据：名称 -> (标签, 节奏)
TASK_META: dict[str, tuple[str, str]] = {
    "news-retention": ("快讯历史清理", "每 6 小时"),
    "security-cleanup": ("安全记录清理", "每 45 天"),
    "lianban-retention": ("连板快照清理", "每 24 小时"),
    "market-sentiment": ("市场情绪采集", "交易日 15:20"),
    "visits-retention": ("访问流水清理", "每 24 小时"),
    "pushlog-retention": ("推送流水清理", "每 24 小时"),
}


async def source_groups(session: AsyncSession) -> dict[str, list[Source]]:
    """RSS 按相同订阅地址归组，兼容历史裸键及新 rss: 键。"""
    rows = (await session.scalars(select(Source).order_by(Source.sort, Source.id))).all()
    return group_source_rows(rows)


async def source_health(session: AsyncSession) -> list[dict[str, Any]]:
    """跨用户聚合采集状态，启用用户按账号去重，故障由启用配置计算。"""
    out = []
    for key, group in (await source_groups(session)).items():
        active = [row for row in group if row.enabled]
        worst = max(active, key=lambda row: row.fail_count, default=None)
        failures = worst.fail_count if worst else 0
        last_ok = max(row.last_ok for row in group)
        if not active:
            status = "disabled"
        elif failures >= 3:
            status = "degraded"
        elif failures:
            status = "retrying"
        elif not any(row.last_ok for row in active):
            status = "idle"
        else:
            status = "ok"
        out.append({
            "key": key,
            "name": group[0].name,
            "sort": group[0].sort,
            "users": len({row.user_id for row in group}),
            "enabled": len({row.user_id for row in active}),
            "last_ok": last_ok,
            "fail_count": failures,
            "last_error": worst.last_error or "" if worst else "",
            "status": status,
        })
    return sorted(out, key=lambda group: (group["sort"], group["key"]))


async def resolve_group(session: AsyncSession, key: str) -> list[Source]:
    groups = await source_groups(session)
    if key in groups:
        return groups[key]
    return next((rows for rows in groups.values() if any(source_key(row) == key for row in rows)), [])


async def task_status() -> list[dict[str, Any]]:
    """任务心跳：注册表里没有记录 = 本轮还没跑过。"""
    snap = task_state.snapshot()
    return [
        {
            "name": name,
            "label": label,
            "cadence": cadence,
            "last_run_at": (snap.get(name) or {}).get("last_run_at", 0),
            "ok": (snap.get(name) or {}).get("ok", True),
            "error": (snap.get(name) or {}).get("error", ""),
        }
        for name, (label, cadence) in TASK_META.items()
    ]


def _db_size_bytes() -> int:
    """SQLite 主库 + WAL/SHM 伴生文件的实际占用。"""
    if not settings.db_url.startswith("sqlite"):
        return 0
    path = settings.db_url.split("///", 1)[1]
    if not path or path == ":memory:":
        return 0
    base = Path(path).resolve()
    return sum(
        os.path.getsize(f) for f in (base, base.with_name(base.name + "-wal"), base.with_name(base.name + "-shm")) if f.exists()
    )


async def system_stats(session: AsyncSession, app_state: Any) -> dict[str, Any]:
    """运营概览计数。app.state 提供启动时间、SSE 连接数与采集器状态。"""
    now = int(time.time())
    week_ago = now - 7 * 86400
    news_count = (await session.execute(select(func.count()).select_from(News))).scalar_one()
    user_count = (await session.execute(select(func.count()).select_from(User))).scalar_one()
    visits_7d = (
        await session.execute(select(func.count()).select_from(Visit).where(Visit.created_at >= week_ago))
    ).scalar_one()
    push_ok = (
        await session.execute(
            select(func.count()).select_from(PushLog).where(PushLog.created_at >= week_ago, PushLog.status == "ok")
        )
    ).scalar_one()
    push_fail = (
        await session.execute(
            select(func.count()).select_from(PushLog).where(PushLog.created_at >= week_ago, PushLog.status == "fail")
        )
    ).scalar_one()
    manager = getattr(app_state, "manager", None)
    hub = getattr(app_state, "hub", None)
    notifier = getattr(app_state, "notifier", None)
    return {
        "news_count": int(news_count),
        "user_count": int(user_count),
        "visits_7d": int(visits_7d),
        "push_ok_7d": int(push_ok),
        "push_fail_7d": int(push_fail),
        "db_size_bytes": _db_size_bytes(),
        "uptime_seconds": max(0, now - int(getattr(app_state, "started_at", now))),
        "sse_clients": hub.subscriber_count if hub is not None else 0,
        "collecting_sources": len(manager.running) if manager is not None else 0,
        "push_enabled": bool(notifier and notifier.enabled),
        "push_pending": notifier.pending if notifier is not None else 0,
    }


async def recent_pushes(session: AsyncSession, limit: int = 50) -> list[dict[str, Any]]:
    rows = (
        await session.execute(select(PushLog).order_by(PushLog.id.desc()).limit(min(limit, 200)))
    ).scalars().all()
    return [
        {
            "created_at": r.created_at,
            "source_key": r.source_key,
            "status": r.status,
            "reason": r.reason,
            "headline": r.headline,
        }
        for r in rows
    ]


__all__ = ["TASK_META", "recent_pushes", "source_health", "system_stats", "task_status"]
