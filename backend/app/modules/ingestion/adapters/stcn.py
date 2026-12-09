"""证券时报 · 时报快讯（页面上标「人民财讯」）。

接口是明面上的 JSON：/article/list.html?type=kx。

关键点：必须带 `X-Requested-With: XMLHttpRequest`。
不带这个头，服务端会把这当成浏览器直接访问，返回整页 HTML 而不是 JSON——
这也是最初判断它「是个 JS 空壳」的原因。
"""
from __future__ import annotations

import httpx

from .base import BaseSource, RawNews


class StcnSource(BaseSource):
    """时报快讯源。"""

    key = "stcn"
    name = "时报快讯"
    type = "stcn"
    interval = 30.0
    min_interval = 20.0

    API = "https://www.stcn.com/article/list.html?type=kx"
    DETAIL = "https://www.stcn.com/article/detail/{}.html"

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取最新一页快讯。"""
        resp = await client.get(
            self.API,
            headers={
                "X-Requested-With": "XMLHttpRequest",
                "Referer": "https://www.stcn.com/article/list/kx.html",
                "Accept": "application/json, text/javascript, */*; q=0.01",
            },
        )
        resp.raise_for_status()

        try:
            payload = resp.json()
        except ValueError as exc:
            # 少了请求头就会走到这里：拿到的是一整页 HTML
            raise RuntimeError("返回的不是 JSON，大概率是缺少 X-Requested-With 头") from exc

        if payload.get("state") != 1:
            raise RuntimeError(f"接口返回 state={payload.get('state')} msg={payload.get('msg')}")

        out: list[RawNews] = []
        for row in payload.get("data") or []:
            news_id = row.get("id")
            if not news_id:
                continue

            tags: list[str] = []
            # tags 是「数组套数组」的结构，摊平后取名字
            for group in row.get("tags") or []:
                items = group if isinstance(group, list) else [group]
                for tag in items:
                    if isinstance(tag, dict):
                        name = tag.get("name") or tag.get("title")
                        if name and name not in tags:
                            tags.append(str(name))

            content = (row.get("content") or "").strip()
            title = (row.get("title") or "").strip()
            if not title and not content:
                continue

            out.append(
                RawNews(
                    raw_id=str(news_id),
                    title=title,
                    content=content,
                    ctime=int(row.get("show_time") or 0),
                    # isRed / red 是该站的「加红」标记
                    important=bool(row.get("isRed") or row.get("red")),
                    tags=tags[:4],
                    reading=0,
                    url=self.DETAIL.format(news_id),
                )
            )
        return out
