"""新浪财经 7×24。

接口无独立标题字段，取 rich_text 前 60 字当标题。
create_time 为北京时间字符串。
"""
from __future__ import annotations

import httpx

from ..dedup import preview_len
from .base import BaseSource, RawNews
from .eastmoney import parse_cst


class SinaSource(BaseSource):
    """新浪财经快讯源。"""

    key = "sina"
    name = "新浪财经"
    interval = 30.0

    API = "https://zhibo.sina.com.cn/api/zhibo/feed"

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取新浪最新快讯。"""
        resp = await client.get(
            self.API,
            params={
                "page": "1",
                "page_size": "30",
                "zhibo_id": "152",
                "tag_id": "0",
                "dire": "f",
                "dpc": "1",
            },
            headers={"Referer": "https://finance.sina.com.cn/"},
        )
        resp.raise_for_status()
        payload = resp.json()
        feed = (((payload.get("result") or {}).get("data") or {}).get("feed")) or {}

        out: list[RawNews] = []
        for row in feed.get("list") or []:
            text = (row.get("rich_text") or "").strip()
            if not text:
                continue
            tags = [t.get("name") for t in (row.get("tag") or []) if t.get("name")]
            out.append(
                RawNews(
                    raw_id=str(row.get("id")),
                    title=preview_len(text, 56),
                    content=text,
                    ctime=parse_cst(row.get("create_time") or ""),
                    important=bool(row.get("top_value")),
                    tags=tags[:4],
                    reading=int(row.get("like_nums") or 0),
                    url=row.get("docurl") or None,
                )
            )
        return out
