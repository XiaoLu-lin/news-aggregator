"""过期清理与磁盘回收的回归测试。

覆盖本次修复的核心行为：删掉过期快讯后，SQLite 文件必须真正缩小，
而不是停在历史峰值。测试用独立临时库 + monkeypatch 掉模块级 engine，
绝不触碰真实的 data/news.db；用 asyncio.run 包一层，保持与现有测试
一致（不引入 pytest-asyncio）。
"""
from __future__ import annotations

import asyncio
import tempfile
import time
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infra.database import Base
from app.modules.news import retention
from app.modules.news.models import News

ROWS = 2400
EXPIRED = 1600
BLOB = "x" * 1024


def _build(tmp_path, migrate: bool):
    """建独立库，灌入 EXPIRED 条过期数据 + 其余近期数据。

    migrate=True 时复现 init_db() 的一次性 auto_vacuum 迁移，用来验证
    生产路径（先迁移、再清理）下 VACUUM 依然能收缩文件。
    """
    path = tmp_path / "retention.db"
    eng = create_async_engine(f"sqlite+aiosqlite:///{path}")
    SF = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
    now = int(time.time())

    async def setup() -> None:
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        if migrate:
            # 对已有表的库，PRAGMA 必须跟一次 VACUUM 才真正切换模式
            async with eng.connect() as conn:
                conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
                await conn.exec_driver_sql("PRAGMA auto_vacuum = INCREMENTAL")
                await conn.exec_driver_sql("VACUUM")
        async with SF() as s:
            s.add_all(
                [
                    News(
                        id=f"t:{i}",
                        source="test",
                        source_name="测试源",
                        content=BLOB,
                        ctime=now - 60 * 86400 if i < EXPIRED else now - 3600,
                    )
                    for i in range(ROWS)
                ]
            )
            await s.commit()

    asyncio.run(setup())
    return eng, SF, path


def _stats(eng):
    """返回 (freelist_count, auto_vacuum, 剩余行数)。"""

    async def run():
        async with eng.connect() as conn:
            fl = (await conn.exec_driver_sql("PRAGMA freelist_count")).scalar()
            av = (await conn.exec_driver_sql("PRAGMA auto_vacuum")).scalar()
            cnt = (await conn.execute(select(func.count(News.id)))).scalar()
            return fl, av, cnt

    return asyncio.run(run())


def test_purge_reclaims_disk_space(monkeypatch):
    # 不用 pytest 的 tmp_path：某些沙箱对 /T/pytest-of-unknown 的 mkdir
    # 不幂等，目录已存在就抛 EEXIST。标准库 TemporaryDirectory 更稳。
    with tempfile.TemporaryDirectory() as td:
        eng, SF, path = _build(Path(td), migrate=True)
        # reclaim_space 用的是模块级 engine，必须改指向临时库
        monkeypatch.setattr(retention, "engine", eng)

        before = path.stat().st_size
        deleted = asyncio.run(retention.purge_once(SF, 45))
        after = path.stat().st_size

        assert deleted == EXPIRED, "应只删除 45 天前的过期数据"
        assert after < before * 0.7, f"文件应明显缩小: {before} -> {after}"

        freelist, auto_vacuum, remaining = _stats(eng)
        assert freelist == 0, "VACUUM 后空闲页应归零"
        assert remaining == ROWS - EXPIRED, "近期数据不能被误删"
        assert auto_vacuum == 2, "VACUUM 不应破坏 init_db 开启的增量回收模式"

        asyncio.run(eng.dispose())


def test_purge_skipped_when_disabled(monkeypatch):
    with tempfile.TemporaryDirectory() as td:
        eng, SF, path = _build(Path(td), migrate=False)
        monkeypatch.setattr(retention, "engine", eng)

        before = path.stat().st_size
        assert asyncio.run(retention.purge_once(SF, 0)) == 0
        assert path.stat().st_size == before, "days<=0 时不应改动文件"
        assert _stats(eng)[2] == ROWS, "days<=0 时不应删除任何数据"

        asyncio.run(eng.dispose())
