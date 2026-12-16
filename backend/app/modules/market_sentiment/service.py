"""市场情绪抓取与落库：同花顺官方金融数据 REST API，按交易日统计全市场涨跌家数。

数据源：https://fuyao.aicubes.cn（同花顺官方），需 X-api-key 鉴权。
用官方 API 替代东财公开接口的原因：东财按 TLS 指纹拒连 Python httpx，
定时任务会静默抓空停更；官方 API 走正规鉴权通道，不受该限制。

时序：收盘后（15:20）由常驻任务调用 fetch_and_save 抓当日；
手动回填也走同一入口（scripts/fetch_market_sentiment.py）。

口径与旧东财版一致：剔除 ST/北交所，涨跌家数按涨跌幅符号，
涨>5%/跌<-5%，涨停跌停家数与连板数取涨跌停池。
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import date as date_cls, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker

from ...core.config import settings
from .models import MarketSentiment

logger = logging.getLogger(__name__)

BASE_URL = "https://fuyao.aicubes.cn"
TICKERS_URL = f"{BASE_URL}/api/meta/tickers/list"
SNAPSHOT_URL = f"{BASE_URL}/api/a-share/prices/snapshot"
HISTORICAL_BATCH_URL = f"{BASE_URL}/api/a-share/prices/historical-batch"
LIMIT_UP_URL = f"{BASE_URL}/api/a-share/special-data/limit-up-pool"
LIMIT_DOWN_URL = f"{BASE_URL}/api/a-share/special-data/limit-down-pool"
CALENDAR_URL = f"{BASE_URL}/api/a-share/calendar/trading-days"

CST = timezone(timedelta(hours=8))
SNAPSHOT_PAGE = 100          # 快照分页大小（接口默认 100）
TICKERS_LIMIT = 10000        # 标的列表一次可取全 A 股（实测 5587 只）
BATCH_SIZE = 10              # historical-batch 单次最多 10 个代码
FETCH_CONCURRENCY = 6        # 批次并发，克制避免触发官方限流
MAX_RETRY = 3


class HithinkError(RuntimeError):
    """同花顺接口返回业务错误码。"""


def _headers() -> dict[str, str]:
    key = settings.hithink_api_key.strip()
    if not key:
        raise HithinkError("未配置 NEWS_HITHINK_API_KEY，市场情绪抓取跳过")
    return {"X-api-key": key}


async def _get(client: httpx.AsyncClient, url: str, params: dict[str, Any]) -> dict[str, Any]:
    """请求同花顺接口：HTTP 200 + code==0 才算成功，其余抛 HithinkError。"""
    last: Exception | None = None
    for attempt in range(MAX_RETRY):
        try:
            r = await client.get(url, params=params, headers=_headers(), timeout=30)
            r.raise_for_status()
            payload = r.json()
            code = payload.get("code")
            if code == 0:
                return payload.get("data") or {}
            if code in (2001, 2003):
                raise HithinkError(f"同花顺鉴权失败 code={code}: {payload.get('message')}")
            last = HithinkError(f"同花顺业务错误 code={code}: {payload.get('message')}")
        except HithinkError:
            raise
        except Exception as exc:  # 网络/解析类可重试
            last = exc
        if attempt < MAX_RETRY - 1:
            await asyncio.sleep(0.5 * (attempt + 1))
    raise HithinkError(f"同花顺请求失败：{last}")


def is_kept(code: str, name: str, exchange: str = "") -> bool:
    """只留 6 位沪深 A 股，去掉 ST/*ST 与北交所。

    保留 exchange 形参是为了兼容旧调用（旧版靠代码前缀判北交所）；
    新版从标的列表直接拿 exchange=BJ 精确剔除。
    """
    if len(code) != 6 or not code.isdigit():
        return False
    if exchange.upper() == "BJ" or code.startswith(("4", "8")):
        return False
    return "ST" not in name.upper()


def _to_iso(day: str) -> str:
    """YYYYMMDD -> YYYY-MM-DD。"""
    return f"{day[:4]}-{day[4:6]}-{day[6:]}"


def _ms(day: date_cls) -> int:
    """北京时间当日零点 -> 毫秒时间戳。"""
    return int(datetime(day.year, day.month, day.day, tzinfo=CST).timestamp() * 1000)


async def get_universe(client: httpx.AsyncClient) -> dict[str, tuple[str, int]]:
    """全市场代码 -> (名称, 市场: 0深/1沪)。

    用标的列表 asset_type=a-share 一次取全（实测 5587 只，含 name/exchange），
    按 is_kept 过滤 ST 与北交所。比旧东财版用代码前缀判断更精确。
    """
    data = await _get(client, TICKERS_URL, {
        "asset_type": "a-share", "limit": TICKERS_LIMIT, "offset": 0,
    })
    universe: dict[str, tuple[str, int]] = {}
    for it in data.get("item") or []:
        code = str(it.get("ticker") or "")
        name = str(it.get("name") or "")
        exchange = str(it.get("exchange") or "")
        if not is_kept(code, name, exchange):
            continue
        market = 1 if exchange.upper() == "SH" else 0
        universe[code] = (name, market)
    return universe


async def get_pool(client: httpx.AsyncClient, day: str) -> tuple[int, int]:
    """涨停家数 + 连板股数（涨停池 continue_day_cnt>=2）。"""
    day_ms = _ms(date_cls(int(day[:4]), int(day[4:6]), int(day[6:])))
    total = 0
    consecutive = 0
    page = 1
    while True:
        data = await _get(client, LIMIT_UP_URL, {
            "date_ms": day_ms, "page": page, "size": 200,
            "sort_field": "last_price", "sort_dir": "desc",
        })
        items = data.get("item") or []
        pagination = data.get("pagination") or {}
        total = int(pagination.get("total") or total)
        consecutive += sum(1 for p in items if int(p.get("continue_day_cnt") or 0) >= 2)
        pages = int(pagination.get("pages") or 1)
        if page >= pages or not items:
            break
        page += 1
    return total, consecutive


async def get_limit_down(client: httpx.AsyncClient, day: str) -> int:
    """跌停家数。"""
    day_ms = _ms(date_cls(int(day[:4]), int(day[4:6]), int(day[6:])))
    data = await _get(client, LIMIT_DOWN_URL, {
        "date_ms": day_ms, "page": 1, "size": 200,
        "sort_field": "last_limit_time", "sort_dir": "desc",
    })
    pagination = data.get("pagination") or {}
    return int(pagination.get("total") or 0)


async def is_trading_day(client: httpx.AsyncClient, day: date_cls | None = None) -> bool:
    """交易日判断：同花顺交易日历含当天即开盘；周末直接 False。"""
    d = day or datetime.now(CST).date()
    if d.weekday() >= 5:
        return False
    try:
        target = d.strftime("%Y%m%d")
        data = await _get(client, CALENDAR_URL, {
            "start_date": target, "end_date": target,
        })
        return any(str(x.get("date") or "") == target for x in data.get("item") or [])
    except Exception as exc:
        logger.warning("交易日判断失败（按非交易日处理）：%s", exc)
        return False


async def get_changes(
    client: httpx.AsyncClient,
    universe: dict[str, tuple[str, int]],
) -> dict[str, dict[str, float]]:
    """{code: {date: 涨跌幅%}}，当日快照的 price_change_ratio_pct。"""
    changes: dict[str, dict[str, float]] = {}
    offset = 0
    while True:
        data = await _get(client, SNAPSHOT_URL, {"limit": SNAPSHOT_PAGE, "offset": offset})
        items = data.get("item") or []
        total = int(data.get("total") or 0)
        stamp_ms = data.get("timestamp")
        if stamp_ms:
            day_iso = datetime.fromtimestamp(int(stamp_ms) / 1000, CST).strftime("%Y-%m-%d")
            for it in items:
                code = str(it.get("ticker") or "")
                if code not in universe:
                    continue
                try:
                    changes.setdefault(code, {})[day_iso] = float(
                        it.get("price_change_ratio_pct")
                    )
                except (TypeError, ValueError):
                    pass
        offset += SNAPSHOT_PAGE
        if not items or offset >= total:
            break
    return changes


async def _historical_changes(
    client: httpx.AsyncClient,
    universe: dict[str, tuple[str, int]],
    start: str,
    end: str,
) -> dict[str, dict[str, float]]:
    """区间回填：historical-batch 每批 10 只，按前收与收盘自算涨跌幅（不复权）。"""
    codes = list(universe)
    batches = [
        (
            ",".join(
                f"{c}.SH" if universe[c][1] == 1 else f"{c}.SZ" for c in codes[i:i + BATCH_SIZE]
            ),
            codes[i:i + BATCH_SIZE],
        )
        for i in range(0, len(codes), BATCH_SIZE)
    ]
    sem = asyncio.Semaphore(FETCH_CONCURRENCY)
    result: dict[str, dict[str, float]] = {}

    async def one(thscodes: str, own_codes: list[str]) -> None:
        async with sem:
            for attempt in range(MAX_RETRY):
                try:
                    data = await _get(client, HISTORICAL_BATCH_URL, {
                        "thscodes": thscodes,
                        "interval": "1d",
                        "start": _ms(date_cls(int(start[:4]), int(start[4:6]), int(start[6:]))),
                        "end": _ms(
                            date_cls(int(end[:4]), int(end[4:6]), int(end[6:])) + timedelta(days=1)
                        ),
                        "adjust": "none",
                    })
                    for group in data.get("item") or []:
                        code = str(group.get("thscode") or "").split(".")[0]
                        if code not in own_codes:
                            continue
                        series: dict[str, float] = {}
                        prev: float | None = None
                        for bar in sorted(bars_key(group.get("item") or [])):
                            close = float(bar.get("close_price") or 0)
                            if prev and close:
                                d = datetime.fromtimestamp(
                                    int(bar["date_ms"]) / 1000, CST
                                ).strftime("%Y-%m-%d")
                                series[d] = (close - prev) / prev * 100
                            prev = close
                        result[code] = series
                    return
                except Exception as exc:
                    if attempt == MAX_RETRY - 1:
                        logger.warning("历史日K批次失败：%s", exc)
                        return
                    await asyncio.sleep(0.5 * (attempt + 1))

    await asyncio.gather(*(one(t, c) for t, c in batches))
    return result


def bars_key(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按 date_ms 升序排 K 线。"""
    return sorted(bars, key=lambda b: int(b.get("date_ms") or 0))


async def fetch_and_save(
    client: httpx.AsyncClient,
    factory: async_sessionmaker,
    *,
    start: str | None = None,
    end: str | None = None,
) -> list[dict[str, Any]]:
    """抓取并落库。默认抓最近一个交易日；传 start/end 回填区间（YYYYMMDD）。"""
    universe = await get_universe(client)
    if not universe:
        logger.warning("全市场清单为空，跳过抓取")
        return []
    logger.info("股票池 %d 只（已剔除 ST/北交所）", len(universe))

    if start and end:
        cur = date_cls(int(start[:4]), int(start[4:6]), int(start[6:]))
        last = date_cls(int(end[:4]), int(end[4:6]), int(end[6:]))
        days = []
        while cur <= last:
            days.append(cur.strftime("%Y%m%d"))
            cur += timedelta(days=1)
    else:
        days = [datetime.now(CST).strftime("%Y%m%d")]

    zt: dict[str, tuple[int, int]] = {}
    dt: dict[str, int] = {}
    for day in days:
        try:
            zt[day] = await get_pool(client, day)
            dt[day] = await get_limit_down(client, day)
        except Exception as exc:
            logger.warning("%s 涨跌停池抓取失败：%s", day, exc)

    if start and end:
        changes = await _historical_changes(client, universe, start, end)
        iso_start = _to_iso(start)
        iso_end = _to_iso(end)
        all_dates = {d for m in changes.values() for d in m}
        dates = sorted(d for d in all_dates if iso_start <= d <= iso_end)
    else:
        changes = await get_changes(client, universe)
        dates = sorted({d for m in changes.values() for d in m})

    rows: list[dict[str, Any]] = []
    for d in dates:
        day_key = d.replace("-", "")
        up = down = big_up = big_down = 0
        for code in universe:
            chg = changes.get(code, {}).get(d)
            if chg is None:
                continue
            if chg > 0:
                up += 1
            elif chg < 0:
                down += 1
            if chg > 5:
                big_up += 1
            elif chg < -5:
                big_down += 1
        limit_up, consecutive = zt.get(day_key, (0, 0))
        rows.append({
            "date": d, "up": up, "down": down,
            "limit_up": limit_up, "limit_down": dt.get(day_key, 0),
            "up_over_5": big_up, "down_over_5": big_down,
            "consecutive": consecutive, "universe": len(universe),
        })

    async with factory() as session:
        for r in rows:
            existing = await session.get(MarketSentiment, r["date"])
            if existing is None:
                session.add(MarketSentiment(
                    date=r["date"], up_count=r["up"], down_count=r["down"],
                    limit_up=r["limit_up"], limit_down=r["limit_down"],
                    up_over_5=r["up_over_5"], down_over_5=r["down_over_5"],
                    consecutive=r["consecutive"], universe=r["universe"],
                    captured_at=int(time.time()),
                ))
            else:
                existing.up_count = r["up"]
                existing.down_count = r["down"]
                existing.limit_up = r["limit_up"]
                existing.limit_down = r["limit_down"]
                existing.up_over_5 = r["up_over_5"]
                existing.down_over_5 = r["down_over_5"]
                existing.consecutive = r["consecutive"]
                existing.universe = r["universe"]
                existing.captured_at = int(time.time())
        await session.commit()
    logger.info("市场情绪已落库 %d 行", len(rows))
    return rows


__all__ = ["fetch_and_save", "is_trading_day"]
