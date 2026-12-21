"""用户表。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ...infra.database import Base


class User(Base):
    """一个登录账号。

    密码只存 bcrypt 哈希，明文任何情况下都不落库、不进日志。
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    # 管理员标记。旧库缺列由 admin/schema.py 的补列迁移填默认值 "user"。
    role: Mapped[str] = mapped_column(String(16), default="user")
    # JSON 数组的权限键列表，仅对未授予 admin 角色的账号生效。
    permissions: Mapped[str] = mapped_column(Text, default="[]")


class LoginSession(Base):
    """每次登录独立续期，只保存随机刷新凭证的摘要。"""

    __tablename__ = "login_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[int] = mapped_column(index=True)


__all__ = ["User", "LoginSession"]
