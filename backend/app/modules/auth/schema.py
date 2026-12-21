"""users 表的历史结构补齐。

auth 域的 pydantic 模型在 schemas.py（历史命名），本文件只放 DDL 补列，
由 `infra.database.init_db` 调用，与 news/ingestion 的 ensure_* 同一模式。
"""
from __future__ import annotations

from typing import Any


async def ensure_user_role_columns(conn: Any) -> None:
    """给旧库 users 表补 role / permissions 列（幂等）。

    旧行统一落到默认值 role='user'、permissions='[]'，
    现有账号的登录与数据完全不受影响。
    """
    columns = await conn.exec_driver_sql("PRAGMA table_info(users)")
    existing = {row[1] for row in columns.fetchall()}
    if "role" not in existing:
        await conn.exec_driver_sql(
            "ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'"
        )
    if "permissions" not in existing:
        await conn.exec_driver_sql(
            "ALTER TABLE users ADD COLUMN permissions TEXT NOT NULL DEFAULT '[]'"
        )


__all__ = ["ensure_user_role_columns"]
