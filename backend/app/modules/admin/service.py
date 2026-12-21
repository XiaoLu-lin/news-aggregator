"""Admin 域业务逻辑：默认管理员 seed 与用户/权限管理。"""
from __future__ import annotations

import json
import logging
import secrets
import time
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.exception import BadRequestError, NotFoundError
from ...core.security import hash_password
from ..auth.models import User
from ..auth.sessions import revoke_user_sessions
from .models import Visit
from .permissions import parse_permissions

logger = logging.getLogger(__name__)

#: 用户列表里「近 N 日活跃天数」的窗口
ACTIVE_WINDOW_SECONDS = 7 * 86400


async def ensure_admin_account(session_factory) -> None:
    """保证系统里存在超级管理员（幂等，只补缺）。

    - 已有 super：不再动作，不覆盖后台改过的配置。
    - 没有 super：按 NEWS_ADMIN_USERNAME（默认 admin）种子创建 role='super'；
      存量管理员不会被自动转正，超管只能由本人或 seed 产生。

    密码优先取 NEWS_ADMIN_PASSWORD；未配置则随机生成并只在日志打印一次。
    """
    async with session_factory() as session:
        super_id = await session.scalar(
            select(User.id).where(User.role == "super").limit(1)
        )
        if super_id is not None:
            return

        username = settings.admin_username.strip() or "admin"
        password = settings.admin_password
        generated = not password
        if generated:
            password = secrets.token_urlsafe(12)

        user = await session.scalar(select(User).where(User.username == username))
        if user is None:
            user = User(
                id=str(uuid.uuid4()),
                username=username,
                password_hash=hash_password(password),
                role="super",
            )
            session.add(user)
        else:
            # 用户名撞了既有账号：直接提权并重置密码，避免 seed 静默失败
            user.role = "super"
            user.password_hash = hash_password(password)
        await session.commit()

        logger.warning(
            "默认超级管理员已就绪：用户名 %s，%s",
            username,
            f"初始密码 {password}（仅本次打印，请妥善保存）"
            if generated
            else "使用 NEWS_ADMIN_PASSWORD 配置的密码",
        )


async def list_users(
    session: AsyncSession, *, q: str = "", page: int = 1, size: int = 20
) -> dict[str, object]:
    """分页列用户，附带近 7 日访问活跃天数（来自 visits 流水）。"""
    cutoff = int(time.time()) - ACTIVE_WINDOW_SECONDS
    active_days = (
        select(Visit.user_id, func.count(func.distinct(Visit.visit_date)).label("active_days"))
        .where(Visit.created_at >= cutoff)
        .group_by(Visit.user_id)
        .subquery()
    )

    stmt = (
        select(User, active_days.c.active_days)
        .outerjoin(active_days, active_days.c.user_id == User.id)
        .order_by(User.created_at.desc())
    )
    if q:
        stmt = stmt.where(User.username.like(f"%{q.strip()}%"))

    count_stmt = select(func.count()).select_from(User)
    if q:
        count_stmt = count_stmt.where(User.username.like(f"%{q.strip()}%"))
    total = await session.scalar(count_stmt)
    rows = (await session.execute(stmt.limit(size).offset((page - 1) * size))).all()

    items = [
        {
            "id": user.id,
            "username": user.username,
            "role": user.role or "user",
            "permissions": parse_permissions(user.permissions),
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "active_days": days or 0,
        }
        for user, days in rows
    ]
    return {"items": items, "total": total or 0, "page": page, "size": size}


async def set_role(session: AsyncSession, user_id: str, role: str, operator: User) -> User:
    """按「超级管理员管管理员、管理员只管普通用户」的规则设置角色。

    - 不能修改自己的角色（防止唯一 super 自锁）。
    - 超级管理员只能由本人调整，他人（含其他 super）不可动。
    - 任命/取消管理员仅限超级管理员操作；super 恒在，管理员不会清零。
    """
    if role not in ("user", "admin"):
        raise BadRequestError("无效的角色")
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("用户不存在")
    if user.id == operator.id:
        raise BadRequestError("不能修改自己的角色")
    if user.role == "super":
        raise BadRequestError("超级管理员只能由本人调整")
    if operator.role != "super":
        raise BadRequestError("只有超级管理员能任命或取消管理员")
    user.role = role
    await session.commit()
    return user


async def set_permissions(session: AsyncSession, user_id: str, keys: list[str]) -> User:
    """覆盖式保存普通用户的权限键列表（admin 隐含全部，不需要存）。"""
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("用户不存在")
    user.permissions = json.dumps(sorted(keys), ensure_ascii=False)
    await session.commit()
    return user


# ---------------------------------------------------------------- 操作审计

async def write_audit(session: AsyncSession, admin: User, action: str, detail: str = "") -> None:
    """记一条管理操作流水。失败只打日志，不影响主操作。"""
    from .models import AdminAudit

    try:
        session.add(
            AdminAudit(
                created_at=int(time.time()),
                admin_id=admin.id,
                admin_name=admin.username,
                action=action,
                detail=detail[:300],
            )
        )
        await session.commit()
    except Exception:  # noqa: BLE001 - 审计不是主流程
        logger.exception("审计流水写入失败 action=%s", action)


async def list_audit(session: AsyncSession, limit: int = 50) -> list[dict]:
    from .models import AdminAudit

    rows = (
        await session.execute(select(AdminAudit).order_by(AdminAudit.id.desc()).limit(min(limit, 200)))
    ).scalars().all()
    return [
        {"created_at": r.created_at, "admin_name": r.admin_name, "action": r.action, "detail": r.detail}
        for r in rows
    ]


# ---------------------------------------------------------------- 会话管理

async def list_sessions(session: AsyncSession) -> list[dict]:
    """按用户汇总活跃登录会话。

    login_sessions 只存刷新摘要与过期时间；
    「最近活跃」用 expires_at 减去刷新窗口近似（每次续期都会推后过期时间）。
    """
    from ..auth.models import LoginSession

    refresh_window = settings.refresh_expire_days * 86400
    rows = (
        await session.execute(
            select(
                LoginSession.user_id,
                User.username,
                func.count().label("n"),
                func.max(LoginSession.expires_at).label("latest"),
            )
            .join(User, User.id == LoginSession.user_id)
            .group_by(LoginSession.user_id, User.username)
        )
    ).all()
    now = int(time.time())
    return [
        {
            "user_id": user_id,
            "username": username,
            "sessions": int(n),
            "last_active_at": max(0, int(latest) - refresh_window),
            "expires_at": int(latest),
        }
        for user_id, username, n, latest in rows
        if int(latest) > now  # 过期行由 auth 域清理，展示时直接过滤
    ]


# ---------------------------------------------------------------- 安全面板

async def list_locks(session: AsyncSession) -> list[dict]:
    """当前仍在锁定/封杀中的安全记录。"""
    from ..security.models import SecurityRecord

    now = int(time.time())
    rows = (
        await session.execute(
            select(SecurityRecord)
            .where(SecurityRecord.locked_until > now)
            .order_by(SecurityRecord.locked_until.desc())
            .limit(200)
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "kind": r.kind,
            "ip": r.ip,
            "username": r.username,
            "count": r.count,
            "locked_until": r.locked_until,
        }
        for r in rows
    ]


async def unlock_record(session: AsyncSession, record_id: str) -> dict:
    """手动解锁：清计数与锁定截止，等价于该键从未失败过。"""
    from ..security.models import SecurityRecord

    record = await session.get(SecurityRecord, record_id)
    if record is None:
        raise NotFoundError("记录不存在")
    record.locked_until = 0
    record.count = 0
    record.updated_at = int(time.time())
    await session.commit()
    return {"id": record.id, "kind": record.kind, "ip": record.ip, "username": record.username}


__all__ = [
    "ensure_admin_account",
    "list_audit",
    "list_locks",
    "list_sessions",
    "list_users",
    "revoke_user_sessions",
    "set_permissions",
    "set_role",
    "unlock_record",
    "write_audit",
]
