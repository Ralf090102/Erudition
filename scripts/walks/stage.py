"""The stage of a walk: one world, its server, and the tabs open on it.

A `Stage` lives as long as its walker and is set anew for each try. Nothing in
it knows what is right; it only acts and looks. Time stands still between two
calls: `pass_time` moves the clocks of the server and of every tab together, in
slices, and each slice ends when no question is on its way."""

from __future__ import annotations

import json
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Dialog, Page
from playwright.sync_api import Error as PlaywrightError

from walks import world

HERE = Path(__file__).resolve().parent
SLICE = 0.5
NOW_MS = int(world.ui_world.NOW.timestamp() * 1000)
EXPECTED = re.compile(r"Failed to load resource|net::ERR_|^WebSocket|ResizeObserver loop completed")
"""What the browser itself logs about an answer that says no, or a server that
is gone: both are part of a walk, and the page says them in its own words. And
that a size changed while sizes were told, which no person sees."""


class Lost(Exception):
    """The stage itself failed: no server, no browser. Never a finding."""


@dataclass
class Look:
    """What one tab showed at one moment, and what it said since the last look."""

    at: str
    title: str
    out: str
    controls: list[dict[str, Any]]
    fields: list[tuple[str | None, str, bool]]
    toasts: list[str]
    said: list[tuple[int, str, str]]
    answers: list[tuple[str, int]]
    trouble: list[str]
    leaks: list[tuple[str, str]]
    held: list[tuple[str, str]]
    text: str
    busy: bool = False
    now: int = 0
    open: int = 0
    """How many questions the page still waits for."""
    writes: bool = False
    """Whether a person is typing or has selected a text, for which the page waits with what is new."""

    def keys(self) -> list[str]:
        return [control["k"] for control in self.controls]


@dataclass
class Tab:
    page: Page
    account: str
    thread: str | None
    name: str
    trouble: list[str] = field(default_factory=list)
    leaves: bool = True
    """Whether the person says yes when the browser asks if they mean to leave."""
    asked: list[str] = field(default_factory=list)
    hidden: bool = False

    def run(self, script: str, given: Any = None) -> Any:
        for _ in range(20):
            try:
                return self.page.evaluate(script, given)
            except PlaywrightError as error:
                if "navigat" not in str(error) and "destroyed" not in str(error):
                    raise
                self.page.wait_for_load_state("load")
        raise Lost("a tab never stopped loading")


class Stage:
    def __init__(self, root: Path, browser: Browser, first_port: int):
        self.root, self.browser, self.first_port = root, browser, first_port
        self.vault = root / "w" / "my-vault"
        (root / "clock").write_bytes(bytes(16))
        self.breeder = subprocess.Popen(
            [sys.executable, str(HERE / "child.py"), str(root), str(first_port)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8", env={**os.environ, "TZ": "Europe/Paris"})
        self.context: BrowserContext | None = None
        self.tabs: list[Tab | None] = []
        self.beside: dict[tuple[str, str | None], Tab] = {}
        self.fresh: Tab | None = None
        """The new tab that is compared just now: time goes on in no other of `beside`."""
        self.elapsed = self.jumped = 0.0
        self.pid = 0
        self.link = self.origin = ""
        self.version = ""
        self.sabotage = ""
        """A script every page runs first: a fault put in on purpose."""
        self.later: list[tuple[float, Callable[[], None]]] = []
        self.patience = 8000

    # --- the world -----------------------------------------------------------

    def anew(self, lot: int = 1) -> None:
        """A new world with its server and no tab."""
        self.clear()
        world.again(self.root)
        self.elapsed = self.jumped = 0.0
        self.version, self.lot = "", lot
        self.later.clear()
        self.patience = 8000
        self.context = self.browser.new_context(viewport={"width": 1280, "height": 900}, timezone_id="Europe/Paris",
                                                locale="en-GB", reduced_motion="reduce")
        self.context.set_default_timeout(20_000)
        if self.sabotage:
            self.context.add_init_script(self.sabotage)
        self.context.add_init_script(path=HERE / "page.js")
        self.start()

    def clear(self) -> None:
        if self.context is not None:
            with suppress(PlaywrightError):
                self.context.close()
        self.context, self.tabs, self.beside = None, [], {}
        self.kill()

    def close(self) -> None:
        self.clear()
        self.breeder.kill()
        self.breeder.wait()

    # --- the server ----------------------------------------------------------

    def start(self, version: str | None = None) -> None:
        """Start the server when none runs. It comes back at its address."""
        if self.pid:
            return
        self.version = self.version if version is None else version
        assert self.breeder.stdin and self.breeder.stdout
        self.breeder.stdin.write(json.dumps({"version": self.version}) + "\n")
        self.breeder.stdin.flush()
        said = json.loads(self.breeder.stdout.readline() or "{}")
        if "pid" not in said:
            raise Lost(f"the server didn't start: {(self.root / 'server.log').read_text(encoding='utf-8')[-2000:]}")
        self.pid, self.link, self.origin = said["pid"], said["link"], "/".join(said["link"].split("/")[:3])
        self.control = socket.create_connection(("127.0.0.1", said["control"]))
        self.lines = self.control.makefile("rw", encoding="utf-8", newline="\n")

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
        self.pid = 0
        self.lines.close()
        self.control.close()

    def working(self) -> list[str]:
        """What the server still does beside answering."""
        if not self.pid:
            return []
        self.lines.write("?\n")
        self.lines.flush()
        return json.loads(self.lines.readline() or "[]")

    def rests(self, within: float = 6) -> bool:
        until = time.monotonic() + within
        while self.working():
            if time.monotonic() > until:
                return False
            time.sleep(0.003)
        return True

    def order(self, path: str, body: dict[str, Any]) -> dict[str, Any] | None:
        """What a hook or a second `erudition ui` tells the server."""
        state = json.loads((self.vault / ".erudition/ui.json").read_text(encoding="utf-8"))
        origin = f"http://127.0.0.1:{state['port']}"
        request = urllib.request.Request(f"{origin}/control/{path}", json.dumps(body).encode(), {
            "Origin": origin, "Content-Type": "application/json", "X-Erudition-Control": state["control"]})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=10) as answer:
            return json.loads(answer.read())

    # --- tabs ----------------------------------------------------------------

    def open(self, account: str, thread: str | None, name: str, secrets: str = "") -> Tab:
        """A new tab with a login of its own, as the link of a session opens
        it. `secrets`: what it may never show, as a pattern."""
        assert self.context
        said = self.order("login-link", {"account": account or "personal", "thread": thread})
        tab = Tab(self.context.new_page(), account, thread, name)
        page = tab.page
        page.on("console", lambda message: tab.trouble.append(f"the console says: {message.text}")
                if message.type in ("error", "warning") and not EXPECTED.search(message.text) else None)
        page.on("crash", lambda _: tab.trouble.append("the tab crashed"))
        page.on("request", lambda request: self._asks_elsewhere(tab, request.url))
        page.on("dialog", lambda dialog: self._answer(tab, dialog))
        page.add_init_script(f"__walk.begin({NOW_MS + (self.elapsed + self.jumped) * 1000}, {self.elapsed * 1000}, {self.lot}, {json.dumps(secrets)})")
        page.goto((said or {})["link"], wait_until="load")
        return tab

    def _asks_elsewhere(self, tab: Tab, url: str) -> None:
        if not url.startswith((f"{self.origin}/", "data:", "blob:", "about:", "chrome-error:")):
            tab.trouble.append(f"a request to another host: {url[:100]}")

    def _answer(self, tab: Tab, dialog: Dialog) -> None:
        tab.asked.append(dialog.type)
        if tab.leaves:
            dialog.accept()
        else:
            dialog.dismiss()

    def open_tabs(self) -> Iterator[Tab]:
        yield from (tab for tab in self.tabs if tab is not None and not tab.page.is_closed())

    # --- time ----------------------------------------------------------------

    def pass_time(self, seconds: float, only: Tab | None = None) -> None:
        """Let time go on for the server and all tabs, and what was set to
        happen `later` happen on the way."""
        until, tabs = self.elapsed + seconds, [only] if only else [*self.open_tabs(), *([self.fresh] if self.fresh else [])]
        while True:
            step = min(SLICE, until - self.elapsed)
            self.elapsed += step
            self._tell_time()
            for due, act in [one for one in self.later if one[0] <= self.elapsed]:
                self.later.remove((due, act))
                act()
            is_last = self.elapsed >= until - 1e-9
            for tab in tabs:
                if not tab.page.is_closed():
                    tab.run("given => __walk.advance(...given)", [step * 1000, self.patience, is_last])
            if is_last:
                return

    def jump(self, seconds: float) -> None:
        """The date moves, as over a night that the machine slept through."""
        self.jumped += seconds
        self._tell_time()
        for tab in self.open_tabs():
            tab.run("ms => __walk.jump(ms)", seconds * 1000)

    def _tell_time(self) -> None:
        with open(self.root / "clock", "r+b") as clock:
            clock.write(struct.pack("dd", self.elapsed, self.elapsed + self.jumped))

    def settle(self, seconds: float = 0.0) -> None:
        """Until nothing is on its way and the server has nothing to do."""
        self.pass_time(seconds)
        for _ in range(8):
            if not self.working():
                return
            self.rests()
            self.pass_time(0)

    # --- looking and acting --------------------------------------------------

    def look(self, tab: Tab) -> Look:
        found = Look(**tab.run("() => __walk.look()"))
        found.trouble = [text for text in found.trouble + tab.trouble if not EXPECTED.search(text)]
        tab.trouble = []
        return found

    def press(self, tab: Tab, key: str, how: str = "click", nth: int = 0) -> bool:
        """Press the control as a person does; False when there is none that
        can be hit."""
        page = tab.page
        if how not in ("click", "held"):
            if not tab.run("([k, nth]) => __walk.focus(k, nth)", [key, nth]):
                return False
            page.keyboard.press(how)
            return True
        at = tab.run("([k, nth]) => __walk.place(k, nth)", [key, nth])
        if at is None:
            return False
        if how == "held":
            page.mouse.move(*at)
            page.mouse.down()
            self.pass_time(1.5)
            page.mouse.up()
        else:
            page.mouse.click(*at)
        return True

    def type(self, tab: Tab, key: str, text: str) -> bool:
        if not tab.run("([k, nth]) => __walk.focus(k, nth)", [key, 0]):
            return False
        tab.page.keyboard.press("ControlOrMeta+a")
        tab.page.keyboard.insert_text(text)
        return True

    @contextmanager
    def reference(self, tab: Tab, at: str) -> Iterator[Tab]:
        """A new tab with the same rights, at the same address, come to from
        the same view."""
        name = (tab.account, tab.thread)
        fresh, state = self.beside.get(name), tab.run("() => JSON.stringify(history.state)")
        if fresh is None:
            fresh = self.beside[name] = self.open(tab.account, tab.thread, "new")
            fresh.page.reload(wait_until="load") if fresh.run("() => !sessionStorage.getItem('key')") else None
        if fresh.page.viewport_size != tab.page.viewport_size and tab.page.viewport_size:
            fresh.page.set_viewport_size(tab.page.viewport_size)
        fresh.run("([at, state, wall, now]) => { __walk.clock(wall, now); history.replaceState(JSON.parse(state), '', at || '#/'); }",
                  [at, state, NOW_MS + (self.elapsed + self.jumped) * 1000, self.elapsed * 1000])
        fresh.page.reload(wait_until="load")
        self.fresh = fresh
        try:
            yield fresh
        finally:
            self.fresh = None
