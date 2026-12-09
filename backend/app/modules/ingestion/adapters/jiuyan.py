"""韭研公社 · 最新发布（页面上叫「韭研社」）。

它没有可直接调用的公开 JSON 接口（web API 全部要 token+timestamp 签名，
「异动」还要登录态）。但 `/study_publish` 这个页面的 SSR 结果里，
`window.__NUXT__` 已经带上了完整列表，免登录可取。

难点是那段数据是「函数式序列化」：
    window.__NUXT__=(function(a,b,c,...){...return {...}})(...参数)
形如 IIFE，不是 JSON，正则取不出来，必须真正执行一次 JavaScript。

这里用 quickjs（可嵌入的 JS 引擎）在进程内执行，代价约 0.01 秒，
不需要 Node、也不需要浏览器。执行完把结果 JSON.stringify 出来再解析。
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

import httpx

from .base import BaseSource, RawNews

_NUXT = re.compile(r"window\.__NUXT__\s*=\s*", re.S)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
BJT = timezone(timedelta(hours=8))


def _clean(raw: str) -> str:
    """去掉正文里的 HTML 标签并压缩空白。"""
    if not raw:
        return ""
    return _WS.sub(" ", _TAG.sub(" ", raw)).strip()


def _to_ts(value: str) -> int:
    """把 "2026-12-07 10:48:03" 这种北京时间字符串转成 unix 秒。"""
    try:
        return int(datetime.strptime(value.strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=BJT).timestamp())
    except (AttributeError, ValueError):
        return 0


class JiuyanSource(BaseSource):
    """韭研公社「最新发布」流。"""

    key = "jiuyan"
    name = "韭研社"
    type = "jiuyan"
    #: 站点 SSR 偶尔要几十秒，间隔给宽一点，也算礼貌限速
    interval = 90.0
    min_interval = 60.0

    PAGE = "https://www.jiuyangongshe.com/study_publish"
    DETAIL = "https://www.jiuyangongshe.com/a/{}"

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """抓「最新发布」页并还原内嵌数据。"""
        resp = await client.get(
            self.PAGE,
            headers={"Referer": "https://www.jiuyangongshe.com/"},
            # 共享客户端默认 15 秒，这个站 SSR 慢的时候会超
            timeout=httpx.Timeout(45.0, connect=10.0),
        )
        resp.raise_for_status()
        return self._parse(resp.text)

    def _parse(self, html: str) -> list[RawNews]:
        """执行页内 __NUXT__ 表达式，取出列表。"""
        match = _NUXT.search(html)
        if not match:
            raise RuntimeError("页面里没有 __NUXT__，站点结构可能改版了")

        end = html.find("</script>", match.start())
        if end < 0:
            raise RuntimeError("__NUXT__ 脚本块没有闭合")
        segment = html[match.start():end].rstrip().rstrip(";")

        try:
            # 延迟导入：quickjs 是 C 扩展，某些平台装不上或加载失败时，
            # 只让这一个源失效，不至于整个应用起不来
            import quickjs

            ctx = quickjs.Context()
            raw = ctx.eval(
                "var window={};var document={};"
                + segment
                + ";JSON.stringify(window.__NUXT__.data[0].list)"
            )
            rows = json.loads(raw)
        except ImportError as exc:
            raise RuntimeError("缺少 quickjs，无法解析韭研社页面（需 pip/uv 安装）") from exc
        except Exception as exc:  # noqa: BLE001 - 站点改版会落到这里
            raise RuntimeError(f"还原 __NUXT__ 失败：{exc}") from exc

        if not isinstance(rows, list):
            raise RuntimeError("__NUXT__ 里没有 data[0].list")

        out: list[RawNews] = []
        for row in rows:
            # 置顶帖是公社会员招募那种长期挂着的，别混进快讯流
            if row.get("is_top"):
                continue
            article_id = row.get("article_id")
            title = (row.get("title") or "").strip()
            if not article_id or not title:
                continue

            out.append(
                RawNews(
                    raw_id=str(article_id),
                    title=title[:300],
                    content=_clean(row.get("content") or ""),
                    ctime=_to_ts(row.get("create_time") or ""),
                    important=False,
                    tags=[],
                    reading=0,
                    url=self.DETAIL.format(article_id),
                )
            )
        return out
