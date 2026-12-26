"""Admin 后台接口。

约定：/api/admin/* 全部要求登录；写操作再叠加权限键校验。
POST /api/visits 是唯一公开端点（埋点上报要覆盖未登录的登录页访问），
恒返回成功，不暴露过滤结果。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ...core.exception import BadRequestError, NotFoundError, ok
from ...infra.database import SessionLocal
from ..auth.models import User
from ..ingestion.registry import preferred_key, source_key
from ..notification.targets import FeishuTargets
from ..security.service import client_ip
from . import ops, runtime, service, visits
from .dependencies import require_admin, require_perm
from .permissions import PERMISSIONS
from .schemas import (
    FeishuSettingsUpdate,
    ParamsUpdate,
    SourceEnabledUpdate,
    UpdatePermissionsRequest,
    UpdateRoleRequest,
    VisitReport,
)

router = APIRouter()


# ---------------------------------------------------------------- 权限注册表


@router.get("/api/admin/permissions")
async def list_permissions(_: User = Depends(require_perm("users:manage"))) -> dict[str, Any]:
    return ok([{"key": key, "label": label} for key, label in PERMISSIONS.items()])


# ---------------------------------------------------------------- 用户管理


@router.get("/api/admin/users")
async def list_users(
    q: str = "",
    page: int = 1,
    size: int = 20,
    _: User = Depends(require_perm("users:manage")),
) -> dict[str, Any]:
    size = min(max(size, 1), 100)
    page = max(page, 1)
    async with SessionLocal() as session:
        return ok(await service.list_users(session, q=q, page=page, size=size))


@router.put("/api/admin/users/{user_id}/role")
async def update_role(
    user_id: str,
    body: UpdateRoleRequest,
    current: User = Depends(require_perm("users:manage")),
) -> dict[str, Any]:
    async with SessionLocal() as session:
        # 谁能改角色、能不能动自己/超级管理员，全部在 set_role 内把关
        user = await service.set_role(session, user_id, body.role, current)
        # 角色变了就让旧会话失效，避免带着旧 JWT 继续用原权限
        await service.revoke_user_sessions(session, user_id)
        await session.commit()
        await service.write_audit(session, current, "role", f"{user.username} -> {body.role}")
    return ok({"id": user.id, "role": user.role})


@router.put("/api/admin/users/{user_id}/permissions")
async def update_permissions(
    user_id: str,
    body: UpdatePermissionsRequest,
    current: User = Depends(require_perm("users:manage")),
) -> dict[str, Any]:
    async with SessionLocal() as session:
        user = await service.set_permissions(session, user_id, body.validated_keys())
        await service.revoke_user_sessions(session, user_id)
        await session.commit()
        await service.write_audit(
            session, current, "permissions", f"{user.username} -> {','.join(body.validated_keys()) or '无'}"
        )
    return ok({"id": user.id, "permissions": body.validated_keys()})


# ---------------------------------------------------------------- 访问统计


@router.post("/api/visits")
async def report_visit(body: VisitReport, request: Request) -> dict[str, Any]:
    """前端埋点上报：bot 过滤 + IP 限流 + 路径白名单，异常也不告诉客户端。"""
    try:
        async with SessionLocal() as session:
            user_id = visits.resolve_user_id(request.headers)
            await visits.record_visit(
                session,
                path=body.path,
                user_agent=request.headers.get("user-agent", ""),
                ip=client_ip(request),
                referer=request.headers.get("referer", ""),
                visitor_id=body.visitor_id,
                user_id=user_id,
            )
    except Exception:  # noqa: BLE001 - 埋点绝不影响用户
        pass
    return ok(None)


@router.get("/api/admin/visits/overview")
async def visits_overview(
    range: str = "7d", _: User = Depends(require_perm("visits:view"))
) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await visits.overview(session, range))


@router.get("/api/admin/visits/records")
async def visits_records(
    date: str,
    page: int = 1,
    size: int = 20,
    _: User = Depends(require_perm("visits:view")),
) -> dict[str, Any]:
    size = min(max(size, 1), 100)
    async with SessionLocal() as session:
        return ok(await visits.records(session, date=date, page=max(page, 1), size=size))


@router.get("/api/admin/visits/stats")
async def visits_stats(
    range: str = "7d", _: User = Depends(require_perm("visits:view"))
) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await visits.stats(session, range))


# ---------------------------------------------------------------- 系统配置


@router.get("/api/admin/settings/feishu")
async def get_feishu_settings(_: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        config = await runtime.load_feishu(session)
    return ok(runtime.masked_view(config))


@router.get("/api/admin/settings/sources")
async def get_source_options(_: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await runtime.list_source_options(session))


@router.put("/api/admin/settings/feishu")
async def update_feishu_settings(
    body: FeishuSettingsUpdate,
    request: Request,
    current: User = Depends(require_perm("settings:edit")),
) -> dict[str, Any]:
    patch = body.model_dump(exclude_none=True)
    if not patch:
        raise BadRequestError("没有需要保存的字段")
    async with runtime.FEISHU_EDIT_LOCK, SessionLocal() as session:
        config = await runtime.save_feishu(session, patch)
        notifier: FeishuTargets | None = getattr(request.app.state, "notifier", None)
        if notifier is not None:
            runtime.apply_to_notifier(notifier, config)
        keys = ",".join(sorted(patch.keys()))
        if body.target is not None:
            keys = f"{keys} · {body.target.name.strip()}"
        await service.write_audit(session, current, "feishu", keys)
    return ok(runtime.masked_view(config))


@router.get("/api/admin/settings/params")
async def get_params(_: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await runtime.load_params(session))


@router.put("/api/admin/settings/params")
async def update_params(
    body: ParamsUpdate,
    current: User = Depends(require_admin),
) -> dict[str, Any]:
    patch = body.model_dump(exclude_none=True)
    if not patch:
        raise BadRequestError("没有需要保存的字段")
    async with SessionLocal() as session:
        config = await runtime.save_params(session, patch)
        await service.write_audit(
            session, current, "params", "; ".join(f"{k}={v}" for k, v in patch.items())
        )
    return ok(config)


# ---------------------------------------------------------------- 系统运维


@router.get("/api/admin/ops/stats")
async def ops_stats(request: Request, _: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await ops.system_stats(session, request.app.state))


@router.get("/api/admin/ops/sources")
async def ops_sources(_: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await ops.source_health(session))


@router.get("/api/admin/ops/tasks")
async def ops_tasks(_: User = Depends(require_admin)) -> dict[str, Any]:
    return ok(await ops.task_status())


@router.get("/api/admin/ops/pushes")
async def ops_pushes(limit: int = 50, _: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await ops.recent_pushes(session, limit))


@router.post("/api/admin/ops/sources/{key}/refresh")
async def ops_source_refresh(
    key: str, request: Request, current: User = Depends(require_admin)
) -> dict[str, Any]:
    manager = getattr(request.app.state, "manager", None)
    if manager is None:
        raise BadRequestError("采集器尚未就绪")
    async with SessionLocal() as session:
        targets = await ops.resolve_group(session, key)
    await manager.sync(preferred_key({source_key(row) for row in targets} or {key}))
    async with SessionLocal() as session:
        await service.write_audit(session, current, "source_refresh", key)
    return ok(None)


@router.put("/api/admin/ops/sources/{key}/enabled")
async def ops_source_enabled(
    key: str,
    body: SourceEnabledUpdate,
    request: Request,
    current: User = Depends(require_admin),
) -> dict[str, Any]:
    """全局启停：跨所有用户把该源键的采集开关对齐（显示开关仍归各用户）。"""
    async with SessionLocal() as session:
        targets = await ops.resolve_group(session, key)
        if not targets:
            raise NotFoundError("源不存在")
        for row in targets:
            row.enabled = body.enabled
        primary = preferred_key({source_key(row) for row in targets})
        users = len({row.user_id for row in targets})
        await session.commit()
        await service.write_audit(
            session, current, "source_enabled", f"{key} -> {'启用' if body.enabled else '停用'}（{users} 个用户）"
        )
    manager = getattr(request.app.state, "manager", None)
    if manager is not None:
        await manager.sync(primary)
    return ok({"key": key, "enabled": body.enabled, "users": users})


# ---------------------------------------------------------------- 会话与安全


@router.get("/api/admin/sessions")
async def list_sessions(_: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await service.list_sessions(session))


@router.delete("/api/admin/sessions/{user_id}")
async def revoke_sessions(
    user_id: str, current: User = Depends(require_admin)
) -> dict[str, Any]:
    async with SessionLocal() as session:
        await service.revoke_user_sessions(session, user_id)
        await session.commit()
        await service.write_audit(session, current, "sessions_revoke", user_id)
    return ok(None)


@router.get("/api/admin/security/locks")
async def list_locks(_: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await service.list_locks(session))


@router.post("/api/admin/security/locks/{record_id}/unlock")
async def unlock(
    record_id: str, current: User = Depends(require_admin)
) -> dict[str, Any]:
    async with SessionLocal() as session:
        record = await service.unlock_record(session, record_id)
        await service.write_audit(
            session, current, "unlock", f"{record['kind']} {record['ip']} {record['username']}".strip()
        )
    return ok(record)


@router.get("/api/admin/audit")
async def list_audit(limit: int = 50, _: User = Depends(require_admin)) -> dict[str, Any]:
    async with SessionLocal() as session:
        return ok(await service.list_audit(session, limit))


__all__ = ["router"]
