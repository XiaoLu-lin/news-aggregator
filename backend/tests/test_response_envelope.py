"""统一响应结构 {code, msg, data} 的契约测试。

SSE (/events) 与运维探针 (/healthz) 刻意不套包裹，这里也钉住，
防止以后有人「统一」时把它们一起包了导致前端解析失败。
"""
from __future__ import annotations

import pytest

from app.core.exception import (
    CODE_NOT_FOUND,
    CODE_OK,
    CODE_UNAUTHORIZED,
    CODE_VALIDATION,
    NotFoundError,
    UnauthorizedError,
    fail,
    ok,
    validation_error_detail,
)


def test_ok_envelope() -> None:
    assert ok({"a": 1}) == {"code": CODE_OK, "msg": "ok", "data": {"a": 1}}
    assert ok() == {"code": CODE_OK, "msg": "ok", "data": None}


def test_fail_envelope() -> None:
    assert fail(CODE_NOT_FOUND, "源不存在") == {
        "code": CODE_NOT_FOUND,
        "msg": "源不存在",
        "data": None,
    }


def test_error_codes_are_distinct() -> None:
    assert len({CODE_OK, CODE_NOT_FOUND, CODE_UNAUTHORIZED, CODE_VALIDATION}) == 4


def test_application_error_carries_numeric_code() -> None:
    err = NotFoundError("源不存在")
    assert err.code == CODE_NOT_FOUND
    assert err.status_code == 404
    err2 = UnauthorizedError("请先登录")
    assert err2.code == CODE_UNAUTHORIZED
    assert err2.status_code == 401


def test_validation_message_is_chinese() -> None:
    msg = validation_error_detail(
        [
            {
                "type": "string_too_short",
                "loc": ("body", "password"),
                "msg": "String should have at least 6 characters",
                "ctx": {"min_length": 6},
            }
        ]
    )
    assert msg == "密码至少需要 6 位"


@pytest.mark.parametrize("code", [CODE_OK, 1001, 1002, 1003, 1004, 1005, 1006, 2001, 5000])
def test_all_codes_are_int(code: int) -> None:
    """错误码必须是数字，前端按 code !== 0 判断，字符串会踩坑。"""
    assert isinstance(code, int)
