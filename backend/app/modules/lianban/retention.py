"""连板快照清理：保留 30 天，每 24 小时一次（启动时先清一次）。

最多 30 行，不需要 news/retention 那套分批 DELETE + VACUUM；库已启用
auto_vacuum=INCREMENTAL，删几行不会让文件卡在历史峰值。
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from ...infra.task_state import report

logger = logging.getLogger(__name__)

CST = timezone(timedelta(hours=8))
KEEP_DAYS = 30
INTERVAL = 24 * 3600


async def purge_once(
    factory: async_sessionmaker, days: int = KEEP_DAYS
) -> int:
    """删除早于保留期的快照，返回实际删除行数。"""
    if days <= 0:
        return 0
    cutoff = (datetime.now(CST).date() - timedelta(days=days)).isoformat()
    async with factory() as session:
        result = await session.execute(
            text("DELETE FROM lianban_snapshots WHERE date < :cutoff"),
            {"cutoff": cutoff},
        )
        await session.commit()
    deleted = result.rowcount or 0
    if deleted:
        logger.info("清理过期连板快照 %d 张（保留 %d 天）", deleted, days)
    return deleted


async def retention_loop(
    factory: async_sessionmaker, interval: float = INTERVAL
) -> None:
    """常驻任务：定期清理过期快照，永不退出。"""
    while True:
        try:
            await purge_once(factory)
            report("lianban-retention")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 清理失败不能拖垮应用
            report("lianban-retention", ok=False, error=str(exc))
            logger.exception("连板快照清理失败")
        await asyncio.sleep(interval)


__all__ = ["INTERVAL", "KEEP_DAYS", "purge_once", "retention_loop"]
