"""应用入口。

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

from .api import router
from .config import settings
from .db import SessionLocal, init_db
from .hub import Hub
from .manager import SourceManager
from .retention import retention_loop
from .scheduler import new_client
from .sources import seed_builtin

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
    seeded = await seed_builtin()
    if seeded:
        logger.info("已写入 %d 个内置源配置", seeded)

    hub = Hub()
    client = new_client()
    manager = SourceManager(client, hub, SessionLocal)
    app.state.hub = hub
    app.state.manager = manager

    await manager.load()
    logger.info("采集已启动：%d 个源 -> %s", len(manager.running), ", ".join(manager.running))

    # 过期数据清理：启动时先清一次，之后每 6 小时一次
    retention_task = asyncio.create_task(
        retention_loop(SessionLocal, settings.retention_days), name="retention"
    )

    try:
        yield
    finally:
        retention_task.cancel()
        await asyncio.gather(retention_task, return_exceptions=True)
        await manager.shutdown()
        await client.aclose()
        logger.info("采集已停止")


app = FastAPI(title="多源财经快讯聚合", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.host, port=settings.port)
