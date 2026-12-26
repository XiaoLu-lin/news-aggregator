"""数据源统一接口。

新增一个源只需两步：
    1. 在 sources/ 下新建文件，继承 BaseSource 实现 fetch()
    2. 在 sources/__init__.py 的 ALL_SOURCES 里追加一行

调度、去重、落库、广播、前端展示全部由框架复用，源适配器只关心"怎么把 JSON 变成 RawNews"。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass(slots=True)
class RawNews:
    """源适配器的标准化输出（尚未入库）。

    Attributes:
        raw_id: 源站内的唯一 id，用于拼「源键:id」主键做幂等写入。
        title: 标题，某些源没有标题则留空。
        content: 正文（已去 HTML）。
        ctime: 发布时间，unix 秒。
        important: 是否重要（各源判定口径不同，如财联社 A/B、同花顺 color=1）。
        tags: 标签 / 板块。
        reading: 阅读数。
        url: 原文链接。
        stocks: 关联个股及其涨跌幅，形如 [{"name": "格尔软件", "code": "sh603232", "change": 10.02}]。
    """

    raw_id: str
    title: str
    content: str
    ctime: int
    important: bool = False
    tags: list[str] = field(default_factory=list)
    reading: int = 0
    url: str | None = None
    stocks: list[dict[str, Any]] = field(default_factory=list)


class BaseSource(ABC):
    """所有源适配器的基类。

    适配器只描述「类型」级别的行为（怎么解析），实例级参数（订阅地址、间隔、
    显示名）由 bind() 从 sources 表注入，所以同一个类可以被实例化多次。
    """

    key: str = ""
    name: str = ""
    type: str = ""
    interval: float = 20.0
    #: 该类型允许的最小采集间隔，防止用户把它设成 3 秒把源站惹毛
    min_interval: float = 10.0

    def __init__(self) -> None:
        self.config: dict[str, Any] = {}
        self.aliases: frozenset[str] = frozenset()
        #: 最近若干次采集是否成功。
        #: 单看数据库里的 fail_count 会把「刚抖了一下」误判成「挂了」——
        #: 真实故障应该是持续的，所以用滑动窗口看比例。
        self.recent_results: deque[bool] = deque(maxlen=10)

    def bind(
        self,
        *,
        key: str,
        name: str,
        interval: float,
        config: dict[str, Any] | None = None,
        source_type: str = "",
    ) -> None:
        """把数据库里的一行配置灌进这个适配器实例。

        Args:
            key: 实例唯一键，同时是 news 表的 source 字段值与主键前缀。
            name: 显示名。
            interval: 采集间隔（秒），调用方需先做下限 clamp。
            config: 该类型的专属参数，如 rss 的 {"url": ...}。
            source_type: 适配器类型，留空则沿用类属性。
        """
        self.key = key
        self.name = name
        self.interval = float(interval)
        self.config = config or {}
        if source_type:
            self.type = source_type

    @abstractmethod
    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取一次最新快讯。

        Args:
            client: 共享的异步 HTTP 客户端（已带浏览器 UA）。

        Returns:
            标准化后的条目列表，按时间倒序或正序均可。

        Raises:
            httpx.HTTPError: 网络或状态码异常。
            RuntimeError: 源站返回业务错误码。
        """

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.key}>"
