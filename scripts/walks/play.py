"""One try: a new world, steps, and the rules held after each.

A step is a small dict that says what a person or the world does, so a path
reads as a story and a saved one still fits when the page changes a little:

  {"do": "open", "account": "acme", "thread": "thread-bakery"}
  {"do": "go", "tab": 0, "at": "#/memories"}
  {"do": "press", "tab": 0, "k": "approve d2", "how": "Enter"}
  {"do": "type", "tab": 0, "k": "#capture-text", "text": "…", "send": true}
  {"do": "key", "tab": 0, "key": "Escape"}
  {"do": "net", "tab": 0, "how": "lost", "on": "write"}
  {"do": "outside", "what": "a draft changes", "n": 7, "about": "d2"}

`then` is how many seconds go by after it, `QUIET` when it isn't given."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from walks import around
from walks.finding import Finding, Name, Step, is_it
from walks.mapping import Map
from walks.oracle import QUIET, Judge, differs
from walks.stage import Look, Stage, Tab

THEN = 3.0
MOST_TABS = 3
SYNCING = "Syncing…"
MOST_WAIT = 30
"""Seconds: a page whose server is gone asks for it every five, and a walk lets
four questions in a row fail."""
WAITS_FOR_TEXT = "reloads once your text is saved"
UNSEEN = ("show", "close", "net")
"""What can happen to a tab that nobody looks at."""


@dataclass
class Try:
    """A world that steps are taken in."""

    stage: Stage
    map: Map
    judge: Judge = field(init=False)
    looks: dict[int, Look] = field(default_factory=dict)
    steps: list[Step] = field(default_factory=list)
    at: list[dict[int, str]] = field(default_factory=list)
    """Where each tab was before each step, to begin again from there."""

    def __post_init__(self) -> None:
        self.judge = Judge(self.stage, self.map)
        self.stage.anew()

    # --- steps ----------------------------------------------------------------------

    def take(self, step: Step) -> bool | None:
        """Take a step and hold the rules. None when it wasn't possible."""
        tab = self.stage.tabs[step["tab"]] if "tab" in step and step["tab"] < len(self.stage.tabs) else None
        if "tab" in step and (tab is None or tab.page.is_closed()):
            return None
        named, step = step, self._as_drawn(step)
        if tab and tab.hidden and step["do"] not in UNSEEN or tab and step["do"] in ("press", "type") and not self._reaches(step, tab):
            return None  # before the judge hears of it
        self.at.append({number: look.at for number, look in self.looks.items()})
        if self.judge.is_approved and self.judge.taken != (taken := self.judge.not_given()):
            self.judge.taken = taken
            self._guard()
        self.judge.step({key: value for key, value in step.items() if key != "send"}, self.looks)
        if getattr(self, f"_{step['do']}")(step, tab) is None:
            self.at.pop()
            return None
        self.steps.append(named)
        self.stage.settle(0)
        before = dict(self.judge.last)
        self._look(is_quiet=False)
        self.judge.stepped(step, before, self.looks)
        then = step.get("then", THEN)
        if then:
            self.stage.pass_time(then)
            self.stage.settle(0)
            self._look(is_quiet=then >= QUIET and not self.stage.later)
            if then >= QUIET and not self.stage.later and not self.judge.found:
                self._compare(step)
        return True

    def _as_drawn(self, step: Step) -> Step:
        """A control whose name varies from world to world stands in a step by
        its name on the map: its own is the one that is drawn now."""
        if not (one := next((one for one in self.map.controls if one.more.get("varies") and one.k == step.get("k")), None)):
            return step
        return {**step, "k": next((key for key in self.looks[step["tab"]].keys() if self.map.find(key) == one), one.k)}

    def _reaches(self, step: Step, tab: Tab) -> bool:
        """Whether the control is still there, and nothing lies over it."""
        if step["do"] == "press" and step.get("how", "click") in ("click", "held"):
            return tab.run("([k, nth]) => __walk.place(k, nth)", [step["k"], 0]) is not None
        return step["k"] in self.looks[step["tab"]].keys()

    def _look(self, is_quiet: bool) -> None:
        for number, tab in enumerate(self.stage.tabs):
            if tab is None or tab.page.is_closed():
                self.looks.pop(number, None)
                continue
            self.looks[number] = self.stage.look(tab)
        self.judge.look(self.looks, is_quiet)

    def _compare(self, step: Step) -> None:
        """R4 for each tab that is shown."""
        if not self.stage.pid:
            return
        for number, tab in enumerate(self.stage.tabs):
            if tab is None or tab.page.is_closed() or tab.hidden or number in self.judge.ended | self.judge.broken or tab.account and "whole" in self.judge.taken:
                continue
            if not self._comes_to_rest(tab, number):
                continue
            if found := differs(self.judge, tab, self.looks[number]):
                self.judge.found.append(found)

    def _comes_to_rest(self, tab: Tab, number: int) -> bool:
        """Once the page waits for no answer and says no more that its server
        is gone. It is given the time its own next question needs."""
        for _ in range(MOST_WAIT):
            look = self.looks[number]
            if self.map.place_of(look.at) is None:
                return False
            if not look.open and not look.out and SYNCING not in look.text:
                drawn = {*look.keys(), *(one["k"] for one in tab.run("() => __walk.folds()"))}
                return not any("again" in control.k.split(" ") for key in drawn if (control := self.map.find(key)))
            self.stage.pass_time(1)
            self.stage.settle(0)
            self._look(is_quiet=False)
            if self.judge.found:
                return False
        if WAITS_FOR_TEXT in self.looks[number].out and (self.looks[number].open or "access back" in self.looks[number].keys() or any(value for key, value, _ in self.looks[number].fields if key != "#q") or any(one.tab == number for one in self.judge.owed()) or number in self.judge.shaken):
            return False
        look, place = self.looks[number], self.judge.map.place_of(self.looks[number].at)["name"]  # type: ignore[index]
        if look.out:
            self.judge.found.append(Finding("R4", f"{place}/the bar", "the page is there again soon after its server is", f"it still says “{look.out[:120]}”"))
        elif SYNCING in look.text and not look.open:
            self.judge.found.append(Finding("R4", f"{place}/sync", "the page says how a sync ended soon after it did", f"it still says “{SYNCING}” {MOST_WAIT} seconds later"))
        return False

    def finish(self) -> Iterator[str]:
        """At the end of a walk each tab goes back to where something was
        typed and left, or the person there stops typing: it has to be there.
        Yields what was just done, after which a failure is named: a way back
        is a step of the walk as any other."""
        for one in self.judge.owed():
            tab = self.stage.tabs[one.tab]
            if tab is None or tab.page.is_closed():
                continue
            if self.take(step := {"do": "go", "tab": one.tab, "at": one.at}):
                yield name_of(step, self.map)
                continue
            tab.run("() => __walk.calm()")
            self.stage.settle(THEN)
            self._look(is_quiet=not self.stage.later)
            yield "going back"

    # --- what a person does -------------------------------------------------------------

    def _open(self, step: Step, _: Tab | None) -> bool | None:
        account, thread = step.get("account", ""), step.get("thread")
        if not self.stage.pid or sum(tab is not None and not tab.page.is_closed() for tab in self.stage.tabs) >= MOST_TABS:
            return None
        if account and "whole" in self.judge.taken or thread and thread in self.bound and self.bound[thread] != account:
            return None
        number = len(self.stage.tabs)
        tab = Tab(None, account, thread, f"tab {number}")  # type: ignore[arg-type]
        self.stage.tabs.append(self.stage.open(account, thread, tab.name, self.judge.forbidden(tab, number)))
        return True

    @property
    def bound(self) -> dict[str, str]:
        return self.judge.bound

    def _go(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        if tab.run("() => location.hash") == step["at"]:
            return None
        tab.run("at => { location.hash = at; }", step["at"])
        return True

    def _press(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        self.judge.is_approved |= step["k"] == "access apply"
        return self.stage.press(tab, step["k"], step.get("how", "click")) or None

    def _key(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        tab.page.keyboard.press(step["key"])
        return True

    def _type(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        number, key, text = step["tab"], step["k"], step["text"]
        control = self.map.find(key)
        fills = control.more.get("fills", "words") if control else "words"
        look = self.looks[number]
        if key not in look.keys():
            return None
        if fills == "more words":
            if not tab.run("k => __walk.focus(k, 0)", key):
                return None
            tab.page.keyboard.press("ControlOrMeta+End")
            tab.page.keyboard.press("ControlOrMeta+ArrowDown")
            tab.page.keyboard.insert_text(f"\n{text}")
        elif not self.stage.type(tab, key, text):
            return None
        is_setting = fills in ("hours", "lines", "percent", "colour")
        if fills in ("words", "more words") and "typedx" in text:
            token = next((word for word in text.split() if word.startswith("typedx")), text)
            self.judge.type(number, key, look.at, "any" if key == "#capture-text" else self.judge.place(look), token, is_exact=False)
        elif not is_setting and text:
            self.judge.type(number, key, look.at, self.judge.place(look), text, is_exact=fills in ("filter", "search", "project"))
        if step.get("send"):
            self.judge.step({**step, "do": "type"}, self.looks)
            tab.page.keyboard.press("Enter")
        if is_setting:
            if fills != "colour":
                self.judge.set_number(number, key, text)
            tab.page.keyboard.press("Tab")
        return True

    def _select(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        return tab.run("k => __walk.select(k, 0)", step["k"]) or None

    def _unselect(self, step: Step, tab: Tab | None) -> bool:
        assert tab
        tab.run("() => __walk.unselect()")
        return True

    def _back(self, step: Step, tab: Tab | None) -> bool | None:
        return self._through(tab, -1)

    def _forward(self, step: Step, tab: Tab | None) -> bool | None:
        return self._through(tab, 1)

    def _through(self, tab: Tab | None, by: int) -> bool | None:
        assert tab
        return tab.run("""by => (by < 0 ? navigation.canGoBack : navigation.canGoForward) && new Promise(done => {
            const end = came => { removeEventListener('hashchange', came_); done(came); }, came_ = () => end(true);
            addEventListener('hashchange', came_);
            __walk.realTimeout(() => end(false), 60);
            history.go(by);
        })""", by) or None

    def _reload(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        if not self.stage.pid:
            return None
        tab.asked.clear()
        tab.page.reload(wait_until="load")
        self.judge.broken.discard(step["tab"])
        self.judge.leaves(step["tab"], self.looks.get(step["tab"]), bool(tab.asked))
        return True

    def _close(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        tab.asked.clear()
        tab.page.close(run_before_unload=True)
        tab.page.wait_for_event("close") if not tab.page.is_closed() else None
        self.judge.leaves(step["tab"], self.looks.get(step["tab"]), bool(tab.asked))
        return True

    def _hide(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        if tab.hidden:
            return None
        tab.hidden = True
        tab.run("() => __walk.hide(true)")
        return True

    def _show(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        if not tab.hidden:
            return None
        tab.hidden = False
        tab.run("() => __walk.hide(false)")
        return True

    def _window(self, step: Step, tab: Tab | None) -> bool:
        assert tab
        tab.page.set_viewport_size({"width": step["width"], "height": 900})
        return True

    # --- what happens around the page ------------------------------------------------------

    def _wait(self, step: Step, _: Tab | None) -> bool:
        return True

    def _net(self, step: Step, tab: Tab | None) -> bool:
        assert tab
        tab.run("one => __walk.net(one)", {key: step[key] for key in ("how", "on", "ms", "for", "times") if key in step})
        return True

    def _server(self, step: Step, _: Tab | None) -> bool | None:
        what = step["what"]
        if (what == "starts") == bool(self.stage.pid):
            return None
        if what == "is killed":
            self.stage.kill()
        elif what == "starts":
            self.stage.start()
        elif what == "starts again":
            self.stage.kill()
            self.stage.start()
        else:
            self.stage.kill()
            self.stage.start(f"99.{len(self.steps)}")
        return True

    def _outside(self, step: Step, _: Tab | None) -> bool | None:
        began = time.time() - 0.01
        self.stage.about = step.get("about", "")
        try:
            wrote = around.OUTSIDE[step["what"]](self.stage, step["n"])
        except PermissionError:  # another program can't write what is held either
            wrote = None
        if wrote is None:
            return None
        around.date(self.stage, began)
        if step["what"] in ("the account's access is taken away", "the approved access is broken"):
            self.judge.taken.add("whole")
            self.judge.is_unread = step["what"] == "the approved access is broken"
        elif step["what"] == "a part of its access is taken away":
            self.judge.taken, self.judge.is_unread = {"part"}, False
        elif step["what"] == "its access is given back":
            self.judge.taken.clear()
            self.judge.is_unread = False
        self._guard()
        self.judge.others_wrote(step["what"], wrote)
        return True

    def _bind(self, step: Step, _: Tab | None) -> bool | None:
        """A session of another account starts in a thread."""
        thread, account = step["thread"], step["account"]
        if self.bound[thread] == account:
            return None
        self.bound[thread] = account
        for number, tab in enumerate(self.stage.tabs):
            if tab is not None and tab.thread == thread and tab.account != account:
                self.judge.ended.add(number)
        around.bind(self.stage, thread, account)
        self.stage.forget(thread)
        self._guard()
        return True

    def _night(self, step: Step, _: Tab | None) -> bool:
        now = around.now(self.stage)
        midnight = now.replace(hour=0, minute=0, second=5) + around.dt.timedelta(days=1)
        self.stage.jump((midnight - now).total_seconds())
        self.stage.pass_time(11)
        return True

    def _guard(self) -> None:
        """Tell each tab what it may not show from here on."""
        for number, tab in enumerate(self.stage.tabs):
            if tab is not None and not tab.page.is_closed():
                tab.run("source => __walk.secrets(source)", self.judge.forbidden(tab, number))


def play(stage: Stage, whole: Map, steps: Iterable[Step], wanted: Name | None = None, shots: Path | None = None,
         is_known: Callable[[Name], Any] | None = None, tell: Callable[[int], None] = lambda number: None) -> tuple[Finding | None, Try]:
    """Take these steps in a new world. The first finding, or the first one
    named `wanted`; what `is_known` is passed over. `tell` hears of each step."""
    one = Try(stage, whole)
    steps = list(steps)
    for number, step in enumerate(steps):
        tell(number)
        one.take(step)
        if shots:
            for at, tab in enumerate(stage.tabs):
                if tab is not None and not tab.page.is_closed():
                    tab.page.screenshot(path=shots / f"{number + 1:02}-{step['do']}-tab{at}.png")
        if found := first(one, name_of(step, whole), wanted, is_known):
            return found, one
    for last in one.finish():
        if found := first(one, last, wanted, is_known):
            return found, one
    return None, one


def first(one: Try, last: str, wanted: Name | None = None, is_known: Callable[[Name], Any] | None = None) -> Finding | None:
    """The finding of the last step, named after it. The others are dropped."""
    for found in one.judge.found:
        named = found.after(last)
        if is_it(named.name, wanted) if wanted else not (is_known and is_known(named.name)):
            one.judge.found.clear()
            return named
    one.judge.found.clear()
    return None


def net_name(whole: Map, step: Step) -> str:
    for one in whole.around:
        if one["do"] == "net" and (one["how"], one["of"]) == (step["how"], step["on"]):
            return one["name"]
    return f"a question for {step['on']} is {step['how']}"


def name_of(step: Step, whole: Map) -> str:
    """A step as the map names it, without what differs from try to try."""
    match step["do"]:
        case "press" | "type" | "select":
            control = whole.find(step["k"])
            return f"{step['do']} {control.k if control else step['k']}"
        case "outside" | "server":
            return step["what"] if step["do"] == "outside" else f"the server {step['what']}"
        case "net":
            return net_name(whole, step)
        case "key":
            return f"key {step['key']}"
        case other:
            return other

