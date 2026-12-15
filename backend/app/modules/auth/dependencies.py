"""当前登录用户的 FastAPI 依赖。

放在 auth 域而不是 core：解析用户需要认识 User 表，core 不该有业务词汇。

认证走 httpOnly cookie 而不是 Authorization header——SSE 的 EventSource
不能自定义 header，而整站又要求登录，只有 cookie 能同时覆盖普通请求和 SSE。
"""
from __future__ import annotations

import time

from fastapi import Request

from ...core.exception import UnauthorizedError
from ...core.security import decode_access_token
from ...infra.database import SessionLocal
from .models import LoginSession, User


async def get_current_user(request: Request) -> User:
    """从 cookie 里的 token 解析出当前用户。

    Raises:
        UnauthorizedError: 没登录、token 无效/过期、或用户已被删除。
    """
    token = request.cookies.get("access_token")
    if not token:
        raise UnauthorizedError("请先登录")

    claims = decode_access_token(token)
    if not claims:
        raise UnauthorizedError("登录已过期，请重新登录")

    user_id, session_id = claims
    async with SessionLocal() as session:
        # 上一版已签发的 JWT 没有 sid，允许使用到原到期时间。
        if session_id is not None:
            login = await session.get(LoginSession, session_id)
            if not login or login.user_id != user_id or login.expires_at <= int(time.time()):
                raise UnauthorizedError("登录已失效，请重新登录")
        user = await session.get(User, user_id)
    if user is None:
        raise UnauthorizedError("用户不存在，请重新登录")
    return user


__all__ = ["get_current_user"]
