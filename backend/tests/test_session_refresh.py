"""通过临时 SQLite 和 ASGI 验证登录会话，不接触开发库。"""
import asyncio
import time
from unittest.mock import AsyncMock

import httpx
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.exception import register_exception_handlers
from app.infra.database import Base
from app.modules.auth import dependencies, router, sessions
from app.modules.auth.models import LoginSession


def test_login_session_lifecycle(tmp_path, monkeypatch):
    async def scenario():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'sessions.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        for module in (dependencies, router, sessions):
            monkeypatch.setattr(module, "SessionLocal", factory)
        monkeypatch.setattr(router, "seed_builtin", AsyncMock())
        app = FastAPI()
        app.state.manager = AsyncMock()
        register_exception_handlers(app)
        app.include_router(router.router)
        options = dict(transport=httpx.ASGITransport(app=app), base_url="https://test")
        account = {"username": "test-session", "password": "fixture-only"}
        try:
            async with httpx.AsyncClient(**options) as first, httpx.AsyncClient(**options) as second:
                assert (await first.post("/api/auth/refresh")).status_code == 401
                registration = await first.post("/api/auth/register", json=account)
                assert registration.json()["success"]
                cookies = registration.headers.get_list("set-cookie")
                assert all("HttpOnly" in value for value in cookies)
                assert any(f"Max-Age={settings.token_expire_hours * 3600}" in value for value in cookies)
                assert any(f"Max-Age={settings.refresh_expire_days * 86400}" in value for value in cookies)
                assert "refresh_token" not in registration.json()["data"]
                assert (await second.post("/api/auth/login", json=account)).json()["success"]
                assert (await second.get("/api/auth/me")).status_code == 200

                async with factory() as db:
                    rows = (await db.scalars(select(LoginSession))).all()
                    assert len(rows) == 2
                    await db.execute(update(LoginSession).values(expires_at=int(time.time()) + 600))
                    await db.commit()

                first.cookies.delete("access_token")
                assert (await first.get("/api/auth/me")).status_code == 401
                previous = first.cookies.get("refresh_token")
                assert (await first.post("/api/auth/refresh")).json()["success"]
                assert first.cookies.get("refresh_token") != previous
                assert (await first.get("/api/auth/me")).json()["data"]["username"] == account["username"]
                async with factory() as db:
                    renewed = await db.scalar(select(LoginSession).where(LoginSession.expires_at > int(time.time()) + 600))
                    assert renewed is not None
                    assert renewed.refresh_hash != first.cookies.get("refresh_token")

                async with httpx.AsyncClient(**options) as stale:
                    stale.cookies.set("refresh_token", previous)
                    assert (await stale.post("/api/auth/refresh")).status_code == 401
                    stale.cookies = httpx.Cookies(first.cookies)
                    assert (await first.post("/api/auth/logout")).json()["success"]
                    assert not first.cookies
                    assert (await stale.get("/api/auth/me")).status_code == 401
                    assert (await stale.post("/api/auth/refresh")).status_code == 401
                assert (await second.get("/api/auth/me")).status_code == 200
                async with factory() as db:
                    await db.execute(update(LoginSession).values(expires_at=0))
                    await db.commit()
                assert (await second.post("/api/auth/refresh")).status_code == 401
        finally:
            await engine.dispose()

    asyncio.run(scenario())
