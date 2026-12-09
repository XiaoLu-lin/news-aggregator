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
    ("美联储", "https://www.federalreserve.gov/feeds/press_all.xml", 600.0, True),
    # 彭博在国内直连不可达，没有代理的用户一开就会红，所以默认停用
    ("彭博市场", "https://feeds.bloomberg.com/markets/news.rss", 300.0, False),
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
        seconds = 60.0
    return max(floor, min(seconds, MAX_INTERVAL))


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
        key=row.id,
        name=row.name,
        interval=clamp_interval(row.type, row.interval),
        config=config if isinstance(config, dict) else {},
        source_type=row.type,
    )
    return source


async def seed_builtin() -> int:
    """把内置源与预置订阅写进 sources 表（幂等，已存在的跳过）。

    只插入缺失的行，绝不覆盖用户改过的配置，也不碰已有历史数据。
    预置订阅用地址哈希做键，所以手动加过同一地址的人不会被重复插入。

    Returns:
        本次新插入的行数。
    """
    async with SessionLocal() as session:
        existing = set((await session.execute(select(Source.id))).scalars())
        added = 0

        for key, name, interval, sort in BUILTIN_SEEDS:
            if key in existing:
                continue
            session.add(
                Source(
                    id=key,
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
            added += 1

        for offset, (name, url, interval, enabled) in enumerate(RSS_SEEDS):
            key = new_rss_id(url)
            if key in existing:
                continue
            session.add(
                Source(
                    id=key,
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
            added += 1

        if added:
            await session.commit()
        return added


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
]
