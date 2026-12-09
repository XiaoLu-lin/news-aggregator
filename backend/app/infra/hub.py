"""SSE 订阅广播。

单进程内使用（uvicorn 必须单 worker），无需加锁。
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
        self._subs: set[asyncio.Queue[dict[str, Any]]] = set()
        self._queue_size = queue_size

    @property
    def subscriber_count(self) -> int:
        return len(self._subs)

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        """注册一个订阅队列。"""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self._queue_size)
        self._subs.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        """注销订阅队列。"""
        self._subs.discard(queue)

    def broadcast(self, item: dict[str, Any]) -> None:
        """非阻塞地把一条快讯推给所有订阅者。"""
        for queue in list(self._subs):
            try:
                queue.put_nowait(item)
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                    queue.put_nowait(item)
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass


__all__ = ["Hub"]
