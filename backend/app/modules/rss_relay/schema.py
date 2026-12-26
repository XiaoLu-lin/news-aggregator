"""RSS 转发历史结构补列。"""
from typing import Any


async def ensure_relay_columns(conn: Any) -> None:
    columns = {
        row[1] for row in (await conn.exec_driver_sql("PRAGMA table_info(rss_relay_sources)")).all()
    }
    if "created_at" not in columns:
        await conn.exec_driver_sql(
            "ALTER TABLE rss_relay_sources ADD COLUMN created_at INTEGER NOT NULL DEFAULT 0"
        )
    columns = {
        row[1] for row in (await conn.exec_driver_sql("PRAGMA table_info(rss_relay_targets)")).all()
    }
    if "created_at" not in columns:
        await conn.exec_driver_sql(
            "ALTER TABLE rss_relay_targets ADD COLUMN created_at INTEGER NOT NULL DEFAULT 0"
        )
