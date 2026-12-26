"""采集调度与入库。

每个源一个独立协程，各自维护自己的退避节奏——同花顺/格隆汇对高频请求敏感，
统一节奏会被一起拖慢或一起被封。
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import Counter
from typing import Any

import httpx
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from ...infra.hub import Hub
from ..news.models import News
from ..news.serializers import to_dict
from .adapters.base import BaseSource, RawNews
from .dedup import fingerprint
from .models import Source

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def new_client() -> httpx.AsyncClient:
    """创建共享的异步 HTTP 客户端。"""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(15.0, connect=8.0),
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    )


async def verify_counts(session: Any, fps: set[str]) -> dict[str, int]:
    """一次性统计每个指纹已被多少个不同源报道过。

    改用批量查询后，一次 ingest 从「每条一个新 COUNT 查询」降到固定一条 SQL。

    Args:
        session: 会话。
        fps: 本批指纹集合。

    Returns:
        指纹 -> 已存在的不同源数量（不含本批尚未插入的记录）。
    """
    if not fps:
        return {}
    stmt = (
        select(News.fingerprint, func.count(func.distinct(News.source)))
        .where(News.fingerprint.in_(fps))
        .group_by(News.fingerprint)
    )
    return {fp: int(n) for fp, n in (await session.execute(stmt)).all()}


async def ingest(
    session_factory: async_sessionmaker,
    hub: Hub,
    source: BaseSource,
    raws: list[RawNews],
    notifier: Any = None,
) -> int:
    """把一批原始条目幂等写入数据库，并广播新增项。

    整批只有三条 SQL：查已存在的主键、查指纹互证数、插入。
    原先是每条新记录各查一次互证数，30 条就是 30 次往返。

    Args:
        session_factory: 会话工厂。
        hub: 广播中心。
        source: 来源适配器。
        raws: 适配器输出的条目。
        notifier: 站外推送器（如飞书群机器人），只需实现非阻塞的 publish()。
            可选，不传则只做站内广播。

    Returns:
        本次真正新增的条数。
    """
    if not raws:
        return 0

    keys = source.aliases or {source.key}
    ids = [f"{key}:{raw.raw_id}" for key in keys for raw in raws]

    async with session_factory() as session:
        existing = set(
            (await session.execute(select(News.id).where(News.id.in_(ids)))).scalars()
        )

        # 本批内同一内容可能出现多次（多源转发），先按指纹计数
        batch_fp = Counter(fingerprint(raw.title, raw.content) for raw in raws)
        db_counts = await verify_counts(session, set(batch_fp))

        objs: list[tuple[News, str]] = []
        seen: set[str] = set()
        for raw in raws:
            news_id = f"{source.key}:{raw.raw_id}"
            if news_id in seen or any(f"{key}:{raw.raw_id}" in existing for key in keys):
                continue
            seen.add(news_id)
            fp = fingerprint(raw.title, raw.content)
            record = News(
                id=news_id,
                source=source.key,
                source_name=source.name,
                title=(raw.title or "")[:300],
                content=raw.content or "",
                ctime=raw.ctime,
                important=raw.important,
                tags=json.dumps(raw.tags, ensure_ascii=False),
                reading=raw.reading,
                url=raw.url,
                stocks=json.dumps(raw.stocks, ensure_ascii=False),
            )
            record.fingerprint = fp
            session.add(record)
            objs.append((record, fp))

        await session.commit()

    # 提交成功后再广播，避免推送了实际没落库的条目
    pending = [
        to_dict(record, db_counts.get(fp, 0) + batch_fp[fp]) for record, fp in objs
    ]
    for payload in pending:
        hub.broadcast(payload)
    if pending and notifier is not None:
        notifier.publish(
            [{**payload, "source_aliases": tuple(keys)} for payload in pending] if len(keys) > 1 else pending
        )
    return len(pending)


async def _record_health(
    session_factory: async_sessionmaker,
    key: str,
    *,
    ok: bool,
    error: str | None = None,
    added: int = 0,
    aliases: frozenset[str] = frozenset(),
) -> None:
    """把单次采集结果写回 sources 表，让状态在重启后依然可见。

    Args:
        session_factory: 会话工厂。
        key: 源键。
        ok: 本次是否成功。
        error: 失败原因，成功时为 None。
        added: 本次新增条数，累加到 fetched 计数。
    """
    values: dict[str, Any] = {}
    if added:
        values["fetched"] = Source.fetched + added
    if ok:
        values["last_ok"] = int(time.time())
        values["last_error"] = None
        values["fail_count"] = 0
    else:
        values["last_error"] = error
        values["fail_count"] = Source.fail_count + 1

    try:
        async with session_factory() as session:
            keys = aliases or {key}
            await session.execute(update(Source).where(or_(
                Source.id.in_(keys), *(Source.id == Source.user_id + ":" + alias for alias in keys),
            )).values(**values))
            await session.commit()
    except Exception:  # noqa: BLE001 - 状态写失败不能拖垮采集循环
        logger.exception("[%s] 状态写库失败", key)


#: 出错时的退避上限。原来 300 秒意味着一抖动就要挂 5 分钟才恢复探测，
#: 实战中网络抖动往往几秒就过去了，120 秒足够拉开重试间隔又不至于迟钝。
MAX_ERROR_BACKOFF = 120.0
#: 静默期（连续无新内容）的放慢上限，与之分开：那是省请求，不是故障
MAX_IDLE_BACKOFF = 300.0


def next_error_backoff(current: float, interval: float) -> float:
    """算出错后下一次重试的等待秒数。

    指数增长（至少翻倍），并且不低于该源自身的正常间隔——
    否则像美联储这种 600 秒一抓的源，出错后反而比平时更勤快，"退避"就名不副实了。

    Args:
        current: 当前退避值。
        interval: 该源的正常采集间隔。

    Returns:
        新的退避秒数。
    """
    grown = max(current * 2, interval * 2)
    ceiling = max(MAX_ERROR_BACKOFF, interval)
    return min(grown, ceiling)


async def run_source(
    source: BaseSource,
    client: httpx.AsyncClient,
    hub: Hub,
    session_factory: async_sessionmaker,
    notifier: Any = None,
) -> None:
    """单个源的采集循环（永不退出，异常转退避）。

    Args:
        source: 源适配器（已 bind 配置）。
        client: 共享 HTTP 客户端。
        hub: 广播中心。
        session_factory: 会话工厂。
        notifier: 站外推送器，透传给 ingest()。
    """
    backoff = source.interval
    idle_rounds = 0

    while True:
        added = 0
        error: str | None = None
        try:
            raws = await source.fetch(client)
            added = await ingest(session_factory, hub, source, raws, notifier)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 单源失败不能拖垮整体
            error = f"{type(exc).__name__}: {exc}"
            logger.warning("[%s] 拉取失败：%s", source.name, exc)
            backoff = next_error_backoff(backoff, source.interval)

        # 记录到滑动窗口，供健康检查区分「持续故障」和「抖了一下」
        source.recent_results.append(error is None)

        if error is None:
            if added:
                # 有新内容：立刻回到该源的正常节奏
                idle_rounds = 0
                backoff = source.interval
                logger.info("[%s] 新增 %d 条", source.name, added)
            else:
                idle_rounds += 1
                # 连续三轮没有新内容才开始放慢，最多退到 5 分钟一轮。
                # 休市、夜盘这类静默期没必要按正常频率猛打源站。
                if idle_rounds >= 3:
                    factor = 2 ** min(idle_rounds - 2, 4)
                    backoff = min(source.interval * factor, MAX_IDLE_BACKOFF)

        await _record_health(
            session_factory, source.key, ok=error is None, error=error, added=added, aliases=source.aliases
        )
        await asyncio.sleep(backoff)
