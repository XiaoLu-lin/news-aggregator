"""认证接口的请求与响应模型。"""
from __future__ import annotations

import json
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, description="3–32 位用户名")
    password: str = Field(min_length=6, max_length=100, description="至少 6 位密码")


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


class UserResponse(BaseModel):
    """允许直接从 SQLAlchemy 的 User 实例构造，省一层手工转 dict。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    created_at: datetime
    role: str = "user"
    permissions: list[str] = Field(default_factory=list)

    @field_validator("role", mode="before")
    @classmethod
    def _role_or_default(cls, value: object) -> str:
        return value if isinstance(value, str) and value else "user"

    @field_validator("permissions", mode="before")
    @classmethod
    def _parse_permissions(cls, value: object) -> list[str]:
        """库里存 JSON 字符串；坏值按无权限处理，不让接口 500。"""
        if isinstance(value, list):
            return [str(v) for v in value]
        if isinstance(value, str) and value:
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return []
            if isinstance(parsed, list):
                return [str(v) for v in parsed]
        return []


__all__ = ["LoginRequest", "RegisterRequest", "TokenResponse", "UserResponse"]
