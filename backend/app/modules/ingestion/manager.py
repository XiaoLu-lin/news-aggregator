"""源的运行时管理：按数据库里的配置动态起停采集协程。

改造前：main.py 里一次性 create_task 六个写死的源，改配置必须重启容器。
改造后：配置即事实。新增源、停用源、调间隔，都只动 sources 表，
       然后让 manager 把对应协程重建一次，进程不重启、SSE 连接不断。

按用户隔离后：每个用户有自己的 sources 行，但 news 表全局只有一份。
采集按原始源键去重，RSS 旧键和新键另按相同订阅地址归并。
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from . import registry
from .adapters.base import BaseSource
from .models import Source
from .scheduler import run_source

logger = logging.getLogger(__name__)


def _raw_key(source_id: str) -> str:
    """从带用户前缀的主键里取原始源键。"""
    if source_id.startswith("rss:"):
        return source_id
    return source_id.split(":", 1)[1] if ":" in source_id else source_id


class SourceManager:
    """维护「原始源键 -> 采集协程」的映射，并让它与 sources 表保持一致。"""

    def __init__(
        self,
        client: httpx.AsyncClient,
        hub: Any,
        session_factory: async_sessionmaker,
        notifier: Any = None,
    ) -> None:
        self.client = client
        self.hub = hub
        self.sessions = session_factory
        self.notifier = notifier
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.sources: dict[str, BaseSource] = {}
        self._lock = asyncio.Lock()

    @property
    def running(self) -> list[str]:
        """当前正在采集的原始源键。"""
        return sorted(self.tasks)

    @property
    def running_keys(self) -> set[str]:
        return {alias for source in self.sources.values() for alias in source.aliases}

    async def _groups(self) -> dict[str, list[Source]]:
        async with self.sessions() as session:
            rows = list(await session.scalars(select(Source).order_by(Source.sort, Source.id)))
        return registry.group_source_rows(rows)

    async def _start(self, key: str, group: list[Source]) -> None:
        """同一 RSS 地址只启动一次，从启用的配置里选取实际采集参数。"""
        row = next((row for row in group if row.enabled), None)
        if row is None:
            return
        aliases = frozenset(registry.source_key(row) for row in group)
        if key in self.tasks:
            self.sources[key].aliases = aliases
            return
        try:
            source = registry.build(row)
        except RuntimeError as exc:  # 配置指向了没注册的类型
            logger.warning("[%s] 建源失败：%s", row.id, exc)
            return
        source.key = key
        source.aliases = aliases
        self.sources[key] = source
        self.tasks[key] = asyncio.create_task(
            run_source(source, self.client, self.hub, self.sessions, self.notifier),
            name=f"src-{key}",
        )
        logger.info("[%s] 采集已启动，间隔 %.0fs", row.name, source.interval)

    async def _stop(self, raw: str) -> None:
        """停掉一个源的协程并等它真正退出。"""
        task = self.tasks.pop(raw, None)
        self.sources.pop(raw, None)
        if task is None:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    async def load(self) -> None:
        """启动时调用：把所有 enabled 的源跑起来。"""
        await self.ensure_all()

    async def ensure_all(self) -> None:
        """补齐所有 enabled 源的采集协程，已在跑的一律不动。

        供「运行中补种源」的场景调用（新用户注册、老账号登录自愈）：
        seed_builtin 只写 sources 表，不会通知 manager。这里把缺失的协程补上。
        _start() 对已存在的键直接返回，因此不会 cancel 其他用户正在跑的源，
        也不会让刚抓完的源被重复抓一次。
        """
        async with self._lock:
            for key, group in (await self._groups()).items():
                aliases = {registry.source_key(row) for row in group}
                for old in aliases.intersection(self.tasks) - {key}:
                    await self._stop(old)
                await self._start(key, group)

    async def sync(self, key: str) -> None:
        """让单个源的任务状态对齐到数据库当前配置。

        传进来的可能是带用户前缀的主键；转成原始键后再对齐。
        只要还有任一用户启用这个源，就保持采集。

        Args:
            key: 源主键或原始源键。
        """
        raw = _raw_key(key)
        async with self._lock:
            previous_keys = {raw}
            for key, source in self.sources.items():
                if raw in source.aliases:
                    previous_keys.add(key)
                    previous_keys.update(source.aliases)
            groups = await self._groups()
            for key, group in groups.items():
                aliases = {registry.source_key(row) for row in group}
                if previous_keys.intersection(aliases):
                    for old in (aliases | previous_keys).intersection(self.tasks):
                        await self._stop(old)
                    await self._start(key, group)
                    return
            for key, source in list(self.sources.items()):
                if raw in source.aliases:
                    await self._stop(key)

    async def reload(self) -> None:
        """全量重建（新增或删除源后调用）。"""
        async with self._lock:
            for key in list(self.tasks):
                await self._stop(key)
            for key, group in (await self._groups()).items():
                await self._start(key, group)

    async def shutdown(self) -> None:
        """停止全部采集协程。"""
        async with self._lock:
            for key in list(self.tasks):
                await self._stop(key)


__all__ = ["SourceManager"]
