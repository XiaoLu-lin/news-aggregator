"""格隆汇 7×24 快讯。

无需签名，limit 上限 15；正文开头会带 contentPrefix（如「格隆汇12月7日｜」），需剥掉。
level >= 2 视为重要。
"""
from __future__ import annotations

import time

import httpx

from .base import BaseSource, RawNews


class GelonghuiSource(BaseSource):
    """格隆汇快讯源。"""

    key = "gelonghui"
    name = "格隆汇"
    interval = 40.0
    #: 格隆汇对高频请求敏感，间隔不许低于 20 秒
    min_interval = 20.0

    API = "https://www.gelonghui.com/api/live-channels/all/lives/v4"

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取格隆汇最新快讯。"""
        resp = await client.get(
            self.API,
            params={"category": "all", "limit": "15", "timestamp": str(int(time.time() * 1000))},
            headers={
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://www.gelonghui.com/live",
            },
        )
        resp.raise_for_status()
        payload = resp.json()

        out: list[RawNews] = []
        for row in payload.get("result") or []:
            content = (row.get("content") or "").strip()
            prefix = row.get("contentPrefix") or ""
            if prefix and content.startswith(prefix):
                content = content[len(prefix):].lstrip()
            title = row.get("title") or ""
            if not title and not content:
                continue
            count = row.get("count") or {}
            out.append(
                RawNews(
                    raw_id=str(row.get("id")),
                    title=title,
                    content=content,
                    ctime=int(row.get("createTimestamp") or time.time()),
                    important=int(row.get("level") or 0) >= 2,
                    tags=[],
                    reading=int(count.get("read") or 0),
                    url=row.get("route") or None,
                )
            )
        return out
