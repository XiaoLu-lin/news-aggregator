"""股票详情：断线侠同源聚合 + 腾讯行情批量补字段。

设计取舍：
- 抽屉里 6 个 Tab 的数据源各不相同，但都是只读；统一在 service 层聚合，
  前端只认一套契约，不直接碰源站。
- 腾讯行情是 GBK 编码的 `~` 分隔串，必须在服务端解码并取字段，
  浏览器直连会乱码且没有 CORS 保证。
- 全部按 key 做 TTL 缓存；不落表（行情是实时数据，快照表只给连板天梯用）。
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import Any, TypedDict

import httpx

API = "https://api.duanxianxia.com"
XAPI = "https://x.duanxianxia.cn"
QT = "https://qt.gtimg.cn/q="
SITE_HEADERS = {
    "Origin": "https://x.duanxianxia.cn",
    "Referer": "https://x.duanxianxia.cn/",
}

CODE_RE = re.compile(r"^\d{6}$")

# 上游抖动/风控的典型表现是「连上后直接被断」（httpx.ReadError，消息为空），
# 一次就失败对交互式抽屉太糙：传输层错误退避重试两次；
# 超时和 4xx 不重试——重试只会把 25 秒预算耗光，结果一样是失败。
RETRY_DELAYS = (0.3, 0.6)
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class StockError(RuntimeError):
    """源站不可用或返回结构异常。"""


# ---------------------------------------------------------------------------
# TypedDict
# ---------------------------------------------------------------------------


class KlineBar(TypedDict):
    date: str
    open: float
    close: float
    low: float
    high: float
    volume: float


class ZtDtZb(TypedDict):
    zt: list[str]
    dt: list[str]
    zb: list[str]


class Weimai(TypedDict):
    """封单曲线，单位亿元。today/last 都是时间->金额。"""

    today: dict[str, float]
    last: dict[str, float]
    mtime: str


class StockDetail(TypedDict):
    code: str
    name: str
    base_describe: str
    base_business: str
    gn: list[str]
    industry: list[str]
    compare_type: str
    compare_list: list[dict[str, str]]
    kline: list[KlineBar]
    zt_dt_zb: ZtDtZb
    weimai: Weimai


class NewsItem(TypedDict):
    title: str
    show_time: str
    media: str
    url: str


class Announcement(TypedDict):
    pubdate: str
    title: str
    art_code: str
    url: str


class Comment(TypedDict):
    createtime: str
    title: str
    article_id: str
    url: str


class YidongItem(TypedDict):
    date: str
    expound: str


class ConceptItem(TypedDict):
    code: str
    name: str
    count: int
    plate: str
    # 腾讯行情补的字段
    change: float | None
    float_mv: float | None
    price: float | None


class ConceptData(TypedDict):
    concepts: list[str]
    items: list[ConceptItem]


class Quote(TypedDict):
    code: str
    name: str
    price: float | None
    change: float | None
    float_mv: float | None
    total_mv: float | None


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _split(value: Any) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in str(value).split("|") if part.strip()]


def _is_code(code: str) -> None:
    if not CODE_RE.fullmatch(code):
        raise StockError(f"股票代码应为 6 位数字：{code!r}")


def _describe_error(exc: Exception) -> str:
    """把传输层异常译成能看懂的中文；末尾带上原异常名，方便对着日志查。"""
    if isinstance(exc, httpx.ReadError):
        return "源站连接被中断"
    if isinstance(exc, httpx.ConnectError):
        return "源站无法连接"
    if isinstance(exc, httpx.TimeoutException):
        return "源站响应超时"
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status in (401, 403):
            return f"源站拒绝访问（HTTP {status}，疑似限流）"
        if status == 429:
            return "源站限流（HTTP 429）"
        return f"源站返回 HTTP {status}"
    return f"{type(exc).__name__}: {exc}"


async def _request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = SITE_HEADERS,
    **kwargs: Any,
) -> httpx.Response:
    """带退避重试的请求：只重试传输断连与 5xx/429，超时与 4xx 直接抛可读错误。

    headers=None 表示不覆盖客户端默认头（腾讯行情不认站点的 Origin/Referer）。
    """
    attempts = len(RETRY_DELAYS) + 1
    for attempt in range(attempts):
        last = attempt + 1 == attempts
        try:
            resp = await client.request(method, url, headers=headers, **kwargs)
        except (httpx.ReadError, httpx.ConnectError) as exc:
            if not last:
                await asyncio.sleep(RETRY_DELAYS[attempt])
                continue
            raise StockError(_describe_error(exc)) from exc
        except httpx.TimeoutException as exc:
            raise StockError(_describe_error(exc)) from exc
        if resp.status_code in RETRYABLE_STATUS and not last:
            await asyncio.sleep(RETRY_DELAYS[attempt])
            continue
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise StockError(_describe_error(exc)) from exc
        return resp
    raise StockError("源站请求失败")  # 循环正常不会走到这里


async def _get_json(client: httpx.AsyncClient, url: str) -> Any:
    resp = await _request(client, "GET", url)
    try:
        return resp.json()
    except ValueError as exc:
        raise StockError(f"源站返回的不是 JSON：{type(exc).__name__}") from exc


class TTLCache:
    """按 key 缓存；锁按事件循环建，避免测试多次 asyncio.run 报循环绑定。"""

    def __init__(self, ttl: float) -> None:
        self.ttl = ttl
        self._data: dict[Any, tuple[float, Any]] = {}
        self._locks: dict[Any, asyncio.Lock] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def _lock_for(self, key: Any) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._loop is not loop:
            self._locks.clear()
            self._loop = loop
        return self._locks.setdefault(key, asyncio.Lock())

    async def get(self, key: Any, loader: Any, *, refresh: bool = False) -> Any:
        if not refresh:
            hit = self._data.get(key)
            if hit and time.monotonic() - hit[0] < self.ttl:
                return hit[1]
        async with self._lock_for(key):
            if not refresh:
                hit = self._data.get(key)
                if hit and time.monotonic() - hit[0] < self.ttl:
                    return hit[1]
            value = await loader()
            self._data[key] = (time.monotonic(), value)
            return value


cache = TTLCache(60.0)


# ---------------------------------------------------------------------------
# 1) 基础信息 + K 线 + 涨跌停炸 + 尾盘
# ---------------------------------------------------------------------------


def normalize_base(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise StockError("基础信息返回结构异常")
    return {
        "code": str(raw.get("code") or ""),
        "name": str(raw.get("name") or ""),
        "base_describe": str(raw.get("base_describe") or ""),
        "base_business": str(raw.get("base_business") or ""),
        "gn": _split(raw.get("gn")),
        "industry": _split(raw.get("industry")),
        "compare_type": str(raw.get("compareType") or ""),
        "compare_list": [
            {"code": str(item.get("code") or ""), "name": str(item.get("name") or "")}
            for item in (raw.get("compareList") or [])
            if isinstance(item, dict)
        ],
    }


def normalize_kline(payload: Any) -> list[KlineBar]:
    """每行 [date, open, close, low, high, volume]（不是常见的 OHLC 顺序）。"""
    if not isinstance(payload, list):
        raise StockError("K 线返回结构异常")
    bars: list[KlineBar] = []
    for row in payload:
        if not isinstance(row, list) or len(row) < 6:
            continue
        open_, close, low, high = (_num(row[1]), _num(row[2]), _num(row[3]), _num(row[4]))
        if None in (open_, close, low, high):
            continue
        bars.append(
            KlineBar(
                date=str(row[0]),
                open=open_,  # type: ignore[arg-type]
                close=close,  # type: ignore[arg-type]
                low=low,  # type: ignore[arg-type]
                high=high,  # type: ignore[arg-type]
                volume=_num(row[5]) or 0.0,
            )
        )
    return bars


def normalize_ztdtzb(payload: Any) -> ZtDtZb:
    if not isinstance(payload, dict):
        raise StockError("涨跌停炸返回结构异常")
    return ZtDtZb(
        zt=[str(d) for d in (payload.get("zt") or [])],
        dt=[str(d) for d in (payload.get("dt") or [])],
        zb=[str(d) for d in (payload.get("zb") or [])],
    )


def normalize_weimai(payload: Any, *, price: float | None = None) -> Weimai:
    """今日是 time->亿元 的 dict；昨日是记录（数组或 {索引: 记录}）。"""
    if not isinstance(payload, dict):
        raise StockError("尾盘数据返回结构异常")

    time_key = re.compile(r"\d{1,2}:\d{2}(:\d{2})?")

    today_raw = payload.get("today")
    today = (
        {
            str(k).strip(): _num(v) or 0.0
            for k, v in today_raw.items()
            if time_key.fullmatch(str(k).strip())
        }
        if isinstance(today_raw, dict)
        else {}
    )

    # 源站 last 是混合结构：索引 -> 明细记录，同时另有 HH:MM:SS -> 亿元汇总。
    # 必须逐项分流，不能用 all(isinstance(v, dict)) 判断整体形态；
    # 索引 key 绝不能进图表，否则时间倒序报错。
    last_raw = payload.get("last")
    last: dict[str, float] = {}
    records: list[dict[str, Any]] = []
    if isinstance(last_raw, dict):
        for k, v in last_raw.items():
            if isinstance(v, dict):
                records.append(v)
                continue
            key = str(k).strip()
            if time_key.fullmatch(key):
                last[key[:8]] = _num(v) or 0.0
    elif isinstance(last_raw, list):
        records = [v for v in last_raw if isinstance(v, dict)]

    for item in records:
        # addtime 形如 "2026-12-09 09:15:06"，取 HH:MM:SS；
        # addtime 缺失时 parts[-1] 可能是序号，必须校验格式后再用
        raw_time = str(item.get("addtime") or "").strip()
        parts = raw_time.split()
        hhmmss = parts[-1] if parts else ""
        if not time_key.fullmatch(hhmmss):
            continue
        key = hhmmss[:8]
        # 汇总值（源站直接给的亿元）优先；明细仅做兜底。
        # fengdan 单位是手（1 手 = 100 股），price 取当日 K 线收盘价
        if key in last or price is None:
            continue
        hands = _num(item.get("fengdan")) or 0.0
        last[key] = hands * 100 * price / 1e8

    return Weimai(today=today, last=last, mtime=str(payload.get("mtime") or ""))


async def get_detail(
    client: httpx.AsyncClient, code: str, *, refresh: bool = False
) -> StockDetail:
    _is_code(code)

    async def loader() -> StockDetail:
        base, kline, zt, weimai = await asyncio.gather(
            _get_json(client, f"{API}/req/getBasicByBase/{code}"),
            _get_json(client, f"{API}/req/getKlineByCode/{code}"),
            _get_json(client, f"{API}/req/getZtDtZb/{code}"),
            _get_json(client, f"{API}/data/getWeimaiData/{code}"),
        )
        normalized = normalize_base(base)
        bars = normalize_kline(kline)
        # 基础接口不返回现价，用当日 K 线收盘价做封单手数 -> 亿元的换算
        price = bars[-1]["close"] if bars else None
        return StockDetail(
            **normalized,
            kline=bars,
            zt_dt_zb=normalize_ztdtzb(zt),
            weimai=normalize_weimai(weimai, price=price),
        )

    return await cache.get(("detail", code), loader, refresh=refresh)


# ---------------------------------------------------------------------------
# 2) 四个文本 Tab
# ---------------------------------------------------------------------------


async def get_news(
    client: httpx.AsyncClient, code: str, *, refresh: bool = False
) -> list[NewsItem]:
    _is_code(code)

    async def loader() -> list[NewsItem]:
        payload = await _get_json(client, f"{XAPI}/req/getBasicByNews/{code}")
        if not isinstance(payload, list):
            raise StockError("资讯返回结构异常")
        return [
            NewsItem(
                title=str(item.get("title") or ""),
                show_time=str(item.get("showTime") or ""),
                media=str(item.get("mediaName") or ""),
                url=str(item.get("url") or ""),
            )
            for item in payload
            if isinstance(item, dict)
        ]

    return await cache.get(("news", code), loader, refresh=refresh)


async def get_announcements(
    client: httpx.AsyncClient, code: str, *, refresh: bool = False
) -> list[Announcement]:
    _is_code(code)

    async def loader() -> list[Announcement]:
        payload = await _get_json(client, f"{XAPI}/req/getBasicByGonggao/{code}")
        if not isinstance(payload, list):
            raise StockError("公告返回结构异常")
        return [
            Announcement(
                pubdate=str(item.get("pubdate") or ""),
                title=str(item.get("title") or ""),
                art_code=str(item.get("art_code") or ""),
                url=str(item.get("url") or ""),
            )
            for item in payload
            if isinstance(item, dict)
        ]

    return await cache.get(("gonggao", code), loader, refresh=refresh)


async def get_comments(
    client: httpx.AsyncClient, code: str, *, refresh: bool = False
) -> list[Comment]:
    _is_code(code)

    async def loader() -> list[Comment]:
        payload = await _get_json(client, f"{XAPI}/req/getBasicByComment/{code}")
        if not isinstance(payload, list):
            raise StockError("讨论返回结构异常")
        return [
            Comment(
                createtime=str(item.get("createtime") or ""),
                title=str(item.get("title") or ""),
                article_id=str(item.get("article_id") or ""),
                url=str(item.get("url") or ""),
            )
            for item in payload
            if isinstance(item, dict)
        ]

    return await cache.get(("comment", code), loader, refresh=refresh)


async def get_yidong(
    client: httpx.AsyncClient, code: str, *, refresh: bool = False
) -> list[YidongItem]:
    _is_code(code)

    async def loader() -> list[YidongItem]:
        payload = await _get_json(client, f"{XAPI}/req/getBasicByYidong/{code}/1")
        if not isinstance(payload, list):
            raise StockError("异动返回结构异常")
        return [
            YidongItem(
                date=str(item.get("date") or ""),
                expound=str(item.get("expound") or ""),
            )
            for item in payload
            if isinstance(item, dict)
        ]

    return await cache.get(("yidong", code), loader, refresh=refresh)


# ---------------------------------------------------------------------------
# 3) 概念匹配 + 腾讯行情
# ---------------------------------------------------------------------------


async def fetch_quotes(
    client: httpx.AsyncClient, codes: list[str]
) -> dict[str, Quote]:
    """腾讯行情：GBK 编码的 `~` 分隔串。URL 过长会被代理截断，调用方按 10 只一批。"""
    if not codes:
        return {}
    resp = await _request(client, "GET", QT + ",".join(codes), headers=None)
    text = resp.content.decode("gbk", errors="replace")

    out: dict[str, Quote] = {}
    for line in text.splitlines():
        match = re.match(r'v_\w+="(.*)";?', line.strip())
        if not match:
            continue
        parts = match.group(1).split("~")
        if len(parts) < 46:
            continue
        code = parts[2]
        out[code] = Quote(
            code=code,
            name=parts[1],
            price=_num(parts[3]),
            change=_num(parts[32]),
            float_mv=_num(parts[38]),
            total_mv=_num(parts[45]),
        )
    return out


def _market_prefix(code: str) -> str:
    return "sh" if code.startswith(("6", "9")) else "sz"


async def get_concepts(
    client: httpx.AsyncClient,
    code: str,
    gn: str,
    *,
    refresh: bool = False,
) -> ConceptData:
    """POST 概念匹配（type=1 必须有）+ 批量腾讯行情补涨幅/流通市值。"""
    _is_code(code)
    if not gn.strip():
        return ConceptData(concepts=[], items=[])

    async def loader() -> ConceptData:
        resp = await _request(
            client,
            "POST",
            f"{XAPI}/data/getConceptMatch/",
            data={"code": code, "gnlist": gn, "type": "1"},
        )
        try:
            payload = resp.json()
        except ValueError as exc:
            raise StockError(f"概念匹配返回的不是 JSON：{type(exc).__name__}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("list"), list):
            raise StockError("概念匹配返回结构异常")

        # 源站 list 第一个元素偶尔是 "603360&col"（把行情 URL 的分隔符混进了代码），
        # 必须只保留纯 6 位数字，否则整批腾讯行情 URL 被污染、只返回 1 只
        codes = [
            str(item.get("code") or "").strip()
            for item in payload["list"]
            if isinstance(item, dict) and CODE_RE.fullmatch(str(item.get("code") or "").strip())
        ]
        # 腾讯行情 URL 太长会被代理截断（实测 URL 约 111 字符/10 只封顶），
        # 小批 + 限并发 3 才能拿全 300 只；并发过高会被限流返回空
        prefixed = [_market_prefix(c) + c for c in codes[:300]]
        batches = [prefixed[i : i + 10] for i in range(0, len(prefixed), 10)]
        quotes: dict[str, Quote] = {}
        for start in range(0, len(batches), 3):
            group = batches[start : start + 3]
            results = await asyncio.gather(
                *(fetch_quotes(client, batch) for batch in group)
            )
            for result in results:
                quotes.update(result)
        # fetch_quotes 已经把 key 归一成裸代码（600141），直接用
        by_code = quotes

        items: list[ConceptItem] = []
        for item in payload["list"]:
            if not isinstance(item, dict):
                continue
            c = str(item.get("code") or "").strip()
            if not CODE_RE.fullmatch(c):
                continue
            quote = by_code.get(c)
            items.append(
                ConceptItem(
                    code=c,
                    name=str(item.get("name") or ""),
                    count=int(_num(item.get("count")) or 0),
                    plate=str(item.get("plate") or ""),
                    change=quote["change"] if quote else None,
                    float_mv=quote["float_mv"] if quote else None,
                    price=quote["price"] if quote else None,
                )
            )
        return ConceptData(
            concepts=[part.strip() for part in gn.split(",") if part.strip()],
            items=items,
        )

    return await cache.get(("concept", code, gn), loader, refresh=refresh)


__all__ = [
    "Announcement",
    "Comment",
    "ConceptData",
    "ConceptItem",
    "KlineBar",
    "NewsItem",
    "Quote",
    "StockDetail",
    "StockError",
    "YidongItem",
    "ZtDtZb",
    "cache",
    "fetch_quotes",
    "get_announcements",
    "get_comments",
    "get_concepts",
    "get_detail",
    "get_news",
    "get_yidong",
    "normalize_base",
    "normalize_kline",
    "normalize_weimai",
    "normalize_ztdtzb",
]
