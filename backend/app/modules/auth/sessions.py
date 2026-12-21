"""登录会话签发、轮换和撤销。"""
from __future__ import annotations

import hashlib
import secrets
import time
from uuid import uuid4

from fastapi import Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.exception import UnauthorizedError
from ...core.security import create_access_token, decode_access_token
from ...infra.database import SessionLocal
from .models import LoginSession, User

REFRESH_PATH = "/api/auth"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


async def issue(response: Response, *, user_id: str | None = None, refresh: str | None = None) -> str:
    """登录时创建独立会话，续期时原子替换旧摘要，避免并发重复消费。"""
    now = int(time.time())
    lifetime = settings.refresh_expire_days * 86400
    value = secrets.token_urlsafe(48)
    digest = _digest(value)
    async with SessionLocal() as db:
        if user_id is not None:
            sid = str(uuid4())
            db.add(LoginSession(id=sid, user_id=user_id, refresh_hash=digest, expires_at=now + lifetime))
        elif refresh:
            result = await db.execute(
                update(LoginSession)
                .where(
                    LoginSession.refresh_hash == _digest(refresh),
                    LoginSession.expires_at > now,
                    LoginSession.user_id.in_(select(User.id)),
                )
                .values(refresh_hash=digest, expires_at=now + lifetime)
                .returning(LoginSession.id, LoginSession.user_id)
            )
            row = result.one_or_none()
            if not row:
                raise UnauthorizedError("登录已过期，请重新登录")
            sid, user_id = row
        else:
            raise UnauthorizedError("请先登录")
        await db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
        token = create_access_token(user_id, sid)
        await db.commit()

    # EventSource 会自动携带根路径的访问凭证。刷新凭证只发给认证接口。
    response.set_cookie("access_token", token, httponly=True, samesite="lax",
                        secure=settings.cookie_secure, max_age=settings.token_expire_hours * 3600, path="/")
    response.set_cookie("refresh_token", value, httponly=True, samesite="lax",
                        secure=settings.cookie_secure, max_age=lifetime, path=REFRESH_PATH)
    return token


async def revoke(access: str | None, refresh: str | None) -> None:
    claims = decode_access_token(access) if access else None
    async with SessionLocal() as db:
        if claims and claims[1]:
            await db.execute(delete(LoginSession).where(LoginSession.id == claims[1]))
        if refresh:
            await db.execute(delete(LoginSession).where(LoginSession.refresh_hash == _digest(refresh)))
        await db.commit()


async def revoke_user_sessions(session: AsyncSession, user_id: str) -> None:
    """撤销某用户的全部会话（角色/权限变更后强制其重新登录拉取新身份）。

    commit 由调用方负责，便于与角色更新共用一个事务。
    """
    await session.execute(delete(LoginSession).where(LoginSession.user_id == user_id))
