"""跨源去重与互证：正文指纹。

不同源报道同一事件时措辞高度接近，但都会带自己的前缀（如「财联社12月6日电，」
「格隆汇12月7日｜」）。先剥掉标题壳与前缀，再取有效字符做指纹，即可跨源比对。
"""
from __future__ import annotations

import hashlib
import re

_SOURCE_PREFIX = re.compile(
    r"^(财联社|格隆汇|金十数据|新浪财经|同花顺|东方财富|华尔街见闻|证券时报)"
    r"\s*\d{1,2}月\d{1,2}日\s*[电迅讯｜|：:]?"
)
_HEADER = re.compile(r"^【[^】]{0,80}】")
_PUNCT = re.compile(r"[\s\u3000·•，。！？、：；\"'“”‘’（）《》〈〉【】\[\]\-—…,.!?:;()|｜]+")

_FP_LEN = 48


def _clean(text: str) -> str:
    """去掉标题壳、源前缀与标点空白。"""
    s = text or ""
    s = _HEADER.sub("", s.strip())
    s = _SOURCE_PREFIX.sub("", s)
    return _PUNCT.sub("", s)


def fingerprint(title: str, content: str) -> str:
    """生成跨源可比的正文指纹。

    Args:
        title: 条目标题，可能为空。
        content: 条目正文。

    Returns:
        16 位十六进制指纹；正文与标题都为空时返回空串。
    """
    base = _clean(content) or _clean(title)
    if not base:
        return ""
    return hashlib.md5(base[:_FP_LEN].encode("utf-8")).hexdigest()[:16]


def preview_len(text: str, limit: int = 60) -> str:
    """从正文截一段当作无标题条目的标题。"""
    s = (text or "").strip().replace("\n", " ")
    return s[:limit] + ("…" if len(s) > limit else "")
