"""安全校验：登录失败锁定、注册频率封杀、过期清理、IP 提取。"""
from __future__ import annotations

import asyncio
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.requests import Request

from app.core.exception import BadRequestError, UnauthorizedError
from app.core.security import hash_password
from app.infra.database import Base
from app.modules.auth import router as auth_router
from app.modules.auth.models import User
from app.modules.auth.schemas import LoginRequest
from app.modules.security import service as security
from app.modules.security.models import SecurityRecord, new_record

IP = "203.0.113.9"


@asynccontextmanager
async def _db():
    """每个用例一套独立临时库，避免互相污染。"""
    with tempfile.TemporaryDirectory() as td:
        engine = create_async_engine(f"sqlite+aiosqlite:///{Path(td) / 'm.db'}")
        factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            yield factory
        finally:
            await engine.dispose()


async def _get(
    session: AsyncSession, kind: str, ip: str, username: str = ""
) -> SecurityRecord | None:
    return await session.scalar(
        select(SecurityRecord).where(
            SecurityRecord.kind == kind,
            SecurityRecord.ip == ip,
            SecurityRecord.username == username,
        )
    )


def test_login_three_fails_lock_for_one_minute() -> None:
    """同 (ip, 用户名) 错 3 次进入锁定，锁定期内即使密码正确也拒绝。"""

    async def scenario() -> None:
        async with _db() as factory:
            async with factory() as session:
                for _ in range(3):
                    await security.ensure_login_allowed(session, IP, "alice")
                    await security.note_login_failure(session, IP, "alice")
                await session.commit()

            async with factory() as session:
                rec = await _get(session, security.KIND_LOGIN_FAIL, IP, "alice")
                assert rec is not None
                assert rec.count == 3
                assert rec.locked_until > int(time.time())
                with pytest.raises(BadRequestError, match="锁定"):
                    await security.ensure_login_allowed(session, IP, "alice")

    asyncio.run(scenario())


def test_login_lock_expiry_restarts_counter() -> None:
    """锁定到期后从头计数，不会一错就再次锁死。"""

    async def scenario() -> None:
        async with _db() as factory:
            async with factory() as session:
                for _ in range(3):
                    await security.note_login_failure(session, IP, "bob")
                await session.commit()

            async with factory() as session:
                rec = await _get(session, security.KIND_LOGIN_FAIL, IP, "bob")
                assert rec is not None
                rec.locked_until = int(time.time()) - 1  # 模拟锁定已过期
                await session.commit()

            async with factory() as session:
                await security.ensure_login_allowed(session, IP, "bob")  # 不抛即解锁
                await security.note_login_failure(session, IP, "bob")
                await session.commit()

            async with factory() as session:
                rec = await _get(session, security.KIND_LOGIN_FAIL, IP, "bob")
                assert rec is not None
                assert rec.count == 1
                assert rec.locked_until == 0

    asyncio.run(scenario())


def test_login_success_clears_failures() -> None:
    """登录成功后失败计数清零，不把历史失败带到下次。"""

    async def scenario() -> None:
        async with _db() as factory:
            async with factory() as session:
                await security.note_login_failure(session, IP, "carol")
                await security.note_login_failure(session, IP, "carol")
                await session.commit()
            async with factory() as session:
                await security.clear_login_failures(session, IP, "carol")
                await session.commit()
            async with factory() as session:
                assert await _get(session, security.KIND_LOGIN_FAIL, IP, "carol") is None

    asyncio.run(scenario())


def test_three_registrations_ban_ip() -> None:
    """同 IP 1 小时内 3 个账号后续注册被挡，但登录不受影响。"""

    async def scenario() -> None:
        async with _db() as factory:
            async with factory() as session:
                for _ in range(3):
                    await security.ensure_register_allowed(session, IP)
                    await security.note_register(session, IP)
                await session.commit()

            async with factory() as session:
                rec = await _get(session, security.KIND_REGISTER, IP)
                ban = await _get(session, security.KIND_IP_BAN, IP)
                assert rec is not None and rec.count == 3
                assert ban is not None and ban.locked_until > int(time.time())
                with pytest.raises(BadRequestError, match="注册过于频繁"):
                    await security.ensure_register_allowed(session, IP)
                # 封杀只挡注册，不挡登录
                await security.ensure_login_allowed(session, IP, "anyone")

    asyncio.run(scenario())


def test_register_window_expiry_restarts_counter() -> None:
    """超过 1 小时的旧计数作废，重新从 1 开始。"""

    async def scenario() -> None:
        async with _db() as factory:
            async with factory() as session:
                await security.note_register(session, IP)
                await security.note_register(session, IP)
                await session.commit()

            async with factory() as session:
                rec = await _get(session, security.KIND_REGISTER, IP)
                assert rec is not None
                rec.created_at = int(time.time()) - security.REGISTER_WINDOW_SECONDS - 1
                await session.commit()

            async with factory() as session:
                await security.note_register(session, IP)
                await session.commit()

            async with factory() as session:
                rec = await _get(session, security.KIND_REGISTER, IP)
                assert rec is not None and rec.count == 1

    asyncio.run(scenario())


def test_cleanup_removes_expired_records() -> None:
    """过期锁定/封杀和 45 天未动的记录被物理删除，活跃记录保留。"""

    async def scenario() -> None:
        now = int(time.time())
        async with _db() as factory:
            async with factory() as session:
                expired = new_record(security.KIND_IP_BAN, "1.1.1.1")
                expired.locked_until = now - 10
                stale = new_record(security.KIND_REGISTER, "2.2.2.2")
                stale.updated_at = now - security.CLEANUP_INTERVAL_SECONDS - 1
                active = new_record(security.KIND_LOGIN_FAIL, "3.3.3.3", "dave")
                active.locked_until = now + 60
                fresh = new_record(security.KIND_REGISTER, "4.4.4.4")
                session.add_all([expired, stale, active, fresh])
                await session.commit()

            deleted = await security.cleanup_once(factory, now=now)
            assert deleted == 2

            async with factory() as session:
                remaining = (await session.scalars(select(SecurityRecord))).all()
                assert {r.ip for r in remaining} == {"3.3.3.3", "4.4.4.4"}

    asyncio.run(scenario())


def test_client_ip_prefers_proxy_headers_then_fallback() -> None:
    """nginx 头优先，本地直连回退 socket；X-Forwarded-For 取第一段。"""

    def make(headers: list[tuple[bytes, bytes]], client: tuple[str, int] | None) -> Request:
        return Request(
            {
                "type": "http",
                "headers": headers,
                "client": client,
                "method": "GET",
                "path": "/",
                "query_string": b"",
                "scheme": "http",
                "server": ("test", 80),
            }
        )

    assert security.client_ip(
        make([(b"x-real-ip", b"198.51.100.7")], ("127.0.0.1", 1234))
    ) == "198.51.100.7"
    assert security.client_ip(
        make([(b"x-forwarded-for", b"198.51.100.8, 10.0.0.1")], ("127.0.0.1", 1234))
    ) == "198.51.100.8"
    assert security.client_ip(make([], ("127.0.0.1", 1234))) == "127.0.0.1"
    assert security.client_ip(make([], None)) == "unknown"


def test_login_counts_failures_under_normalized_username(monkeypatch: Any) -> None:
    """带空格的用户名与规范化用户名共用计数，不能靠空格绕过锁定。"""

    async def scenario() -> None:
        async with _db() as factory:
            async with factory() as session:
                session.add(
                    User(
                        id="u-1",
                        username="alice",
                        password_hash=hash_password("Passw0rd!"),
                    )
                )
                await session.commit()

            monkeypatch.setattr(auth_router, "SessionLocal", factory)
            request = Request(
                {
                    "type": "http",
                    "headers": [],
                    "client": ("127.0.0.1", 1234),
                    "method": "POST",
                    "path": "/api/auth/login",
                    "query_string": b"",
                    "scheme": "http",
                    "server": ("test", 80),
                }
            )
            with pytest.raises(UnauthorizedError):
                await auth_router.login(
                    LoginRequest(username=" alice ", password="wrong"),
                    Response(),
                    request,
                )

            async with factory() as session:
                assert (
                    await _get(session, security.KIND_LOGIN_FAIL, "127.0.0.1", "alice")
                    is not None
                )
                assert (
                    await _get(session, security.KIND_LOGIN_FAIL, "127.0.0.1", " alice ")
                    is None
                )

    asyncio.run(scenario())
