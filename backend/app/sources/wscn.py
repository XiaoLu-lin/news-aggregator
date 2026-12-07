"""华尔街见闻 7×24。

正文 content_text 已去 HTML；score >= 2 视为重要（见闻自带的重要度打分）。
"""
from __future__ import annotations

import httpx

from .base import BaseSource, RawNews


class WscnSource(BaseSource):
    """华尔街见闻快讯源。"""

    key = "wscn"
    name = "华尔街见闻"
    interval = 30.0

    API = "https://api-one-wscn.awtmt.com/apiv1/content/lives"

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取见闻最新快讯。"""
        resp = await client.get(
            self.API,
            params={"channel": "global-channel", "limit": "30"},
            headers={"Referer": "https://wallstreetcn.com/live/global"},
        )
        resp.raise_for_status()
        payload = resp.json()
        if str(payload.get("code")) != "20000":
            raise RuntimeError(f"见闻 code={payload.get('code')}")

        out: list[RawNews] = []
        for row in (payload.get("data") or {}).get("items") or []:
            text = row.get("content_text") or ""
            if not text:
                continue
            tags = [t.get("name") if isinstance(t, dict) else str(t) for t in (row.get("tags") or [])]
            out.append(
                RawNews(
                    raw_id=str(row.get("id")),
                    title=row.get("title") or row.get("highlight_title") or "",
                    content=text,
                    ctime=int(row.get("display_time") or 0),
                    important=int(row.get("score") or 0) >= 2,
                    tags=[t for t in tags if t][:4],
                    reading=0,
                    url=row.get("uri") or None,
                )
            )
        return out
