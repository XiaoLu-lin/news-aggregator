"""登录/注册的防滥用校验（纯逻辑，不碰路由与响应契约）。

计数全部落库，时间用 Unix 秒整数，避免 SQLite 上 aware/naive datetime
比较报错。IP 优先取 nginx 写的 X-Real-IP，本地直连回退 request.client.host。

安全前提：X-Real-IP / X-Forwarded-For 只有在后端端口不对外暴露、请求必经
nginx 时才可信任。本项目 docker 部署下后端 8000 不映射出去，满足该前提；
本地开发没有 nginx，走 request.client.host 兜底。
"""
from __future__ import annotations

import asyncio
import logging
import time

from fastapi import Request
from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...core.exception import BadRequestError
from ...infra.task_state import report
from .models import SecurityRecord, new_record

logger = logging.getLogger(__name__)

# 登录：同 (ip, 用户名) 连续失败 3 次 -> 锁定 60 秒
LOGIN_MAX_FAILS = 3
LOGIN_LOCK_SECONDS = 60

# 注册：同 IP 1 小时内满 3 个账号 -> 封杀，封杀有效期 45 天
REGISTER_MAX = 3
REGISTER_WINDOW_SECONDS = 3600
BAN_DAYS = 45
BAN_SECONDS = BAN_DAYS * 86400

# 清理周期与封杀有效期一致：每 45 天物理删除过期记录
CLEANUP_INTERVAL_SECONDS = BAN_SECONDS

KIND_LOGIN_FAIL = "login_fail"
KIND_REGISTER = "register"
KIND_IP_BAN = "ip_ban"


def client_ip(request: Request) -> str:
    """取客户端真实 IP：nginx 头优先，本地直连回退 socket 地址。"""
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    forwarded = request.headers.get("x-forwarded-for", "").split(",", 1)[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


async def _find(
    session: AsyncSession, kind: str, ip: str, username: str = ""
) -> SecurityRecord | None:
    return await session.scalar(
        select(SecurityRecord).where(
            SecurityRecord.kind == kind,
            SecurityRecord.ip == ip,
            SecurityRecord.username == username,
        )
    )


# ---- 登录失败锁定 ----

async def ensure_login_allowed(session: AsyncSession, ip: str, username: str) -> None:
    """锁定中直接拒绝；返回 None 表示允许本次登录尝试。"""
    rec = await _find(session, KIND_LOGIN_FAIL, ip, username)
    if rec is not None and rec.locked_until > int(time.time()):
        raise BadRequestError("密码连续错误，账号已锁定 1 分钟，请稍后再试")


async def note_login_failure(session: AsyncSession, ip: str, username: str) -> None:
    """记一次失败，满 3 次进入 60 秒锁定。锁定期满后从头计数。"""
    now = int(time.time())
    rec = await _find(session, KIND_LOGIN_FAIL, ip, username)
    if rec is None:
        session.add(new_record(KIND_LOGIN_FAIL, ip, username, count=1))
        return

    if rec.locked_until and rec.locked_until <= now:
        # 上一次锁定已结束，开启新一轮计数
        rec.count = 0
        rec.locked_until = 0
    rec.count += 1
    rec.updated_at = now
    if rec.count >= LOGIN_MAX_FAILS:
        rec.locked_until = now + LOGIN_LOCK_SECONDS


async def clear_login_failures(session: AsyncSession, ip: str, username: str) -> None:
    """登录成功后清掉该 (ip, 用户名) 的失败记录。"""
    rec = await _find(session, KIND_LOGIN_FAIL, ip, username)
    if rec is not None:
        await session.delete(rec)


# ---- 注册频率与 IP 封杀 ----

async def ensure_register_allowed(session: AsyncSession, ip: str) -> None:
    """被封杀的 IP 拒绝注册；封杀只挡注册，不影响登录。"""
    ban = await _find(session, KIND_IP_BAN, ip)
    if ban is not None and ban.locked_until > int(time.time()):
        raise BadRequestError("该 IP 注册过于频繁，已被限制，请稍后再试")


async def note_register(session: AsyncSession, ip: str) -> None:
    """记一次注册，同 IP 1 小时内满 3 次即封杀。"""
    now = int(time.time())
    rec = await _find(session, KIND_REGISTER, ip)
    if rec is None:
        rec = new_record(KIND_REGISTER, ip, count=1)
        session.add(rec)
    else:
        if now - rec.created_at >= REGISTER_WINDOW_SECONDS:
            # 窗口过期，重新开始计数
            rec.count = 1
            rec.created_at = now
        else:
            rec.count += 1
        rec.updated_at = now

    if rec.count >= REGISTER_MAX:
        ban = await _find(session, KIND_IP_BAN, ip)
        if ban is None:
            ban = new_record(KIND_IP_BAN, ip)
            session.add(ban)
        ban.locked_until = now + BAN_SECONDS
        ban.updated_at = now


# ---- 过期记录清理 ----

async def cleanup_once(
    session_factory: async_sessionmaker, *, now: int | None = None
) -> int:
    """物理删除过期锁定/封杀与 45 天未动过的记录，返回删除行数。"""
    current = int(time.time()) if now is None else now
    cutoff = current - CLEANUP_INTERVAL_SECONDS
    async with session_factory() as session:
        result = await session.execute(
            delete(SecurityRecord).where(
                or_(
                    and_(
                        SecurityRecord.locked_until > 0,
                        SecurityRecord.locked_until < current,
                    ),
                    SecurityRecord.updated_at < cutoff,
                )
            )
        )
        await session.commit()
        return result.rowcount or 0


async def cleanup_loop(
    session_factory: async_sessionmaker, interval: float = CLEANUP_INTERVAL_SECONDS
) -> None:
    """常驻任务：启动时清一次，之后每 45 天清一次。"""
    while True:
        try:
            deleted = await cleanup_once(session_factory)
            if deleted:
                logger.info("已清理 %d 条过期安全记录", deleted)
            report("security-cleanup")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 清理失败不能拖垮应用
            report("security-cleanup", ok=False, error=str(exc))
            logger.exception("安全记录清理失败")
        await asyncio.sleep(interval)


__all__ = [
    "client_ip",
    "ensure_login_allowed",
    "note_login_failure",
    "clear_login_failures",
    "ensure_register_allowed",
    "note_register",
    "cleanup_once",
    "cleanup_loop",
]
