"""What a page server takes of a core with many tabs open (v23/08):

    uv run python scripts/tabs_replay.py                         # 18 tabs, all in use
    uv run python scripts/tabs_replay.py --quiet 17              # one in use, 17 that nobody touched for a while
    uv run python scripts/tabs_replay.py --version-of <checkout> # another checkout's server, to compare with this one's

The server is a process of its own with a built vault: `tests/page_world.py`'s with 960 more notes and 55 old sessions, as
`tests/test_page_speed.py` has it, and 20 threads with made-up transcripts. Four of them grow, each by a record every two
seconds, as those of agents at work do. T3 Code and `claude` are stand-ins, nothing syncs, and the machine's own vault,
home and Tailscale are left alone.

A tab is what a page beside a thread asks over HTTP, each request with the proof (`/api/hello`) before it. One in use asks
once a second what changed and loads that. A quiet one asks that every 15 seconds, all quiet ones at one moment, and once a
second whether its login stands (`/api/ping`): by one request that needs no proof before it, where the server knows of that,
as 0.26.0's does. The clock starts once every tab has loaded and asked for a while.

Two runs at once are the way to compare: a machine's load moves both. The share is the server's own processor time; what
it starts (git, the stand-ins) isn't in it."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import hmac
import http.client
import json
import os
import random
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import hook_speed

REPO = Path(__file__).resolve().parent.parent
THREADS, AT_WORK, NOTES, GROWS_EVERY = 20, 4, 960, 0.5
RECORDS, SAYS = 400, 300
"""A transcript's records and the lines of a tool's answer: 2 MB, as the middle one of 309 on a Mac in a week of December 2026."""
EVERY, QUIET_EVERY, SETTLES = 1.0, 15.0, 5.0
COUNTED = ("questions", "vault walks", "documents built", "documents sent")
OF_THIS_MACHINE = ("ERUDITION", "CLAUDE", "T3CODE", "GIT_", "PYTHON", "PYTEST")


# --- the server's process ----------------------------------------------------------------------------------


def serve(folder: Path) -> None:
    """Runs with the other checkout's `erudition` and `tests/`. It says where it is, then its numbers for each line."""
    import page_world
    import pytest
    import test_page_speed
    import ui_world

    import erudition
    from erudition import tailscale, threadpage, ui

    tailscale.installed = lambda: None
    vault = page_world.build(folder, pytest.MonkeyPatch())
    for n in range(NOTES):
        links = " ".join(f"[[Note {(n * k + 7) % NOTES}]]" for k in range(1, 6))
        ui_world.write(vault, f"{f'01-Projects/P{n % 40}' if n % 5 == 0 else f'02-Areas/A{n % 60}'}/Note {n}.md",
                       f"---\ntype: note\n---\n\n# Note {n}\n\n{links}\n" + "Some text of the note, a line.\n" * 40)
    for n in range(40):
        ui_world.write(vault, f"01-Projects/P{n}/P{n}.md", ui_world.project("building", "", "### Now\n- [ ] One\n- [ ] Two\n"))
    page_world.declare_inputs(vault)
    for n in range(55):
        test_page_speed.session(folder, f"home/.t3/worktrees/Shop-Site/t3-{n % 12:04}" if n % 3 else "code/Shop-Site", n)
    ui_world.shift_clock()

    class Transcript(page_world.Transcript):
        """Its last record is of now, and each a quarter of a minute after the one before."""

        def add(self, kind: str, **fields: object) -> None:
            at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=15 * (RECORDS - len(self.lines)))
            self.lines.append(json.dumps({**self.base, "type": kind, "timestamp": f"{at:%Y-%m-%dT%H:%M:%S.000Z}", **fields}))

    transcripts = {}
    for n in range(THREADS):
        code = folder / "code" / ("Garden", "Shop-Site")[n % 2]
        log = Transcript(f"{n:08}-2222-4333-8444-555555555555", code)
        while len(log.lines) < RECORDS:
            turn = len(log.lines)
            if turn % 50 == 0:
                log.prompt(f"Go on with step {turn // 50}")
            for tool, given in (("Read", {"file_path": str(code / f"src/part-{turn % 37}.py")}), ("Bash", {"command": f"uv run pytest -q tests/test_{turn}.py"}),
                                ("mcp__my-notes__read_note", {"path": f"02-Areas/A{turn % 60}/Note {turn % 60 + 60}.md"})):
                log.tool(tool, given, f"{turn} says a line of some length.\n" * SAYS, 400 * turn)
        path = log.save(folder / "home/.claude")
        threadpage.bind(vault, f"thread-{n}", str(path))
        transcripts[f"thread-{n}"] = [str(path), log.base]
    server = ui.Server(ui_world.config(), ui.Limits(), (sys.executable, "-c", "print('{}')"))
    server.syncer.ask = lambda *args, **kwargs: None  # type: ignore[method-assign]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    logins = [server.session.log_in(server.session.new_token("personal")) for _ in range(THREADS)]
    keys = [login[0] for login in logins if login]
    print(json.dumps({"version": erudition.__version__, "port": server.server_port, "keys": keys, "transcripts": transcripts}), flush=True)
    for _ in sys.stdin:
        print(json.dumps({"processor": time.process_time(), "at": time.monotonic(), "now": f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%S.000Z}",
                          **{name: server.stats()[name] for name in COUNTED}}), flush=True)
    server.finish()


class Served:
    def __init__(self, folder: Path, checkout: Path):
        given = {name: value for name, value in os.environ.items() if not name.startswith(OF_THIS_MACHINE)}
        self.process = subprocess.Popen(
            [sys.executable, "-P", __file__, "--serve", str(folder)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", cwd=folder,
            env={**given, "PYTHONPATH": os.pathsep.join([str(checkout), str(checkout / "tests"), str(REPO / "scripts")]), "HOME": str(folder), "USERPROFILE": str(folder),
                 "LOCALAPPDATA": str(folder), "PYTHONDONTWRITEBYTECODE": "1"})

    def line(self) -> dict[str, Any]:
        assert self.process.stdout is not None
        line = self.process.stdout.readline()
        if not line:
            raise hook_speed.CantMeasure("the server ended by itself.")
        said: dict[str, Any] = json.loads(line)
        return said

    def now(self) -> dict[str, Any]:
        assert self.process.stdin is not None
        self.process.stdin.write("now\n")
        self.process.stdin.flush()
        return self.line()

    def end(self) -> None:
        assert self.process.stdin is not None
        self.process.stdin.close()
        try:
            self.process.wait(20)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


# --- the tabs -------------------------------------------------------------------------------------------------


class Tab:
    def __init__(self, port: int, key: str, thread: str):
        self.port, self.key, self.thread, self.id = port, key, thread, secrets.token_hex(8)
        self.topics = {f"thread:{thread}": ("/api/thread", {"thread": thread}), f"settings:{thread}": (f"/api/context-settings?thread={thread}", None),
                       "home": ("/api/home?poll=1", None), "look": ("/api/look", {})}
        self.tags: dict[str, str] = {}
        self.known = hashlib.sha256(key.encode()).digest()
        self.is_heard_without_its_key = True

    def _proof(self, nonce: str) -> str:
        return hmac.new(self.known, f"{nonce} http://127.0.0.1:{self.port}".encode(), "sha256").hexdigest()

    def _asked(self, path: str, body: object, headers: dict[str, str]) -> tuple[str, dict[str, Any]]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {
                "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json", **headers})
            answer = connection.getresponse()
            said = json.loads(answer.read() or b"{}")
            if answer.status != 200:
                raise hook_speed.CantMeasure(f"the server answered {path.partition('?')[0]} with {answer.status}.")
            return answer.getheader("X-Erudition-Tag") or "", said
        finally:
            connection.close()

    def ask(self, path: str, body: object = None, follows: bool = False) -> tuple[str, dict[str, Any]]:
        """After the proof that this is the server that gave the key, as `server.js` asks for it."""
        nonce = secrets.token_hex(16)
        _, said = self._asked("/api/hello", {"id": self.known.hex()[:16], "nonce": nonce}, {})
        if said["proof"] != self._proof(nonce):
            raise hook_speed.CantMeasure("the server's proof is a wrong one.")
        return self._asked(path, body, {"X-Erudition-Key": self.key, **({"X-Erudition-Follows": "1"} if follows else {})})

    def load(self, topic: str, follows: bool = False) -> None:
        path, body = self.topics[topic]
        self.tags[topic] = self.ask(path, body, follows)[0]

    def what_changed(self) -> None:
        now = self.ask("/api/changes", {"page": self.id, "thread": self.thread, "have": self.tags})[1]["tags"]
        for topic in [topic for topic, tag in self.tags.items() if now[topic] != tag]:
            self.load(topic, follows=True)

    def ping(self) -> None:
        body, nonce = {"page": self.id, "thread": self.thread}, secrets.token_hex(16)
        if self.is_heard_without_its_key:
            try:
                _, said = self._asked("/api/ping", {**body, "nonce": nonce}, {"X-Erudition-Standing": f"{self.known.hex()[:16]} {self._proof('standing')}"})
                if said["proof"] == self._proof(nonce):
                    return
            except hook_speed.CantMeasure:
                self.is_heard_without_its_key = False
        self.ask("/api/ping", body)


class Play:
    """The tabs, each in a thread of its own, and the four agents at work."""

    def __init__(self, tabs: list[Tab], quiet: int, transcripts: dict[str, list[Any]], now: str):
        self.over = threading.Event()
        self.failed: list[str] = []
        self.began = time.monotonic()
        self.day = dt.datetime.fromisoformat(now.replace("Z", "+00:00"))
        self.them = [threading.Thread(target=self._tab, args=(tab, n < quiet), daemon=True) for n, tab in enumerate(tabs)]
        self.them.append(threading.Thread(target=self._grow, args=(transcripts,), daemon=True))
        for one in self.them:
            one.start()

    def _tab(self, tab: Tab, is_quiet: bool) -> None:
        """Each asks at a moment of its own within the second, but for what the quiet ones ask together."""
        due = {tab.ping if is_quiet else tab.what_changed: (self.began + random.random() * EVERY, EVERY)}
        if is_quiet:
            due[tab.what_changed] = self.began + QUIET_EVERY, QUIET_EVERY
        while True:
            ask, (at, every) = min(due.items(), key=lambda one: one[1][0])
            if self.over.wait(max(at - time.monotonic(), 0)):
                return
            try:
                ask()
            except (hook_speed.CantMeasure, OSError, http.client.HTTPException, ValueError, KeyError) as exc:
                self.failed.append(str(exc) or type(exc).__name__)
                return
            due[ask] = max(at + every, time.monotonic()), every

    def _grow(self, transcripts: dict[str, list[Any]]) -> None:
        turn = 0
        while not self.over.wait(max(self.began + turn * GROWS_EVERY - time.monotonic(), 0)):
            path, base = transcripts[f"thread-{turn % AT_WORK}"]
            at = f"{self.day + dt.timedelta(seconds=time.monotonic() - self.began):%Y-%m-%dT%H:%M:%S.000Z}"
            record = {**base, "type": "assistant", "timestamp": at, "message": {
                "model": "claude-opus-4-6", "content": [{"type": "text", "text": f"Step {turn}. " + "It goes on. " * 20}], "usage": {"input_tokens": 20_000 + turn}}}
            with open(path, "a", encoding="utf-8", newline="\n") as log:
                log.write(json.dumps(record) + "\n")
            turn += 1

    def end(self) -> None:
        self.over.set()
        for one in self.them:
            one.join(60)
        if self.failed:
            raise hook_speed.CantMeasure(f"a tab stopped: {self.failed[0]}")


def replay(checkout: Path, tabs: int, quiet: int, seconds: float) -> str:
    with tempfile.TemporaryDirectory(prefix="tabs-", ignore_cleanup_errors=True) as folder:
        served = Served(Path(folder).resolve(), checkout)
        try:
            told = served.line()
            them = [Tab(told["port"], told["keys"][n % THREADS], f"thread-{n % THREADS}") for n in range(tabs)]
            for tab in them:
                for topic in tab.topics:
                    tab.load(topic)
            play = Play(them, quiet, told["transcripts"], served.now()["now"])
            time.sleep(SETTLES)
            before = served.now()
            time.sleep(seconds)
            after = served.now()
            play.end()
        finally:
            served.end()
    over = after["at"] - before["at"]
    rates = ", ".join(f"{(after[name] - before[name]) / over:.1f} {name}" for name in COUNTED)
    return (f"Erudition {told['version']}, {tabs} tabs, {quiet} of them quiet, {over:.0f} s: "
            f"{100 * (after['processor'] - before['processor']) / over:.1f}% of a core; a second {rates}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="What a page server takes of a core with many tabs open.")
    parser.add_argument("--tabs", type=int, default=18, help="how many tabs, each beside a thread (18)")
    parser.add_argument("--quiet", type=int, default=0, help="how many of them nobody touched for a while (0)")
    parser.add_argument("--seconds", type=float, default=30, help="how long it is measured (30)")
    parser.add_argument("--version-of", type=Path, default=REPO, metavar="CHECKOUT", help="the checkout whose server runs (this one)")
    parser.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.serve:
        serve(args.serve)
        return 0
    if not 0 <= args.quiet <= args.tabs or args.tabs < 1:
        parser.error("--quiet is at most --tabs")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("ended"))
    print(hook_speed.machine(), flush=True)
    try:
        print(replay(args.version_of.resolve(), args.tabs, args.quiet, args.seconds), flush=True)
    except hook_speed.CantMeasure as exc:
        print(f"No number: {exc}", flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
