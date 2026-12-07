"""东方财富 7×24 快讯。

接口返回 showTime 为北京时间字符串，需显式按 +08:00 解析，
否则容器默认 UTC 时区会导致时间偏移 8 小时。
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import httpx

from .base import BaseSource, RawNews

CST = timezone(timedelta(hours=8))


def parse_cst(text: str) -> int:
    """把「2026-12-06 23:56:24」按北京时间转成 unix 秒。"""
    try:
        dt = datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=CST)
        return int(dt.timestamp())
    except (ValueError, TypeError):
        return int(time.time())


class EastMoneySource(BaseSource):
    """东方财富快讯源。"""

    key = "eastmoney"
    name = "东方财富"
    interval = 25.0

    API = "https://np-listapi.eastmoney.com/comm/web/getFastNewsList"

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取东财最新快讯。"""
        resp = await client.get(
            self.API,
            params={
                "client": "web",
                "biz": "web_724",
                "fastColumn": "102",
                "sortEnd": "",
                "pageSize": "30",
                "req_trace": str(int(time.time() * 1000)),
            },
            headers={"Referer": "https://kuaixun.eastmoney.com/"},
        )
        resp.raise_for_status()
        payload = resp.json()
        if str(payload.get("code")) != "1":
            raise RuntimeError(f"东财 code={payload.get('code')}")

        out: list[RawNews] = []
        for row in (payload.get("data") or {}).get("fastNewsList") or []:
            summary = row.get("summary") or ""
            code = str(row.get("code") or "")
            out.append(
                RawNews(
                    raw_id=code,
                    title=row.get("title") or "",
                    content=summary,
                    ctime=parse_cst(row.get("showTime") or ""),
                    important=bool(row.get("titleColor")),
                    tags=[],
                    reading=0,
                    # 东财快讯详情页固定为 /a/{code}.html（kuaixun 域名下的 /{code}.html 是 404）
                    url=f"https://finance.eastmoney.com/a/{code}.html" if code else None,
                )
            )
        return out
