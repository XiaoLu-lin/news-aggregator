"""从持久化待发送表投递，每个目标串行发送。"""
from __future__ import annotations

import asyncio
import logging
import time

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from ..notification.feishu import FeishuNotifier
from .models import RelayBinding, RelayDelivery, RelayEntry, RelaySource, RelayTarget
from .service import WRITE_LOCK, item_dict

logger = logging.getLogger(__name__)


def due_query(now: int):
    return (
        select(RelayDelivery, RelayTarget, RelayEntry, RelaySource.name).select_from(RelayDelivery)
        .join(RelayTarget, RelayTarget.id == RelayDelivery.target_id)
        .join(RelayEntry, RelayEntry.id == RelayDelivery.entry_id)
        .join(RelaySource, RelaySource.id == RelayEntry.source_id)
        .join(RelayBinding, (RelayBinding.target_id == RelayDelivery.target_id)
              & (RelayBinding.source_id == RelayEntry.source_id))
        .where(
            RelayDelivery.next_attempt <= now, RelayTarget.enabled.is_(True), RelaySource.enabled.is_(True),
            RelayEntry.ctime >= now - RelaySource.retention_days * 86400,
        )
    )


class RelayDeliveryWorker:
    def __init__(self, client: httpx.AsyncClient, sessions: async_sessionmaker) -> None:
        self.client = client
        self.sessions = sessions
        self.senders: dict[str, FeishuNotifier] = {}
        self.tasks: dict[str, asyncio.Task[None]] = {}

    def cancel(self, target_id: str) -> None:
        task = self.tasks.get(target_id)
        if task is not None:
            task.cancel()

    async def drain(self, target_id: str) -> None:
        try:
            while True:
                async with self.sessions() as session:
                    job = (await session.execute(
                        due_query(int(time.time())).where(RelayDelivery.target_id == target_id)
                        .order_by(RelayDelivery.next_attempt, RelayEntry.ctime, RelayEntry.id).limit(1)
                    )).first()
                if job is None:
                    return
                delivery, target, entry, source_name = job
                sender = self.senders.get(target_id)
                if sender is None or sender.webhook != target.webhook:
                    sender = FeishuNotifier(target.webhook, target.secret, client=self.client)
                    self.senders[target_id] = sender
                else:
                    sender.secret = target.secret
                success, _ = await sender.deliver(item_dict(entry, source_name))
                await self._ack(delivery, target.webhook, success)
        except Exception:
            logger.exception("RSS 转发任务处理失败 target=%s", target_id)

    async def _ack(self, delivery: RelayDelivery, webhook: str, success: bool) -> None:
        async with WRITE_LOCK, self.sessions() as session:
            row = await session.get(RelayDelivery, (delivery.target_id, delivery.entry_id))
            target = await session.get(RelayTarget, delivery.target_id)
            if row is None or target is None or target.webhook != webhook:
                return
            now = int(time.time())
            target.last_sent = now
            target.last_send_ok = success
            if success:
                await session.delete(row)
            else:
                row.failures += 1
                row.next_attempt = now + min(15 * 2 ** min(row.failures - 1, 6), 900)
            await session.commit()

    async def run(self) -> None:
        try:
            while True:
                try:
                    async with self.sessions() as session:
                        targets = (await session.scalars(
                            due_query(int(time.time())).with_only_columns(RelayDelivery.target_id).distinct()
                        )).all()
                    self.tasks = {key: task for key, task in self.tasks.items() if not task.done()}
                    for key in targets:
                        if key not in self.tasks:
                            self.tasks[key] = asyncio.create_task(self.drain(key))
                except Exception:
                    logger.exception("RSS 转发待发送表检查失败")
                await asyncio.sleep(1)
        finally:
            for task in self.tasks.values():
                task.cancel()
            await asyncio.gather(*self.tasks.values(), return_exceptions=True)
