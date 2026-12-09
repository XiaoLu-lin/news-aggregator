"""seed_builtin 的旧源认领语义。

登录隔离上线前的老库，源 id 是裸键、user_id 为 NULL。这类源必须
**认领**（补 user_id）而不是删掉重建——重建会让主键变成带前缀的
``{user_id}:jin10``，和 news.source 里的历史裸键对不上，历史全丢。
测试用独立临时库 + monkeypatch 模块级 SessionLocal，绝不碰真实库。
"""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infra.database import Base
from app.modules.ingestion import registry
from app.modules.ingestion.models import Source

USER = "legacy-user"


def _setup(td: str):
    path = Path(td) / "seed.db"
    eng = create_async_engine(f"sqlite+aiosqlite:///{path}")
    SF = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)

    async def setup() -> None:
        # 先按当前模型建表，再把 sources 重建为「老库结构」：
        # 老库的 user_id 是 init_db 用 ALTER TABLE ADD COLUMN 补的，nullable。
        # ORM 里是 NOT NULL，直接 create_all 后没法插 NULL，所以这里手动重建。
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.exec_driver_sql("DROP TABLE sources")
            await conn.exec_driver_sql(
                "CREATE TABLE sources ("
                "id VARCHAR(80) NOT NULL PRIMARY KEY, "
                "user_id VARCHAR(36), "
                "type VARCHAR(32) NOT NULL, "
                "name VARCHAR(64) NOT NULL, "
                "enabled BOOLEAN NOT NULL, "
                "visible BOOLEAN NOT NULL, "
                "interval FLOAT NOT NULL, "
                "sort INTEGER NOT NULL, "
                "config TEXT NOT NULL, "
                "builtin BOOLEAN NOT NULL, "
                "last_ok BIGINT NOT NULL, "
                "last_error TEXT, "
                "fail_count INTEGER NOT NULL, "
                "fetched INTEGER NOT NULL, "
                "created_at DATETIME NOT NULL)"
            )
            # 复现老库数据：裸键 id、user_id 为 NULL，带用户改过的 sort
            await conn.exec_driver_sql(
                "INSERT INTO sources "
                "(id, user_id, type, name, enabled, visible, interval, sort, config, "
                "builtin, last_ok, fail_count, fetched, created_at) "
                "VALUES ('jin10', NULL, 'jin10', '金十数据', 1, 1, 60, -1, '{}', 1, 0, 0, 0, "
                "'2026-01-01 00:00:00')"
            )

    asyncio.run(setup())
    return SF


def test_seed_adopts_legacy_source_without_rebuilding(monkeypatch):
    """旧源被认领：id 保持裸键、配置不变，只补 user_id。"""
    with tempfile.TemporaryDirectory() as td:
        SF = _setup(td)
        monkeypatch.setattr(registry, "SessionLocal", SF)

        asyncio.run(registry.seed_builtin(USER))

        async def check():
            async with SF() as s:
                rows = list((await s.execute(select(Source))).scalars())
                legacy = [r for r in rows if r.id == "jin10"]
                assert len(legacy) == 1, "旧源不能被删掉重建"
                assert legacy[0].user_id == USER, "旧源应被认领给当前用户"
                assert legacy[0].sort == -1, "用户改过的排序不能丢"
                # 不该再冒出一个带前缀的重复源
                assert not [r for r in rows if r.id == f"{USER}:jin10"]

        asyncio.run(check())


def test_seed_is_idempotent(monkeypatch):
    """重复 seed 不会重复认领或重复插入。"""
    with tempfile.TemporaryDirectory() as td:
        SF = _setup(td)
        monkeypatch.setattr(registry, "SessionLocal", SF)

        asyncio.run(registry.seed_builtin(USER))
        asyncio.run(registry.seed_builtin(USER))

        async def check():
            async with SF() as s:
                rows = list((await s.execute(select(Source))).scalars())
                jin10 = [r for r in rows if registry.source_key(r) == "jin10"]
                assert len(jin10) == 1, "jin10 只能有一份"

        asyncio.run(check())
