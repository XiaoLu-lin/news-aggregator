"""源键契约：对外一律裸键，数据库主键带用户前缀。

隔离改造踩过两次坑，必须用测试钉住：
1. 旧库迁移来的源 id 是裸键（``jin10``），news.source 也是裸键；
2. 新用户 seed 出来的源 id 带前缀（``{user_id}:jin10``）。

如果对外暴露了带前缀的 id，前端筛选时 ``enabledKeys.has(item.source)``
就会用 ``{user_id}:jin10`` 去匹配裸键 ``jin10``，结果一条快讯都看不到。
"""
from __future__ import annotations

from app.modules.ingestion.models import Source
from app.modules.ingestion.registry import resolve_source_id, source_key

USER = "user-abc"


def _row(source_id: str, user_id: str | None = USER) -> Source:
    return Source(
        id=source_id,
        user_id=user_id,
        type="jin10",
        name="金十数据",
        interval=60,
        sort=0,
        config="{}",
        builtin=True,
        enabled=True,
        visible=True,
    )


def test_source_key_strips_prefix() -> None:
    """带前缀主键取原始键；旧库的裸键原样返回。"""
    assert source_key(_row(f"{USER}:jin10")) == "jin10"
    assert source_key(_row("jin10")) == "jin10"
    assert source_key(_row(f"{USER}:rss:abc123")) == "rss:abc123"


def test_resolve_prefixed_id_by_raw_key() -> None:
    """前端传裸键，能定位到带前缀的真实主键。"""
    rows = [_row(f"{USER}:jin10"), _row(f"{USER}:cls")]
    assert resolve_source_id(USER, "jin10", rows) == f"{USER}:jin10"
    assert resolve_source_id(USER, "cls", rows) == f"{USER}:cls"


def test_resolve_legacy_plain_id() -> None:
    """旧库迁移来的源，主键本身就是裸键，也能解析到。"""
    rows = [_row("jin10", USER)]
    assert resolve_source_id(USER, "jin10", rows) == "jin10"


def test_resolve_accepts_full_id() -> None:
    """调用方直接传带前缀主键时同样认，保持向后兼容。"""
    rows = [_row(f"{USER}:jin10")]
    assert resolve_source_id(USER, f"{USER}:jin10", rows) == f"{USER}:jin10"


def test_resolve_missing_returns_none() -> None:
    """不存在的源返回 None，让上层抛 404。"""
    rows = [_row(f"{USER}:jin10")]
    assert resolve_source_id(USER, "cls", rows) is None


def test_resolve_is_scoped_to_owner() -> None:
    """只在指定用户的行里找，不能通过裸键越权操作别人的源。"""
    mine = _row(f"{USER}:jin10", USER)
    other = _row("other-user:jin10", "other-user")
    assert resolve_source_id(USER, "jin10", [other]) is None
    assert resolve_source_id(USER, "jin10", [other, mine]) == f"{USER}:jin10"
