"""News 记录到前端响应形状的转换。

放在 news 域而不是 common：它描述的是 News 这一业务对象怎么出站，
采集侧（广播新条目）只是消费者，不该反过来拥有它。
"""
from __future__ import annotations

import json
from typing import Any

from .models import News


def to_dict(record: News, verified: int = 1) -> dict[str, Any]:
    """ORM 记录转前端需要的字典。

    Args:
        record: 快讯记录。
        verified: 该条已由多少个不同源报道（用于前端「N 家报道」）。

    Returns:
        可直接 JSON 序列化的字典。
    """
    try:
        tags = json.loads(record.tags or "[]")
    except json.JSONDecodeError:
        tags = []
    try:
        stocks = json.loads(record.stocks or "[]")
    except json.JSONDecodeError:
        stocks = []
    return {
        "id": record.id,
        "source": record.source,
        "source_name": record.source_name,
        "title": record.title,
        "content": record.content,
        "ctime": record.ctime,
        "important": record.important,
        "tags": tags,
        "reading": record.reading,
        "url": record.url,
        "stocks": stocks,
        "verified": verified,
    }


__all__ = ["to_dict"]
