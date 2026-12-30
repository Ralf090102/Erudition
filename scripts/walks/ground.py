"""What a walk stands on: one world, its server and its clock. There is no
browser here: `stage.py` adds the tabs, `server.py` asks the server itself.

Time stands still between two calls. A process that is warm beside this one
(`child.py`) forks the server for each start."""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from walks import holds, tailnet, world
from walks.child import CLOCK, TAILNET

HERE = Path(__file__).resolve().parent
PATIENCE = 8000
"""Real milliseconds that a tab waits for an answer before time goes on; one
that needs the walk's time to be given is waited for less (`Ground.patience`)."""
SLICE, LONG_SLICE = 0.5, 2.0
"""How far time goes at once, and how far while much of it is left."""
DELIVERED = 2.0
"""Seconds in which the browser delivers what a page sent as it went."""
BROWSERS_OWN = "the browser's own page"
"""Where a tab is that was loaded while no server was there."""


class Lost(Exception):
    """The ground itself failed: no server, no browser. Never a finding."""


class Machine:
    """One machine of a walk: its world at `root`, and the server that is
    forked for it. `Ground` is the one that is walked, `There` the one that is
    paired with it."""

    name = world.HERE
    elapsed: float
    jumped: float
    later: list[tuple[float, Callable[[], None]]]
    patience: int
    net: tailnet.Net

    def __init__(self, root: Path, pages: range, tailnet: str | None, builds: bool = False):
        """`pages`: the ports that its server chooses from. `tailnet`: the way
        into the walk's; without it the server finds none, whatever the real
        machine has. `builds`: whether its world is still to be built."""
        self.root, self.pages = root, pages
        self.vault = root / "w" / "my-vault"
        self.breeder = subprocess.Popen(
            [sys.executable, str(HERE / "child.py"), str(root), str(pages.start), str(len(pages)), *(["--build", self.name] if builds else [])], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8", env={**os.environ, "TZ": "Europe/Paris", **({TAILNET: tailnet} if tailnet else {})})
        self.pid = 0
        self.link = self.origin = ""
        self.version = ""
        self.broken = ""
        """A fault of `child.BROKEN` that each server gets on purpose."""
        self.about = ""
        """What the next thing that another program does is aimed at."""
        self.wrote = 0
        """How many files other programs wrote: no two get the same time."""
        self.pushed: dict[str, str] = {}
        """What other machines pushed, by its place here: a sync may bring it."""
        self.texts: dict[str, tuple[tuple[int, ...], str]] = {}
        """Each file as it was read last, with what tells that it is still the same."""
        self.stood: set[str] = set()
        """What was on the disk when the walker looked last."""
        self.held_until: dict[str, float] = {}
        """When another program let go of each file that it held."""
        self.held_from: dict[str, float] = {}
        """When it took each for itself."""
        self.sent_off, self.sent_at = 0, 0.0
        """How much pages sent to this server as they went, and when the last did, by the real clock."""

    # --- the world -----------------------------------------------------------

    def begins(self) -> None:
        """The world was just set anew, and nothing happened in it."""
        for them in (self.pushed, self.texts, self.stood, self.held_until, self.held_from):
            them.clear()
        self.version = self.about = ""
        (self.root / "server.log").write_bytes(b"")  # each server only adds to it

    def clear(self) -> None:
        self.kill()

    def close(self) -> None:
        self.clear()
        self.breeder.kill()
        self.breeder.wait()

    @property
    def held_now(self) -> list[Path]:
        """The files of this machine that another program holds."""
        return [path for path in map(Path, holds.OWN) if path.is_relative_to(self.vault.parent)]

    # --- the server ----------------------------------------------------------

    def start(self, version: str | None = None) -> None:
        """Start the server when none runs. It comes back at its address."""
        if self.pid:
            return
        self.version = self.version if version is None else version
        said = self.fork({"version": self.version, "broken": self.broken})
        self.pid, self.link, self.origin = said["pid"], said["link"], "/".join(said["link"].split("/")[:3])
        self.control = socket.create_connection(("127.0.0.1", said["control"]))
        self.lines = self.control.makefile("rw", encoding="utf-8", newline="\n")

    def fork(self, order: dict[str, Any]) -> dict[str, Any]:
        """A server as `child.py` makes it to this order, and where it is. In a
        run with `tests/stalls.py` it stops now and then, but for one that is
        only compared with."""
        assert self.breeder.stdin and self.breeder.stdout
        if "stalls" in sys.modules and "heard" not in order:
            order = {**order, **sys.modules["stalls"].for_a_process(self.root / "stalls.jsonl")}
        self.breeder.stdin.write(json.dumps(order) + "\n")
        self.breeder.stdin.flush()
        said = json.loads(self.breeder.stdout.readline() or "{}")
        if "pid" not in said:
            raise Lost(f"the server didn't start: {(self.root / 'server.log').read_text(encoding='utf-8')[-2000:]}")
        return said

    def kill(self) -> None:
        """End the server at once, with all it started, as a crash does."""
        if not self.pid:
            return
        with suppress(ProcessLookupError):
            os.killpg(self.pid, signal.SIGKILL)
        until = time.monotonic() + 10
        while time.monotonic() < until:
            try:
                os.kill(self.pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.001)
        self.pid = self.sent_off = 0
        self.lines.close()
        self.control.close()

    def working(self) -> list[str]:
        """What the server still does beside answering. What waits until a
        file is free again doesn't count, as time has to go on for that. What
        a page sent as it went does, which the browser delivers on its own."""
        if not self.pid:
            return []
        them = [one for one in self._asks("?") or [] if one != "what waits for a file" or not self.later]
        if self.sent_off and time.monotonic() - self.sent_at < DELIVERED and self._asks("left") < self.sent_off:
            them.append("the last words of a page")
        return them

    def _asks(self, what: str) -> Any:
        self.lines.write(f"{what}\n")
        self.lines.flush()
        return json.loads(self.lines.readline() or "null")

    def rests(self, within: float = 6) -> bool:
        until = time.monotonic() + within
        while self.working():
            if time.monotonic() > until:
                return False
            time.sleep(0.003)
        return True

    def heard(self) -> dict[str, Any]:
        """What the server knows that stands in no file."""
        return dict(self._asks("heard"))

    def why(self, failed: str) -> str:
        """`failed`, as "500 for /api/look", with what the server wrote down of it last."""
        lines = (self.root / "server.log").read_text(encoding="utf-8", errors="replace").splitlines()
        return next((line for line in reversed(lines) if line.startswith(f"{failed}: ")), failed)

    def order(self, path: str, body: dict[str, Any]) -> dict[str, Any] | None:
        """What a hook or a second `erudition ui` tells the server."""
        state = json.loads((self.vault / ".erudition/ui.json").read_text(encoding="utf-8"))
        return self.post(f"/control/{path}", body, {"X-Erudition-Control": state["control"]})

    def post(self, path: str, body: dict[str, Any], headers: dict[str, str]) -> Any:
        """What the server answers at its own address."""
        request = urllib.request.Request(f"{self.origin}{path}", json.dumps(body).encode(), {"Origin": self.origin, "Content-Type": "application/json", **headers})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=30) as answer:
            return json.loads(answer.read() or b"null")

    # --- files ---------------------------------------------------------------

    def text_of(self, path: str) -> str:
        """What stands in it, read once for each time that it is written. Of a
        transcript only whether it was written matters: no page may."""
        now = os.stat(path)
        same = now.st_ino, now.st_mtime_ns, now.st_size, now.st_ctime_ns
        if self.texts.get(path, ((),))[0] != same:
            is_transcript = path.endswith(".jsonl") and Path(path).is_relative_to(self.vault.parent / "home")
            self.texts[path] = same, f"{now.st_mtime_ns} {now.st_size}" if is_transcript else Path(path).read_text(encoding="utf-8")
        return self.texts[path][1]

    def hold(self, path: Path, is_held: bool) -> None:
        """Another program takes this file for itself, or lets it go. That is
        told with the time, once everything is let go that is due by then."""
        if is_held:
            self.text_of(str(path))  # as nobody can read it from here on
        (holds.OWN.add if is_held else holds.OWN.discard)(str(path))
        rel = path.relative_to(self.vault.parent).as_posix()
        self.held_until[rel] = float("inf") if is_held else self.elapsed
        if is_held:
            self.held_from[rel] = self.elapsed
        (self.root / "held").write_text("\n".join(sorted(holds.OWN)), encoding="utf-8")

    def lets_go_after(self, seconds: float, act: Callable[[], None]) -> None:
        """`act` lets go of what the walk holds from now on. An answer that
        waits for it needs the walk's time, so no tab waits long for one."""
        self.patience = 60
        self.later.append((self.elapsed + seconds, act))
        self._tell_time()

    def _tell_time(self) -> None:
        raise NotImplementedError


class Ground(Machine):
    """The machine that is walked, with the clock of the walk and the tailnet."""

    def __init__(self, root: Path, first_port: int, has_tailscale: bool = True):
        self.first_port = first_port
        (root / "clock").write_bytes(bytes(CLOCK.size))
        holds.in_this_process()
        self.elapsed = self.jumped = 0.0
        self.later = []
        self.patience = PATIENCE
        self.hangs = False
        """Whether what had waited for a file still wasn't done when the clock had stood still for it as long as it may."""
        self.net = tailnet.Net(root, lambda: self.elapsed + self.jumped)
        super().__init__(root, world.pages_of(first_port), self.net.environment(world.HERE) if has_tailscale else None)

    def anew(self) -> None:
        """A new world with its server."""
        self.clear()
        holds.OWN.clear()
        world.again(self.root)
        self.net.anew()
        self.begins()
        self.elapsed = self.jumped = 0.0
        self.later.clear()
        self._tell_time()
        self.patience, self.hangs = PATIENCE, False
        self.start()

    def close(self) -> None:
        super().close()
        self.net.closes()

    # --- time ----------------------------------------------------------------

    def pass_time(self, seconds: float) -> None:
        """Let time go on, and what was set to happen `later` happen on the way."""
        until = self.elapsed + seconds
        while True:
            self._waits_for_what_was_held_up()
            step = min(LONG_SLICE if until - self.elapsed > 20 else SLICE, until - self.elapsed)
            self.elapsed += step
            for due, act in [one for one in self.later if one[0] <= self.elapsed]:
                self.later.remove((due, act))
                act()
            self._tell_time()
            is_last = self.elapsed >= until - 1e-9
            self._goes_on(step, is_last)
            if self.patience < PATIENCE and self._waits_for_the_switch():
                self._goes_on(0, is_last)
            if is_last:
                return

    def _waits_for_what_was_held_up(self) -> None:
        """Once nothing is held any more, until the server did what had waited
        for it: of two that did, one waits for the other's lock, by the walk's
        clock. No tab waits for what a page sent as it went. What hangs for
        good is waited for once, and not in each slice."""
        until = time.monotonic() + (0 if self.hangs else 6)
        while (waits := not self.later and "what waits for a file" in self.working()) and time.monotonic() < until:
            time.sleep(0.003)
        self.hangs = waits

    def _waits_for_the_switch(self) -> bool:
        """Until the server did all that it can do for the switch by now.
        Whether it had to. The tabs wait for no answer for long then, and it
        comes to them in the same slice on each try."""
        until, had_to = time.monotonic() + 6, False
        while "the switch" in self.working() and time.monotonic() < until:
            had_to = True
            time.sleep(0.003)
        return had_to

    def lets_time_go_on(self, does: Callable[[], Any]) -> Any:
        """What comes of `does`, which asks the server. While that waits for
        what another program holds, for Tailscale or for another machine, it
        is given the time that this takes."""
        said: list[Any] = []
        doing = threading.Thread(target=lambda: said.append(does()), daemon=True)
        doing.start()
        doing.join(0.5)
        while doing.is_alive() and (self.later or self.net.takes_time):
            self.pass_time(1)
            doing.join(0.2)
        doing.join()
        return said[0]

    def code_shown(self) -> str:
        """The code that a tab shows for another machine; nobody sees one here."""
        return ""

    def _goes_on(self, seconds: float, is_last: bool) -> None:
        """What else has a clock of its own."""

    def jump(self, seconds: float) -> None:
        """The date moves, as over a night that the machine slept through."""
        self.jumped += seconds
        self._tell_time()

    def _tell_time(self) -> None:
        with open(self.root / "clock", "r+b") as clock:
            clock.write(CLOCK.pack(self.elapsed, self.elapsed + self.jumped, len(holds.OWN), len(self.later)))

    def settle(self, seconds: float = 0.0) -> None:
        """Until nothing is on its way and the server has nothing to do, or
        only what waits for something that the walk has yet to let go."""
        self.pass_time(seconds)
        for _ in range(4):
            if not self.working() or not self.rests() and self.later:
                return
            self.pass_time(0)
