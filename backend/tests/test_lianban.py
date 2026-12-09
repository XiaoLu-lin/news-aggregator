"""连板天梯的回归测试。

不打真实网络：源站请求用 httpx.MockTransport 顶掉；异步统一用 asyncio.run
包一层，和现有测试保持一致（不引入 pytest-asyncio）。
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.infra.database import Base
from app.modules.lianban import service as lb
from app.modules.lianban.models import LianbanSnapshot  # noqa: F401 - 注册建表
from app.modules.lianban.retention import CST, purge_once

DAY = "2026-12-09"


def stock(code: str, status: str, **overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "market": "深",
        "name": f"股票{code}",
        "code": code,
        "status": status,
        "zf": "10.02",
        "open": "21.44",
        "high": "22.51",
        "low": "21.35",
        "close": "22.51",
        "pre_close": "20.46",
        "ftime": "09:34:48",
        "etime": "13:43:03" if status == "成" else None,
        "fund": 68130000 if status == "成" else None,
        "amount": 4093300000,
        "realsz": 12081303552,
        "realhs": 33.88,
        "plate": "数字经济",
        "tag": "",
    }
    row.update(overrides)
    return row


def payload(day: str = DAY) -> dict[str, object]:
    """两梯队：3 板 1 成 1 炸，1 板 2 成；源站故意给错 probaby。"""
    return {
        "date": day,
        "data": [
            {
                "title": "2进3",
                "bannum": 3,
                "jinjiCount": 1,
                "total": 4,
                "probaby": 99,
                "stocks": [
                    stock("000721", "成", plate="旅游", tag="一字"),
                    stock("603273", "炸", plate="并购重组", tag="炸"),
                ],
            },
            {
                "title": "0进1",
                "bannum": 1,
                "jinjiCount": 2,
                "total": 3,
                "probaby": 0,
                "stocks": [
                    stock("002268", "成"),
                    stock("600654", "成"),
                    stock("002642", "败", zf="-1.94"),
                ],
            },
        ],
    }


def mock_client(body: object, calls: list[int]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def factory() -> async_sessionmaker:
    """独立的内存库，不碰项目 data/*.db。"""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:", poolclass=StaticPool
    )

    async def setup() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(setup())
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


# ---------------- 解析与归一化 ----------------


def test_parse_payload_rejects_bad_shape():
    with pytest.raises(lb.LianbanError, match="无效日期"):
        lb.parse_payload({"date": "bad", "data": []})
    with pytest.raises(lb.LianbanError, match="data 为空"):
        lb.parse_payload({"date": DAY, "data": []})


def test_normalize_recomputes_probaby_and_stats():
    day, groups = lb.parse_payload(payload())
    data = lb.normalize(day, groups, 1765219200)

    assert [g["bannum"] for g in data["groups"]] == [3, 1]
    # 源站写了 99 / 0，必须按 成 ÷ 总数 自己算
    assert [g["probaby"] for g in data["groups"]] == [25, 67]
    assert data["stats"] == {
        "sealed": 3,
        "broken": 1,
        "failed": 1,
        "board_max": 3,
    }
    assert data["source"] == lb.SOURCE
    assert data["updated_at"] == 1765219200


def test_normalize_converts_numeric_strings_and_keeps_nulls():
    day, groups = lb.parse_payload(payload())
    data = lb.normalize(day, groups, 0)
    first = data["groups"][0]["stocks"][0]
    assert first["zf"] == 10.02
    assert first["fund"] == 68130000
    assert first["realhs"] == 33.88
    assert first["tag"] == "一字"
    assert data["groups"][0]["stocks"][1]["etime"] is None
    assert data["groups"][0]["stocks"][1]["fund"] is None


def test_fetch_live_hits_expected_endpoint():
    calls: list[int] = []
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        seen.append(str(request.url))
        return httpx.Response(200, json=payload())

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await lb.fetch_live(client)

    day, _ = asyncio.run(run())
    assert day == DAY
    assert len(calls) == 1
    assert seen[0] == lb.API


def test_fetch_live_reports_upstream_failure():
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503, text="down")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await lb.fetch_live(client)

    with pytest.raises(lb.LianbanError):
        asyncio.run(run())
    assert len(calls) == 1


# ---------------- 快照落盘 / 读取 ----------------


def test_upsert_is_idempotent_and_history_reads_back():
    db = factory()
    day, groups = lb.parse_payload(payload())
    first = lb.normalize(day, groups, 1)
    second = lb.normalize(day, groups, 2)

    async def run():
        await lb.save_snapshot(db, first)
        await lb.save_snapshot(db, second)
        dates = await lb.snapshot_dates(db)
        saved = await lb.read_snapshot(db, DAY)
        missing = await lb.read_snapshot(db, "2026-12-08")
        return dates, saved, missing

    dates, saved, missing = asyncio.run(run())
    assert dates == [DAY], "同一交易日必须覆盖而不是插两行"
    assert saved is not None and saved["updated_at"] == 2
    assert len(saved["groups"]) == 2
    assert missing is None


def test_neighbors_only_point_to_existing_snapshots():
    db = factory()

    async def run():
        for day in ("2026-12-08", DAY, "2026-12-10"):
            _, groups = lb.parse_payload(payload(day))
            await lb.save_snapshot(db, lb.normalize(day, groups, 1))
        data = await lb.read_snapshot(db, DAY)
        return await lb.with_neighbors(db, data)

    data = asyncio.run(run())
    assert data["prev_date"] == "2026-12-08"
    assert data["next_date"] == "2026-12-10"


def test_get_ladder_history_does_not_touch_network():
    db = factory()
    _, groups = lb.parse_payload(payload("2026-12-08"))
    asyncio.run(lb.save_snapshot(db, lb.normalize("2026-12-08", groups, 1)))

    def handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("查历史快照不应该打源站")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await lb.get_ladder(client, db, day="2026-12-08")

    data = asyncio.run(run())
    assert data["date"] == "2026-12-08"

    async def missing():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await lb.get_ladder(client, db, day="2020-01-01")

    with pytest.raises(Exception, match="暂无连板天梯快照"):
        asyncio.run(missing())


# ---------------- TTL 缓存 ----------------


def test_cache_deduplicates_and_refresh_bypasses_ttl():
    db = factory()
    calls: list[int] = []
    cache = lb.LadderCache(ttl=3600)

    async def run():
        async with mock_client(payload(), calls) as client:
            await cache.latest(client, db)
            await cache.latest(client, db)
            await cache.latest(client, db, refresh=True)
            return await lb.snapshot_dates(db)

    dates = asyncio.run(run())
    assert len(calls) == 2, "TTL 内只打一次，refresh 再打一次"
    assert dates == [DAY]


# ---------------- 清理 ----------------


def test_purge_once_keeps_recent_snapshots():
    db = factory()
    today = datetime.now(CST).date()
    recent = today.isoformat()
    old = (today - timedelta(days=40)).isoformat()

    async def run():
        for day in (old, recent):
            _, groups = lb.parse_payload(payload(day))
            await lb.save_snapshot(db, lb.normalize(day, groups, 1))
        deleted = await purge_once(db)
        dates = await lb.snapshot_dates(db)
        return deleted, dates

    deleted, dates = asyncio.run(run())
    assert deleted == 1
    assert dates == [recent]


def test_route_is_registered():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "/api/lianban" in paths
    assert "/api/lianban/range" in paths
    assert "/api/lianban/kline" in paths


# ---------------- 多日矩阵 ----------------


def range_stock(
    code: str, name: str, reason: str, bantype: str, isup: bool
) -> dict[str, object]:
    return {
        "code": code,
        "name": name,
        "zf": "10.02",
        "open": "7.55",
        "high": "7.55",
        "low": "7.55",
        "close": "7.55",
        "pre_close": "6.86",
        "fund": 106050000,
        "lianban": "2",
        "reason": reason,
        "ftime": "09:25:00",
        "etime": "09:25:00",
        "realsz": "2500548096",
        "realhs": 3.71,
        "amount": "92890000.00",
        "isup": isup,
        "bantype": bantype,
        "showHeightTag": False,
    }


def range_payload() -> dict[str, object]:
    return {
        "result": "success",
        "dateList": ["2026-12-09", "2026-12-08"],
        "maxHeight": 2,
        "rows": [
            {
                "height": 2,
                "cells": {
                    "2026-12-09": [
                        range_stock("000721", "西安饮食", "旅游", "一字", True)
                    ],
                    "2026-12-08": [],
                },
            },
            {
                "height": 1,
                "cells": {
                    "2026-12-09": [],
                    "2026-12-08": [
                        range_stock("002268", "电科网安", "数字经济", "硬板", False)
                    ],
                },
            },
        ],
    }


def test_normalize_range_builds_matrix():
    data = lb.normalize_range(range_payload())
    assert data["dates"] == ["2026-12-09", "2026-12-08"]
    assert data["start"] == "2026-12-08" and data["end"] == "2026-12-09"
    assert data["max_height"] == 2
    assert [row["height"] for row in data["rows"]] == [2, 1]
    top = data["rows"][0]["cells"]["2026-12-09"][0]
    assert top["name"] == "西安饮食"
    assert top["reason"] == "旅游"
    assert top["bantype"] == "一字"
    assert top["isup"] is True
    assert top["amount"] == 92890000
    assert data["rows"][1]["cells"]["2026-12-09"] == []


def test_fetch_range_posts_expected_form():
    seen: list[tuple[str, bytes]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((str(request.url), request.content))
        return httpx.Response(200, json=range_payload())

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await lb.fetch_range(client, "2026-12-08", "2026-12-09")

    payload = asyncio.run(run())
    assert payload["result"] == "success"
    assert seen[0][0] == lb.RANGE_API
    # httpx 会把空格编码成 +，源站就吃这个格式
    assert b"2026-12-08+-+2026-12-09" in seen[0][1]


def test_range_cache_deduplicates():
    calls: list[int] = []
    cache = lb.TTLCache(60)

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json=range_payload())

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await cache.get(("a", "b"), lambda: lb.fetch_range(client, "a", "b"))
            await cache.get(("a", "b"), lambda: lb.fetch_range(client, "a", "b"))
            return await cache.get(
                ("a", "b"), lambda: lb.fetch_range(client, "a", "b"), refresh=True
            )

    asyncio.run(run())
    assert len(calls) == 2


# ---------------- 列表 K 线 ----------------


def kline_payload() -> list[dict[str, object]]:
    return [
        {
            "code": "002268",
            "date": "2026-12-10",
            "open": "21.440",
            "high": 22.51,
            "low": 21.35,
            "close": 22.51,
            "pre_close": "20.460",
            "ulimit": "22.510",
            "dlimit": "18.410",
            "fund": 1976379,
            "amount": "4093350144.00",
            "his_kline": [
                ["2026-12-08", "18.650", "20.460", "20.460", "17.850", "1627295.000"],
                ["2026-12-09", "21.440", "22.510", "22.510", "21.350", "1843630.000"],
            ],
        }
    ]


def test_normalize_kline_reads_field_order():
    items = lb.normalize_kline(kline_payload())
    stock = items[0]
    assert stock["code"] == "002268"
    assert stock["amount"] == 4093350144
    assert stock["ulimit"] == 22.51
    assert len(stock["kline"]) == 2
    # his_kline 的顺序是 date/open/close/high/low/volume，不是常见的 OHLC
    assert stock["kline"][1] == {
        "date": "2026-12-09",
        "open": 21.44,
        "close": 22.51,
        "high": 22.51,
        "low": 21.35,
        "volume": 1843630.0,
    }


def test_fetch_kline_posts_gethis_flag():
    seen: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.content)
        return httpx.Response(200, json=kline_payload())

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await lb.fetch_kline(client, ["002268", "000521"])

    asyncio.run(run())
    assert seen[0] == b"codes=002268%2C000521&gethis=1"
