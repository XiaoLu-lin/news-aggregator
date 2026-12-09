"""认证接口：注册、登录、退出、当前用户。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from ...core.config import settings
from ...core.exception import UnauthorizedError, ok
from ...core.security import create_access_token
from ...infra.database import SessionLocal
from ..ingestion.models import Source
from ..ingestion.registry import seed_builtin
from sqlalchemy import select
from . import service
from .dependencies import get_current_user
from .models import User
from .schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse

router = APIRouter()


def _set_token_cookie(response: Response, token: str) -> None:
    """把 token 写进 httpOnly cookie。

    httpOnly 让 JS 读不到，降低 XSS 窃取风险；SSE 的 EventSource 会自动带上它，
    这是选 cookie 而不是 Authorization header 的根本原因。
    """
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.token_expire_hours * 3600,
        path="/",
    )


@router.post("/api/auth/register")
async def register(
    body: RegisterRequest, response: Response, request: Request
) -> dict[str, object]:
    """注册即登录：建号后直接下发 cookie 并返回用户信息。"""
    async with SessionLocal() as session:
        user = await service.register(session, body.username, body.password)
        await session.commit()
    # 新用户要有自己的一份默认源配置，否则进来是空的。
    # 补种只写库，必须再唤醒采集器——否则进程不重启就永远 running=[]。
    await seed_builtin(user.id)
    await request.app.state.manager.ensure_all()
    token = create_access_token(user.id)
    _set_token_cookie(response, token)
    return ok(TokenResponse(access_token=token, username=user.username).model_dump())


@router.post("/api/auth/login")
async def login(
    body: LoginRequest, response: Response, request: Request
) -> dict[str, object]:
    """用户名 + 密码登录，成功后下发 cookie。"""
    async with SessionLocal() as session:
        user = await service.authenticate(session, body.username, body.password)
    # 用户不存在与密码错误返回同一句话，避免枚举账号
    if user is None:
        raise UnauthorizedError("用户名或密码错误")

    # 隔离改造前注册的旧账号没有自己的源，登录后补一次：
    # seed_builtin 会把 user_id 为空的旧源认领过来，再补齐缺失的内置源。
    # 已有源的账号不受影响（幂等），不会覆盖用户改过的配置。
    async with SessionLocal() as session:
        has_source = await session.scalar(
            select(Source.id).where(Source.user_id == user.id).limit(1)
        )
    if has_source is None:
        await seed_builtin(user.id)
        # 同注册：补种后要唤醒采集器，不能等下次重启
        await request.app.state.manager.ensure_all()

    token = create_access_token(user.id)
    _set_token_cookie(response, token)
    return ok(TokenResponse(access_token=token, username=user.username).model_dump())


@router.post("/api/auth/logout")
async def logout(response: Response) -> dict[str, object]:
    """清除登录 cookie。不需要登录态也能调用（幂等）。"""
    response.delete_cookie("access_token", path="/")
    return ok(None)


@router.get("/api/auth/me")
async def me(current: User = Depends(get_current_user)) -> dict[str, object]:
    """返回当前登录用户，前端刷新页面时用 cookie 恢复登录态。"""
    return ok(UserResponse.model_validate(current).model_dump())
