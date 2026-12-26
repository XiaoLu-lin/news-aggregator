"""独立 RSS 转发的配置、历史和去重记录。"""
from sqlalchemy import BigInteger, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


class RelaySource(Base):
    __tablename__ = "rss_relay_sources"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    url: Mapped[str] = mapped_column(String(1000), unique=True)
    interval: Mapped[int]
    retention_days: Mapped[int]
    enabled: Mapped[bool]
    show_on_home: Mapped[bool]
    last_ok: Mapped[int] = mapped_column(BigInteger, default=0)
    last_error: Mapped[str] = mapped_column(String(160), default="")
    created_at: Mapped[int] = mapped_column(BigInteger, default=lambda: int(__import__("time").time()))


class RelayTarget(Base):
    __tablename__ = "rss_relay_targets"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    webhook: Mapped[str] = mapped_column(String(500), unique=True)
    secret: Mapped[str] = mapped_column(String(200), default="")
    enabled: Mapped[bool]
    last_sent: Mapped[int] = mapped_column(BigInteger, default=0)
    last_send_ok: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[int] = mapped_column(BigInteger, default=lambda: int(__import__("time").time()))


class RelayBinding(Base):
    __tablename__ = "rss_relay_bindings"

    target_id: Mapped[str] = mapped_column(ForeignKey("rss_relay_targets.id"), primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("rss_relay_sources.id"), primary_key=True)


class RelayEntry(Base):
    __tablename__ = "rss_relay_entries"
    __table_args__ = (Index("ix_relay_entry_time", "ctime", "id"),)

    id: Mapped[str] = mapped_column(String(90), primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("rss_relay_sources.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(String(2048))
    ctime: Mapped[int] = mapped_column(BigInteger)


class RelaySeen(Base):
    __tablename__ = "rss_relay_seen"

    entry_id: Mapped[str] = mapped_column(String(90), primary_key=True)


class RelayDelivery(Base):
    """待投递凭据在发送时读取，表中只保存订阅条目与目标的关联。"""

    __tablename__ = "rss_relay_deliveries"
    __table_args__ = (Index("ix_rss_relay_due", "target_id", "next_attempt"),)

    target_id: Mapped[str] = mapped_column(ForeignKey("rss_relay_targets.id"), primary_key=True)
    entry_id: Mapped[str] = mapped_column(ForeignKey("rss_relay_entries.id"), primary_key=True, index=True)
    next_attempt: Mapped[int] = mapped_column(BigInteger, default=0)
    failures: Mapped[int] = mapped_column(default=0)
