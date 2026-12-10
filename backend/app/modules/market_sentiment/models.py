"""市场情绪日快照表。

一天一行，按交易日做主键——重复回填直接覆盖。只存"涨跌家数"这类聚合值，
不存个股明细，所以一年也才 250 行、几十 KB。
"""
from __future__ import annotations

from sqlalchemy import BigInteger, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


class MarketSentiment(Base):
    """某交易日的全市场情绪快照。"""

    __tablename__ = "market_sentiment"

    date: Mapped[str] = mapped_column(String(10), primary_key=True)
    # 涨跌比：上涨家数 / 下跌家数（平盘不记，可从总数反推）
    up_count: Mapped[int] = mapped_column(Integer, default=0)
    down_count: Mapped[int] = mapped_column(Integer, default=0)
    # 涨停 / 跌停家数
    limit_up: Mapped[int] = mapped_column(Integer, default=0)
    limit_down: Mapped[int] = mapped_column(Integer, default=0)
    # 涨幅 > 5% / 跌幅 < -5% 的家数
    up_over_5: Mapped[int] = mapped_column(Integer, default=0)
    down_over_5: Mapped[int] = mapped_column(Integer, default=0)
    # 连板股数量（连板数 >= 2）
    consecutive: Mapped[int] = mapped_column(Integer, default=0)
    # 统计口径：参与统计的股票数（去掉 ST/北交所后）
    universe: Mapped[int] = mapped_column(Integer, default=0)
    captured_at: Mapped[int] = mapped_column(BigInteger, default=0)


__all__ = ["MarketSentiment"]
