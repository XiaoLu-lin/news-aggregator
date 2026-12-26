"""Admin 接口的请求与响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field

from .permissions import PERMISSIONS


class UpdateRoleRequest(BaseModel):
    """角色只在 admin/user 间切换；super 仅由启动 seed 产生，不从接口授予。"""

    role: str = Field(pattern="^(admin|user)$")


class UpdatePermissionsRequest(BaseModel):
    permissions: list[str] = Field(default_factory=list)

    def validated_keys(self) -> list[str]:
        """过滤掉注册表之外的键，防前端旧缓存写入脏权限。"""
        return sorted({k for k in self.permissions if k in PERMISSIONS})


class VisitReport(BaseModel):
    """前端埋点上报体。UA、IP、Referer 一律取请求头，不信任客户端伪造。"""

    path: str = Field(max_length=200)
    # 未登录场景的匿名访客 id（localStorage UUID），登录后以 user_id 为准
    visitor_id: str = Field(default="", max_length=64, pattern=r"^[A-Za-z0-9_-]*$")


class FeishuTargetUpdate(BaseModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")
    name: str = Field(min_length=1, max_length=40)
    enabled: bool
    inherit: bool
    webhook: str | None = Field(default=None, max_length=500)
    secret: str | None = Field(default=None, max_length=200)
    sources: str = Field(default="", max_length=500)
    only_important: bool = False
    all_sources: str = Field(default="", max_length=500)


class FeishuSettingsUpdate(BaseModel):
    """字段省略 = 保持原值；webhook/secret 传空串 = 清除。"""

    target: FeishuTargetUpdate | None = None
    enabled: bool | None = None
    webhook: str | None = Field(default=None, max_length=500)
    secret: str | None = Field(default=None, max_length=200)
    sources: str | None = Field(default=None, max_length=500)
    only_important: bool | None = None
    all_sources: str | None = Field(default=None, max_length=500)


class SourceEnabledUpdate(BaseModel):
    enabled: bool


class ParamsUpdate(BaseModel):
    """系统参数补丁：省略的字段保持原值，越界值由 runtime 夹紧。"""

    retention_days: int | None = None
    visits_retention_days: int | None = None
    page_size: int | None = None
    keepalive: int | None = None


__all__ = [
    "FeishuSettingsUpdate",
    "ParamsUpdate",
    "SourceEnabledUpdate",
    "UpdatePermissionsRequest",
    "UpdateRoleRequest",
    "VisitReport",
]
