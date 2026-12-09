"""健康判定与退避策略。

这两处决定「界面上的红点该不该亮」以及「抖动后多久能自愈」。
之前的实现是累计失败 3 次就报故障、退避封顶 300 秒，
结果是财联社因为代理抖了一下，红了整整 4 分钟——比不报还糟。
"""
from __future__ import annotations

from collections import deque

from app.modules.ingestion.models import Source
from app.modules.ingestion.router import (
    DEGRADE_FAIL_RATIO,
    DEGRADE_MIN_SAMPLES,
    degraded_keys,
    failing_keys,
)
from app.modules.ingestion.scheduler import MAX_ERROR_BACKOFF, next_error_backoff


class FakeSource:
    """只带一个结果窗口的假源，够 degraded_keys 用。"""

    def __init__(self, results: list[bool]) -> None:
        self.recent_results = deque(results, maxlen=10)


def test_single_blip_is_not_degraded() -> None:
    """十来次里偶发一两次失败，不该判定为故障。"""
    assert degraded_keys({"cls": FakeSource([True] * 8 + [False, False])}) == []


def test_early_samples_not_judged() -> None:
    """刚启动只有一两次采样，不下结论。"""
    assert degraded_keys({"cls": FakeSource([False, False])}) == []


def test_persistent_failure_is_degraded() -> None:
    """连续大面积失败才算真挂。"""
    assert degraded_keys({"cls": FakeSource([False] * 8 + [True] * 2)}) == ["cls"]


def test_threshold_boundary() -> None:
    """正好达到失败比例阈值应当判故障。"""
    fail_n = int(DEGRADE_MIN_SAMPLES * DEGRADE_FAIL_RATIO)
    results = [False] * fail_n + [True] * (DEGRADE_MIN_SAMPLES - fail_n)
    assert degraded_keys({"x": FakeSource(results)}) == ["x"]


def test_recovery_clears_degraded() -> None:
    """恢复后成功占多数，应自动摘掉故障标记。"""
    assert degraded_keys({"x": FakeSource([False] * 4 + [True] * 6)}) == []
    # 6 失败 / 10 正好等于阈值，仍算故障
    assert degraded_keys({"x": FakeSource([False] * 6 + [True] * 4)}) == ["x"]


def test_backoff_doubles() -> None:
    """首次失败至少在正常间隔的两倍以上。"""
    assert next_error_backoff(12.0, 12.0) == 24.0
    assert next_error_backoff(24.0, 12.0) == 48.0


def test_backoff_caps() -> None:
    """连续失败要封顶，不能无限增长。"""
    backoff = 12.0
    for _ in range(20):
        backoff = next_error_backoff(backoff, 12.0)
    assert backoff == MAX_ERROR_BACKOFF


def test_backoff_never_shorter_than_interval() -> None:
    """退避不低于该源正常间隔：600 秒一抓的源出错后不该 120 秒就去撞一次。"""
    assert next_error_backoff(300.0, 600.0) == 600.0
    assert next_error_backoff(30.0, 120.0) == 120.0


def _source_row(
    ident: str, user: str, *, enabled: bool = True, fail_count: int = 0
) -> Source:
    """构造一行 sources，够 failing_keys 用（不落库、不 flush）。"""
    return Source(
        id=ident,
        user_id=user,
        type="rss",
        name="测试源",
        enabled=enabled,
        visible=True,
        interval=60.0,
        sort=0,
        config="{}",
        builtin=False,
        last_ok=0,
        last_error=None,
        fail_count=fail_count,
        fetched=0,
    )


def test_failing_keys_strips_user_prefix() -> None:
    """/healthz 是公开端点，失败源只能以裸键输出，不能带用户前缀。"""
    assert failing_keys([_source_row("u-1:jin10", "u-1", fail_count=2)]) == ["jin10"]


def test_failing_keys_dedups_same_source_across_users() -> None:
    """多个用户配了同一个源，列表里只该出现一次。"""
    rows = [
        _source_row("u-1:jin10", "u-1", fail_count=1),
        _source_row("u-2:jin10", "u-2", fail_count=3),
    ]
    assert failing_keys(rows) == ["jin10"]


def test_failing_keys_ignores_disabled_and_healthy() -> None:
    """停用的源不采集、健康的源没失败，都不该出现在失败列表里。"""
    rows = [
        _source_row("u-1:ths", "u-1", enabled=False, fail_count=5),
        _source_row("u-1:cls", "u-1", fail_count=0),
    ]
    assert failing_keys(rows) == []
