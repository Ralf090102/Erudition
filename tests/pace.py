"""Time limits in the machine's own pace. A text built to be slow to read
takes a reader that is wrong seconds to minutes, and one that is right next to
nothing. A limit in seconds between the two holds for one machine: CI's Macs
took up to 100 times as long over a large text as a fast one (2026-12-23)."""

from __future__ import annotations

import re
import time
from collections.abc import Callable

MEGABYTE = "a/b.c [d] `e` " * 75_000
SLOW = 40
"""Passes that no hostile text may take. On 2026-12-23 the readers took at most
4 here, and each one broken on purpose took from 62 to 458 for some text."""


def seconds(work: Callable[[], object]) -> float:
    """The best of three runs of `work`, in processor time."""
    spent = []
    for _ in range(3):
        begun = time.process_time()
        work()
        spent.append(time.process_time() - begun)
    return min(spent)


def a_pass() -> float:
    """The seconds it takes here and now to split a megabyte of text into its
    words and signs."""
    return seconds(lambda: re.findall(r"\w+|\W", MEGABYTE))


def passes(work: Callable[[], object]) -> float:
    return seconds(work) / a_pass()
