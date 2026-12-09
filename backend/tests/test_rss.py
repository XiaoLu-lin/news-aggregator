"""RSS / Atom 解析。

这个适配器是「用户自己加源」的唯一通道，它的失败模式特别隐蔽：
解析不出来时不会抛异常，只是那个源永远 0 条，界面上看着「状态正常」。
所以每种格式都要有样本钉住。
"""
from __future__ import annotations

import time

import httpx
import pytest

from app.modules.ingestion.adapters.rss import RssSource, _decode

RSS_20 = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>示例</title>
  <item>
    <title>央行开展逆回购操作</title>
    <link>https://example.com/a/1</link>
    <description>&lt;p&gt;为维护流动性合理充裕&lt;/p&gt;</description>
    <pubDate>Mon, 07 Dec 2026 10:30:00 +0800</pubDate>
    <guid>post-1</guid>
  </item>
  <item>
    <title>第二条</title>
    <link>https://example.com/a/2</link>
    <description>正文</description>
    <pubDate>Mon, 07 Dec 2026 10:20:00 +0800</pubDate>
  </item>
</channel></rss>
"""

ATOM_10 = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>示例 Atom</title>
  <entry>
    <title>美联储维持利率不变</title>
    <link rel="alternate" href="https://example.com/atom/1"/>
    <summary>FOMC 会议决定</summary>
    <updated>2026-12-07T02:30:00Z</updated>
    <id>urn:atom:1</id>
  </entry>
</feed>
"""

NO_DATE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item><title>没有时间的条目</title><description>正文</description></item>
</channel></rss>
"""

NOT_A_FEED = "<html><body><h1>这是网页不是订阅源</h1></body></html>"


def make_source(url: str = "https://example.com/feed.xml") -> RssSource:
    """构造一个绑定了配置的适配器实例。"""
    source = RssSource()
    source.bind(key="rss:test", name="测试", interval=120.0, config={"url": url})
    return source


def test_rss_20_fields() -> None:
    """RSS 2.0：标题、链接、正文、时间、guid 都要取到。"""
    items = make_source()._parse(RSS_20)
    assert len(items) == 2

    first = items[0]
    assert first.title == "央行开展逆回购操作"
    assert first.url == "https://example.com/a/1"
    assert first.raw_id == "post-1"
    # description 里的 HTML 要剥掉
    assert first.content == "为维护流动性合理充裕"
    # RFC822 时间要能解析成正确的时间戳
    assert first.ctime == 1796610600


def test_atom_fields() -> None:
    """Atom：link 在 href 属性上，时间在 updated，不能漏。"""
    items = make_source()._parse(ATOM_10)
    assert len(items) == 1
    item = items[0]
    assert item.title == "美联储维持利率不变"
    assert item.url == "https://example.com/atom/1"
    assert item.raw_id == "urn:atom:1"
    assert item.content == "FOMC 会议决定"
    # 02:30Z 与 RSS 样本里的 10:30+0800 是同一瞬间，时间戳必然相同
    assert item.ctime == 1796610600


def test_missing_date_falls_back_to_now() -> None:
    """没有发布时间时用当前时刻兜底，否则会永远沉在列表底部。"""
    before = int(time.time())
    items = make_source()._parse(NO_DATE)
    assert len(items) == 1
    assert items[0].ctime >= before


def test_non_feed_raises() -> None:
    """普通网页要明确报错，而不是静默返回空列表。"""
    with pytest.raises(RuntimeError, match="item/entry"):
        make_source()._parse(NOT_A_FEED)


def test_malformed_xml_raises() -> None:
    """坏 XML 要报错，提示可能是地址填错。"""
    with pytest.raises(RuntimeError, match="合法 XML"):
        make_source()._parse("<rss><channel><item>")


def test_missing_url_config_raises() -> None:
    """没配 url 时给出明确原因。"""
    source = RssSource()
    source.bind(key="rss:x", name="x", interval=120.0, config={})
    import asyncio

    with pytest.raises(RuntimeError, match="缺少 url"):
        asyncio.run(source.fetch(httpx.AsyncClient()))


def test_decode_gbk_feed() -> None:
    """声明 GBK 的中文源也能正确解码，否则标题全是乱码。"""
    raw = """<?xml version="1.0" encoding="GBK"?>
<rss version="2.0"><channel><item><title>沪指收涨</title></item></channel></rss>""".encode("gbk")
    response = httpx.Response(200, content=raw)
    assert "沪指收涨" in _decode(response)


def test_decode_ignores_wrong_header() -> None:
    """响应头谎报编码时，以 XML 声明为准。"""
    raw = """<?xml version="1.0" encoding="GBK"?>
<rss><channel><item><title>深成指</title></item></channel></rss>""".encode("gbk")
    response = httpx.Response(
        200, content=raw, headers={"content-type": "text/xml; charset=utf-8"}
    )
    assert "深成指" in _decode(response)
