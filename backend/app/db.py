"""数据库模型与连接管理。"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import BigInteger, Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .config import settings


class Base(DeclarativeBase):
    """ORM 基类。"""


class News(Base):
    """一条快讯。

    主键使用「源键:源内 id」的形式，天然跨源唯一，直接做幂等写入。
    """

    __tablename__ = "news"
    __table_args__ = (
        # 列表查询固定是 ORDER BY ctime DESC, id DESC，复合索引让游标分页走范围扫描，
        # 而不是先把行都捞出来再 USE TEMP B-TREE FOR ORDER BY
        Index("ix_news_ctime_id", "ctime", "id"),
        # 按源筛选时同理：source 定位 + ctime/id 有序，一步到位
        Index("ix_news_source_ctime_id", "source", "ctime", "id"),
    )

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source: Mapped[str] = mapped_column(String(32), index=True)
    source_name: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="")
    ctime: Mapped[int] = mapped_column(BigInteger, index=True)
    important: Mapped[bool] = mapped_column(Boolean, default=False)
    tags: Mapped[str] = mapped_column(Text, default="[]")
    reading: Mapped[int] = mapped_column(Integer, default=0)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    stocks: Mapped[str] = mapped_column(Text, default="[]")
    fingerprint: Mapped[str] = mapped_column(String(32), index=True, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class Source(Base):
    """一个数据源的配置与运行状态。

    这张表取代了原来写死在 sources/__init__.py 里的常量列表：
    适配器是「类型」（type 字段，指向代码里的类），配置是「实例」（config 字段）。
    同一个 rss 适配器可以挂任意多个订阅地址。

    enabled 与 visible 是两件独立的事，不能合成一个开关：
        enabled 管后端要不要抓（省带宽、省源站请求）
        visible 管前端列表显示谁（纯视觉偏好）
    """

    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    type: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)  # 参与采集
    visible: Mapped[bool] = mapped_column(Boolean, default=True)  # 参与显示
    interval: Mapped[float] = mapped_column(Float, default=20.0)
    sort: Mapped[int] = mapped_column(Integer, default=0, index=True)
    config: Mapped[str] = mapped_column(Text, default="{}")
    builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    last_ok: Mapped[int] = mapped_column(BigInteger, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    fail_count: Mapped[int] = mapped_column(Integer, default=0)
    fetched: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


def _ensure_sqlite_dir(url: str) -> None:
    """SQLite 库文件所在目录不存在时先建出来，否则首次连接会失败。"""
    if url.startswith("sqlite") and "///" in url:
        path = url.split("///", 1)[1]
        if path and path != ":memory:":
            Path(path).resolve().parent.mkdir(parents=True, exist_ok=True)


_ensure_sqlite_dir(settings.db_url)

engine = create_async_engine(settings.db_url, echo=False, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    """建表（幂等），并给旧库补上后来新增的列与索引。"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # create_all 只建不存在的表，不会改动已存在的表，下面两项手动补齐
        columns = await conn.exec_driver_sql("PRAGMA table_info(news)")
        existing = {row[1] for row in columns.fetchall()}
        if "stocks" not in existing:
            await conn.exec_driver_sql(
                "ALTER TABLE news ADD COLUMN stocks TEXT NOT NULL DEFAULT '[]'"
            )
        await conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_news_ctime_id ON news (ctime, id)"
        )
        await conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_news_source_ctime_id ON news (source, ctime, id)"
        )
