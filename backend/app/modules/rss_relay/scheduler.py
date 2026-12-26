"""RSS 转发模块独立调度，运行中读配置并更新机器人。"""
from __future__ import annotations

import asyncio
import logging
import time

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from ...core.exception import BadRequestError
from ...infra.hub import Hub
from .delivery import RelayDeliveryWorker
from .feed import fetch_feed
from .models import RelaySource
from .service import WRITE_LOCK, purge_entries, record_items

logger = logging.getLogger(__name__)


class RelayScheduler:
    def __init__(self, client: httpx.AsyncClient, hub: Hub, sessions: async_sessionmaker) -> None:
        self.hub = hub
        self.sessions = sessions
        self.delivery = RelayDeliveryWorker(client, sessions)
        self.next_poll: dict[str, tuple[str, int, float]] = {}
        self.running: dict[str, asyncio.Task[None]] = {}
        self.slots = asyncio.Semaphore(4)

    async def _poll(self, ident: str, url: str) -> None:
        try:
            async with self.slots:
                items = await fetch_feed(url)
            error = ""
        except BadRequestError as exc:
            items, error = [], str(exc)
        try:
            async with WRITE_LOCK, self.sessions() as session:
                src = await session.get(RelaySource, ident)
                if not src or src.url != url or not src.enabled:
                    return
                if error:
                    src.last_error = error[:160]
                    await session.commit()
                    return
                rows = await record_items(session, src, items, int(time.time()))
                if src.show_on_home:
                    for row in rows:
                        self.hub.broadcast(row, public=True)
        except Exception:
            logger.exception("RSS 转发采集处理失败 source=%s", ident)

    async def run(self) -> None:
        clean_at = 0.0
        delivery_task = asyncio.create_task(self.delivery.run(), name="rss-relay-delivery")
        try:
            while True:
                try:
                    now = time.monotonic()
                    async with self.sessions() as session:
                        sources = (await session.scalars(select(RelaySource).where(RelaySource.enabled.is_(True)))).all()
                    self.running = {key: task for key, task in self.running.items() if not task.done()}
                    active_ids = {src.id for src in sources}
                    self.next_poll = {key: due for key, due in self.next_poll.items() if key in active_ids}
                    for src in sources:
                        url, interval, due = self.next_poll.get(src.id, ("", 0, 0))
                        if src.id not in self.running and (src.url != url or src.interval != interval or now >= due):
                            self.next_poll[src.id] = (src.url, src.interval, now + src.interval)
                            self.running[src.id] = asyncio.create_task(self._poll(src.id, src.url))
                    if now >= clean_at:
                        async with WRITE_LOCK, self.sessions() as session:
                            await purge_entries(session, int(time.time()))
                        clean_at = now + 3600
                except Exception:
                    logger.exception("RSS 转发调度失败")
                await asyncio.sleep(5)
        finally:
            for task in self.running.values():
                task.cancel()
            await asyncio.gather(*self.running.values(), return_exceptions=True)
            delivery_task.cancel()
            await asyncio.gather(delivery_task, return_exceptions=True)
