"""按飞书机器人隔离队列和发送任务。"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import httpx

from .feishu import FeishuNotifier


class FeishuTargets:
    def __init__(
        self,
        client: httpx.AsyncClient,
        writer: Callable[[str], Callable[[dict[str, Any], bool, str], None]],
    ) -> None:
        self.client = client
        self.writer = writer
        self.workers: dict[str, FeishuNotifier] = {}
        self.retiring: set[asyncio.Task[None]] = set()

    @property
    def enabled(self) -> bool:
        return bool(self.workers)

    @property
    def pending(self) -> int:
        return sum(worker.pending for worker in self.workers.values())

    def configure(self, targets: list[dict[str, Any]]) -> None:
        active = {target["id"]: target for target in targets if target["enabled"] and target["webhook"]}
        for key, worker in list(self.workers.items()):
            target = active.get(key)
            if target is None or worker.webhook != target["webhook"]:
                del self.workers[key]
                task = asyncio.create_task(worker.stop())
                self.retiring.add(task)
                task.add_done_callback(self.retiring.discard)

        for key, target in active.items():
            worker = self.workers.get(key)
            if worker is None:
                worker = self.workers[key] = FeishuNotifier("", client=self.client)
            worker.on_result = self.writer(target["name"])
            worker.configure(
                enabled=True,
                webhook=target["webhook"],
                secret=target["secret"],
                sources=target["sources"],
                only_important=target["only_important"],
                all_sources=target["all_sources"],
            )

    def publish(self, items: list[dict[str, Any]]) -> None:
        for worker in self.workers.values():
            worker.publish(items)

    async def stop(self) -> None:
        await asyncio.gather(*self.retiring, *(worker.stop() for worker in self.workers.values()))
        self.workers.clear()
