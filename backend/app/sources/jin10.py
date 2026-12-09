"""金十数据 7×24 电报（flash）。

接口要点（2026-12 实测）：
- 必须**同时**带 x-app-id / x-version / Referer，缺任何一个都返回 502。
  这是它的弱风控，不是网络故障，别误判成源站挂掉。
- 正文可能包着 <b> 等 HTML 标签（用来标涨跌），入库前必须剥掉，
  否则前端会把标签当字面量显示出来。
- 分页参数是 max_time，且返回结果**包含边界那条**，靠 news 表
  「源:id」主键的幂等写入天然去重，不需要在适配器里做。
- remark 里挂的行情需要登录态（返回「请升级APP后查看」），只取正文。
- 电报没有独立详情页（flash.jin10.com 是 SPA 壳），url 只能留空。
"""
from __future__ import annotations

import re
from typing import Any

import httpx

from .base import BaseSource, RawNews
from .eastmoney import parse_cst

API = "https://flash-api.jin10.com/get_flash_list"

#: 三件套缺一不可，少一个直接 502
HEADERS: dict[str, str] = {
    "x-app-id": "bVBF4FyRTn5NJF5n",
    "x-version": "1.0.0",
    "Referer": "https://flash.jin10.com/",
}

#: 金十用 <b> 标涨跌、<br> 换行，剥标签但保留文字
_TAG_RE = re.compile(r"<[^>]+>")


def clean_content(raw: str) -> str:
    """去掉正文里的 HTML 标签。

    Args:
        raw: 源站返回的 content，可能含 <b> / <br> 等标签。

    Returns:
        去标签后的纯文本；空输入返回空串。
    """
    return _TAG_RE.sub("", raw or "").strip()


class Jin10Source(BaseSource):
    """金十数据电报源。

    电报是高频源，速度在同类里属第一梯队，所以默认 25 秒一轮；
    但别低于 20 秒，否则容易撞风控。
    """

    key = "jin10"
    name = "金十数据"
    interval = 25.0
    min_interval = 20.0

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取最新一页电报。

        Args:
            client: 共享的异步 HTTP 客户端（已带浏览器 UA）。

        Returns:
            标准化条目，按源站顺序（新到旧）。

        Raises:
            httpx.HTTPError: 网络异常或非 2xx（含缺少三件套头时的 502）。
            RuntimeError: 响应里的 status 不是 200。
        """
        resp = await client.get(
            API,
            params={"channel": "-8200", "vip": "1"},
            headers=HEADERS,
        )
        resp.raise_for_status()

        payload: dict[str, Any] = resp.json()
        if payload.get("status") != 200:
            detail = f" {payload.get('message')}" if payload.get("message") else ""
            raise RuntimeError(f"金十 status={payload.get('status')}{detail}")

        out: list[RawNews] = []
        for row in payload.get("data") or []:
            ident = str(row.get("id") or "").strip()
            if not ident:
                continue
            body = clean_content((row.get("data") or {}).get("content") or "")
            if not body:
                continue
            out.append(
                RawNews(
                    raw_id=ident,
                    # 电报没有独立标题，正文自带【标题】壳，交给前端按既有规则剥
                    title="",
                    content=body,
                    ctime=parse_cst(str(row.get("time") or "")),
                    important=bool(row.get("important")),
                    tags=[],
                    reading=0,
                    url=None,
                )
            )
        return out
