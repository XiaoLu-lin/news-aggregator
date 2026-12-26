"""通用 RSS / Atom 订阅源适配器。

这是「用户自己加源」的落地通道：不用为每个源写代码，只要填一个订阅地址。
RSS 2.0 与 Atom 1.0 两种格式都在这里统一成 RawNews。

设计要点：
    1. 用标准库 xml.etree 解析，不引第三方依赖。
    2. 先剥掉全部命名空间再取值，这样 <dc:date>、<content:encoded>、
       Atom 的默认命名空间都能用同一套 find() 处理。
    3. 编码不信任响应头：先看 XML 声明里的 encoding，再回退 utf-8。
"""
from __future__ import annotations

import email.utils
import hashlib
import html as htmllib
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import httpx

from .base import BaseSource, RawNews

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_XML_ENC = re.compile(rb"""encoding=["']([\w.-]+)["']""")

ACCEPT = (
    "application/rss+xml, application/atom+xml, application/xml, "
    "text/xml;q=0.9, */*;q=0.8"
)


def _strip_tags(raw: str) -> str:
    """去掉 HTML 标签并压缩空白，HTML 实体一并还原。"""
    if not raw:
        return ""
    text = _TAG.sub(" ", raw)
    text = htmllib.unescape(text)
    return _WS.sub(" ", text).strip()


def _localise(elem: ET.Element) -> ET.Element:
    """把 {namespace}tag 形式的标签名统一削成裸 tag。"""
    for el in elem.iter():
        if isinstance(el.tag, str) and el.tag.startswith("{"):
            el.tag = el.tag.split("}", 1)[1]
    return elem


def _child_text(item: ET.Element, *names: str) -> str:
    """按给定顺序取第一个非空子元素文本。"""
    for name in names:
        el = item.find(name)
        if el is not None:
            value = (el.text or "").strip()
            if value:
                return value
    return ""


def _item_link(item: ET.Element) -> str:
    """取条目链接：兼容 RSS 的 <link>文本</link> 与 Atom 的 <link href=""/>。"""
    for el in item.findall("link"):
        href = (el.get("href") or "").strip()
        if href and el.get("rel") in (None, "alternate"):
            return href
        text = (el.text or "").strip()
        if text:
            return text
    return ""


def _parse_time(value: str) -> int:
    """把 RFC822（RSS pubDate）或 ISO8601（Atom updated）转成 unix 秒。"""
    value = (value or "").strip()
    if not value:
        return 0
    try:
        dt = email.utils.parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except (TypeError, ValueError):
        pass
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except ValueError:
        return 0


def _decode(resp: httpx.Response) -> str:
    """按 XML 声明优先、响应头次之、utf-8 兜底的方式解码订阅内容。"""
    raw = resp.content
    declared = _XML_ENC.search(raw[:300])
    candidates = []
    if declared:
        candidates.append(declared.group(1).decode("ascii", "ignore"))
    if resp.charset_encoding:
        candidates.append(resp.charset_encoding)
    candidates.extend(["utf-8", "gb18030"])

    for enc in candidates:
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", "replace")


class RssSource(BaseSource):
    """通用的 RSS / Atom 订阅源。

    config 需要形如 {"url": "https://example.com/feed.xml"}。
    """

    type = "rss"
    interval = 10
    min_interval = 10

    async def fetch(self, client: httpx.AsyncClient) -> list[RawNews]:
        """拉取并解析一次订阅内容。"""
        url = str((self.config or {}).get("url") or "").strip()
        if not url:
            raise RuntimeError("RSS 源缺少 url 配置")

        resp = await client.get(url, headers={"Accept": ACCEPT})
        resp.raise_for_status()
        return self._parse(_decode(resp))

    def _parse(self, text: str, *, stable_undated: bool = False) -> list[RawNews]:
        """把订阅 XML 解析成标准化条目。"""
        text = text.lstrip("\ufeff \t\r\n")
        try:
            root = _localise(ET.fromstring(text))
        except ET.ParseError as exc:
            raise RuntimeError(f"订阅内容不是合法 XML：{exc}") from exc

        items = root.findall(".//item") or root.findall(".//entry")
        if not items:
            raise RuntimeError("订阅内容里没有 item/entry，可能不是订阅源")

        now = int(time.time())
        out: list[RawNews] = []
        for item in items[:60]:
            title = _strip_tags(_child_text(item, "title"))
            body = _strip_tags(
                _child_text(item, "encoded", "content", "description", "summary")
            )
            link = _item_link(item)
            published = _parse_time(
                _child_text(item, "pubDate", "date", "published", "updated")
            )
            ctime = published or now

            if not title and body:
                title = body[:40]
            if not title and not body:
                continue

            identity_time = published if stable_undated else ctime
            raw_id = (
                _child_text(item, "guid", "id")
                or link
                or hashlib.md5(f"{title}{identity_time}".encode()).hexdigest()[:16]
            )

            out.append(
                RawNews(
                    raw_id=str(raw_id)[:200],
                    title=title[:300],
                    content=body,
                    ctime=ctime,
                    important=False,
                    tags=[],
                    reading=0,
                    url=link or None,
                )
            )
        return out
