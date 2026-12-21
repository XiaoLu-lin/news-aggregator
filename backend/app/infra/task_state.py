"""后台常驻任务心跳注册表（进程内存，不落库）。

各清理/采集循环每跑完一轮 report 一次，管理后台的「系统运维」页
读取 snapshot 展示上次执行时间与结果。单 worker 部署，内存态即真值。
"""
from __future__ import annotations

import time
from typing import Any

_STATES: dict[str, dict[str, Any]] = {}


def report(name: str, *, ok: bool = True, error: str = "") -> None:
    """记录一次任务执行结果。"""
    _STATES[name] = {"last_run_at": int(time.time()), "ok": ok, "error": error[:300]}


def snapshot() -> dict[str, dict[str, Any]]:
    return {name: dict(state) for name, state in _STATES.items()}


__all__ = ["report", "snapshot"]
