"""The paired growth ratio of ``tests/selfcert/test_linear.py`` (stage 2b, ruling R-2.e, interface I21).

``paired(small, large)`` makes one unmeasured warm-up call of each callable, then takes alternating samples (small, large,
small, large, ...), each after the package's caches are emptied and under ``gc.freeze`` (unfrozen after), and returns the
median of the per-pair ratios ``large_i / max(small_i, floor)`` with both series of walls. These tests drive it with an
injected clock, so every value below is exact."""
from __future__ import annotations

import gc
import statistics

import pytest

from . import test_linear
from .test_linear import paired


def _clock(walls, log=None):
    """A clock that advances by each wall in turn between a start and a stop reading (and logs every reading)."""
    readings = []
    now = 0.0
    for wall in walls:
        readings += [now, now + wall]
        now += wall + 1.0
    it = iter(readings)

    def clock():
        if log is not None:
            log.append("clock")
        return next(it)
    return clock


def _interleave(small, large):
    out = []
    for s, b in zip(small, large):
        out += [s, b]
    return out


def test_the_ratio_is_the_median_of_the_per_pair_ratios():
    small_walls, large_walls = [1, 1, 1, 1, 1], [4, 4, 9, 4, 4]
    ratio, small, large = paired(lambda: None, lambda: None, clock=_clock(_interleave(small_walls, large_walls)))
    assert ratio == 4.0
    assert statistics.median(large) == 4.0
    assert small == (1.0, 1.0, 1.0, 1.0, 1.0)
    assert large == (4.0, 4.0, 9.0, 4.0, 4.0)


def test_times_under_the_50_ms_floor_are_noise():
    ratio, small, large = paired(lambda: None, lambda: None, pairs=5,
                                 clock=_clock(_interleave([0.01] * 5, [0.04] * 5)))
    assert ratio == pytest.approx(0.8, abs=1e-12)
    assert len(small) == len(large) == 5


def test_the_defaults_are_five_pairs_and_a_50_ms_floor():
    ratio, small, large = paired(lambda: None, lambda: None, clock=_clock(_interleave([0.0] * 5, [0.1] * 5)))
    assert (len(small), len(large)) == (5, 5)
    assert ratio == pytest.approx(2.0, abs=1e-12)


def test_the_order_of_the_calls(monkeypatch):
    """One unmeasured call of each, then small, large, small, large, ... (10 measured calls), each after the caches are
    emptied and under ``gc.freeze``, the clock read around the call alone, the heap unfrozen after it."""
    log = []
    monkeypatch.setattr(test_linear, "empty_caches", lambda: log.append("empty"))
    monkeypatch.setattr(gc, "freeze", lambda: log.append("freeze"))
    monkeypatch.setattr(gc, "unfreeze", lambda: log.append("unfreeze"))
    paired(lambda: log.append("small"), lambda: log.append("large"), clock=_clock([1.0] * 10, log))
    calls = [entry for entry in log if entry in ("small", "large")]
    assert calls == ["small", "large"] + ["small", "large"] * 5
    assert len(calls) - 2 == 10
    sample = lambda name: ["empty", "freeze", "clock", name, "clock", "unfreeze"]  # noqa: E731
    assert log == ["small", "large"] + (sample("small") + sample("large")) * 5


def test_a_measured_call_that_raises_still_unfreezes_the_heap():
    count = gc.get_freeze_count()
    calls = []

    def large():
        calls.append(1)
        if len(calls) > 1:
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        paired(lambda: None, large)
    assert gc.get_freeze_count() <= count


def test_three_pairs_take_six_measured_calls():
    ratio, small, large = paired(lambda: None, lambda: None, pairs=3, clock=_clock(_interleave([1, 2, 1], [3, 4, 6])))
    assert (small, large) == ((1.0, 2.0, 1.0), (3.0, 4.0, 6.0))
    assert ratio == 3.0
