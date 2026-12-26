"""数据库引擎、会话工厂与 ORM 基类。

这里只负责「怎么连」和「怎么建表」，不认识任何具体业务表——
表结构在 modules/*/models.py，依赖方向是 infra ← modules。

建表时必须保证所有 model 已完成注册（SQLAlchemy 靠 import 副作用收集），
所以 init_db 里用延迟导入，避免 infra → modules → infra 的循环。
"""
from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from ..core.config import settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """ORM 基类，所有业务表继承它。"""


def _ensure_sqlite_dir(url: str) -> None:
    """SQLite 库文件所在目录不存在时先建出来，否则首次连接会失败。"""
    if url.startswith("sqlite") and "///" in url:
        path = url.split("///", 1)[1]
        if path and path != ":memory:":
            Path(path).resolve().parent.mkdir(parents=True, exist_ok=True)


_ensure_sqlite_dir(settings.db_url)

engine = create_async_engine(settings.db_url, echo=False, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _enable_incremental_vacuum() -> bool:
    """把库切换成 auto_vacuum=INCREMENTAL（一次性迁移）。

    SQLite 默认 auto_vacuum=0：删数据只把页标成空闲留在文件里，文件大小
    永远停在历史峰值。切到增量回收后库会维护 ptrmap，空闲页可被 relocate
    和回收；清理任务再配合一次 VACUUM 把文件截断到实际大小。

    注意：对已有数据的库，直接 `PRAGMA auto_vacuum=2` **不会生效**，
    必须再执行一次 VACUUM 才会真正切换——所以这里两步都做。

    Returns:
        本次是否执行了迁移（True 表示库里发生过 VACUUM）。
    """
    # PRAGMA 与 VACUUM 都不能在事务里跑，必须用 AUTOCOMMIT 连接
    async with engine.connect() as conn:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        mode = (await conn.exec_driver_sql("PRAGMA auto_vacuum")).scalar()
        if mode == 2:
            return False
        await conn.exec_driver_sql("PRAGMA auto_vacuum = INCREMENTAL")
        await conn.exec_driver_sql("VACUUM")
        return True


async def init_db() -> None:
    """建表（幂等），交给各模块补自己的历史结构，并启用增量回收。"""
    # 延迟导入：让 SQLAlchemy 注册所有表，同时避免 infra 与 modules 循环引用
    from ..modules.admin import models as _admin_models  # noqa: F401
    from ..modules.auth import models as _auth_models  # noqa: F401
    from ..modules.auth import schema as auth_schema
    from ..modules.ingestion import models as _ingestion_models  # noqa: F401
    from ..modules.ingestion import schema as ingestion_schema
    from ..modules.lianban import models as _lianban_models  # noqa: F401
    from ..modules.market_sentiment import models as _market_sentiment_models  # noqa: F401
    from ..modules.news import models as _news_models  # noqa: F401
    from ..modules.news import schema as news_schema
    from ..modules.notification import models as _notification_models  # noqa: F401
    from ..modules.rss_relay import models as _relay_models  # noqa: F401
    from ..modules.rss_relay import schema as relay_schema
    from ..modules.security import models as _security_models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # create_all 只建不存在的表，已存在表的补列/补索引由各模块自己负责
        await news_schema.ensure_news_columns(conn)
        await ingestion_schema.ensure_source_columns(conn)
        await relay_schema.ensure_relay_columns(conn)
        await auth_schema.ensure_user_role_columns(conn)

    if await _enable_incremental_vacuum():
        logger.info("数据库已启用增量回收（auto_vacuum=INCREMENTAL）")


__all__ = ["Base", "SessionLocal", "engine", "init_db"]
