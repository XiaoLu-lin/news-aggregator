"""应用入口——只做装配。

建表、种子、采集器、清理任务的生命周期在这里；具体接口分散在
modules/*/router.py，异常映射在 core/exception.py，这里只负责挂载。

注意：必须单 worker 运行（uvicorn app.main:app 默认即单进程）。
多 worker 会导致每个进程各起一套采集协程，重复请求源站且内存状态分裂。
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .core.config import settings
from .core.exception import register_exception_handlers
from .infra.database import SessionLocal, init_db
from .infra.hub import Hub
from .modules.auth.router import router as auth_router
from .modules.calendar.router import router as calendar_router
from .modules.health.router import router as health_router
from .modules.ingestion.manager import SourceManager
from .modules.ingestion.router import router as ingestion_router
from .modules.ingestion.scheduler import new_client
from .modules.lianban.retention import retention_loop as lianban_retention_loop
from .modules.lianban.router import router as lianban_router
from .modules.market_sentiment.router import router as market_sentiment_router
from .modules.market_sentiment.scheduler import scheduled_loop as market_sentiment_loop
from .modules.news.retention import retention_loop
from .modules.news.router import router as news_router
from .modules.notification.feishu import FeishuNotifier
from .modules.security.service import cleanup_loop as security_cleanup_loop
from .modules.stock.router import router as stock_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-5s %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("news")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """建表、补内置源、按数据库配置启动采集。"""
    await init_db()

    hub = Hub()
    client = new_client()
    push_sources = {
        key.strip() for key in settings.feishu_sources.split(",") if key.strip()
    }
    push_all_sources = {
        key.strip() for key in settings.feishu_all_sources.split(",") if key.strip()
    }
    notifier = FeishuNotifier(
        settings.feishu_webhook,
        settings.feishu_secret,
        client=client,
        sources=push_sources or None,
        only_important=settings.feishu_only_important,
        all_sources=push_all_sources or None,
    )
    if notifier.enabled:
        notifier.start()
        logger.info(
            "飞书群推送已启用（%s；全量：%s；其余%s）",
            ",".join(sorted(push_sources)) if push_sources else "全部源",
            ",".join(sorted(push_all_sources)) or "无",
            "仅加红" if settings.feishu_only_important else "全量",
        )
    manager = SourceManager(client, hub, SessionLocal, notifier=notifier)
    app.state.hub = hub
    app.state.manager = manager
    app.state.notifier = notifier

    await manager.load()
    logger.info("采集已启动：%d 个源 -> %s", len(manager.running), ", ".join(manager.running))

    # 过期数据清理：启动时先清一次，之后每 6 小时一次
    retention_task = asyncio.create_task(
        retention_loop(SessionLocal, settings.retention_days), name="retention"
    )
    # 安全记录清理：启动时先清一次，之后每 45 天一次
    security_task = asyncio.create_task(
        security_cleanup_loop(SessionLocal), name="security-cleanup"
    )
    # 连板快照保留 30 天：启动时先清一次，之后每 24 小时一次
    lianban_task = asyncio.create_task(
        lianban_retention_loop(SessionLocal), name="lianban-retention"
    )
    # 市场情绪：交易日 15:20 抓当日全市场涨跌家数
    sentiment_task = asyncio.create_task(
        market_sentiment_loop(client, SessionLocal), name="market-sentiment"
    )
    try:
        yield
    finally:
        retention_task.cancel()
        security_task.cancel()
        lianban_task.cancel()
        sentiment_task.cancel()
        await asyncio.gather(
            retention_task, security_task, lianban_task, sentiment_task,
            return_exceptions=True,
        )
        await manager.shutdown()
        await notifier.stop()
        await client.aclose()
        logger.info("采集已停止")


app = FastAPI(title="多源财经快讯聚合", version="0.1.0", lifespan=lifespan)

# 业务异常统一在这里映射成 JSON，路由层只抛 ApplicationError 子类
register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
    # 认证走 httpOnly cookie，跨域请求必须带上凭证
    allow_credentials=True,
)

# 一个业务域一个 router，这里只负责挂载
app.include_router(auth_router)
app.include_router(health_router)  # 公开探针，不要求登录
app.include_router(news_router)
app.include_router(ingestion_router)
app.include_router(calendar_router)
app.include_router(lianban_router)
app.include_router(stock_router)
app.include_router(market_sentiment_router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.host, port=settings.port)
