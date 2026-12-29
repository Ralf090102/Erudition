"""Not part of the suite: check 1 of v23/12, how long a start takes by what its remote does. Prints the medians."""

import os
import statistics
import sys
import threading
import time

import pytest

from test_catchup import NOTE, Network, git, two, until, write  # noqa: F401
from erudition import syncing

TIMES = int(os.environ.get("CATCHUP_TIMES", "10"))


@pytest.mark.parametrize("hook", ["session-start", "repo-start"])
def test_times(two, hook, capsys):  # noqa: F811
    network = Network(two.tmp / "network")
    manifest = two.vault / "System/machines.toml"
    on = manifest.read_text(encoding="utf-8")
    place = {"cwd": str(two.vault)} if hook == "session-start" else {}

    def none():
        git(two.vault, "branch", "--unset-upstream")

    def quick():
        network.silent = False

    def slow():
        network.silent = True
        timers.append(threading.Timer(5, setattr, (network, "silent", False)))
        timers[-1].start()

    def dead():
        network.silent = True

    def failing():
        network.silent, network.broken = False, True

    def held():
        locks.append(syncing.lock(two.vault, 1))
        locks[-1].__enter__()

    timers, locks = [], []
    took: dict[str, list[float]] = {}
    for n in range(TIMES):
        for state in (none, quick, slow, dead, failing, held):
            git(two.vault, "config", "remote.origin.uploadpack", network.command)
            state()
            began = time.monotonic()
            two.process(hook, session_id=f"{state.__name__}-{n}", source="startup", **place)
            took.setdefault(state.__name__, []).append((time.monotonic() - began) * 1000)
            while locks:
                locks.pop().__exit__(None, None, None)
            while timers:
                timers.pop().join()
            network.silent = network.broken = False
            until(two.is_quiet)
            if state is none:
                git(two.vault, "branch", "--set-upstream-to=origin/main")
    with capsys.disabled():
        print(f"\n{sys.platform} {sys.version.split()[0]} {hook}: " + ", ".join(f"{name} {statistics.median(ms):.0f} ms" for name, ms in took.items()))
    assert on
