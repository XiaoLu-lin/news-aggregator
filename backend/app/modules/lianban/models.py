"""连板天梯快照表。

和 news 表刻意分开：快讯是 20 秒滚动的流，连板是一天一张的快照。
按源站返回的交易日做主键——休市日源站仍给上一交易日，不能用本地日期，
否则会写出一张「今天」的空快照，日期箭头也就乱了。
"""
from __future__ import annotations

from sqlalchemy import BigInteger, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


class LianbanSnapshot(Base):
    """某交易日的连板天梯快照；同一天重复抓取直接覆盖。"""

    __tablename__ = "lianban_snapshots"

    date: Mapped[str] = mapped_column(String(10), primary_key=True)
    #: 归一化后的完整响应（groups/stats/...），读历史时直接反序列化
    payload: Mapped[str] = mapped_column(Text, default="{}")
    board_max: Mapped[int] = mapped_column(Integer, default=0)
    sealed_count: Mapped[int] = mapped_column(Integer, default=0)
    #: Unix 秒整数：SQLite 的 DateTime 读回丢 tzinfo，避免 aware/naive 比较
    captured_at: Mapped[int] = mapped_column(BigInteger, default=0)


__all__ = ["LianbanSnapshot"]
