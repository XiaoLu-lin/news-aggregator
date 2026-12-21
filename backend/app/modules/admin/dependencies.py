"""Admin 接口的权限依赖。

admin 角色隐含全部权限；单独授权给普通用户的权限键只放行对应接口。
未登录沿用 get_current_user 的 401（触发前端自动续期），
已登录但权限不足返回 ForbiddenError（HTTP 200 + statusCode 300）。
"""
from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Depends

from ...core.exception import ForbiddenError
from ..auth.dependencies import get_current_user
from ..auth.models import User
from .permissions import has_perm, is_admin


def require_admin(user: User = Depends(get_current_user)) -> User:
    """要求当前用户是管理员（super 或 admin）。"""
    if not is_admin(user):
        raise ForbiddenError("需要管理员权限")
    return user


def require_perm(key: str) -> Callable[..., Coroutine[Any, Any, User]]:
    """依赖工厂：管理员或持有该权限键的用户可通过。"""

    async def dependency(user: User = Depends(get_current_user)) -> User:
        if not has_perm(user, key):
            raise ForbiddenError("当前账号没有该操作的权限")
        return user

    return dependency


__all__ = ["require_admin", "require_perm"]
