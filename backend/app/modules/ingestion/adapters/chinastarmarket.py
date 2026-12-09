"""科创板日报（截图里叫「科创日报」）。

站点 www.chinastarmarket.cn 是 Next.js 渲染，首屏数据直接内嵌在
<script id="__NEXT_DATA__"> 里，不需要调任何私有接口、也没有签名。
原先记的 chinaipo.com 已经 NXDOMAIN，不是同一个站。
"""
from __future__ import annotations

import json
import re

import httpx

from .base import BaseSource, RawNews

_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


class ChinastarmarketSource(BaseSource):
    """科创板日报快讯源。"""

    key = "chinastarmarket"
    name = "科创板日报"
    type = "chinastarmarket"
    interval = 45.0
    #: 站点是 SSR 页面，比接口重，别打太密
    min_interval = 30.0

    PAGE = "https://www.chinastarmarket.cn/"

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """抓首页并解析内嵌数据。"""
        resp = await client.get(self.PAGE, headers={"Referer": self.PAGE})
        resp.raise_for_status()
        return self._parse(resp.text)

    def _parse(self, html: str) -> list[RawNews]:
        """从 __NEXT_DATA__ 的 props.pageProps.data.depth_list 取条目。"""
        match = _NEXT_DATA.search(html)
        if not match:
            raise RuntimeError("页面里找不到 __NEXT_DATA__，站点结构可能改版了")

        try:
            payload = json.loads(match.group(1))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"__NEXT_DATA__ 不是合法 JSON：{exc}") from exc

        page = (payload.get("props") or {}).get("pageProps") or {}
        rows = (page.get("data") or {}).get("depth_list") or []
        if not rows:
            raise RuntimeError("depth_list 为空，可能被改成了懒加载")

        out: list[RawNews] = []
        for row in rows[:40]:
            news_id = row.get("id")
            title = (row.get("title") or "").strip()
            content = (row.get("brief") or "").strip()
            if not news_id or (not title and not content):
                continue

            tags: list[str] = []
            subject = row.get("subjectStib")
            if isinstance(subject, dict) and subject.get("name"):
                tags.append(str(subject["name"]))
            for tag in row.get("article_tag") or []:
                name = tag.get("name")
                # 「原创」这种是稿件属性不是话题，不进标签
                if name and name != "原创" and name not in tags:
                    tags.append(str(name))

            external = (row.get("external_link") or "").strip()
            out.append(
                RawNews(
                    raw_id=str(news_id),
                    title=title,
                    content=content,
                    ctime=int(row.get("ctime") or 0),
                    # 该站 level 全是 C，没有财联社那种加红标记
                    important=False,
                    tags=tags[:4],
                    reading=int(row.get("reading_num") or 0),
                    url=external or f"https://www.chinastarmarket.cn/detail/{news_id}",
                )
            )
        return out
