"""认证安全：密码哈希与 JWT 签发/校验。

只放纯技术逻辑，不认识 User 表，也不依赖 FastAPI——
业务判断在 modules/auth 里，这里可以被任何层复用。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from .config import settings


def hash_password(password: str) -> str:
    """生成 bcrypt 密码哈希。

    bcrypt 自带随机盐，同一个密码每次哈希结果都不同。
    """
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """校验明文密码是否匹配哈希；哈希损坏时返回 False 而不是抛异常。"""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: str, session_id: str) -> str:
    """签发 JWT，subject 是用户 id。"""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "sid": session_id,
        "iat": now,
        "exp": now + timedelta(hours=settings.token_expire_hours),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> tuple[str, str | None] | None:
    """解析 JWT 取出用户和会话 id；签名不对、过期或格式错误都返回 None。"""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        sub = payload.get("sub")
        return (str(sub), payload.get("sid")) if sub else None
    except jwt.PyJWTError:
        return None


__all__ = ["create_access_token", "decode_access_token", "hash_password", "verify_password"]
