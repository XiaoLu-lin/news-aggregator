"""422 校验错误的中文文案。

FastAPI 默认把 Pydantic 校验错误原样吐成数组，前端 new Error(数组)
会显示成 [object Object]。后端统一压成一句中文，这里钉住映射规则。
"""
from __future__ import annotations

from app.core.exception import validation_error_detail


def test_password_too_short() -> None:
    """密码太短：截图中用户实际遇到的场景。"""
    errors = [
        {
            "type": "string_too_short",
            "loc": ("body", "password"),
            "msg": "String should have at least 6 characters",
            "ctx": {"min_length": 6},
        }
    ]
    assert validation_error_detail(errors) == "密码至少需要 6 位"


def test_username_too_long() -> None:
    errors = [
        {
            "type": "string_too_long",
            "loc": ("body", "username"),
            "msg": "String should have at most 32 characters",
            "ctx": {"max_length": 32},
        }
    ]
    assert validation_error_detail(errors) == "用户名最多 32 位"


def test_missing_field() -> None:
    errors = [{"type": "missing", "loc": ("body", "password"), "msg": "Field required"}]
    assert validation_error_detail(errors) == "缺少密码"


def test_only_first_error() -> None:
    """只取第一条，不给用户堆一长串。"""
    errors = [
        {"type": "missing", "loc": ("body", "username"), "msg": "Field required"},
        {"type": "missing", "loc": ("body", "password"), "msg": "Field required"},
    ]
    assert validation_error_detail(errors) == "缺少用户名"


def test_unregistered_type_falls_back_to_msg() -> None:
    """未登记的 type 回退到 Pydantic msg，前面补字段名，不会变空。"""
    errors = [
        {"type": "value_error", "loc": ("body", "url"), "msg": "invalid url"}
    ]
    assert validation_error_detail(errors) == "订阅地址：invalid url"


def test_empty_errors() -> None:
    assert validation_error_detail([]) == "请求参数无效"
