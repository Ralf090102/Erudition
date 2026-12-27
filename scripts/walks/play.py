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

from walks import around, world
from walks.finding import Finding, Name, Step, is_it
from walks.ground import BROWSERS_OWN
from walks.mapping import Map, title
from walks.oracle import QUIET, UNAPPLIED, UNDONE, WAITS_FOR_TEXT, Judge, differs, read_access
from walks.stage import Look, Stage, Tab

THEN = 3.0
MOST_TABS = 3
SYNCING = "Syncing…"
LATE_IN_THE_EVENING = 10.0
NEWS = "/api/changes"
MOST_WAIT = 30
"""Seconds: a page whose server is gone asks for it every five, and a walk lets
four questions in a row fail."""
ASKS_SELDOM = 62
"""Seconds: what couldn't be loaded is asked for again after 1.5, 3, 6 and more,
and at the latest after a minute (`SELDOM_MS` in `live.js`)."""
GIVES_UP = 125
"""Seconds: the page waits twice as long for an answer each time that it asks
again for what a view shows beside its documents, and never longer than two
minutes (`askOthers` in `live.js`)."""
CATCHES_UP = 5
"""Seconds that a page has once its server is there again: it asks for one
thing after the other, and the server first for what it stopped asking T3 Code."""
SAYS_WHY = ("Not up to date: ", "The list of accounts can't be read")
"""What a view says while the approved access can't be read: that it is old, or
why it, or a part of it, isn't there."""
UNSEEN = ("show", "close", "net")
"""What can happen to a tab that nobody looks at."""
AWAY = ("reload", "close", "hide", "show")
"""What can be done with a tab that the browser shows its own page in."""


@dataclass
class Try:
    """A world that steps are taken in."""

    stage: Stage
    map: Map
    judge: Judge = field(init=False)
    looks: dict[int, Look] = field(default_factory=dict)
    steps: list[Step] = field(default_factory=list)
    told: dict[int, str] = field(default_factory=dict)
    """Where a tab was as it was told that it never comes to rest: until its
    person does something there, or it shows something else, it is so for good."""
    old: dict[int, tuple[str, str]] = field(default_factory=dict)
    """Where a tab was as it was told what it shows and a new one doesn't: what
    else comes to differ there is told too."""
    at: list[dict[int, str]] = field(default_factory=list)
    """Where each tab was before each step, to begin again from there."""

    def __post_init__(self) -> None:
        self.judge = Judge(self.stage, self.map)
        self.stage.anew()
        self.judge.begins()

    # --- steps ----------------------------------------------------------------------

    def take(self, step: Step) -> bool | None:
        """Take a step and hold the rules. None when it wasn't possible."""
        tab = self.stage.tabs[step["tab"]] if "tab" in step and step["tab"] < len(self.stage.tabs) else None
        if "tab" in step and (tab is None or tab.page.is_closed()):
            return None
        named, step = step, self._as_drawn(step)
        if tab and (tab.hidden and step["do"] not in UNSEEN or tab.is_away and step["do"] not in AWAY) or tab and step["do"] in ("press", "type") and not self._reaches(step, tab):
            return None  # before the judge hears of it
        self.at.append({number: look.at for number, look in self.looks.items()})
        self._heed_access()
        self.judge.step({key: value for key, value in step.items() if key != "send"}, self.looks)
        if getattr(self, f"_{step['do']}")(step, tab) is None:
            self.at.pop()
            return None
        self.steps.append(named)
        self.stage.settle(0)
        self._heed_access()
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
        if self.judge.hears_codes(self.looks):
            self._guard()
        self.judge.look(self.looks, is_quiet)

    def _compare(self, step: Step) -> None:
        """R4 for each tab that is shown."""
        if not self.stage.pid:
            return
        for them in (self.told, self.old):
            them.pop(step.get("tab", -1), None)
        for number, tab in enumerate(self.stage.tabs):
            if tab is None or tab.page.is_closed() or tab.hidden or self.told.get(number) == self.looks[number].at:
                continue
            if found := self._never_rests(tab, number):
                self.told[number] = self.looks[number].at
                self.judge.found.append(found)
            elif not self.judge.found and not self._is_over(tab, number) and (found := differs(self.judge, tab, self.looks[number])):
                at = self.looks[number].at
                if (at, found.place) != self.old.get(number):
                    self.old[number] = at, found.place
                    self.judge.found.append(found)
            if self.judge.found:
                return

    def _is_over(self, tab: Tab, number: int) -> bool:
        """Whether no new tab can be given to its account now, to compare it with."""
        return self.looks[number].at == BROWSERS_OWN or self.judge.is_over(number) or bool(tab.account) and self.judge.is_unread

    def _never_rests(self, tab: Tab, number: int) -> Finding | None:
        """A tab that never comes to rest is a finding of its own. One whose
        login is over has to say so, and one of an account whose access can't
        be read has to say that it is old."""
        if self.looks[number].at == BROWSERS_OWN:
            return None
        if not self._is_over(tab, number):
            return self._comes_to_rest(tab, number)
        for _ in range(MOST_WAIT):
            look = self.looks[number]
            if self.judge.place(look) == "out" or not self.judge.is_over(number) and any(text in look.text for text in SAYS_WHY):
                return None
            self._goes_on(1)
            if self.judge.found:
                return None
        place = self.judge.place(self.looks[number])
        if self.judge.is_over(number):
            return Finding("R4", f"{place}, after its login ended", "the page says that it is over", "it still shows its view")
        why = "" if self.judge.is_readable(world.APPROVED) else ", while its access can't be read"
        return Finding("R4", f"{place}/the bar{why}", f"the page says “{SAYS_WHY[0]}” while the approved access can't be read", "it says nothing")

    def _goes_on(self, seconds: float) -> None:
        self.stage.pass_time(seconds)
        self.stage.settle(0)
        self._look(is_quiet=False)

    def _again(self, tab: Tab, number: int) -> str:
        """The control that asks again for something which couldn't be loaded, as
        the map names it, and why it couldn't. Where every answer was a good
        one, the server itself says that there is nothing, and a new tab tells
        whether that is so. While a person writes, the page waits with what is
        new, and this with it."""
        look = self.looks[number]
        if look.writes:
            return ""
        if any(at > look.known.get(name, -1) for name, at in look.missed.items()):
            why = self.judge.untold(tab, look) or "after an answer that failed"
        elif self.judge.was_gone(number):
            why = self.judge.untold(tab, look) or "after its server was gone"
        else:
            return ""
        drawn = {*self.looks[number].keys(), *(one["k"] for one in tab.run("() => __walk.folds()"))}
        return next((f'{control.k.removesuffix(" *")}, {why}' for key in sorted(drawn) if (control := self.map.find(key)) and control.kind == "ask" and "again" in control.k.split(" ")), "")

    @staticmethod
    def _syncs(look: Look) -> bool:
        """Whether it says so. While a person writes, the page waits with how it ended."""
        return SYNCING in look.text and not look.writes

    @staticmethod
    def _gives_up(look: Look) -> bool:
        """Whether the page itself said how long it waits for each answer that is still to come."""
        return bool(look.waits) and all(ends is not None for *_, ends in look.waits)

    @staticmethod
    def _asks_in_vain(look: Look) -> bool:
        """Whether the last question for what changed had no good answer."""
        good, bad = (max((at for name, at in them.items() if name.startswith(NEWS)), default=-1) for them in (look.known, look.missed))
        return bad > good

    def _names_nothing(self, at: str) -> bool:
        """An address of no view, or a project's of a note that is none."""
        place = self.map.place_of(at)
        return place is not None and (place["name"] == "unknown" or place["name"] == "project" and any(look.at == at and "This note isn't a project: " in look.text for look in self.looks.values()))

    def _comes_to_rest(self, tab: Tab, number: int) -> Finding | None:
        """The page waits for no answer, says no more that its server is gone,
        and offers to try nothing again that failed. It is given the time its own next
        question needs, once the net and the server are well."""
        last, was = self.steps[-1], self.at[-1].get(number, "")
        if last.get("tab") == number and last["do"] in ("press", "key") and self._names_nothing(self.looks[number].at) and not self._names_nothing(was):
            return Finding("R4", "an address that names nothing", "a control leads to a view that is there", self.looks[number].at)
        waited, restless, patient, had_to_wait = 0, 0, 0, False
        while restless < MOST_WAIT and waited < ASKS_SELDOM:
            look = self.looks[number]
            if self.map.place_of(look.at) is None:
                return Finding("R4", "an address without a place on the map", "every address that the page leads to is on the map", look.at)
            rests = not look.open and not look.out and not self._syncs(look) and not self._asks_in_vain(look)
            if rests and not self._again(tab, number):
                if had_to_wait:
                    self._goes_on(CATCHES_UP)
                if self.judge.is_shut_out(number, self.looks[number]):
                    return Finding("R4", "any, shut out with a login that stands", "a page shows its views as long as its login and its access stand", self.looks[number].text[:160])
                return None
            had_to_wait = True
            is_well = tab.run("() => __walk.isWell()")
            if patient < GIVES_UP and self._gives_up(look):
                patient += is_well
            else:
                waited, restless = waited + is_well, restless + (is_well and not rests)
            self._goes_on(1)
            if self.judge.found:
                return None
        look = self.looks[number]
        place = self.judge.map.place_of(look.at)["name"]  # type: ignore[index]
        if WAITS_FOR_TEXT in look.out and self.judge.no_more.get(number):
            return Finding("R4", "any, as what was being changed is gone", "the page is there again once the person is done with the text", f"it still says “{look.out[:120]}”, and nothing takes that text any more")
        if WAITS_FOR_TEXT in look.out and (UNAPPLIED.intersection(look.keys()) or any(value for key, value, _ in look.fields if key != "#q") or self.judge.is_unsaved(number, look)):
            self.told[number] = look.at
            return None
        if look.out and not (WAITS_FOR_TEXT in look.out and look.open):  # it waits for that answer too
            return Finding("R4", f"{place}/the bar", "the page is there again soon after its server is", f"it still says “{look.out[:120]}”")
        if look.open:
            path, is_silent, _ = look.waits[0]
            return Finding("R4", f"the page{path}" + (", as it is never answered" if is_silent else ", as its server never answers" if path in look.mute else ""), "the page gives up on a question that stays without an answer", f"{MOST_WAIT} seconds later it still waits for {path}")
        if self._asks_in_vain(look):
            return Finding("R4", f"the page{NEWS}" + (", as its server never answers" if NEWS in look.mute else ""), "the page says that its server has stopped", f"for {MOST_WAIT} seconds none of these questions had a good answer, and it doesn't say so")
        if self._syncs(look):
            return Finding("R4", f"{place}/sync", "the page says how a sync ended soon after it did", f"it still says “{SYNCING}” {MOST_WAIT} seconds later")
        if again := self._again(tab, number):
            return Finding("R4", f"{place}/{again}", "what couldn't be loaded is there soon after the server is well", f"{ASKS_SELDOM} seconds later it still offers “{again.partition(', ')[0]}”")
        return None

    def finish(self) -> Iterator[str]:
        """At the end of a walk the server runs and every tab is looked at, so
        that each is judged. Each goes back to where something was typed and
        left, or the person there stops typing: it has to be there. Yields what
        was just done, after which a failure is named: a way back is a step of
        the walk as any other."""
        ends = [{"do": "server", "what": "starts"}] if not self.stage.pid else []
        ends += [{"do": "show", "tab": number} for number, tab in enumerate(self.stage.tabs) if tab is not None and tab.hidden and not tab.page.is_closed()]
        ends += [{"do": "reload", "tab": number} for number, tab in enumerate(self.stage.tabs) if tab is not None and tab.is_away and not tab.page.is_closed()]
        for step in ends:
            if self.take(step):
                yield name_of(step, self.map)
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
        if self.stage.later or self.judge.claims or any(look.toasts or look.writes for look in self.looks.values()):
            for tab in self.stage.open_tabs():
                tab.run("() => __walk.rest()")
            self.stage.pass_time(UNDONE)
            self.stage.settle(0)
            self._look(is_quiet=not self.stage.later)
            if not self.judge.found:
                self._compare({})
            yield "the end"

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
        if fills == "code":
            text = self.stage.net.codes.typed(text)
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
            self.judge.type(number, key, look.at, "any" if key == "#capture-text" else self.judge.view(look), token, is_exact=False, text=text)
        elif not is_setting and text:
            self.judge.type(number, key, look.at, self.judge.view(look), text, is_exact=fills in ("filter", "search", "project"))
        if step.get("send"):
            self.judge.step({**step, "do": "type"}, self.looks)
            tab.page.keyboard.press("Enter")
        if is_setting:
            if any(name == key and value != text for name, value, _ in look.fields):  # the same again is no change for the browser
                self.judge.set_typed(number, "accent" if fills == "colour" else key, text)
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
        tab.asked.clear()
        self.stage.reload(tab)
        self.judge.broken.discard(step["tab"])
        self.judge.leaves(step["tab"], self.looks.get(step["tab"]), bool(tab.asked))
        return True

    def _close(self, step: Step, tab: Tab | None) -> bool | None:
        """It listens before it closes: once in thousands the tab is gone
        before a question whether it is closed knows of it, and what listens
        by then waits for good."""
        assert tab
        tab.asked.clear()
        with tab.page.expect_event("close"):
            tab.page.close(run_before_unload=True)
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
        tab.run("one => __walk.net(one)", {key: step[key] for key in ("how", "on", "ms", "for", "times", "status") if key in step})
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
            if step["what"] == "the account's access is taken away":
                self.judge.doubtful |= {number for number, tab in enumerate(self.stage.tabs) if tab is not None and tab.account}
            self.judge.is_unread = step["what"] == "the approved access is broken"
        elif step["what"] == "a part of its access is taken away":
            self.judge.taken, self.judge.is_unread = {"part"}, False
        elif step["what"] == "its access is given back":
            self.judge.taken.clear()
            self.judge.is_unread = False
        self._guard()
        if step["what"] == "this machine's code is typed at another one":
            self.judge.typed_there(self.looks)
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
        self.judge.others_wrote("a session", ())
        self.stage.forget(thread)
        self._guard()
        return True

    def _night(self, step: Step, _: Tab | None) -> bool:
        """The clock goes on to the last seconds of the day. The tabs ask in
        them, and then midnight comes second by second. `late`: midnight is
        left to the steps that come next."""
        self.stage.jump(around.to_midnight(self.stage) - LATE_IN_THE_EVENING)
        if not step.get("late"):
            self.stage.pass_time(LATE_IN_THE_EVENING + 11)
        return True

    def _heed_access(self) -> None:
        """What a person approved in the page says from then on what the account may see."""
        judge = self.judge
        if judge.is_approved and (judge.is_unread or judge.taken != judge.not_given()):
            judge.taken, judge.is_unread = judge.not_given(), read_access(self.stage.vault, world.APPROVED) is None
            self._guard()

    def _guard(self) -> None:
        """Tell each tab what it may not show from here on."""
        self.judge.access_is()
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
    them = [one for one in whole.around if one["do"] == "net" and (one["how"], one["of"], one.get("status")) == (step["how"], step["on"], step.get("status"))]
    one = next((one for one in them if one.get("times") == step.get("times")), them[0] if them else None)
    return one["name"] if one else f"a question for {step['on']} is {step['how']}"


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
        case "night":
            return title(step)
        case other:
            return other

