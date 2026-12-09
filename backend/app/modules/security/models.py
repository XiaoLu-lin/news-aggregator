"""安全计数与封杀记录。

一张表用 kind 区分三类记录，唯一键 (kind, ip, username)：
  - login_fail：同 (ip, 用户名) 的连续失败次数，锁定期用 locked_until 表示；
  - register：同 IP 的窗口内注册次数，username 存空串；
  - ip_ban：同 IP 的封杀记录，username 存空串，locked_until 是解封时间。

时间统一用 Unix 秒整数（和 news.ctime、sources.last_ok 一致）：SQLite 上
DateTime(timezone=True) 读回来会丢 tzinfo，aware 与 naive 比较会直接报错。
"""
from __future__ import annotations

import time
import uuid

from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


def _now() -> int:
    return int(time.time())


class SecurityRecord(Base):
    """一条安全计数/封杀记录。"""

    __tablename__ = "security_records"
    __table_args__ = (
        UniqueConstraint("kind", "ip", "username", name="uq_security_kind_ip_username"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    ip: Mapped[str] = mapped_column(String(64), index=True)
    username: Mapped[str] = mapped_column(String(32), default="")
    count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[int] = mapped_column(Integer, default=_now)
    updated_at: Mapped[int] = mapped_column(Integer, default=_now)
    #: 锁定/封杀截止时间戳，0 表示未锁定；到期即自动失效
    locked_until: Mapped[int] = mapped_column(Integer, default=0)

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"<SecurityRecord {self.kind} ip={self.ip} user={self.username!r} count={self.count}>"


def new_record(kind: str, ip: str, username: str = "", *, count: int = 0) -> SecurityRecord:
    """构造一条记录，id 由应用侧生成（与 User 保持一致）。"""
    now = _now()
    return SecurityRecord(
        id=str(uuid.uuid4()),
        kind=kind,
        ip=ip,
        username=username,
        count=count,
        created_at=now,
        updated_at=now,
    )


__all__ = ["SecurityRecord", "new_record"]
