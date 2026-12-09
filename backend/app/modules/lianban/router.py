"""连板天梯接口：当日实时 / 历史快照共用同一入口。"""
from __future__ import annotations

import asyncio
import re
from datetime import date as date_cls
from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from ...core.exception import ApplicationError, BadRequestError, UpstreamError, ok
from ...infra.database import SessionLocal
from ..auth.dependencies import get_current_user
from .service import (
    MAX_CODES,
    MAX_RANGE_DAYS,
    get_kline,
    get_ladder,
    get_range,
)

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/api/lianban")
async def api_lianban(
    request: Request,
    date: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    refresh: bool = Query(default=False, description="绕过 TTL 强制重拉并覆盖当天快照"),
) -> dict[str, Any]:
    """某交易日的连板天梯。

    不传 date 拉最新并落盘；传 date 只读快照，没有就明确报「暂无快照」，
    不回落到当天，免得日期箭头指到 12-08 却看到 12-09 的数据。
    """
    try:
        async with asyncio.timeout(25):
            data = await get_ladder(
                request.app.state.manager.client, SessionLocal, day=date, refresh=refresh
            )
            return ok(dict(data))
    except ApplicationError:
        raise
    except TimeoutError as exc:
        raise UpstreamError("连板天梯源站响应超时，请稍后重试") from exc
    except Exception as exc:  # noqa: BLE001 - 源站故障要把原因原样带给前端
        raise UpstreamError(f"连板天梯暂时不可用：{type(exc).__name__}: {exc}") from exc


def _parse_day(value: str, label: str) -> date_cls:
    try:
        return date_cls.fromisoformat(value)
    except ValueError as exc:
        raise BadRequestError(f"{label}格式应为 YYYY-MM-DD") from exc


@router.get("/api/lianban/range")
async def api_lianban_range(
    request: Request,
    start: str = Query(description="起始交易日 YYYY-MM-DD"),
    end: str = Query(description="结束交易日 YYYY-MM-DD"),
    refresh: bool = Query(default=False, description="绕过缓存强制重拉"),
) -> dict[str, Any]:
    """多日连板矩阵（高度 × 交易日）。只含封板成功的股票。"""
    start_day = _parse_day(start, "开始日期")
    end_day = _parse_day(end, "结束日期")
    if start_day > end_day:
        raise BadRequestError("开始日期不能晚于结束日期")
    if (end_day - start_day).days > MAX_RANGE_DAYS:
        raise BadRequestError(f"查询区间不能超过 {MAX_RANGE_DAYS} 天")

    try:
        async with asyncio.timeout(25):
            data = await get_range(
                request.app.state.manager.client, start, end, refresh=refresh
            )
            return ok(dict(data))
    except ApplicationError:
        raise
    except TimeoutError as exc:
        raise UpstreamError("多日连板源站响应超时，请稍后重试") from exc
    except Exception as exc:  # noqa: BLE001
        raise UpstreamError(f"多日连板暂时不可用：{type(exc).__name__}: {exc}") from exc


@router.get("/api/lianban/kline")
async def api_lianban_kline(
    request: Request,
    codes: str = Query(description="逗号分隔的 6 位股票代码"),
    refresh: bool = Query(default=False, description="绕过缓存强制重拉"),
) -> dict[str, Any]:
    """批量 K 线（含近 20 个交易日历史），供列表视图画走势。"""
    parsed = [code.strip() for code in codes.split(",") if code.strip()]
    if not parsed or len(parsed) > MAX_CODES:
        raise BadRequestError(f"股票代码数量应在 1–{MAX_CODES} 之间")
    if any(not re.fullmatch(r"\d{6}", code) for code in parsed):
        raise BadRequestError("股票代码应为 6 位数字，用逗号分隔")

    try:
        async with asyncio.timeout(25):
            items = await get_kline(
                request.app.state.manager.client, parsed, refresh=refresh
            )
            return ok({"codes": parsed, "items": items})
    except ApplicationError:
        raise
    except TimeoutError as exc:
        raise UpstreamError("K 线源站响应超时，请稍后重试") from exc
    except Exception as exc:  # noqa: BLE001
        raise UpstreamError(f"K 线暂时不可用：{type(exc).__name__}: {exc}") from exc
