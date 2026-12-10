"""注册与登录的业务逻辑。"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.exception import ConflictError
from ...core.security import hash_password, verify_password
from .models import User

# 用户不存在时也跑一次 bcrypt，抹平「有此用户」与「无此用户」的响应时长差，
# 避免通过耗时枚举用户名。启动时生成一次，不用固定常量（避免被当成真哈希）。
_DUMMY_HASH = hash_password("timing-equalization-dummy-password")


async def register(session: AsyncSession, username: str, password: str) -> User:
    """创建一个账号，调用方负责 commit。

    Raises:
        ConflictError: 用户名已被占用。
    """
    name = username.strip()
    existing = await session.scalar(select(User).where(User.username == name))
    if existing is not None:
        raise ConflictError("用户名已存在")

    user = User(
        id=str(uuid.uuid4()),
        username=name,
        password_hash=hash_password(password),
    )
    session.add(user)
    await session.flush()  # 拿到数据库赋的默认值，事务仍由调用方提交
    return user


async def authenticate(session: AsyncSession, username: str, password: str) -> User | None:
    """校验用户名与密码；失败统一返回 None，不区分"用户不存在"和"密码错"。"""
    user = await session.scalar(select(User).where(User.username == username.strip()))
    if user is None:
        # 同样消耗一次 bcrypt 时间，防止按响应耗时枚举用户名
        verify_password(password, _DUMMY_HASH)
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


__all__ = ["authenticate", "register"]
