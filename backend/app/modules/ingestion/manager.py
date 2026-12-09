"""源的运行时管理：按数据库里的配置动态起停采集协程。

改造前：main.py 里一次性 create_task 六个写死的源，改配置必须重启容器。
改造后：配置即事实。新增源、停用源、调间隔，都只动 sources 表，
       然后让 manager 把对应协程重建一次，进程不重启、SSE 连接不断。
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from ...infra.hub import Hub
from . import registry
from .adapters.base import BaseSource
from .models import Source
from .scheduler import run_source

logger = logging.getLogger(__name__)


class SourceManager:
    """维护「源键 -> 采集协程」的映射，并让它与 sources 表保持一致。"""

    def __init__(
        self,
        client: httpx.AsyncClient,
        hub: Hub,
        session_factory: async_sessionmaker,
    ) -> None:
        self.client = client
        self.hub = hub
        self.sessions = session_factory
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.sources: dict[str, BaseSource] = {}
        self._lock = asyncio.Lock()

    @property
    def running(self) -> list[str]:
        """当前正在采集的源键。"""
        return sorted(self.tasks)

    async def _rows(self) -> list[Source]:
        async with self.sessions() as session:
            stmt = select(Source).order_by(Source.sort, Source.id)
            return list((await session.execute(stmt)).scalars())

    async def _start(self, row: Source) -> None:
        """为一个已启用的源起采集协程。"""
        if row.id in self.tasks:
            return
        try:
            source = registry.build(row)
        except RuntimeError as exc:  # 配置指向了没注册的类型
            logger.warning("[%s] 建源失败：%s", row.id, exc)
            return
        self.sources[row.id] = source
        self.tasks[row.id] = asyncio.create_task(
            run_source(source, self.client, self.hub, self.sessions),
            name=f"src-{row.id}",
        )
        logger.info("[%s] 采集已启动，间隔 %.0fs", row.name, source.interval)

    async def _stop(self, key: str) -> None:
        """停掉一个源的协程并等它真正退出。"""
        task = self.tasks.pop(key, None)
        self.sources.pop(key, None)
        if task is None:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async def load(self) -> None:
        """启动时调用：把所有 enabled 的源跑起来。"""
        async with self._lock:
            for row in await self._rows():
                if row.enabled:
                    await self._start(row)

    async def sync(self, key: str) -> None:
        """让单个源的任务状态对齐到数据库当前配置。

        采用「先停后起」而不是比对差异：源数量是个位数，重建成本可忽略，
        但能保证任何一处配置改动都不会被漏掉。

        Args:
            key: 源键。
        """
        async with self._lock:
            await self._stop(key)
            async with self.sessions() as session:
                row = await session.get(Source, key)
            if row is not None and row.enabled:
                await self._start(row)

    async def reload(self) -> None:
        """全量重建（新增或删除源后调用）。"""
        async with self._lock:
            for key in list(self.tasks):
                await self._stop(key)
            for row in await self._rows():
                if row.enabled:
                    await self._start(row)

    async def shutdown(self) -> None:
        """停止全部采集协程。"""
        async with self._lock:
            for key in list(self.tasks):
                await self._stop(key)


__all__ = ["SourceManager"]
