"""应用异常基类与统一异常处理。

路由层只抛 ApplicationError 及其子类，响应格式由这里统一决定，
不用每个端点各自拼 HTTPException 的措辞。

响应体保留 `detail` 字段（与 FastAPI 默认一致，前端无需改动），
额外带 `code` 便于日志检索和前端做分支判断。
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class ApplicationError(Exception):
    """业务异常基类。

    Attributes:
        message: 给用户看的提示。
        status_code: HTTP 状态码。
        code: 机器可读的错误码。
    """

    def __init__(self, message: str, *, status_code: int = 400, code: str = "bad_request") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class NotFoundError(ApplicationError):
    """资源不存在。"""

    def __init__(self, message: str, *, code: str = "not_found") -> None:
        super().__init__(message, status_code=404, code=code)


class ConflictError(ApplicationError):
    """与现有状态冲突，例如重复添加同一个订阅地址。"""

    def __init__(self, message: str, *, code: str = "conflict") -> None:
        super().__init__(message, status_code=409, code=code)


class BadRequestError(ApplicationError):
    """请求参数合法但语义不成立。"""

    def __init__(self, message: str, *, code: str = "bad_request") -> None:
        super().__init__(message, status_code=400, code=code)


class UnauthorizedError(ApplicationError):
    """未登录或登录态失效。"""

    def __init__(self, message: str, *, code: str = "unauthorized") -> None:
        super().__init__(message, status_code=401, code=code)


class UpstreamError(ApplicationError):
    """上游源站不可用或返回异常。"""

    def __init__(self, message: str, *, code: str = "upstream_error") -> None:
        super().__init__(message, status_code=502, code=code)


def register_exception_handlers(app: FastAPI) -> None:
    """把 ApplicationError 映射成统一 JSON。

    只处理可预期的业务异常；未捕获的异常仍交给框架回 500，
    这样堆栈不会泄露给调用方，但会被日志完整记录。
    """

    @app.exception_handler(ApplicationError)
    async def _handle_application_error(_: Request, exc: ApplicationError) -> JSONResponse:
        payload: dict[str, Any] = {"detail": exc.message, "code": exc.code}
        return JSONResponse(status_code=exc.status_code, content=payload)


__all__ = [
    "ApplicationError",
    "BadRequestError",
    "ConflictError",
    "NotFoundError",
    "UnauthorizedError",
    "UpstreamError",
    "register_exception_handlers",
]
