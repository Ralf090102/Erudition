"""The stage of a walk through the page: the ground, and the tabs open on it.

A `Stage` lives as long as its walker and is set anew for each try. Nothing in
it knows what is right; it only acts and looks. `pass_time` moves the clocks of
the server and of every tab together, in slices, and each slice ends when no
question is on its way."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Dialog, Page, Request
from playwright.sync_api import Error as PlaywrightError

from walks import world
from walks.ground import BROWSERS_OWN, HERE, Ground, Lost, Machine
from walks.there import There

NOW_MS = int(world.ui_world.NOW.timestamp() * 1000)
KEPT_OPEN = ("commands", "routine", "how")
"""What a tab remembers to show at a thread. A new tab begins with the same, as
the server counts some things only once they were asked for."""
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
    behind: list[str] = field(default_factory=list)
    """The memories in hand whose form isn't drawn, since another one is chosen beside the list."""
    busy: bool = False
    forms: int = 0
    """How many forms are open, also behind what lies over the view."""
    entered: list[str] = field(default_factory=list)
    """Those that Enter sends though they show no Save."""
    now: int = 0
    stopped: int | None = None
    """When it said last that its server doesn't answer."""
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
    passed: list[str] = field(default_factory=list)
    """Those of them that had none before the tab went to another view."""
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
    whose: str = ""
    """The other machine that the page says it is of, above all else."""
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
    machine: str = world.HERE
    """Whose page it shows."""
    has_been_there: bool = False
    """Whether it was at the other machine's page, which its history has since."""
    is_led_by_link: bool = False
    """Whether a link leads it there or back just now; else it is the browser's Back or Forward."""
    leads: str = ""
    """The machine that a press or the browser's Back leads it to just now."""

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
    def __init__(self, root: Path, launches: Callable[[list[str]], Browser], first_port: int):
        """`launches`: a browser that is started with these arguments."""
        super().__init__(root, first_port)
        self.browser = launches(self.net.tailnet.browser_args)
        self.context: BrowserContext | None = None
        self.tabs: list[Tab | None] = []
        self.beside: dict[tuple[str, str | None, str], Tab] = {}
        self.built: There | None = None
        """The paired machine, once a walk had Erudition start there."""
        self.there: There | None = None
        """The same in a walk that had, since that."""
        self.fresh: Tab | None = None
        """The new tab that is compared just now: time goes on in no other of `beside`."""
        self.sabotage = ""
        """A script every page runs first: a fault put in on purpose."""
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
        if self.there:
            self.there.clear()
        self.there = None
        super().clear()

    def close(self) -> None:
        super().close()
        if self.built:
            self.built.close()

    # --- the other machine -----------------------------------------------------

    def starts_there(self) -> There:
        """Erudition starts on the paired machine, whose world is as it was at first."""
        self.built = self.built or There(self)
        self.built.anew()
        self.there = self.built
        return self.there

    def machine(self, name: str) -> Machine:
        """The one of the two that has this name."""
        return self.there if self.there and name == self.there.name else self

    def machines(self) -> list[Machine]:
        return [self, *([self.there] if self.there else [])]

    def where(self, tab: Tab) -> str:
        """Whose page the tab shows by its address. The browser's own page is
        that of the machine that didn't answer."""
        url = tab.page.url
        if url.startswith("chrome-error:"):
            return tab.leads or tab.machine
        return next((name for name, begins in ((world.DESK, f"https://{world.name_of(world.DESK)}:"), (world.HERE, "http://127.0.0.1:")) if url.startswith(begins)), tab.machine)

    # --- tabs ----------------------------------------------------------------

    def open(self, account: str, thread: str | None, name: str, secrets: str = "", machine: str = world.HERE) -> Tab:
        """A new tab with a login of its own, as the link of a session opens
        it, or as the first machine opens the other's page. `secrets`: what it
        may never show, as a pattern."""
        assert self.context
        said = self.order("login-link", {"account": account or "personal", "thread": thread}) if machine == world.HERE else {"link": self.net.link_to(machine, account or "personal", f"{self.origin}/")}
        tab = Tab(self.context.new_page(), account, thread, name, machine=machine)
        page = tab.page
        page.on("console", lambda message: self._hears(tab, message.type, message.text))
        page.on("crash", lambda _: tab.trouble.append("the tab crashed"))
        page.on("request", lambda request: self._asks_elsewhere(tab, request))
        page.on("dialog", lambda dialog: self._answer(tab, dialog))
        page.add_init_script(f"__walk.begin({NOW_MS + (self.elapsed + self.jumped) * 1000}, {self.elapsed * 1000}, 1, {json.dumps(secrets)})")
        page.goto((said or {})["link"], wait_until="load")
        return tab

    def sends(self, tab: Tab, machine: str, secrets: str) -> None:
        """The tab may go to that machine's page by what comes next, where it may not show `secrets`."""
        self._catches_up(tab, secrets)
        tab.asked.clear()
        tab.leads = machine

    def goes_by_history(self, tab: Tab, by: int) -> bool:
        """The browser's Back or Forward to the page of the other machine,
        which no page of its own tells of. Whether there was one."""
        was = self.where(tab)
        try:
            (tab.page.go_back if by < 0 else tab.page.go_forward)(wait_until="load")
        except PlaywrightError as error:
            if "net::ERR" not in str(error):
                raise
            tab.is_away = True
            tab.page.wait_for_url("chrome-error://**")
        return self.where(tab) != was

    def reload(self, tab: Tab, secrets: str) -> None:
        """Without a server the browser shows a page of its own, and the clock
        that the tab keeps stands still until it is loaded again. `secrets`:
        what it may not show; it may have been sent elsewhere before, in vain."""
        self._catches_up(tab, secrets)
        tab.is_away = False
        try:
            tab.page.reload(wait_until="load")
        except PlaywrightError as error:
            if self.machine(tab.machine).pid and tab.machine == world.HERE or "net::ERR" not in str(error):
                raise
            tab.is_away = True
            tab.page.wait_for_url("chrome-error://**")  # it comes a moment after the error, and a closing asked for before is lost with the old page

    def _catches_up(self, tab: Tab, secrets: str | None = None) -> None:
        """What the tab loads next begins with the walk's time, also at an
        address where it was before, or never. `secrets`: what it may not show there."""
        tab.page.add_init_script(f"__walk.catchUp({NOW_MS + (self.elapsed + self.jumped) * 1000}, {self.elapsed * 1000}, {json.dumps(secrets)})")

    def _hears(self, tab: Tab, kind: str, text: str) -> None:
        if text == "walk: the page's last words":
            to = self.machine(tab.machine)
            to.sent_off, to.sent_at = to.sent_off + 1, time.monotonic()
        elif kind in ("error", "warning") and not EXPECTED.search(text):
            tab.trouble.append(f"the console says: {text}")

    def working(self) -> list[str]:
        return super().working() + (self.there.working() if self.there else [])

    def _asks_elsewhere(self, tab: Tab, request: Request) -> None:
        """A page asks the server that it came from and nobody else. The tab
        goes to the paired machine, and back."""
        there = f"{world.address_of(self.net.doors, world.DESK)}/"
        own = (f"{self.origin}/", there) if request.is_navigation_request() else (there if request.frame.url.startswith(there) else f"{self.origin}/",)
        if not request.url.startswith((*own, "data:", "blob:", "about:", "chrome-error:")):
            tab.trouble.append(f"a request to another host: {request.url[:100]}")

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
        self.cuts(self.name)

    def cuts(self, machine: str) -> None:
        """What the pages of this machine wait for never comes, as its server is gone."""
        for tab in self.open_tabs():
            if tab.machine == machine:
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
        if shown is None or shown["at"] == BROWSERS_OWN:
            tab.is_away = True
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
        name = (tab.account, tab.thread, tab.machine)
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
        name = (tab.account, tab.thread, tab.machine)
        fresh, state = self.beside.get(name), tab.run("() => JSON.stringify(history.state)")
        if fresh is None:
            fresh = self.beside[name] = self.fresh = self.open(tab.account, tab.thread, "new", machine=tab.machine)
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
