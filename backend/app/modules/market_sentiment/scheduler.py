"""市场情绪定时抓取：每个交易日 15:20（北京时间）跑一次。

先判断是否交易日（周末/节假日跳过），是则抓当日落库。
复用 manager 的 httpx client（带统一超时/连接池），不另建客户端。
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker

from ...infra.task_state import report
from .service import fetch_and_save, is_trading_day

logger = logging.getLogger(__name__)

CST = timezone(timedelta(hours=8))
RUN_HOUR, RUN_MINUTE = 15, 20
CHECK_INTERVAL = 60  # 每分钟检查一次，确保 5 分钟窗口内一定命中（进程任意时刻启动都不漏）


async def run_once(client: httpx.AsyncClient, factory: async_sessionmaker) -> None:
    """一次定时检查：交易日才抓。"""
    if not await is_trading_day(client):
        logger.info("今日非交易日，跳过市场情绪抓取")
        report("market-sentiment", error="非交易日跳过")
        return
    try:
        async with asyncio.timeout(600):  # 5600 只 × 分页，最长 10 分钟
            rows = await fetch_and_save(client, factory)
        report("market-sentiment")
        logger.info("市场情绪定时抓取完成：%d 行", len(rows))
    except TimeoutError:
        report("market-sentiment", ok=False, error="抓取超时")
        logger.error("市场情绪定时抓取超时")
    except Exception as exc:
        report("market-sentiment", ok=False, error=str(exc))
        logger.exception("市场情绪定时抓取失败")


async def scheduled_loop(client: httpx.AsyncClient, factory: async_sessionmaker) -> None:
    """常驻任务：每 5 分钟检查，到 15:20~15:25 窗口内且今天没抓过就抓。"""
    last_run_date = None
    while True:
        try:
            now = datetime.now(CST)
            in_window = (
                now.hour == RUN_HOUR
                and RUN_MINUTE <= now.minute < RUN_MINUTE + 5
                and last_run_date != now.date()
            )
            if in_window:
                last_run_date = now.date()
                await run_once(client, factory)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("市场情绪定时任务异常")
        await asyncio.sleep(CHECK_INTERVAL)


__all__ = ["scheduled_loop", "run_once"]
