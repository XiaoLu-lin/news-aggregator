"""数据源注册表与工厂。

这里不再持有「源实例」，只持有「适配器类型」。具体某个源是否存在、叫什么名字、
多久抓一次、要不要抓，全部由数据库 sources 表决定，改配置即时生效、无需重启。

新增一种源类型：写一个 BaseSource 子类，然后往 ADAPTERS 里加一行。
新增一个源实例：界面上点「添加源」，或在 sources 表插一行。
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select

from ...infra.database import SessionLocal
from .adapters.base import BaseSource, RawNews
from .adapters.chinastarmarket import ChinastarmarketSource
from .adapters.cls import ClsSource
from .adapters.eastmoney import EastMoneySource
from .adapters.gelonghui import GelonghuiSource
from .adapters.jin10 import Jin10Source
from .adapters.jiuyan import JiuyanSource
from .adapters.rss import RssSource
from .adapters.sina import SinaSource
from .adapters.stcn import StcnSource
from .adapters.ths import ThsSource
from .adapters.wscn import WscnSource
from .models import Source

#: 类型 -> 适配器类。内置源的类型名与它的 key 同名。
ADAPTERS: dict[str, type[BaseSource]] = {
    "jin10": Jin10Source,
    "cls": ClsSource,
    "eastmoney": EastMoneySource,
    "sina": SinaSource,
    "ths": ThsSource,
    "wscn": WscnSource,
    "gelonghui": GelonghuiSource,
    "chinastarmarket": ChinastarmarketSource,
    "stcn": StcnSource,
    "jiuyan": JiuyanSource,
    "rss": RssSource,
}

#: 首次启动时写入的来源种子：(key, 显示名, 默认间隔, 排序值)
#:
#: sort 这里写死而不是用列表下标：金十要排在筛选列表最上面（-1），
#: 而 seed_builtin 只插入缺失行、不覆盖已有行——只有负数才能让老库里
#: 新插入的金十稳定压过 cls 的 0，不用去改别人的 sort。
BUILTIN_SEEDS: list[tuple[str, str, float, int]] = [
    ("jin10", "金十数据", 25.0, -1),
    ("cls", "财联社", 12.0, 0),
    ("eastmoney", "东方财富", 25.0, 1),
    ("sina", "新浪财经", 30.0, 2),
    ("ths", "同花顺", 30.0, 3),
    ("wscn", "华尔街见闻", 30.0, 4),
    ("gelonghui", "格隆汇", 40.0, 5),
    ("chinastarmarket", "科创板日报", 45.0, 6),
    ("stcn", "时报快讯", 30.0, 7),
    ("jiuyan", "韭研社", 90.0, 8),
]

#: 预置的 RSS 订阅：(显示名, 订阅地址, 默认间隔, 是否默认启用)
#: 源键由地址哈希生成，与界面里手动添加同一条地址得到的是同一个键，
#: 所以已经加过的人不会被重复插入。
RSS_SEEDS: list[tuple[str, str, float, bool]] = [
    ("美联储", "https://www.federalreserve.gov/feeds/press_all.xml", RssSource.interval, True),
    # 彭博在国内直连不可达，没有代理的用户一开就会红，所以默认停用
    ("彭博市场", "https://feeds.bloomberg.com/markets/news.rss", RssSource.interval, False),
]

MAX_INTERVAL = 3600.0


def clamp_interval(source_type: str, value: Any) -> float:
    """把用户填的间隔夹到「该类型允许的」闭区间里。

    下限来自适配器的 min_interval：同花顺、格隆汇对高频敏感，低于 20 秒会被封。

    Args:
        source_type: 适配器类型。
        value: 用户提交的秒数，可能是字符串或 None。

    Returns:
        夹紧后的间隔秒数。
    """
    adapter = ADAPTERS.get(source_type)
    floor = float(getattr(adapter, "min_interval", 10.0)) if adapter else 10.0
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        seconds = RssSource.interval if source_type == "rss" else 60.0
    return max(floor, min(seconds, MAX_INTERVAL))


def source_key(row: Source) -> str:
    """取出源的原始键（去掉用户前缀）。

    sources.id 形如 "9f8e...:cls" 或 "9f8e...:rss:abc123"；
    登录前遗留的老数据没有冒号，原样返回，保证迁移期兼容。
    """
    return row.id.split(":", 1)[1] if ":" in row.id else row.id



def rss_url(row: Source) -> str | None:
    if row.type != "rss":
        return None
    try:
        config = json.loads(row.config or "{}")
    except json.JSONDecodeError:
        return None
    url = config.get("url") if isinstance(config, dict) else None
    return url.strip() or None if isinstance(url, str) else None


def preferred_key(keys: set[str]) -> str:
    return min(keys, key=lambda key: (not key.startswith("rss:"), key))


def group_source_rows(rows: list[Source]) -> dict[str, list[Source]]:
    grouped: dict[tuple[str, str], list[Source]] = {}
    for row in rows:
        url = rss_url(row)
        group = ("rss", url) if url else ("key", source_key(row))
        grouped.setdefault(group, []).append(row)
    return {preferred_key({source_key(row) for row in group}): group for group in grouped.values()}


def build(row: Source) -> BaseSource:
    """把数据库里的一行配置实例化成一个可跑的适配器。

    Args:
        row: sources 表的一行。

    Returns:
        已 bind 好 key / name / interval / config 的适配器实例。

    Raises:
        RuntimeError: type 指向了未注册的适配器。
    """
    adapter_cls = ADAPTERS.get(row.type)
    if adapter_cls is None:
        raise RuntimeError(f"未注册的源类型：{row.type}")
    try:
        config = json.loads(row.config or "{}")
    except json.JSONDecodeError:
        config = {}

    source = adapter_cls()
    source.bind(
        # 用原始键而不是带用户前缀的主键：news 表全局只有一份，
        # 不同用户配置同一个源时共用同一批新闻，不重复抓源站
        key=source_key(row),
        name=row.name,
        interval=clamp_interval(row.type, row.interval),
        config=config if isinstance(config, dict) else {},
        source_type=row.type,
    )
    return source


async def seed_builtin(user_id: str) -> int:
    """给指定用户初始化内置源与预置订阅（幂等）。

    只插入缺失的行，不覆盖用户改过的配置。主键加用户前缀，
    这样不同用户可以各自配置同名源、互不干扰。

    登录前遗留的全局源（user_id 为空）**认领**给当前用户，而不是删掉重建：
    旧库的源 id 是裸键（如 ``jin10``），与 news.source 里的历史数据对得上；
    一旦删掉按 ``{user_id}:jin10`` 重建，前端拿到的键就和 5540 条历史快讯
    的 source 字段对不上，等于历史全部消失。认领则保留原 id 与全部配置。

    认领后仍缺失的内置源才按带前缀的新格式补种，兼容全新注册用户。

    Returns:
        本次新插入的行数。
    """
    async with SessionLocal() as session:
        orphans = list(
            (await session.execute(select(Source).where(Source.user_id.is_(None)))).scalars()
        )
        for row in orphans:
            row.user_id = user_id

        # 按「原始键」去重，而不是按完整主键。旧源被认领后 id 是裸键
        # （jin10），补种若按 {user_id}:jin10 判断会误以为缺失，插出第二份。
        # 采集本来就是按原始键去重的，这里保持一致。
        mine = list(
            (
                await session.execute(
                    select(Source).where(Source.user_id == user_id)
                )
            ).scalars()
        )
        existing = {source_key(row) for row in mine}
        added = 0

        for key, name, interval, sort in BUILTIN_SEEDS:
            if key in existing:
                continue
            full_key = f"{user_id}:{key}"
            session.add(
                Source(
                    id=full_key,
                    user_id=user_id,
                    type=key,
                    name=name,
                    interval=interval,
                    sort=sort,
                    config="{}",
                    builtin=True,
                    enabled=True,
                    visible=True,
                )
            )
            existing.add(key)
            added += 1

        for offset, (name, url, interval, enabled) in enumerate(RSS_SEEDS):
            key = new_rss_id(url)
            if key in existing:
                continue
            full_key = f"{user_id}:{key}"
            session.add(
                Source(
                    id=full_key,
                    user_id=user_id,
                    type="rss",
                    name=name,
                    interval=clamp_interval("rss", interval),
                    sort=len(BUILTIN_SEEDS) + offset,
                    config=json.dumps({"url": url}, ensure_ascii=False),
                    builtin=True,
                    enabled=enabled,
                    visible=enabled,
                )
            )
            existing.add(key)
            added += 1

        if added or orphans:
            await session.commit()
        return added


def resolve_source_id(user_id: str, key: str, rows: list[Source]) -> str | None:
    """把前端传来的裸源键解析成该用户名下的真实主键。

    对外契约里源键是裸键（``jin10``），而数据库主键带用户前缀
    （``{user_id}:jin10``）；旧库迁移来的源则可能本身就是裸键。
    两种都认，并且只在指定用户的行里找，避免越权操作别人的源。

    Args:
        user_id: 当前登录用户。
        key: 前端传来的源键，裸键或带前缀主键均可。
        rows: 该用户名下的所有源行。

    Returns:
        匹配到的主键；找不到返回 None。
    """
    for row in rows:
        if row.id == key or (row.user_id == user_id and source_key(row) == key):
            return row.id
    return None


def new_rss_id(url: str) -> str:
    """由订阅地址生成稳定且可读的源键。"""
    import hashlib

    digest = hashlib.sha1(url.strip().encode()).hexdigest()[:8]
    return f"rss:{digest}"


__all__ = [
    "ADAPTERS",
    "BUILTIN_SEEDS",
    "RSS_SEEDS",
    "BaseSource",
    "RawNews",
    "build",
    "clamp_interval",
    "new_rss_id",
    "seed_builtin",
    "source_key",
]
