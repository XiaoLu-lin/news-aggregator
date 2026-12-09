"""应用异常基类与统一响应格式。

所有 HTTP 接口（除 SSE 与 healthz）统一返回 skill 约定的 ``GlobalResponse``：

    {
      "success": bool,     # 业务是否成功——前端据此判断是否继续往下走
      "data": T | None,    # 业务数据
      "alertMsg": str,     # 给用户看的提示，失败时前端弹窗展示
      "statusCode": int,   # 200 成功 / 300 无权限 / 400 校验失败 / ...
      "errorMsg": str?,    # 系统错误（调试用）
      "traceLogId": str?   # 追踪号
    }

关键约定：**业务失败用 HTTP 200 + success=false**，让 axios 走正常响应
拦截器（beforeResponse）统一弹窗；只有未登录（401）用真实 HTTP 状态码——
EventSource 读不到响应体，只能靠 HTTP 状态判断认证失效。
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# 业务状态码（写进响应体的 statusCode）
STATUS_OK = 200
STATUS_NO_PERMISSION = 300
STATUS_BAD_REQUEST = 400
STATUS_UNAUTHORIZED = 401
STATUS_FORBIDDEN = 403
STATUS_NOT_FOUND = 404
STATUS_CONFLICT = 409
STATUS_VALIDATION = 400
STATUS_UPSTREAM = 502

# 真实 HTTP 状态码：只有认证失效用 401，其余业务失败一律 200
HTTP_OK = 200
HTTP_UNAUTHORIZED = 401


def _trace_id() -> str:
    return uuid.uuid4().hex[:12]


def ok(data: Any = None, *, status_code: int = STATUS_OK) -> dict[str, Any]:
    """构造成功响应。"""
    return {
        "success": True,
        "data": data,
        "alertMsg": "",
        "statusCode": status_code,
    }


def fail(
    alert_msg: str,
    *,
    status_code: int = STATUS_BAD_REQUEST,
    error_msg: str | None = None,
) -> dict[str, Any]:
    """构造失败响应（异常处理器用）。

    Args:
        alert_msg: 给用户看的中文提示，前端弹窗展示。
        status_code: 业务状态码，写进 statusCode。
        error_msg: 供调试的系统错误信息，不展示给用户。
    """
    payload: dict[str, Any] = {
        "success": False,
        "data": None,
        "alertMsg": alert_msg,
        "statusCode": status_code,
        "traceLogId": _trace_id(),
    }
    if error_msg:
        payload["errorMsg"] = error_msg
    return payload


class ApplicationError(Exception):
    """业务异常基类。

    Attributes:
        message: 给用户看的提示（alertMsg）。
        status_code: 业务状态码（响应体 statusCode）。
        http_status: 真实 HTTP 状态码，默认 200；认证失效子类设为 401。
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int = STATUS_BAD_REQUEST,
        http_status: int = HTTP_OK,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.http_status = http_status


class BadRequestError(ApplicationError):
    """请求参数合法但语义不成立。"""

    def __init__(self, message: str, *, status_code: int = STATUS_BAD_REQUEST) -> None:
        super().__init__(message, status_code=status_code)


class NotFoundError(ApplicationError):
    """资源不存在。"""

    def __init__(self, message: str, *, status_code: int = STATUS_NOT_FOUND) -> None:
        super().__init__(message, status_code=status_code)


class ConflictError(ApplicationError):
    """与现有状态冲突，例如重复添加同一个订阅地址。"""

    def __init__(self, message: str, *, status_code: int = STATUS_CONFLICT) -> None:
        super().__init__(message, status_code=status_code)


class UnauthorizedError(ApplicationError):
    """未登录或登录态失效。HTTP 也用 401，让 EventSource 能感知。"""

    def __init__(self, message: str, *, status_code: int = STATUS_UNAUTHORIZED) -> None:
        super().__init__(message, status_code=status_code, http_status=HTTP_UNAUTHORIZED)


class ForbiddenError(ApplicationError):
    """已登录但无权限。业务码 300，前端拦截器据此跳转/提示。"""

    def __init__(self, message: str, *, status_code: int = STATUS_NO_PERMISSION) -> None:
        super().__init__(message, status_code=status_code)


class UpstreamError(ApplicationError):
    """上游源站不可用或返回异常。"""

    def __init__(self, message: str, *, status_code: int = STATUS_UPSTREAM) -> None:
        super().__init__(message, status_code=status_code)


# 请求体字段名 -> 中文标签
_FIELD_LABELS: dict[str, str] = {
    "username": "用户名",
    "password": "密码",
    "url": "订阅地址",
    "name": "名称",
    "interval": "刷新间隔",
}

# Pydantic 校验错误 type -> 中文模板
_TYPE_TEMPLATES: dict[str, str] = {
    "string_too_short": "{field}至少需要 {min_length} 位",
    "string_too_long": "{field}最多 {max_length} 位",
    "missing": "缺少{field}",
    "string_type": "{field}必须是文本",
    "int_parsing": "{field}必须是整数",
    "float_parsing": "{field}必须是数字",
    "greater_than": "{field}必须大于 {gt}",
    "less_than_equal": "{field}不能大于 {le}",
}


def _format_validation_error(err: dict[str, Any]) -> str:
    loc = err.get("loc") or ()
    field_raw = str(loc[-1]) if loc else "参数"
    field = _FIELD_LABELS.get(field_raw, field_raw)
    err_type = str(err.get("type", ""))
    ctx = err.get("ctx") or {}
    template = _TYPE_TEMPLATES.get(err_type)
    if template:
        try:
            return template.format(field=field, **ctx)
        except (KeyError, IndexError):
            pass
    return f"{field}：{err.get('msg', '参数无效')}"


def validation_error_detail(errors: list[dict[str, Any]]) -> str:
    """把 422 的错误数组压成一句中文提示。"""
    if not errors:
        return "请求参数无效"
    return _format_validation_error(errors[0])


def register_exception_handlers(app: FastAPI) -> None:
    """把各类异常映射成统一 JSON。

    业务异常一律 HTTP 200 + success=false，走前端 beforeResponse 弹窗；
    只有 UnauthorizedError 用 HTTP 401（EventSource 依赖真实状态码）。
    """

    @app.exception_handler(ApplicationError)
    async def _handle_application_error(_: Request, exc: ApplicationError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=fail(exc.message, status_code=exc.status_code),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        msg = validation_error_detail(exc.errors())
        return JSONResponse(
            status_code=HTTP_OK,
            content=fail(msg, status_code=STATUS_VALIDATION),
        )


__all__ = [
    "STATUS_OK",
    "STATUS_NO_PERMISSION",
    "STATUS_BAD_REQUEST",
    "STATUS_UNAUTHORIZED",
    "STATUS_FORBIDDEN",
    "STATUS_NOT_FOUND",
    "STATUS_CONFLICT",
    "STATUS_VALIDATION",
    "STATUS_UPSTREAM",
    "ok",
    "fail",
    "ApplicationError",
    "BadRequestError",
    "ConflictError",
    "ForbiddenError",
    "NotFoundError",
    "UnauthorizedError",
    "UpstreamError",
    "validation_error_detail",
    "register_exception_handlers",
]
