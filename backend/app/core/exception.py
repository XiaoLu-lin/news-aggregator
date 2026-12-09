"""应用异常基类与统一响应格式。

所有 HTTP 接口（除 SSE 与 healthz）统一返回 ``{code, msg, data}``：
- code=0 成功，data 为业务数据；
- code 非 0 失败，msg 是给用户看的中文提示，data 为 null。

路由层只抛 ApplicationError 及其子类、或用 ok() 包成功结果，
响应格式由这里统一决定，不用每个端点各自拼结构。
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# ---------------------------------------------------------------------------
# 数字错误码。分段便于前端按区间处理（如 1002 统一跳登录）。
# ---------------------------------------------------------------------------
CODE_OK = 0
CODE_BAD_REQUEST = 1001
CODE_UNAUTHORIZED = 1002
CODE_FORBIDDEN = 1003
CODE_NOT_FOUND = 1004
CODE_CONFLICT = 1005
CODE_VALIDATION = 1006
CODE_UPSTREAM = 2001
CODE_INTERNAL = 5000


def ok(data: Any = None) -> dict[str, Any]:
    """构造成功响应。"""
    return {"code": CODE_OK, "msg": "ok", "data": data}


def fail(code: int, msg: str) -> dict[str, Any]:
    """构造失败响应（异常处理器用）。"""
    return {"code": code, "msg": msg, "data": None}


class ApplicationError(Exception):
    """业务异常基类。

    Attributes:
        message: 给用户看的提示。
        status_code: HTTP 状态码。
        code: 数字错误码。
    """

    def __init__(
        self, message: str, *, status_code: int = 400, code: int = CODE_BAD_REQUEST
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class NotFoundError(ApplicationError):
    """资源不存在。"""

    def __init__(self, message: str, *, code: int = CODE_NOT_FOUND) -> None:
        super().__init__(message, status_code=404, code=code)


class ConflictError(ApplicationError):
    """与现有状态冲突，例如重复添加同一个订阅地址。"""

    def __init__(self, message: str, *, code: int = CODE_CONFLICT) -> None:
        super().__init__(message, status_code=409, code=code)


class BadRequestError(ApplicationError):
    """请求参数合法但语义不成立。"""

    def __init__(self, message: str, *, code: int = CODE_BAD_REQUEST) -> None:
        super().__init__(message, status_code=400, code=code)


class UnauthorizedError(ApplicationError):
    """未登录或登录态失效。"""

    def __init__(self, message: str, *, code: int = CODE_UNAUTHORIZED) -> None:
        super().__init__(message, status_code=401, code=code)


class ForbiddenError(ApplicationError):
    """已登录但无权限。"""

    def __init__(self, message: str, *, code: int = CODE_FORBIDDEN) -> None:
        super().__init__(message, status_code=403, code=code)


class UpstreamError(ApplicationError):
    """上游源站不可用或返回异常。"""

    def __init__(self, message: str, *, code: int = CODE_UPSTREAM) -> None:
        super().__init__(message, status_code=502, code=code)


# 请求体字段名 -> 中文标签。只映射用户会在表单里看到的字段，
# 没登记的字段回退到原名，不至于变成空白。
_FIELD_LABELS: dict[str, str] = {
    "username": "用户名",
    "password": "密码",
    "url": "订阅地址",
    "name": "名称",
    "interval": "刷新间隔",
}

# Pydantic 校验错误 type -> 中文模板。ctx 提供 min_length / max_length 等参数。
# 没登记的 type 回退到 Pydantic 的英文 msg，至少比 [object Object] 可读。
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
    """把单个 Pydantic 错误转成一句中文。"""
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
    msg = str(err.get("msg", "参数无效"))
    return f"{field}：{msg}"


def validation_error_detail(errors: list[dict[str, Any]]) -> str:
    """把 422 的错误数组压成一句给普通用户看的中文提示。"""
    if not errors:
        return "请求参数无效"
    return _format_validation_error(errors[0])


def register_exception_handlers(app: FastAPI) -> None:
    """把各类异常映射成统一的 ``{code,msg,data}`` JSON。

    未捕获的异常仍交给框架回 500，堆栈不泄露给调用方但会被日志记录。
    """

    @app.exception_handler(ApplicationError)
    async def _handle_application_error(_: Request, exc: ApplicationError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=fail(exc.code, exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        msg = validation_error_detail(exc.errors())
        return JSONResponse(status_code=422, content=fail(CODE_VALIDATION, msg))


__all__ = [
    "CODE_OK",
    "CODE_BAD_REQUEST",
    "CODE_UNAUTHORIZED",
    "CODE_FORBIDDEN",
    "CODE_NOT_FOUND",
    "CODE_CONFLICT",
    "CODE_VALIDATION",
    "CODE_UPSTREAM",
    "CODE_INTERNAL",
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
