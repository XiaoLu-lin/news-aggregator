"""news 表的历史结构补齐。

`create_all` 只建不存在的表、不会改动已有表；老库里缺的列和索引在这里补，
由 `infra.database.init_db` 调用。这样 infra 层不需要认识 news 表的结构。
"""
from __future__ import annotations

from typing import Any


async def ensure_news_columns(conn: Any) -> None:
    """给旧库补 stocks 列与两个复合索引（幂等）。

    Args:
        conn: 已开启事务的 AsyncConnection。
    """
    columns = await conn.exec_driver_sql("PRAGMA table_info(news)")
    existing = {row[1] for row in columns.fetchall()}
    if "stocks" not in existing:
        await conn.exec_driver_sql(
            "ALTER TABLE news ADD COLUMN stocks TEXT NOT NULL DEFAULT '[]'"
        )
    await conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_news_ctime_id ON news (ctime, id)"
    )
    await conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_news_source_ctime_id ON news (source, ctime, id)"
    )


__all__ = ["ensure_news_columns"]
