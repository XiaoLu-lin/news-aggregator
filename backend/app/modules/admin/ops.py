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


def _raw_key(source_id: str) -> str:
    return source_id.split(":", 1)[1] if ":" in source_id else source_id


async def source_health(session: AsyncSession) -> list[dict[str, Any]]:
    """跨用户聚合每个源键的采集状态。

    同一源键在不同用户各有一行；健康口径取「最差代表行」：
    fail_count 取最大，last_error 取该行的；last_ok 取全部行的最新值。
    """
    rows = (await session.execute(select(Source))).scalars().all()
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = _raw_key(row.id)
        g = grouped.get(key)
        if g is None:
            g = {
                "key": key,
                "name": row.name,
                "sort": row.sort,
                "users": 0,
                "enabled": 0,
                "last_ok": 0,
                "fail_count": 0,
                "last_error": "",
            }
            grouped[key] = g
        g["users"] += 1
        g["enabled"] += 1 if row.enabled else 0
        g["last_ok"] = max(g["last_ok"], row.last_ok)
        g["sort"] = min(g["sort"], row.sort)
        if row.fail_count > g["fail_count"]:
            g["fail_count"] = row.fail_count
            g["last_error"] = row.last_error or ""
    out = []
    for g in grouped.values():
        if g["enabled"] == 0:
            g["status"] = "disabled"
        elif g["fail_count"] >= 3:
            g["status"] = "degraded"
        elif g["fail_count"] > 0:
            g["status"] = "retrying"
        else:
            g["status"] = "ok"
        out.append(g)
    out.sort(key=lambda g: (g["sort"], g["key"]))
    return out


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
