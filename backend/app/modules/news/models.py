"""快讯表。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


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


__all__ = ["News"]
