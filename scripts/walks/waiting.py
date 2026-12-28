"""What the server of a walk waits for beside the disk: Tailscale and other
machines, each played, and all of it by the walk's clock. It is the server's
side of `tailnet.py`, in the forked process.

`Waits` says whether the switch's part of the server is at work now, or stands
still until the walk lets time go on. That is what a step waits for."""

from __future__ import annotations

import json
import ssl
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

ANSWERS_IN, CHANGES_IN, WITHIN = 3.0, 6.0, 5.0
"""Seconds that the server waits for Tailscale's word, for a change that it
makes, and for another machine."""
SLOWLY = 1.0
"""Seconds until a slow Tailscale answers."""
AT_MOST = 30.0
"""Real seconds that the stand-in has."""
STANDS_STILL = 0.1
"""Real seconds after which one that isn't waiting itself, but beside one that
is, counts as held up by that one."""


class Waits:
    def __init__(self, clock: Any):
        self.clock, self.real = clock, time.perf_counter
        self.at_work: set[int] = set()
        """The threads that do something for the switch, a code or a pairing."""
        self.until: dict[int, tuple[float, bool]] = {}
        """Until when each of them waits, and whether others may have to wait for it."""
        self.is_held: Callable[[], bool] = lambda: False
        self.changed_at = 0.0

    @contextmanager
    def works(self) -> Iterator[None]:
        me = threading.get_ident()
        self.at_work.add(me)
        self.changed_at = self.real()
        try:
            yield
        finally:
            self.at_work.discard(me)
            self.changed_at = self.real()

    def wait(self, seconds: float, is_over: Callable[[], bool] = lambda: False, holds_up: bool = False) -> bool:
        """Until so much of the walk's time went by, or `is_over`; whether it is."""
        me, until = threading.get_ident(), self.clock.deadlines() + seconds
        self.until[me] = until, holds_up
        try:
            while not is_over() and self.clock.deadlines() < until:
                time.sleep(0.003)
            return is_over()
        finally:
            self.changed_at = self.real()
            self.until.pop(me, None)

    @property
    def are_over(self) -> bool:
        """Whether nothing is done now that needs no more of the walk's time."""
        now, until = self.clock.deadlines(), dict(self.until)
        if not [one for one in self.at_work if one not in until or until[one][0] <= now]:
            return True
        may_be_held_up = self.is_held() or any(holds_up and at > now for at, holds_up in until.values())
        return may_be_held_up and self.real() - self.changed_at > STANDS_STILL


class Event(threading.Event):
    """One that is waited for by the walk's clock."""

    waits: Waits

    def wait(self, timeout: float | None = None) -> bool:
        return self.waits.wait(float("inf") if timeout is None else timeout, self.is_set)


class Thread(threading.Thread):
    """One of the switch's, which counts as at work and is waited for by the walk's clock."""

    waits: Waits

    def run(self) -> None:
        with self.waits.works():
            super().run()

    def join(self, timeout: float | None = None) -> None:
        self.waits.wait(float("inf") if timeout is None else timeout, lambda: not self.is_alive())


def stand_in(waits: Waits, command: tuple[str, ...], run: Callable[..., Any]) -> Callable[..., Any]:
    """`summarise.run` for Tailscale alone: it starts the walk's stand-in and
    nothing else, and the time it takes is the walk's."""
    at = Path(command[-1])

    def plays() -> list[str]:
        return list(json.loads(at.read_text(encoding="utf-8"))["plays"])

    def runs(argv: list[str], prompt: str, timeout: float, cwd: str | None, env: dict[str, str], grace: float = 0) -> Any:
        if tuple(argv[:len(command)]) != command:
            raise AssertionError(f"a walk starts no other Tailscale: {argv[:1]}")
        asked, modes = argv[len(command):], plays()
        is_change = asked[0] == "serve" and asked[1] != "status"
        if "slow" in modes:
            waits.wait(SLOWLY, holds_up=True)
        if "mute" in modes or is_change and "silent" in modes:
            waits.wait(timeout, holds_up=True)
            raise subprocess.TimeoutExpired(argv, timeout)
        if is_change and "after" in modes:
            _changes(argv, at)
            waits.wait(timeout, holds_up=True)
            raise subprocess.TimeoutExpired(argv, timeout)
        return run(argv, prompt, AT_MOST, cwd, env, grace)

    return runs


def _changes(argv: list[str], at: Path) -> None:
    """The stand-in makes the change, and is ended before it says so."""
    before = at.stat().st_ino
    process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until = time.perf_counter() + AT_MOST
    while process.poll() is None and at.stat().st_ino == before and time.perf_counter() < until:
        time.sleep(0.003)
    process.kill()
    process.wait()


def way(said: str, waits: Waits, door: ModuleType, tailscale: ModuleType, ui: ModuleType, today: Callable[[], float]) -> Any:
    """The server's way into the tailnet that `tailnet.Net.environment` tells of."""
    import ui_world

    given = json.loads(said)
    command = tuple(given["command"])
    tailscale.PORTS = range(*given["doors"])
    tailscale.summarise = SimpleNamespace(run=stand_in(waits, command, tailscale.summarise.run))
    Event.waits = Thread.waits = waits
    door.threading = SimpleNamespace(**{**vars(threading), "Event": Event, "Thread": Thread})
    dials = ui_world.dialer(Path(given["folder"]), given["relay"])
    made, machines = door.Host.__init__, ui.Handler._machines

    def host(self: Any, *args: Any, **more: Any) -> None:
        made(self, *args, **more)
        self.clock, self.pages = today, range(1024, 65536)  # each machine's server has ports of its own here, and all have the same ones in the product

    def asked(self: Any, path: str) -> None:
        with waits.works():
            machines(self, path)

    def dial(name: str, port: int, within: float) -> Any:
        """A machine that sleeps gives no answer, for as long as one waits."""
        me = next((one for one in map(_read, Path(given["folder"]).glob("*.json")) if one["name"] == name), None)
        if me and not me["online"]:
            waits.wait(within)
            raise TimeoutError("timed out")
        return dials(name, port, within)

    door.Host.__init__, ui.Handler._machines = host, asked
    return door.Way(tailscale.Tailscale(command, ANSWERS_IN, CHANGES_IN), dial, lambda: ssl.create_default_context(cafile=given["trusted"]), WITHIN)


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))
