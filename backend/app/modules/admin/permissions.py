"""权限键注册表与判定工具。

新增接口权限时在这里登记键名与中文名，前端从 GET /api/admin/permissions
拉取渲染勾选项，避免两侧硬编码漂移。
"""
from __future__ import annotations

import json

from ..auth.models import User

#: 权限键 -> 中文名。admin 角色隐含全部权限，此表同时是授权 UI 的可选项。
PERMISSIONS: dict[str, str] = {
    "users:manage": "用户与权限管理",
    "visits:view": "访问统计查看",
    "settings:edit": "系统配置修改",
}


def parse_permissions(raw: str | None) -> list[str]:
    """解析 users.permissions 列的 JSON 数组，坏值按空处理。"""
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []
    return [str(v) for v in parsed] if isinstance(parsed, list) else []


def has_perm(user: User, key: str) -> bool:
    """管理员（含超级管理员）隐含一切权限；普通用户须显式持有该键。"""
    return user.role in ("admin", "super") or key in parse_permissions(user.permissions)


def is_admin(user: User) -> bool:
    return user.role in ("admin", "super")


__all__ = ["PERMISSIONS", "has_perm", "is_admin", "parse_permissions"]
