"""Notification 域的表：飞书推送结果流水。"""
from __future__ import annotations

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


class PushLog(Base):
    """一条快讯的出站投递结果。status: ok / fail。"""

    __tablename__ = "push_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[int] = mapped_column(Integer, index=True)
    source_key: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(8))
    # 失败原因或跳过说明，成功为空
    reason: Mapped[str] = mapped_column(String(300), default="")
    # 卡片标题摘要，仅供后台回看
    headline: Mapped[str] = mapped_column(String(80), default="")


__all__ = ["PushLog"]
