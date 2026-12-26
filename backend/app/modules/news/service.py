"""快讯查询：游标分页 + 筛选 + 批量补互证数。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...infra.database import SessionLocal
from ..ingestion.models import Source
from ..ingestion.registry import preferred_key, rss_url, source_key
from ..rss_relay.service import home_entries
from .models import News
from .serializers import to_dict


def parse_cursor(raw: str | None) -> tuple[int, str] | None:
    """把 "ctime:id" 形式的游标拆开。

    用复合游标而不是 offset：快讯是持续插入的，offset 分页会重复和漏条。
    id 自身可能含冒号（如 "gelonghui:2797240"），所以只切第一个。

    Args:
        raw: 形如 "1796608775:gelonghui:2797240" 的游标。

    Returns:
        (ctime, id)；格式不合法时返回 None。
    """
    if not raw:
        return None
    ctime, _, ident = raw.partition(":")
    if not ident:
        return None
    try:
        return int(ctime), ident
    except ValueError:
        return None


async def user_source_scope(user_id: str) -> dict[str, str]:
    """同地址 RSS 历史键映射回当前账号启用的源键。"""
    async with SessionLocal() as session:
        rows = (await session.scalars(
            select(Source).where(Source.user_id == user_id, Source.enabled.is_(True))
        )).all()
        scope = {source_key(row): source_key(row) for row in rows}
        owned: dict[str, set[str]] = {}
        for row in rows:
            if url := rss_url(row):
                owned.setdefault(url, set()).add(source_key(row))
        if owned:
            names = {url: preferred_key(keys) for url, keys in owned.items()}
            for row in await session.scalars(select(Source).where(Source.type == "rss")):
                if (url := rss_url(row)) in names:
                    scope[source_key(row)] = names[url]
        return scope


def project_source(item: dict[str, Any], scope: dict[str, str]) -> dict[str, Any]:
    source = item["source"]
    if source not in scope:
        return item
    label = scope[source]
    aliases = [key for key, preferred in scope.items() if preferred == label]
    if len(aliases) == 1:
        return item
    return {**item, "source": label, "source_aliases": aliases}


def filter_scope(
    sources: list[str], scope: dict[str, str],
) -> tuple[list[str] | None, dict[str, str]]:
    if not sources:
        return None, scope
    requested = {scope[key]: key for key in sources if key in scope}
    projection = {key: requested[label] for key, label in scope.items() if label in requested}
    return list(dict.fromkeys([*sources, *projection])), projection


async def query_news(
    limit: int,
    sources: list[str] | None = None,
    important: bool = False,
    keyword: str | None = None,
    before: str | None = None,
    allowed_sources: list[str] | None = None,
    include_relay: bool = False,
) -> tuple[list[dict[str, Any]], bool, str | None]:
    """按游标分页查询快讯，并一次性补上每条的多源互证数。

    Args:
        limit: 本页最多返回条数。
        sources: 源键过滤，None 表示全部。
        important: 是否只看重要（加红）条目。
        keyword: 标题/正文关键词，None 或空串表示不搜。
        before: 上一页最后一条的游标 "ctime:id"，用于取更旧的一页。
        allowed_sources: 当前用户有权看到的源键；None 表示不过滤（仅内部使用）。

    Returns:
        (条目列表, 是否还有下一页, 下一页游标)
    """
    async with SessionLocal() as session:
        stmt = select(News).order_by(News.ctime.desc(), News.id.desc())
        if allowed_sources is not None:
            stmt = stmt.where(News.source.in_(allowed_sources))
        if sources:
            stmt = stmt.where(News.source.in_(sources))
        if important:
            stmt = stmt.where(News.important.is_(True))
        if keyword and keyword.strip():
            kw = keyword.strip()
            stmt = stmt.where(
                or_(
                    News.title.contains(kw, autoescape=True),
                    News.content.contains(kw, autoescape=True),
                )
            )
        cursor = parse_cursor(before)
        if cursor is not None:
            ctime, ident = cursor
            stmt = stmt.where(
                or_(News.ctime < ctime, and_(News.ctime == ctime, News.id < ident))
            )

        # 多取一条用来判断有没有下一页，省掉一次 count 查询
        rows = list((await session.execute(stmt.limit(limit + 1))).scalars())

        fps = {r.fingerprint for r in rows if r.fingerprint}
        counts: dict[str, int] = {}
        if fps:
            cstmt = (
                select(News.fingerprint, func.count(func.distinct(News.source)))
                .where(News.fingerprint.in_(fps))
                .group_by(News.fingerprint)
            )
            counts = {fp: int(n) for fp, n in (await session.execute(cstmt)).all()}

        items = [to_dict(r, counts.get(r.fingerprint, 1)) for r in rows]
        if include_relay and not important:
            items.extend(await home_entries(session, limit + 1, sources, keyword, cursor))
            items.sort(key=lambda item: (item["ctime"], item["id"]), reverse=True)
        has_more = len(items) > limit
        items = items[:limit]
        last = items[-1] if items and has_more else None
        next_cursor = f"{last['ctime']}:{last['id']}" if last else None
        return items, has_more, next_cursor


async def sync_source_name(session: AsyncSession, key: str, name: str) -> None:
    """源改名时同步历史快讯的 source_name。

    接受调用方的 session 而不是自己开一个：改名要同时改 sources 与 news 两张表，
    拆成两个事务会出现「源名已变、历史条目还是旧名」的中间态。

    Args:
        session: 调用方已开启的会话（事务由调用方提交）。
        key: 源键。
        name: 新显示名。
    """
    await session.execute(update(News).where(News.source == key).values(source_name=name))


__all__ = ["parse_cursor", "query_news", "sync_source_name", "user_source_scope"]
