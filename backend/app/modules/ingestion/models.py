"""数据源配置表。

这张表取代了原来写死在代码里的常量列表：
适配器是「类型」（type 字段，指向代码里的类），配置是「实例」（config 字段）。
同一个 rss 适配器可以挂任意多个订阅地址。

enabled 与 visible 是两件独立的事，不能合成一个开关：
    enabled 管后端要不要抓（省带宽、省源站请求）
    visible 管前端列表显示谁（纯视觉偏好）
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


class Source(Base):
    """一个数据源的配置与运行状态。"""

    __tablename__ = "sources"
    __table_args__ = (Index("ix_sources_user_sort", "user_id", "sort", "id"),)

    # 主键是「用户 id:原始源键」，保证不同用户可以各自配置同名源；
    # 原始源键由 source_key() 从 id 里取出来，用作 news.source（全局共享一条新闻）
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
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


__all__ = ["Source"]
