"""The stage of a walk through the page: the ground, and the tabs open on it.

A `Stage` lives as long as its walker and is set anew for each try. Nothing in
it knows what is right; it only acts and looks. `pass_time` moves the clocks of
the server and of every tab together, in slices, and each slice ends when no
question is on its way."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Dialog, Page
from playwright.sync_api import Error as PlaywrightError

from walks import world
from walks.ground import BROWSERS_OWN, HERE, Ground, Lost

NOW_MS = int(world.ui_world.NOW.timestamp() * 1000)
KEPT_OPEN = ("commands", "routine", "how")
"""What a tab remembers to show at a thread. A new tab begins with the same, as
the server counts some things only once they were asked for."""
DELIVERED = 2.0
"""Seconds in which the browser delivers what a page sent as it went."""
EXPECTED = re.compile(r"Failed to load resource|net::ERR_|^WebSocket|ResizeObserver loop completed")
"""What the browser itself logs about an answer that says no, or a server that
is gone: both are part of a walk, and the page says them in its own words. And
that a size changed while sizes were told, which no person sees."""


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
    """Where a word stands now that its account may not see, and the word."""
    flashed: list[tuple[str, str]]
    """The same of all that was drawn since the last look, also where it is gone by now."""
    text: str
    rows: list[tuple[str, str]] = field(default_factory=list)
    """What each row of the settings says of itself now."""
    busy: bool = False
    forms: int = 0
    """How many forms are open, also behind what lies over the view."""
    now: int = 0
    stopped: int | None = None
    """When it said last that its server has stopped."""
    open: int = 0
    """How many questions the page still waits for."""
    sent: list[dict[str, Any]] = field(default_factory=list)
    """Each change that it asked for since it was loaded, and its end: "done",
    "refused", "unsure" when the server says so itself, "failed" where it never
    left, "lost" where nobody heard of it."""
    known: dict[str, int] = field(default_factory=dict)
    """When each question that had a good answer was asked last, by its path and what it was about: none that changes something."""
    missed: dict[str, int] = field(default_factory=dict)
    """The same of those that had none."""
    waits: list[tuple[str, bool, float | None]] = field(default_factory=list)
    """The questions that it waits for, whether the net will never answer them, and when the page gives each up."""
    mute: list[str] = field(default_factory=list)
    """The questions that the server left without an answer, though it was there."""
    barrier: str = ""
    """What the next change would meet on its way to the server, as a step says it."""
    born: float = 0
    """When this page was loaded: another number says that it was loaded anew."""
    told: bool = True
    """Whether the server answered it since what it may not show changed."""
    door: dict[str, Any] | None = None
    """What stands under the list of the machines, where that is drawn: whether
    the switch is `on` or still `turning`, at which `address`, what is `bad`
    about it, the `code` that is shown, who is `paired`, and whether this login
    `may_change` it."""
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
    is_away: bool = False
    """Whether the browser shows a page of its own here, as no server was there to load this one from."""

    def run(self, script: str, given: Any = None) -> Any:
        if self.is_away:
            return None
        for _ in range(20):
            try:
                return self.page.evaluate(script, given)
            except PlaywrightError as error:
                if self.page.url.startswith("chrome-error:"):  # the page loaded itself again, and no server was there
                    self.is_away = True
                    return None
                if "navigat" not in str(error) and "destroyed" not in str(error):
                    raise
                self.page.wait_for_load_state("load")
        raise Lost("a tab never stopped loading")


class Stage(Ground):
    def __init__(self, root: Path, browser: Browser, first_port: int):
        super().__init__(root, first_port)
        self.browser = browser
        self.context: BrowserContext | None = None
        self.tabs: list[Tab | None] = []
        self.beside: dict[tuple[str, str | None], Tab] = {}
        self.fresh: Tab | None = None
        """The new tab that is compared just now: time goes on in no other of `beside`."""
        self.sabotage = ""
        """A script every page runs first: a fault put in on purpose."""
        self.sent_off, self.sent_at = 0, 0.0
        """How much pages sent to this server as they went, and when the last did, by the real clock."""
        self.only: Tab | None = None
        """The one tab that time goes on in, when it does so in one."""

    def anew(self) -> None:
        """A new world with its server and no tab."""
        super().anew()
        self.context = self.browser.new_context(viewport={"width": 1280, "height": 900}, timezone_id="Europe/Paris",
                                                locale="en-GB", reduced_motion="reduce")
        self.context.set_default_timeout(20_000)
        if self.sabotage:
            self.context.add_init_script(self.sabotage)
        self.context.add_init_script(path=HERE / "page.js")

    def clear(self) -> None:
        if self.context is not None:
            with suppress(PlaywrightError):
                self.context.close()
        self.context, self.tabs, self.beside = None, [], {}
        super().clear()

    # --- tabs ----------------------------------------------------------------

    def open(self, account: str, thread: str | None, name: str, secrets: str = "") -> Tab:
        """A new tab with a login of its own, as the link of a session opens
        it. `secrets`: what it may never show, as a pattern."""
        assert self.context
        said = self.order("login-link", {"account": account or "personal", "thread": thread})
        tab = Tab(self.context.new_page(), account, thread, name)
        page = tab.page
        page.on("console", lambda message: self._hears(tab, message.type, message.text))
        page.on("crash", lambda _: tab.trouble.append("the tab crashed"))
        page.on("request", lambda request: self._asks_elsewhere(tab, request.url))
        page.on("dialog", lambda dialog: self._answer(tab, dialog))
        page.add_init_script(f"__walk.begin({NOW_MS + (self.elapsed + self.jumped) * 1000}, {self.elapsed * 1000}, 1, {json.dumps(secrets)})")
        page.goto((said or {})["link"], wait_until="load")
        return tab

    def reload(self, tab: Tab) -> None:
        """Without a server the browser shows a page of its own, and the clock
        that the tab keeps stands still until it is loaded again."""
        tab.page.add_init_script(f"__walk.catchUp({NOW_MS + (self.elapsed + self.jumped) * 1000}, {self.elapsed * 1000})")
        tab.is_away = False
        try:
            tab.page.reload(wait_until="load")
        except PlaywrightError as error:
            if self.pid or "net::ERR" not in str(error):
                raise
            tab.is_away = True
            tab.page.wait_for_url("chrome-error://**")  # it comes a moment after the error, and a closing asked for before is lost with the old page

    def _hears(self, tab: Tab, kind: str, text: str) -> None:
        if text == "walk: the page's last words":
            self.sent_off, self.sent_at = self.sent_off + 1, time.monotonic()
        elif kind in ("error", "warning") and not EXPECTED.search(text):
            tab.trouble.append(f"the console says: {text}")

    def working(self) -> list[str]:
        """Also what a page sent as it went, which the browser delivers on its own."""
        them = super().working()
        if self.pid and self.sent_off and time.monotonic() - self.sent_at < DELIVERED:
            self.lines.write("left\n")
            self.lines.flush()
            if json.loads(self.lines.readline()) < self.sent_off:
                them.append("the last words of a page")
        return them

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

    def kill(self) -> None:
        super().kill()
        self.sent_off = 0
        for tab in self.open_tabs():
            tab.run("() => __walk.cut()")

    # --- time ----------------------------------------------------------------

    def pass_time(self, seconds: float, only: Tab | None = None) -> None:
        self.only = only
        super().pass_time(seconds)
        self.only = None

    def _goes_on(self, seconds: float, is_last: bool) -> None:
        for tab in [self.only] if self.only else [*self.open_tabs(), *([self.fresh] if self.fresh else [])]:
            if not tab.page.is_closed():
                tab.run("given => __walk.advance(...given)", [self.elapsed * 1000, self.patience, is_last])

    def jump(self, seconds: float) -> None:
        super().jump(seconds)
        for tab in self.open_tabs():
            tab.run("ms => __walk.jump(ms)", seconds * 1000)

    # --- looking and acting --------------------------------------------------

    def look(self, tab: Tab) -> Look:
        shown = tab.run("() => __walk.look()")
        if shown is None:
            return Look(BROWSERS_OWN, "", "", controls=[], fields=[], toasts=[], said=[], answers=[], trouble=[], leaks=[], held=[], flashed=[], text="")
        found = Look(**shown)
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
            if how in ("ArrowDown", "ArrowUp") and tab.run("([k, by]) => __walk.choose(k, by)", [key, 1 if how == "ArrowDown" else -1]):
                return True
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

    def code_shown(self) -> str:
        """The code that a tab shows to be typed at another machine, "" when none does."""
        shown = (tab.run("() => __walk.door()?.code") for tab in self.open_tabs() if not tab.account and not tab.hidden)
        return next(filter(None, shown), "")

    def type(self, tab: Tab, key: str, text: str) -> bool:
        if not tab.run("([k, nth]) => __walk.focus(k, nth)", [key, 0]):
            return False
        tab.run("() => document.activeElement.select()")
        tab.page.keyboard.insert_text(text)
        return True

    def forget(self, thread: str) -> None:
        """The logins of this thread have ended, also those of the tabs that others are compared with."""
        for name in [name for name in self.beside if name[1] == thread]:
            self.beside.pop(name).page.close()

    @contextmanager
    def reference(self, tab: Tab, at: str) -> Iterator[Tab]:
        """A new tab with the same rights, at the same address, come to from
        the same view, once it drew that view. The login that it was given
        before ends when its account has no access for a while, and doesn't
        come back with it: then it gets another one."""
        name = (tab.account, tab.thread)
        was_there = name in self.beside
        try:
            fresh = self._brought_to(tab, at)
            if was_there and not fresh.run("() => !!sessionStorage.getItem('key')"):
                self.beside.pop(name).page.close()
                fresh = self._brought_to(tab, at)
            yield fresh
        finally:
            self.fresh = None

    def _brought_to(self, tab: Tab, at: str) -> Tab:
        name = (tab.account, tab.thread)
        fresh, state = self.beside.get(name), tab.run("() => JSON.stringify(history.state)")
        if fresh is None:
            fresh = self.beside[name] = self.fresh = self.open(tab.account, tab.thread, "new")
            for _ in range(10):
                self.settle(0)
                if fresh.run("() => !!sessionStorage.getItem('key')"):
                    break
        if fresh.page.viewport_size != tab.page.viewport_size and tab.page.viewport_size:
            fresh.page.set_viewport_size(tab.page.viewport_size)
        opened = tab.run("names => names.map(name => [name, sessionStorage.getItem(name)])", list(KEPT_OPEN))
        fresh.run("""([at, state, wall, now, opened]) => {
            __walk.clock(wall, now);
            history.replaceState(JSON.parse(state), '', at || '#/');
            for (const [name, held] of opened) held === null ? sessionStorage.removeItem(name) : sessionStorage.setItem(name, held);
        }""", [at, state, NOW_MS + (self.elapsed + self.jumped) * 1000, self.elapsed * 1000, opened])
        fresh.page.reload(wait_until="load")
        self.fresh = fresh
        self._comes_up(fresh)
        return fresh

    def _comes_up(self, fresh: Tab) -> None:
        """Until the new tab drew its view, and measured it. One that never does
        is compared as it is."""
        self.settle(0)
        for _ in range(10):
            if fresh.run("() => __walk.isThere()"):
                break
            self.settle(1)
        self.pass_time(0.1, only=fresh)
        self.settle(0)
