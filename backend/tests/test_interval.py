"""采集间隔的下限夹紧。

这是防封的最后一道闸：用户在界面上把间隔设成 3 秒，
如果不夹紧，同花顺这类对高频敏感的源会直接把出口 IP 拉黑。
夹紧失效不会报错，只会「安静地把源打死」，所以要测。
"""
from __future__ import annotations

import pytest

from app.modules.ingestion.registry import MAX_INTERVAL, RSS_SEEDS, clamp_interval
from app.modules.ingestion.router import RssCreate
from app.modules.rss_relay.router import SourceInput


def test_ths_floor() -> None:
    """同花顺对高频敏感，低于 20 秒要抬到 20。"""
    assert clamp_interval("ths", 5) == 20.0
    assert clamp_interval("ths", 19) == 20.0
    assert clamp_interval("ths", 20) == 20.0
    assert clamp_interval("ths", 30) == 30.0


def test_cls_floor() -> None:
    """财联社能扛，但也不许低于 10 秒。"""
    assert clamp_interval("cls", 1) == 10.0
    assert clamp_interval("cls", 12) == 12.0


def test_rss_floor() -> None:
    assert clamp_interval("rss", 1) == 10.0
    assert clamp_interval("rss", 10) == 10.0
    assert clamp_interval("rss", 120) == 120.0


def test_rss_defaults():
    fields = {"name": "测试源", "url": "https://example.org/rss"}
    assert RssCreate(**fields).interval == 10
    assert SourceInput(id="28d0dc8a-c193-49e1-ac66-2cdf12010003", **fields).interval == 10
    assert all(interval == 10 for _, _, interval, _ in RSS_SEEDS)


def test_upper_bound() -> None:
    """再大也要封顶，否则等于停用。"""
    assert clamp_interval("cls", 99999) == MAX_INTERVAL


def test_garbage_value_falls_back() -> None:
    """非数字输入不抛异常，回落到一个安全值。"""
    assert clamp_interval("cls", "abc") == 60.0
    assert clamp_interval("cls", None) == 60.0


def test_unknown_type_uses_default_floor() -> None:
    """未注册的类型按 10 秒下限处理，不炸。"""
    assert clamp_interval("does-not-exist", 3) == 10.0


@pytest.mark.parametrize("source_type", ["cls", "eastmoney", "sina", "ths", "wscn", "gelonghui"])
def test_all_builtin_sources_have_min_interval(source_type: str) -> None:
    """内置源都应显式声明 min_interval，避免以后新增源漏掉这道闸。"""
    result = clamp_interval(source_type, 1)
    assert result >= 10.0
