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

from ...infra.database import engine
from ...infra.task_state import report

logger = logging.getLogger(__name__)

#: 单批删除行数，兼顾速度与锁持有时间
BATCH = 5000
#: 两次清理之间的间隔（秒）
INTERVAL = 6 * 3600


async def reclaim_space() -> None:
    """把删除后留下的空闲页真正还给文件系统。

    SQLite 执行 DELETE 只是把页挂到 freelist，文件大小不变，新写入会优先
    复用这些页——所以库会一直停在历史峰值。要真正缩小只能重建：VACUUM 把
    库拷成紧凑的新文件再替换旧文件，freelist 归零、文件截断到实际大小。

    这里不采用 `PRAGMA incremental_vacuum(N)`：实测（SQLite 3.50.4）单次
    调用无论 N 取多大都只释放 1 个空闲页，删 2000 行留下的 667 个空闲页
    需循环 667 次才能还清；VACUUM 则一次把 5.24 MB 缩回 2.63 MB。本项目
    库只有几 MB、6 小时才清理一次，VACUUM 的重建开销可以忽略。

    VACUUM 和 PRAGMA 一样不能在事务里执行，单独开 AUTOCOMMIT 连接；
    回收失败只记日志，不能影响清理结果。
    """
    try:
        async with engine.connect() as conn:
            conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
            await conn.exec_driver_sql("VACUUM")
        logger.info("已回收空闲页，数据库文件收缩到实际大小")
    except Exception:  # noqa: BLE001 - 回收失败不能影响清理本身
        logger.exception("回收空闲页失败")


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
        # 删完之后把腾出来的页还给文件系统，否则文件会一直停在历史峰值
        await reclaim_space()
        logger.info("清理过期快讯 %d 条（保留 %d 天）", deleted, days)
    return deleted


async def retention_loop(
    session_factory: async_sessionmaker,
    days: int,
    interval: float = INTERVAL,
) -> None:
    """常驻任务：定期清理过期数据，永不退出。

    days 可传取值函数，便于运行期配置改动后下一轮生效。
    """
    while True:
        try:
            await purge_once(session_factory, days() if callable(days) else days)
            report("news-retention")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 清理失败不能拖垮应用
            report("news-retention", ok=False, error=str(exc))
            logger.exception("过期清理失败")
        await asyncio.sleep(interval)


__all__ = ["purge_once", "reclaim_space", "retention_loop"]
