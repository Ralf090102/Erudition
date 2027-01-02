"""A process of this suite ends itself when it holds more memory than any test needs, or when what started it is gone.

A module broken on purpose collected memory without end. The time limit ended `uv run` alone: pytest and its two workers
went on, seen by nobody, until they held 50 GB each and the Mac stopped (2027-01-02)."""

from __future__ import annotations

import os
import sys
import threading
import time

MOST = 4 * 2**30
"""The whole suite runs below it, in CI and on the Mac. Ten workers at the limit would still be too much for 16 GB, so it is a last resort."""


def watch() -> None:
    """From now on, in a thread of its own. Call it where the process still has its real stderr: pytest keeps what a test writes there."""
    if sys.platform == "win32":
        return  # platform: no `resource`, and a process there keeps the number of a parent that is gone
    threading.Thread(target=_watch, args=(os.getppid(), os.dup(2)), daemon=True).start()


def _watch(parent: int, stderr: int) -> None:
    is_left_on_purpose = "UV" not in os.environ and "PYTEST_XDIST_WORKER" not in os.environ
    while True:
        if _most_held() > MOST:
            _end(stderr, f"held more than {MOST >> 20} MB")
        if os.getppid() != parent and not is_left_on_purpose:
            _end(stderr, "was left behind by what started it")
        time.sleep(0.5)


def _most_held() -> int:
    import resource

    most = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return most if sys.platform == "darwin" else most * 1024  # platform: kilobytes everywhere else


def _end(stderr: int, why: str) -> None:
    os.write(stderr, f"\n{os.environ.get('PYTEST_CURRENT_TEST', 'pytest')} {why}, so this process of the run ended itself (tests/own_end.py)\n".encode())
    os._exit(70)
