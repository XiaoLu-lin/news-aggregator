"""登录时序对齐：用户不存在时也走一次 bcrypt，行为与耗时都应和「密码错」一致。"""
from __future__ import annotations

import asyncio
import tempfile
import time
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infra.database import Base
from app.modules.auth import service as auth_service
from app.modules.auth.models import User
from app.core.security import hash_password


def _setup():
    td = tempfile.TemporaryDirectory()
    engine = create_async_engine(f"sqlite+aiosqlite:///{Path(td.name) / 'm.db'}")
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def create() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    return td, engine, factory, create


def test_authenticate_missing_user_still_returns_none():
    """不存在用户返回 None，且因对齐了 bcrypt，耗时与存在的用户密码错同量级。"""
    td, engine, factory, create = _setup()

    async def scenario() -> None:
        await create()
        async with factory() as session:
            session.add(
                User(
                    id="u1",
                    username="alice",
                    password_hash=hash_password("correct-password"),
                )
            )
            await session.commit()

        # 先各跑一次预热，避免首次调用开销干扰
        async with factory() as session:
            await auth_service.authenticate(session, "alice", "wrong")
        async with factory() as session:
            await auth_service.authenticate(session, "nobody", "wrong")

        async def elapsed(username: str) -> float:
            async with factory() as session:
                start = time.perf_counter()
                result = await auth_service.authenticate(session, username, "wrong")
                cost = time.perf_counter() - start
            assert result is None
            return cost

        missing = await elapsed("nobody")
        wrong_pw = await elapsed("alice")
        # 两者都跑一次 bcrypt，耗时应在同一量级（阈值放宽，避免 CI 抖动误报）
        assert missing > 0.01, f"不存在用户未做 bcrypt 对齐：{missing:.4f}s"
        ratio = max(missing, wrong_pw) / max(min(missing, wrong_pw), 1e-6)
        assert ratio < 10, f"耗时差异过大：{missing:.4f}s vs {wrong_pw:.4f}s"

    try:
        asyncio.run(scenario())
    finally:
        asyncio.run(engine.dispose())
        td.cleanup()
