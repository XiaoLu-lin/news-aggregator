"""过期数据清理。

`retention_days` 从项目第一天就写在配置里，但一直没有任何地方使用——
结果是库只增不减。这个模块把它接上：启动时清一次，之后定时清。

删除采用分批（每批 5000 行）+ 独立事务：
一次性 DELETE 几十万行会长时间持有写锁，把采集入库全部堵住。
"""
from __future__ import annotations

import asyncio
import logging
import time

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

logger = logging.getLogger(__name__)

#: 单批删除行数，兼顾速度与锁持有时间
BATCH = 5000
#: 两次清理之间的间隔（秒）
INTERVAL = 6 * 3600


async def purge_once(session_factory: async_sessionmaker, days: int) -> int:
    """删除早于保留期的快讯。

    Args:
        session_factory: 会话工厂。
        days: 保留天数，<=0 表示不清理。

    Returns:
        实际删除的行数。
    """
    if days <= 0:
        return 0

    cutoff = int(time.time()) - days * 86400
    deleted = 0

    while True:
        async with session_factory() as session:
            result = await session.execute(
                text(
                    "DELETE FROM news WHERE id IN ("
                    "  SELECT id FROM news WHERE ctime < :cutoff LIMIT :batch"
                    ")"
                ),
                {"cutoff": cutoff, "batch": BATCH},
            )
            await session.commit()
            affected = result.rowcount or 0

        deleted += affected
        if affected < BATCH:
            break

    if deleted:
        logger.info("清理过期快讯 %d 条（保留 %d 天）", deleted, days)
    return deleted


async def retention_loop(
    session_factory: async_sessionmaker,
    days: int,
    interval: float = INTERVAL,
) -> None:
    """常驻任务：定期清理过期数据，永不退出。"""
    while True:
        try:
            await purge_once(session_factory, days)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - 清理失败不能拖垮应用
            logger.exception("过期清理失败")
        await asyncio.sleep(interval)


__all__ = ["purge_once", "retention_loop"]
