"""ETF 分时快照表。

一天一行，payload 存「类别 -> {时间点: 累计成交额(亿元)}」。
分时是 241 点/类 × 11 类，逐点一行会爆表；JSON 一天一行最省。
"""
from __future__ import annotations

from sqlalchemy import BigInteger, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


class EtfBreadthSnapshot(Base):
    """某交易日的 ETF 分时累计成交额快照。"""

    __tablename__ = "etf_breadth_snapshots"

    date: Mapped[str] = mapped_column(String(10), primary_key=True)
    #: {"时间轴": [...], "类别": {"类别名": [累计值(亿元), ...]}, "etf_count": N}
    payload: Mapped[str] = mapped_column(Text, default="{}")
    captured_at: Mapped[int] = mapped_column(BigInteger, default=0)


__all__ = ["EtfBreadthSnapshot"]
