"""访问统计：埋点入库、聚合查询与保留期清理。

流水表 + 查询时 SQL 聚合，不做预聚合；日界按北京时间（UTC+8，无夏令时）。
PV = 行数，UV = COUNT(DISTINCT visitor_key)。
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ...core.config import settings
from ...core.security import decode_access_token
from ...infra.task_state import report
from ..auth.models import User
from .models import Visit

logger = logging.getLogger(__name__)

CST = timezone(timedelta(hours=8))

#: 只统计这些站内路由，跳过后台与接口路径
TRACKABLE_PATHS = {"/", "/calendar", "/ladder", "/login", "/register"}

#: 明显是爬虫/探测器的 UA，直接丢弃
_BOT_UA = re.compile(
    r"bot|crawl|spider|slurp|curl|wget|python-requests|headless|electron"
    r"|phantomjs|selenium|playwright|puppeteer|okhttp|java/",
    re.IGNORECASE,
)

#: 单 IP 每分钟允许的埋点数，防手滑脚本刷表
_RATE_LIMIT_PER_MINUTE = 30
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)

_DEVICE_RE = re.compile(r"iPad|iPhone|iPod|Android.*Mobile|Mobile")
_TABLET_RE = re.compile(r"iPad|Android(?!.*Mobile)|Tablet")


def _clean_ip_bucket(now: float) -> None:
    """清掉 60 秒前的限流记录，顺带防止桶字典无限增长。"""
    stale = [ip for ip, bucket in _rate_buckets.items() if not bucket or now - bucket[-1] > 120]
    for ip in stale:
        _rate_buckets.pop(ip, None)


def allow_report(ip: str) -> bool:
    """内存令牌桶：同一 IP 每分钟最多 N 条埋点。"""
    now = time.monotonic()
    bucket = _rate_buckets[ip]
    while bucket and now - bucket[0] >= 60.0:
        bucket.popleft()
    if len(bucket) >= _RATE_LIMIT_PER_MINUTE:
        return False
    bucket.append(now)
    _clean_ip_bucket(now)
    return True


def parse_device(ua: str) -> tuple[str, str, str]:
    """从 UA 粗解析 (device_type, browser, os)。够用即可，不引第三方库。"""
    if _TABLET_RE.search(ua):
        device = "tablet"
    elif _DEVICE_RE.search(ua) or "Mobile" in ua:
        device = "mobile"
    else:
        device = "desktop"

    if "Edg/" in ua:
        browser = "Edge"
    elif "OPR/" in ua or "Opera" in ua:
        browser = "Opera"
    elif "Chrome/" in ua or "CriOS/" in ua:
        browser = "Chrome"
    elif "Safari/" in ua and "Version/" in ua:
        browser = "Safari"
    elif "Firefox/" in ua:
        browser = "Firefox"
    else:
        browser = "Other"

    if "iPhone" in ua or "iPad" in ua:
        os_name = "iOS"
    elif "Android" in ua:
        os_name = "Android"
    elif "Windows" in ua:
        os_name = "Windows"
    elif "Mac OS X" in ua:
        os_name = "macOS"
    elif "Linux" in ua:
        os_name = "Linux"
    else:
        os_name = "Other"
    return device, browser, os_name


def classify_referrer(referer: str, own_hosts: str = "") -> str:
    """来源归类：direct（无）/ internal（本站）/ external（其他）。"""
    if not referer:
        return "direct"
    host = re.sub(r"^https?://", "", referer).split("/", 1)[0]
    own = {h.strip() for h in own_hosts.split(",") if h.strip()}
    if not host or host in own or "localhost" in host or "127.0.0.1" in host:
        return "internal"
    return "external"


def hash_ip(ip: str) -> str:
    return hashlib.sha256(f"{ip}:{settings.secret_key}".encode()).hexdigest()[:16]


def resolve_user_id(request_headers: Any) -> str | None:
    """尽力从 access_token cookie 解析用户 id；无效即游客，不抛 401。"""
    cookie = request_headers.get("cookie") or ""
    match = re.search(r"access_token=([^;]+)", cookie)
    if not match:
        return None
    claims = decode_access_token(match.group(1))
    return claims[0] if claims else None


def today_cst(ts: float | None = None) -> str:
    dt = datetime.fromtimestamp(ts if ts is not None else time.time(), CST)
    return dt.date().isoformat()


async def record_visit(
    session: AsyncSession,
    *,
    path: str,
    user_agent: str,
    ip: str,
    referer: str,
    visitor_id: str,
    user_id: str | None,
) -> bool:
    """处理一条埋点上报，返回是否入库。被过滤的上报静默成功，前端无须感知。"""
    path = path.split("?", 1)[0].split("#", 1)[0]
    if path not in TRACKABLE_PATHS:
        return False
    if _BOT_UA.search(user_agent):
        return False
    if not allow_report(ip):
        return False

    device, browser, os_name = parse_device(user_agent)
    visitor_key = f"u:{user_id}" if user_id else f"a:{visitor_id or 'unknown'}"
    now = int(time.time())
    session.add(
        Visit(
            created_at=now,
            visit_date=today_cst(now),
            visitor_key=visitor_key[:64],
            user_id=user_id,
            path=path[:200],
            device_type=device,
            browser=browser,
            os=os_name,
            referrer_class=classify_referrer(referer),
            ip_hash=hash_ip(ip),
        )
    )
    await session.commit()
    return True


# ---------------------------------------------------------------- 查询

_RANGE_DAYS = {"today": 1, "7d": 7, "30d": 30}


def _window(range_key: str) -> tuple[int, int, int, int]:
    """返回 (本期起, 本期止, 环比上期起, 上期止)，Unix 秒。"""
    days = _RANGE_DAYS.get(range_key, 7)
    # 上界 +1 秒：刚插入的同秒流水不能漏计（created_at < end 是开区间）
    end = int(time.time()) + 1
    start = end - days * 86400
    return start, end, start - days * 86400, start


async def _metrics(session: AsyncSession, start: int, end: int) -> dict[str, int]:
    row = (
        await session.execute(
            text(
                "SELECT COUNT(*) AS pv, COUNT(DISTINCT visitor_key) AS uv,"
                " COUNT(DISTINCT CASE WHEN NOT EXISTS ("
                "   SELECT 1 FROM visits v2 WHERE v2.visitor_key = visits.visitor_key"
                "     AND v2.created_at < :start) THEN visitor_key END) AS new_visitors"
                " FROM visits WHERE created_at >= :start AND created_at < :end"
            ),
            {"start": start, "end": end},
        )
    ).one()
    return {"pv": row.pv or 0, "uv": row.uv or 0, "new_visitors": row.new_visitors or 0}


async def overview(session: AsyncSession, range_key: str) -> dict[str, object]:
    start, end, prev_start, prev_end = _window(range_key)
    current = await _metrics(session, start, end)
    previous = await _metrics(session, prev_start, prev_end)
    days = max(1, (end - start) // 86400)

    rows = (
        await session.execute(
            text(
                "SELECT visit_date, COUNT(*) AS pv, COUNT(DISTINCT visitor_key) AS uv"
                " FROM visits WHERE created_at >= :start AND created_at < :end"
                " GROUP BY visit_date ORDER BY visit_date"
            ),
            {"start": start, "end": end},
        )
    ).all()
    by_date = {r.visit_date: {"pv": r.pv, "uv": r.uv} for r in rows}
    series = []
    today = datetime.now(CST).date()
    for offset in range(days - 1, -1, -1):
        date = (today - timedelta(days=offset)).isoformat()
        item = by_date.get(date, {"pv": 0, "uv": 0})
        series.append({"date": date, **item})

    return {
        "range": range_key if range_key in _RANGE_DAYS else "7d",
        "current": current,
        "previous": previous,
        "series": series,
        "timezone": "UTC+8",
    }


async def records(
    session: AsyncSession, *, date: str, page: int = 1, size: int = 20
) -> dict[str, object]:
    """某天的访客明细：按访客聚合，展示其浏览路径数与设备信息。"""
    total = await session.scalar(
        text(
            "SELECT COUNT(DISTINCT visitor_key) FROM visits WHERE visit_date = :d"
        ),
        {"d": date},
    )
    rows = (
        await session.execute(
            text(
                "SELECT visitor_key, MIN(user_id) AS user_id, COUNT(*) AS pv,"
                " MIN(created_at) AS first_at, MAX(created_at) AS last_at,"
                " MIN(device_type) AS device, MIN(browser) AS browser, MIN(os) AS os,"
                " MIN(referrer_class) AS referrer"
                " FROM visits WHERE visit_date = :d"
                " GROUP BY visitor_key ORDER BY first_at DESC"
                " LIMIT :limit OFFSET :offset"
            ),
            {"d": date, "limit": size, "offset": (page - 1) * size},
        )
    ).all()
    user_ids = [r.user_id for r in rows if r.user_id]
    users: dict[str, str] = {}
    if user_ids:
        name_rows = (
            await session.execute(select(User.id, User.username).where(User.id.in_(user_ids)))
        ).all()
        users = {row.id: row.username for row in name_rows}
    items = [
        {
            "visitor_key": r.visitor_key,
            "username": users.get(r.user_id) if r.user_id else None,
            "pv": r.pv,
            "first_at": r.first_at,
            "last_at": r.last_at,
            "device": r.device,
            "browser": r.browser,
            "os": r.os,
            "referrer": r.referrer,
        }
        for r in rows
    ]
    return {"items": items, "total": total or 0, "page": page, "size": size}


async def stats(session: AsyncSession, range_key: str) -> dict[str, list[dict[str, Any]]]:
    """热门页面 / 设备 / 浏览器分布。"""
    start, end, _, _ = _window(range_key)
    params = {"start": start, "end": end}

    async def group_by(column: str, limit: int = 10) -> list[dict[str, Any]]:
        rows = (
            await session.execute(
                text(
                    f"SELECT {column} AS name, COUNT(*) AS pv,"
                    " COUNT(DISTINCT visitor_key) AS uv"
                    f" FROM visits WHERE created_at >= :start AND created_at < :end"
                    f" GROUP BY {column} ORDER BY pv DESC LIMIT {limit}"
                ),
                params,
            )
        ).all()
        return [{"name": r.name, "pv": r.pv, "uv": r.uv} for r in rows]

    return {
        "paths": await group_by("path"),
        "devices": await group_by("device_type", 5),
        "browsers": await group_by("browser", 5),
    }


# ---------------------------------------------------------------- 清理

async def purge_once(factory: async_sessionmaker, days: int | None = None) -> int:
    """删除早于保留期的流水，返回删除行数。"""
    days = settings.visits_retention_days if days is None else days
    if days <= 0:
        return 0
    cutoff = (datetime.now(CST).date() - timedelta(days=days)).isoformat()
    async with factory() as session:
        result = await session.execute(text("DELETE FROM visits WHERE visit_date < :c"), {"c": cutoff})
        await session.commit()
    deleted = result.rowcount or 0
    if deleted:
        logger.info("清理过期访问流水 %d 条（保留 %d 天）", deleted, days)
    return deleted


async def retention_loop(factory: async_sessionmaker, interval: float = 24 * 3600) -> None:
    """常驻任务：每天清理一次过期流水。"""
    while True:
        try:
            await purge_once(factory)
            report("visits-retention")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 清理失败不能拖垮应用
            report("visits-retention", ok=False, error=str(exc))
            logger.exception("访问流水清理失败")
        await asyncio.sleep(interval)


__all__ = [
    "CST",
    "TRACKABLE_PATHS",
    "classify_referrer",
    "hash_ip",
    "overview",
    "parse_device",
    "purge_once",
    "record_visit",
    "records",
    "resolve_user_id",
    "retention_loop",
    "stats",
    "today_cst",
]
