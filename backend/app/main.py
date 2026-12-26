"""应用入口——只做装配。

建表、种子、采集器、清理任务的生命周期在这里；具体接口分散在
modules/*/router.py，异常映射在 core/exception.py，这里只负责挂载。

注意：必须单 worker 运行（uvicorn app.main:app 默认即单进程）。
多 worker 会导致每个进程各起一套采集协程，重复请求源站且内存状态分裂。
"""
from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .core.config import settings
from .core.exception import register_exception_handlers
from .infra.database import SessionLocal, init_db
from .infra.hub import Hub
from .modules.admin import runtime as admin_runtime
from .modules.admin import service as admin_service
from .modules.admin.router import router as admin_router
from .modules.admin.visits import retention_loop as visits_retention_loop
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
from .modules.notification import push_log as notification_push_log
from .modules.notification.feishu import WebhookLogFilter
from .modules.notification.targets import FeishuTargets
from .modules.rss_relay.router import router as rss_relay_router
from .modules.rss_relay.scheduler import RelayScheduler
from .modules.security.service import cleanup_loop as security_cleanup_loop
from .modules.stock.router import router as stock_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-5s %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logging.getLogger("httpx").addFilter(WebhookLogFilter())
logger = logging.getLogger("news")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """建表、补内置源、按数据库配置启动采集。"""
    await init_db()
    # 首次启动 seed 默认管理员；失败只记日志，不阻断服务
    try:
        await admin_service.ensure_admin_account(SessionLocal)
    except Exception:  # noqa: BLE001
        logger.exception("默认管理员初始化失败")

    hub = Hub()
    client = new_client()
    notifier = FeishuTargets(client, lambda name: notification_push_log.make_writer(SessionLocal, name))
    async with SessionLocal() as session:
        feishu_cfg = await admin_runtime.load_feishu(session)
        # 系统参数：DB 保存过的值写回 settings，后续循环/连接按新值运行
        admin_runtime.apply_params(await admin_runtime.load_params(session))
    admin_runtime.apply_to_notifier(notifier, feishu_cfg)
    logger.info("已启用 %d 个飞书推送目标", len(notifier.workers))
    manager = SourceManager(client, hub, SessionLocal, notifier=notifier)
    app.state.hub = hub
    app.state.manager = manager
    app.state.notifier = notifier
    app.state.rss_relay = RelayScheduler(client, hub, SessionLocal)
    app.state.started_at = int(time.time())

    await manager.load()
    logger.info("采集已启动：%d 个源 -> %s", len(manager.running), ", ".join(manager.running))

    # 过期数据清理：启动时先清一次，之后每 6 小时一次（保留天数取实时 settings，后台改参后下一轮生效）
    retention_task = asyncio.create_task(
        retention_loop(SessionLocal, lambda: settings.retention_days), name="retention"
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
    # 访问流水保留 180 天：启动时先清一次，之后每 24 小时一次
    visits_task = asyncio.create_task(
        visits_retention_loop(SessionLocal), name="visits-retention"
    )
    # 推送流水保留 7 天：同上节奏
    pushlog_task = asyncio.create_task(
        notification_push_log.retention_loop(SessionLocal), name="pushlog-retention"
    )
    relay_task = asyncio.create_task(app.state.rss_relay.run(), name="rss-relay")
    try:
        yield
    finally:
        retention_task.cancel()
        security_task.cancel()
        lianban_task.cancel()
        sentiment_task.cancel()
        visits_task.cancel()
        pushlog_task.cancel()
        relay_task.cancel()
        await asyncio.gather(
            retention_task, security_task, lianban_task, sentiment_task, visits_task,
            pushlog_task, relay_task,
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
app.include_router(admin_router)
app.include_router(rss_relay_router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.host, port=settings.port)
