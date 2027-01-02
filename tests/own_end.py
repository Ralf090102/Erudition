"""A process of this suite ends itself when it holds more memory than any test needs, or when what started it is gone.

A module broken on purpose collected memory without end. The time limit ended `uv run` alone: pytest and its two workers
went on, seen by nobody, until they held 50 GB each and the Mac stopped (2027-01-02)."""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Callable
from os import _exit, getppid, write
from time import sleep  # by its name, as those of `os`: a test may put another in the module's place, and this thread runs beside every test

MOST = 4 * 2**30
"""The whole suite runs below it, in CI and on the Mac. Ten workers at the limit would still be too much for 16 GB, so it is a last resort."""


def watch() -> None:
    """From now on, in a thread of its own. Call it before the first test, where the process still has its real stderr: pytest keeps what
    a test writes there."""
    if sys.platform == "win32":
        return  # platform: no `resource`, and a process there keeps the number of a parent that is gone
    is_left_on_purpose = "UV" not in os.environ and "PYTEST_XDIST_WORKER" not in os.environ
    threading.Thread(target=_watch, args=(None if is_left_on_purpose else getppid(), os.dup(2), _meter()), daemon=True).start()


def _watch(parent: int | None, stderr: int, most_held: Callable[[], int]) -> None:
    while True:
        if most_held() > MOST:
            _end(stderr, f"held more than {MOST >> 20} MB")
        if parent is not None and getppid() != parent:
            _end(stderr, "was left behind by what started it")
        sleep(0.5)


def _meter() -> Callable[[], int]:
    """What says how many bytes this process held at most. The system is asked for its name here, once: many tests play another one."""
    from resource import RUSAGE_SELF, getrusage

    unit = 1 if sys.platform == "darwin" else 1024  # platform: kilobytes everywhere else
    return lambda: getrusage(RUSAGE_SELF).ru_maxrss * unit


def _end(stderr: int, why: str) -> None:
    write(stderr, f"\n{os.environ.get('PYTEST_CURRENT_TEST', 'pytest')} {why}, so this process of the run ended itself (tests/own_end.py)\n".encode())
    _exit(70)
