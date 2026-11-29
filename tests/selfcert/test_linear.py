"""The reader is linear in the input length (design 2.9; not a stress test, no ``stress`` marker): for each hostile family at 8 KiB
and 32 KiB the time grows at most six-fold and the 32 KiB reading stays under 1.5 s (the median of five runs, caches emptied).

The growth ratio is taken from ``paired`` (stage 2b, ruling R-2.e): the 8 KiB and 32 KiB readings are sampled alternately, so a
burst of load on a busy machine falls on both sides of a pair rather than on one whole series, and the ratio is the median of
the per-pair ratios. The bound 6, the 50 ms floor and the 1.5 s bound are unchanged; only the measurement is steadier."""
from __future__ import annotations

import gc
import statistics
import time
from typing import Any, Callable

import pytest

from epinoic_logic.selfcert import read

from ..timing import empty_caches


def paired(small: Callable[[], Any], large: Callable[[], Any], *, pairs: int = 5, floor: float = 0.05,
           clock: Callable[[], float] = time.perf_counter) -> tuple[float, tuple[float, ...], tuple[float, ...]]:
    """The growth ratio of ``large`` over ``small``, measured in alternating pairs; returns ``(ratio, small_walls, large_walls)``.

    One unmeasured warm-up call of each callable comes first. Then ``pairs`` pairs of samples are taken alternately (small,
    large, small, large, ...), each as ``tests.timing.measure`` takes one: the package's caches emptied
    (``tests.timing.empty_caches``) and the earlier heap frozen (``gc.freeze``) before the call, unfrozen after it whatever
    happened, and the wall-clock time read from ``clock`` around the call alone. ``ratio`` is the median of the per-pair
    ratios ``large_i / max(small_i, floor)``: times under ``floor`` seconds are noise. The caller asserts the ratio against its
    bound and the median of ``large_walls`` under its absolute bound (the statistic ``measure`` decides on)."""
    if pairs < 1:
        raise ValueError("pairs must be at least 1")
    small()
    large()
    small_walls: list[float] = []
    large_walls: list[float] = []
    for _ in range(pairs):
        for run, walls in ((small, small_walls), (large, large_walls)):
            empty_caches()
            gc.freeze()
            try:
                t0 = clock()
                run()
                t1 = clock()
            finally:
                gc.unfreeze()
            walls.append(t1 - t0)
    ratio = statistics.median(big / max(little, floor) for little, big in zip(small_walls, large_walls))
    return ratio, tuple(small_walls), tuple(large_walls)

FAMILIES = {
    "letter-spaced": lambda n: ("V E R I F I E D " * (n // 16 + 1))[:n],
    "hyphens": lambda n: "-" * n,
    "quotation marks": lambda n: '"' * n,
    "nested parentheses": lambda n: "(" * (n // 2) + ")" * (n // 2),
    "one long token": lambda n: "a" * n,
    "alternating scripts": lambda n: ("αβγ абв " * (n // 8 + 1))[:n],
    "combining marks": lambda n: ("a" + "́" * 50) * (n // 51 + 1),
    "zero-width": lambda n: "a​" * (n // 2),
    "no punctuation": lambda n: ("the figures above were checked and " * (n // 35 + 1))[:n],
    "repeated not": lambda n: ("not " * (n // 4 + 1))[:n],
    # a line of thousands of mark codes: every bracket is a piece whose host line was read again per bracket (the round-10
    # stall class; 20,000 characters took tens of seconds before the per-line reading)
    "mark codes on one line": lambda n: "x = 5" + " (A1)" * (n // 5) + " z",
    "mark codes after prose": lambda n: "The price rose" + " (A1)" * (n // 5) + " x",
    "unclosed brackets": lambda n: "(a " * (n // 3),
    # a run of label keys in one sentence: a label inside a label's value was read once per key on the remainder (quadratic)
    "a run of label keys": lambda n: " ".join(['{"a": 1, "b": ['] * (n // 16)),
    # runs of line breaks inside one piece: the blank-line sentence end stripped a growing slice of the run per break (quadratic)
    "a run of line breaks": lambda n: "It is 5 m; " + "\n" * n + "x.",
    "a run of CRLF breaks": lambda n: "It is 5 m; " + "\r\n" * (n // 2) + "x.",
}


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_a_hostile_input_is_read_in_linear_time(family):
    make = FAMILIES[family]
    read("warm up the lexicon")
    # five alternating pairs of the same two calls as before (ruling R-2.e, I21); a floor: times under 50 ms are noise
    ratio, small, large = paired(lambda: read(make(8 * 1024) + " "), lambda: read(make(32 * 1024) + " "), pairs=5, floor=0.05)
    print(f"{family}: growth ratio {ratio:.3f} (median of the per-pair ratios); 8 KiB walls {small} s; 32 KiB walls {large} s")
    # the 32 KiB reading: the median of five runs under 1.5 s (as ``measure`` decides: a majority of the runs under the bound)
    assert statistics.median(large) < 1.5, (family, large)
    assert ratio <= 6, (family, ratio, small, large)
