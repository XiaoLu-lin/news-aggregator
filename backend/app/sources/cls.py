"""财联社电报。

接口是逆向私有接口：sign = md5(sha1(按 key 字母序拼好的 query))。
2026-12 实测：/nodeapi/telegraphList 已下线，现行 /api/cache?name=telegraph 可用。
该接口不支持 last_time 翻页，固定返回最新 20 条，靠 id 去重即可。
"""
from __future__ import annotations

import hashlib

import httpx

from .base import BaseSource, RawNews


class ClsSource(BaseSource):
    """财联社电报源。"""

    key = "cls"
    name = "财联社"
    interval = 12.0
    #: 财联社扛得住，但仍不许低于 10 秒
    min_interval = 10.0

    API = "https://www.cls.cn/api/cache"
    QUERY = "app=CailianpressWeb&name=telegraph&os=web&sv=8.7.9"

    @staticmethod
    def _sign(query: str) -> str:
        sha1_hex = hashlib.sha1(query.encode("utf-8")).hexdigest()
        return hashlib.md5(sha1_hex.encode("utf-8")).hexdigest()

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取财联社最新电报。"""
        query = self.QUERY
        resp = await client.get(
            f"{self.API}?{query}&sign={self._sign(query)}",
            headers={"Referer": "https://www.cls.cn/telegraph"},
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("errno") != 0:
            raise RuntimeError(f"财联社 errno={payload.get('errno')}")

        out: list[RawNews] = []
        for row in (payload.get("data") or {}).get("roll_data") or []:
            tags = [
                s.get("subject_name")
                for s in (row.get("subjects") or [])
                if s.get("subject_name")
            ]
            # 电报底下那排「格尔软件 +10.02%」就是 stock_list，不取的话
            # 页面上会比财联社官网少一整块行情信息
            stocks: list[dict[str, object]] = []
            for stock in row.get("stock_list") or []:
                # 注意：rise_range_has_null 不是「是否为空」的布尔标志，
                # 它自身的值就是涨跌幅的小数形式（0.0396 对应 3.96%）。
                # 用它做过滤会把几乎所有个股都丢掉，只能以 RiseRange 为准。
                change = stock.get("RiseRange")
                if change is None:
                    continue
                try:
                    change = round(float(change), 2)
                except (TypeError, ValueError):
                    continue
                stocks.append(
                    {
                        "name": stock.get("name") or "",
                        "code": stock.get("StockID") or "",
                        "change": change,
                    }
                )

            out.append(
                RawNews(
                    raw_id=str(row.get("id")),
                    title=row.get("title") or "",
                    content=row.get("content") or row.get("brief") or "",
                    ctime=int(row.get("ctime") or 0),
                    important=row.get("level") in ("A", "B"),
                    tags=tags[:4],
                    reading=int(row.get("reading_num") or 0),
                    url=f"https://www.cls.cn/detail/{row.get('id')}",
                    stocks=stocks[:8],
                )
            )
        return out
