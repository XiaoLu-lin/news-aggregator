"""认证接口的请求与响应模型。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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


__all__ = ["LoginRequest", "RegisterRequest", "TokenResponse", "UserResponse"]
