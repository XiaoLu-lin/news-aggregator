"""飞书推送结果流水：每次投递落一行，保留 7 天。

写入由 FeishuNotifier.on_result 回调触发（发送协程内同步调用），
这里把落库转成后台任务并吞掉所有异常——流水绝不能影响推送本身。
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker

from ...infra.task_state import report
from .models import PushLog

logger = logging.getLogger(__name__)

KEEP_DAYS = 7
INTERVAL = 24 * 3600

#: 落库任务的强引用：asyncio 对裸 create_task 只持弱引用，不挂住可能被 GC
_PENDING: set[asyncio.Task] = set()


def make_writer(session_factory: async_sessionmaker, target: str = "") -> Callable[[dict[str, Any], bool, str], None]:
    """构造 notifier.on_result 回调：把 (item, ok, error) 异步写入流水表。"""

    def on_result(item: dict[str, Any], ok: bool, error: str) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # 无运行中循环（理论不会发生）
            return
        task = loop.create_task(_write(session_factory, item, ok, error, target))
        _PENDING.add(task)
        task.add_done_callback(_PENDING.discard)

    return on_result


async def _write(factory: async_sessionmaker, item: dict[str, Any], ok: bool, error: str, target: str = "") -> None:
    title = str(item.get("title") or "")
    headline = f"【{target}】{title}" if target else title
    try:
        async with factory() as session:
            session.add(
                PushLog(
                    created_at=int(time.time()),
                    source_key=str(item.get("source") or "")[:64],
                    status="ok" if ok else "fail",
                    reason="" if ok else error[:300],
                    headline=headline[:80],
                )
            )
            await session.commit()
    except Exception:  # noqa: BLE001 - 流水失败只记调试日志
        logger.debug("推送流水写入失败", exc_info=True)


async def purge_once(factory: async_sessionmaker, days: int = KEEP_DAYS) -> None:
    cutoff = int(time.time()) - days * 86400
    async with factory() as session:
        await session.execute(delete(PushLog).where(PushLog.created_at < cutoff))
        await session.commit()


async def retention_loop(factory: async_sessionmaker, interval: float = INTERVAL) -> None:
    """常驻任务：每天清一次过期推送流水。"""
    while True:
        try:
            await purge_once(factory)
            report("pushlog-retention")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 清理失败不能拖垮应用
            report("pushlog-retention", ok=False, error=str(exc))
            logger.exception("推送流水清理失败")
        await asyncio.sleep(interval)


__all__ = ["INTERVAL", "KEEP_DAYS", "make_writer", "purge_once", "retention_loop"]
