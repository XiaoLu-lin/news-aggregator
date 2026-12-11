"""ETF 分时累计成交额定时抓取：每个交易日 15:05（北京时间）跑一次。

15:00 收盘后分时曲线定型即可抓；周末/节假日靠 is_trading_day 跳过。
落库日期仍取自分时时间戳的真实交易日，所以即使判断失误也不会把上一交易日的
数据记成今天（双重保证）。

交易日判断复用市场情绪域的涨停池探针：同一个数据源、同一套口径，
不在这里再写一份（两处各写一份最容易悄悄跑偏）。
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker

from ..market_sentiment.service import is_trading_day
from .service import CST, fetch_and_save

logger = logging.getLogger(__name__)

RUN_HOUR, RUN_MINUTE = 15, 5
WINDOW_MINUTES = 5
CHECK_INTERVAL = 60  # 每分钟检查一次，进程任意时刻启动都不会漏掉窗口


async def run_once(client: httpx.AsyncClient, factory: async_sessionmaker) -> None:
    """一次定时检查：交易日才抓。"""
    if not await is_trading_day(client):
        logger.info("今日非交易日，跳过 ETF 分时抓取")
        return
    try:
        async with asyncio.timeout(900):  # 约 300 只 × 2 并发，最长 15 分钟
            trade_date = await fetch_and_save(client, factory)
        if trade_date is None:
            logger.warning("ETF 分时抓取无数据，未落库")
        else:
            logger.info("ETF 分时定时抓取完成：%s", trade_date)
    except TimeoutError:
        logger.error("ETF 分时定时抓取超时")
    except Exception:
        logger.exception("ETF 分时定时抓取失败")


async def scheduled_loop(client: httpx.AsyncClient, factory: async_sessionmaker) -> None:
    """常驻任务：每 60 秒检查，落在 15:05~15:10 窗口且今天没抓过就抓。"""
    last_run_date = None
    while True:
        try:
            now = datetime.now(CST)
            in_window = (
                now.hour == RUN_HOUR
                and RUN_MINUTE <= now.minute < RUN_MINUTE + WINDOW_MINUTES
                and last_run_date != now.date()
            )
            if in_window:
                last_run_date = now.date()
                await run_once(client, factory)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("ETF 分时定时任务异常")
        await asyncio.sleep(CHECK_INTERVAL)


__all__ = ["scheduled_loop", "run_once"]
