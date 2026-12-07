"""同花顺快讯。

ctime 为字符串秒；color == "1" 表示加红（重要）。
"""
from __future__ import annotations

import time

import httpx

from .base import BaseSource, RawNews


class ThsSource(BaseSource):
    """同花顺快讯源。"""

    key = "ths"
    name = "同花顺"
    interval = 30.0
    #: 同花顺对高频请求敏感，间隔不许低于 20 秒
    min_interval = 20.0

    API = "https://news.10jqka.com.cn/tapp/news/push/stock/"

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取同花顺最新快讯。"""
        resp = await client.get(
            self.API,
            params={"page": "1", "tag": "", "track": "website", "pagesize": "30"},
            headers={"Referer": "https://news.10jqka.com.cn/"},
        )
        resp.raise_for_status()
        payload = resp.json()
        if str(payload.get("code")) != "200":
            raise RuntimeError(f"同花顺 code={payload.get('code')}")

        out: list[RawNews] = []
        for row in (payload.get("data") or {}).get("list") or []:
            try:
                ctime = int(row.get("ctime") or row.get("rtime") or 0)
            except (TypeError, ValueError):
                ctime = int(time.time())
            tags = [t.get("name") for t in (row.get("tags") or []) if t.get("name")]
            out.append(
                RawNews(
                    raw_id=str(row.get("id")),
                    title=row.get("title") or "",
                    content=row.get("digest") or row.get("short") or "",
                    ctime=ctime,
                    important=str(row.get("color")) == "1",
                    tags=tags[:4],
                    reading=0,
                    url=row.get("url") or None,
                )
            )
        return out
