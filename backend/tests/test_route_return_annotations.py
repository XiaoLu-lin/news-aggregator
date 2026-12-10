"""路由返回注解必须能容纳统一响应 GlobalResponse。

踩过的坑：``reorder_sources`` 的注解写成 ``dict[str, bool]``，实际却返回
``ok(None)`` 的 GlobalResponse（含 None 与多种字段类型）。FastAPI 按注解
做响应校验时抛 ``ResponseValidationError``，前端看到的就是 500。

这里遍历所有返回 dict 的端点，用真实的 ``ok()`` 输出喂给注解做校验，
一次性钉住同类问题：以后谁再把接口注解写窄，测试直接失败。
"""
from __future__ import annotations

import importlib
import inspect
from typing import get_origin, get_type_hints

from pydantic import TypeAdapter, ValidationError

from app.core.exception import ok

ROUTER_MODULES = [
    "app.modules.auth.router",
    "app.modules.calendar.router",
    "app.modules.etf_breadth.router",
    "app.modules.health.router",
    "app.modules.ingestion.router",
    "app.modules.lianban.router",
    "app.modules.market_sentiment.router",
    "app.modules.news.router",
    "app.modules.stock.router",
]

# 覆盖 ok() 最常见的两种形态：data=None 与 data 为对象
PAYLOADS = [ok(), ok({"items": [], "count": 0})]


def test_all_dict_routes_accept_global_response() -> None:
    offenders: list[str] = []
    for module_name in ROUTER_MODULES:
        module = importlib.import_module(module_name)
        for name, fn in vars(module).items():
            if not inspect.isfunction(fn) or fn.__module__ != module_name:
                continue
            ret = get_type_hints(fn).get("return")
            if get_origin(ret) is not dict:
                continue
            adapter = TypeAdapter(ret)
            for payload in PAYLOADS:
                try:
                    adapter.validate_python(payload)
                except ValidationError as exc:
                    offenders.append(
                        f"{module_name}.{name} 注解 {ret} 拒绝 GlobalResponse: "
                        f"{exc.errors()[0]['msg']}"
                    )
                    break

    assert not offenders, "以下路由返回注解无法容纳 GlobalResponse:\n" + "\n".join(offenders)
