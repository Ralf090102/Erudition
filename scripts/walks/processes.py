"""The processes of a run, known by their numbers and when they began.

A number alone can be another program's by now, and a command line that names
the run's folder can be anybody's. So the run says which processes it started,
and `Watched` follows what these start in turn, by parent and by group, for as
long as the run goes on. Only what was seen to come from them is ever ended."""

from __future__ import annotations

import datetime as dt
import os
import signal
import subprocess
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import NamedTuple

SAME = 2.0
"""Seconds: Linux tells the start of one process now and then a second apart."""


class Process(NamedTuple):
    pid: int
    parent: int
    group: int
    began: float
    kb: int
    command: str


def every() -> list[Process]:
    # platform: Linux' `ps` cuts each line at the width that COLUMNS names, unless `-ww` says not to (procps 4.0.4).
    said = subprocess.run(["ps", "-axwwo", "pid=,ppid=,pgid=,rss=,stat=,lstart=,command="], capture_output=True, text=True, errors="replace",
                          stdin=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C", "TZ": "UTC"}, check=False).stdout
    found = []
    for line in said.splitlines():
        words = line.split(None, 10)
        if len(words) < 10 or words[4].startswith("Z"):  # it ended, and its parent hasn't heard of it yet
            continue
        began = dt.datetime.strptime(" ".join(words[5:10]), "%a %b %d %H:%M:%S %Y").replace(tzinfo=dt.timezone.utc).timestamp()
        found.append(Process(int(words[0]), int(words[1]), int(words[2]), began, int(words[3]), words[10] if len(words) > 10 else ""))
    return found


def began(pid: int) -> float | None:
    """When the process with this number began, None when there is none."""
    return next((one.began for one in every() if one.pid == pid), None)


@dataclass
class Watched:
    """Some processes and all that came from them."""

    known: dict[int, float] = field(default_factory=dict)
    """Each number with when its process began."""

    def add(self, pid: int, began: float) -> None:
        self.known[pid] = began

    def is_one(self, one: Process) -> bool:
        return one.pid in self.known and abs(self.known[one.pid] - one.began) <= SAME

    def look(self, them: Iterable[Process] | None = None) -> list[Process]:
        """Those that are there now, after what they started since the last
        look is known too: by its parent, or by its group when that is one of
        theirs."""
        them = list(every() if them is None else them)
        while True:
            here = {one.pid: one for one in them if self.is_one(one)}
            more = [one for one in them if one.pid not in here and any(one.began >= its.began - SAME for its in (here.get(one.parent), self._leader(one, here)) if its)]
            if not more:
                return list(here.values())
            for one in more:
                self.add(one.pid, one.began)

    def _leader(self, one: Process, here: dict[int, Process]) -> Process | None:
        """One of theirs that is in the same group, when that group was made by one of theirs."""
        if one.group not in self.known:
            return None
        return next((its for its in here.values() if its.group == one.group), None)

    def end(self, within: float = 5.0) -> list[Process]:
        """End them all, and what they start meanwhile. Those that are left."""
        until = time.monotonic() + within
        while (left := [one for one in self.look() if one.pid != os.getpid()]) and time.monotonic() < until:
            for one in left:
                try:
                    os.kill(one.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    continue
            time.sleep(0.05)
        return left
