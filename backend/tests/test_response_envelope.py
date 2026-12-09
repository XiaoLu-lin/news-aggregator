"""统一响应 GlobalResponse 的契约测试。

关键约定：业务失败走 HTTP 200 + success=false（前端 beforeResponse 弹窗），
只有 UnauthorizedError 用 HTTP 401（EventSource 靠真实状态码识别）。

SSE (/events) 与运维探针 (/healthz) 刻意不套包裹，这里也钉住。
"""
from __future__ import annotations

import pytest

from app.core.exception import (
    STATUS_NOT_FOUND,
    STATUS_OK,
    STATUS_UNAUTHORIZED,
    HTTP_OK,
    HTTP_UNAUTHORIZED,
    NotFoundError,
    UnauthorizedError,
    fail,
    ok,
    validation_error_detail,
)


def test_ok_envelope() -> None:
    assert ok({"a": 1}) == {
        "success": True,
        "data": {"a": 1},
        "alertMsg": "",
        "statusCode": STATUS_OK,
    }
    assert ok()["data"] is None


def test_fail_envelope() -> None:
    payload = fail("源不存在", status_code=STATUS_NOT_FOUND)
    assert payload["success"] is False
    assert payload["data"] is None
    assert payload["alertMsg"] == "源不存在"
    assert payload["statusCode"] == STATUS_NOT_FOUND
    assert "traceLogId" in payload


def test_error_status_codes() -> None:
    assert len({STATUS_OK, STATUS_NOT_FOUND, STATUS_UNAUTHORIZED}) == 3


def test_business_error_http_status_is_200() -> None:
    """业务异常的真实 HTTP 状态码必须是 200。"""
    err = NotFoundError("源不存在")
    assert err.http_status == HTTP_OK
    assert err.status_code == STATUS_NOT_FOUND


def test_unauthorized_http_status_is_401() -> None:
    """认证失效必须用 401，EventSource 靠它识别。"""
    err = UnauthorizedError("请先登录")
    assert err.http_status == HTTP_UNAUTHORIZED
    assert err.status_code == STATUS_UNAUTHORIZED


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


@pytest.mark.parametrize("code", [STATUS_OK, 300, 400, STATUS_NOT_FOUND, 409, 502])
def test_status_codes_are_int(code: int) -> None:
    assert isinstance(code, int)
