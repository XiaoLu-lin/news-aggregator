"""游标分页的解析逻辑。

这一块错了不会抛异常，只会表现为「翻页时重复出现或悄悄漏条」——
列表看起来是正常的，所以必须用测试钉住。

重点覆盖 id 自身含冒号的情况：源键形如 "gelonghui:2797240"，
游标是 "ctime:源键:id"，只按第一个冒号切分才不会解析错。
"""
from __future__ import annotations

import pytest

from app.modules.news.service import parse_cursor


def test_cursor_with_colon_in_id() -> None:
    """id 里带冒号时，只切第一个冒号，后面整体作为 id。"""
    assert parse_cursor("1796608775:gelonghui:2797240") == (
        1796608775,
        "gelonghui:2797240",
    )


def test_cursor_simple() -> None:
    """普通形态。"""
    assert parse_cursor("1796608775:2554360") == (1796608775, "2554360")


@pytest.mark.parametrize("value", [None, "", "1796608775", "abc:def", ":x"])
def test_cursor_invalid_returns_none(value: str | None) -> None:
    """非法游标一律当「没有游标」处理，回到第一页而不是报错。"""
    assert parse_cursor(value) is None


def test_cursor_garbage_ctime() -> None:
    """ctime 不是数字时不抛异常。"""
    assert parse_cursor("not-a-number:someid") is None
