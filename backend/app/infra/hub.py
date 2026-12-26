"""SSE 订阅广播。

单进程内使用（uvicorn 必须单 worker），无需加锁。

按用户隔离后，每个订阅者带一份「允许看到的源键」：
广播一条快讯时只推给有权看到该源的订阅者，避免 A 用户收到 B 用户源的内容。
"""
from __future__ import annotations

import asyncio
from typing import Any


class Hub:
    """把新快讯广播给所有 SSE 订阅者。"""

    def __init__(self, queue_size: int = 200) -> None:
        """初始化。

        Args:
            queue_size: 每个订阅者的队列容量，满了丢最旧一条，避免慢客户端拖累采集。
        """
        self._subs: dict[asyncio.Queue[dict[str, Any]], set[str] | None] = {}
        self._queue_size = queue_size

    @property
    def subscriber_count(self) -> int:
        return len(self._subs)

    def subscribe(self, source_filter: set[str] | None = None) -> asyncio.Queue[dict[str, Any]]:
        """注册一个订阅队列。

        Args:
            source_filter: 允许看到的原始源键集合；None 表示不过滤。
        """
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self._queue_size)
        self._subs[queue] = source_filter
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        """注销订阅队列。"""
        self._subs.pop(queue, None)

    def broadcast(self, item: dict[str, Any], *, public: bool = False) -> None:
        """非阻塞地把一条快讯推给有权看到它的订阅者。"""
        source = item.get("source")
        for queue, allowed in list(self._subs.items()):
            if not public and allowed is not None and source not in allowed:
                continue
            try:
                queue.put_nowait(item)
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                    queue.put_nowait(item)
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass


__all__ = ["Hub"]
