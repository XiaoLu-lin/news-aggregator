"""股票详情接口：抽屉里 K 线 / 简介 / 六个 Tab 的聚合入口。"""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from ...core.exception import ApplicationError, UpstreamError, ok
from ..auth.dependencies import get_current_user
from .service import (
    get_announcements,
    get_comments,
    get_concepts,
    get_detail,
    get_news,
    get_yidong,
)

router = APIRouter(dependencies=[Depends(get_current_user)])


def _client(request: Request):
    return request.app.state.manager.client


@router.get("/api/stock/{code}/detail")
async def api_stock_detail(
    request: Request,
    code: str,
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    """K 线 + 简介 + 涨跌停炸 + 尾盘封单。"""
    try:
        async with asyncio.timeout(25):
            data = await get_detail(_client(request), code, refresh=refresh)
            return ok(dict(data))
    except ApplicationError:
        raise
    except TimeoutError as exc:
        raise UpstreamError("股票详情源站响应超时，请稍后重试") from exc
    except Exception as exc:  # noqa: BLE001
        raise UpstreamError(f"股票详情暂时不可用：{type(exc).__name__}: {exc}") from exc


@router.get("/api/stock/{code}/news")
async def api_stock_news(request: Request, code: str) -> dict[str, Any]:
    try:
        async with asyncio.timeout(20):
            items = await get_news(_client(request), code)
            return ok({"items": items})
    except ApplicationError:
        raise
    except TimeoutError as exc:
        raise UpstreamError("资讯源站响应超时") from exc
    except Exception as exc:  # noqa: BLE001
        raise UpstreamError(f"资讯暂时不可用：{type(exc).__name__}: {exc}") from exc


@router.get("/api/stock/{code}/announcements")
async def api_stock_announcements(request: Request, code: str) -> dict[str, Any]:
    try:
        async with asyncio.timeout(20):
            items = await get_announcements(_client(request), code)
            return ok({"items": items})
    except ApplicationError:
        raise
    except TimeoutError as exc:
        raise UpstreamError("公告源站响应超时") from exc
    except Exception as exc:  # noqa: BLE001
        raise UpstreamError(f"公告暂时不可用：{type(exc).__name__}: {exc}") from exc


@router.get("/api/stock/{code}/comments")
async def api_stock_comments(request: Request, code: str) -> dict[str, Any]:
    try:
        async with asyncio.timeout(20):
            items = await get_comments(_client(request), code)
            return ok({"items": items})
    except ApplicationError:
        raise
    except TimeoutError as exc:
        raise UpstreamError("讨论源站响应超时") from exc
    except Exception as exc:  # noqa: BLE001
        raise UpstreamError(f"讨论暂时不可用：{type(exc).__name__}: {exc}") from exc


@router.get("/api/stock/{code}/yidong")
async def api_stock_yidong(request: Request, code: str) -> dict[str, Any]:
    try:
        async with asyncio.timeout(20):
            items = await get_yidong(_client(request), code)
            return ok({"items": items})
    except ApplicationError:
        raise
    except TimeoutError as exc:
        raise UpstreamError("异动源站响应超时") from exc
    except Exception as exc:  # noqa: BLE001
        raise UpstreamError(f"异动暂时不可用：{type(exc).__name__}: {exc}") from exc


@router.get("/api/stock/{code}/concepts")
async def api_stock_concepts(
    request: Request,
    code: str,
    gn: str = Query(description="逗号分隔的概念，如 存储芯片,机器人概念"),
) -> dict[str, Any]:
    try:
        async with asyncio.timeout(25):
            data = await get_concepts(_client(request), code, gn)
            return ok(dict(data))
    except ApplicationError:
        raise
    except TimeoutError as exc:
        raise UpstreamError("概念匹配源站响应超时") from exc
    except Exception as exc:  # noqa: BLE001
        raise UpstreamError(f"概念匹配暂时不可用：{type(exc).__name__}: {exc}") from exc
