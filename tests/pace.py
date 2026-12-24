"""Time limits in the machine's own pace. A text built to be slow to read
takes a reader that is wrong seconds to minutes, and one that is right next to
nothing. A limit in seconds between the two holds for one machine: CI's Macs
took up to 100 times as long over a large text as a fast one (2026-12-23)."""

from __future__ import annotations

import contextlib
import gc
import itertools
import re
import sys
import time
from collections.abc import Callable, Iterator

MEGABYTE = "a/b.c [d] `e` " * 75_000
SLOW = 40
"""Passes that no hostile text may take. On 2026-12-23 the readers took at most
4 here, and each one broken on purpose took from 62 to 458 for some text."""


ENOUGH = 0.15 if sys.platform == "win32" else 0.0
"""Seconds a run is measured for: Windows counts processor time in steps of
15.6 ms, and work shorter than that took none or a whole one."""


def seconds(work: Callable[[], object]) -> float:
    """The best of three runs of `work`, in processor time."""
    with no_tidying():
        return min(_a_run(work) for _ in range(3))


@contextlib.contextmanager
def no_tidying() -> Iterator[None]:
    """Python looks for objects that nobody uses while work makes new ones,
    and the look takes as long as the process is large: after 3,800 tests it
    took most of a run on CI (2026-12-24). It also calls whom it finds in
    `gc.callbacks`, Hypothesis among them, and drops an error raised there."""
    was_on = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was_on:
            gc.enable()


def _a_run(work: Callable[[], object]) -> float:
    begun = time.process_time()
    for times in itertools.count(1):
        work()
        spent = time.process_time() - begun
        if spent >= ENOUGH:
            return spent / times
    raise AssertionError


def a_pass() -> float:
    """The seconds it takes here and now to split a megabyte of text into its
    words and signs."""
    return seconds(lambda: re.findall(r"\w+|\W", MEGABYTE))


def passes(work: Callable[[], object]) -> float:
    return seconds(work) / a_pass()
