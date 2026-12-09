"""sources 表的历史结构补齐。

``create_all`` 只建不存在的表、不会改动已有表；老库里缺的列和索引在这里补，
由 ``infra.database.init_db`` 回调调用。和 ``modules/news/schema.py`` 是同一套做法：
业务表的 SQL 留在自己的域里，infra 层不认识任何业务表的结构。

老库（登录隔离上线前）的 sources 没有 ``user_id``，值为 NULL。这些孤儿源由
``seed_builtin`` **认领**给第一个注册 / 登录的账号（只补 user_id，不删不重建），
主键因此仍是裸键，与 news.source 里存着的历史值对得上。
"""
from __future__ import annotations

from typing import Any


async def ensure_source_columns(conn: Any) -> None:
    """给旧库补 sources.user_id 列与 (user_id, sort, id) 复合索引（幂等）。

    Args:
        conn: 已开启事务的 AsyncConnection。
    """
    columns = await conn.exec_driver_sql("PRAGMA table_info(sources)")
    if "user_id" not in {row[1] for row in columns.fetchall()}:
        await conn.exec_driver_sql("ALTER TABLE sources ADD COLUMN user_id VARCHAR(36)")

    # 源列表固定按 (user_id, sort, id) 取，复合索引让「某用户的源、已排序」一步到位
    await conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_sources_user_sort ON sources (user_id, sort, id)"
    )


__all__ = ["ensure_source_columns"]
