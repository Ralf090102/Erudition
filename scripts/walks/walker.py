"""The page's walker: random steps over the whole map, from a seed.

A walk is a Hypothesis state machine. Its rules only draw numbers; what a
number means is decided by the map, by what the tabs show at that moment and by
what this walker did least so far, so a walk reaches the rare controls too. The
same seed takes the same steps.

What breaks a rule ends the walk, unless it is known already, and is shortened:
each try begins in a new world and has to end in the same finding, told by its
rule, its place and its last step."""

from __future__ import annotations

import random
import time
import traceback
import zlib
from collections import Counter, deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from hypothesis import HealthCheck, Phase, seed, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, rule, run_state_machine_as_test

from walks import around, world
from walks.finding import Finding, Name, Step, from_here, shorten
from walks.ground import Lost
from walks.mapping import Control, Map, pattern, title
from walks.oracle import Typed, memory_places
from walks.play import THEN, UNSEEN, Try, name_of, net_name, play
from walks.stage import Stage

NUMBERS = st.integers(0, 2**48)
STEPS = 45
ANOTHER = 5000
"""What a second text of one step has more in its token than the first."""
UNDO_MS = 6000
LONG = 9.0
"""Seconds in which a change is sent after its Undo, asked for again and answered."""
CHANGES = ("write", "hold", "undo")
OFTEN = (*CHANGES, "field")
SORTS = {"lost": "is done and not heard of", "never": "is done and not heard of", "failed": "isn't done", "server": "isn't done", "outside": "is refused", "refused": "is refused", "slow": "is late", "held": "is late"}
"""What becomes of a change by each trouble: a change meets one of each sort before it meets the next of any."""
HOLDS = ("a file is held", "a note is written and held", "the vault is being written")
THREATS = ({"do": "server", "what": "comes back in a new version"}, {"do": "reload"}, {"do": "hide"}, {"do": "night"}, {"do": "go"},
           {"do": "server", "what": "is killed"}, {"do": "server", "what": "starts again"}, {"do": "key", "key": "Escape"})
"""What can happen to a text that is typed, in the order in which each kind of
form meets it: first what makes the page itself load again."""
ENOUGH, LONG_RUN = 20, 2500
"""How often each way is to be walked in an hour by all walkers together, and
after how many steps of one it catches up on what was walked less."""
HELD = 6
"""Steps after which a person is taken to have put down what they had in hand."""
WALKS_AT_A_TIME = 16
BESIDE = 0.5
"""In how many walks Erudition runs on the paired machine too: that is a second server, with a world of its own."""
A_NIGHT = 0.04
"""How likely a day ends at each step of a walk that saw none end: what the
views say of a day is wrong for a moment only."""

GOOD_STILL, RUNS_OUT = 400, 620
"""Seconds after which a code that a tab shows is good no longer."""
NEXT = ({"do": "wait"}, {"do": "wait"}, {"do": "go"}, {"do": "reload"}, {"do": "close"}, {"do": "hide"})
"""What a person does just after a change."""

WAYS_OUT = ("reload", "close", "sign out")
LEAVES = 0.05
"""How often a person leaves on purpose with a change that isn't sent yet."""

PROJECTS = {"": (world.BAKERY, world.GARDEN, world.MENU), world.ACCOUNT: (world.BAKERY, world.MENU)}
NOTES = {"": (world.OVEN, world.BAKERY, world.GARDEN, world.BEDS, world.DAILY), world.ACCOUNT: (world.OVEN, world.BAKERY, world.OVEN, world.MENU)}
FILLS = {
    "search": ("oven", "Bakery", "cake", "zzz", "a", "baker"), "project": ("Bakery", "Menu", "zzz"), "filter": ("hose", "oven", "zzz", "labels"),
    "code": ("the code", "the code", "the code in small letters", "the code in two parts", "another code", "bread"),
    "colour": ("#336699", "#00ff88", "#12", "red"), "hours": ("1", "8", "24", "0", "999"), "lines": ("5", "12", "1", "0", "500"), "percent": ("60", "85", "99", "0", "101"),
}


def leavings(whole: Map) -> dict[str, tuple[str, dict[str, Any]]]:
    """Each way out of a tab with each trouble that can meet what it still has to send, by its name."""
    troubles = [one for one in whole.around if one["do"] == "net" and one["of"] in ("write", "all") and "times" not in one and one.get("status") in (None, 500) or one.get("what") in ("is killed", "starts again")]
    return {f"{way}, as {title(one)}": (way, one) for way in WAYS_OUT for one in troubles}


def of_a_code(lot: random.Random) -> list[Step]:
    """What becomes of a code that a tab shows: a person types it at another
    machine, right, wrong or wrong too often, some minutes later too, a
    program tries it, or it runs out, and after that somebody types it once more."""
    def typed(is_right: bool) -> Step:
        """Mostly at the machine that isn't paired from the start: two are paired then."""
        return {"do": "outside", "what": around.TYPED_THERE, "n": 3 * (2 * lot.randrange(15_000) + (lot.random() < 0.25)) + (lot.randrange(2) if is_right else 2)}

    again, tried = ({"do": "outside", "what": what, "n": lot.randrange(100_000)} for what in (around.TYPED_AGAIN, around.TRIED))
    return lot.choice(([typed(True), again], [typed(True)], [typed(False), typed(True), again], [*(typed(False) for _ in range(5)), again], [tried, again], [{"do": "wait", "then": RUNS_OUT}, again], [{"do": "wait", "then": GOOD_STILL}, typed(True)], []))


class Chooser:
    """What one walker did how often, which decides what it does next. Of what
    it did as often, its own share comes first: `share` is its number and how
    many walk beside each other."""

    def __init__(self, whole: Map, share: tuple[int, int] = (0, 1), part: str = ""):
        self.map, self.share = whole, share
        self.done: Counter[tuple[str, str]] = Counter()
        self.missed: Counter[tuple[str, str]] = Counter()
        self.how: Counter[tuple[str, str]] = Counter()
        self.met: Counter[tuple[str, str]] = Counter()
        """How often each change met each trouble on its way, each typed text
        what threatens it, and each view what happens around it."""
        self.controls = [one for one in whole.controls if not one.more.get("generic") and part in ("", one.part)]
        self.is_beside = False
        """Whether Erudition runs on the paired machine as well, in this walk."""
        self.often = {one.k for one in self.controls if one.kind in OFTEN and one.more.get("fills") not in FILLS}
        """What a person's text or a change hangs on is done three times as often, and a text is saved five times as often."""
        self.owners = {one.k for one in self.controls if one.more.get("who") == "owner"}
        """What only the owner has is done twice as often, as no other account does it as well."""
        self.is_long = False
        self.leavings = leavings(whole)

    def _least(self, lot: random.Random, them: list[tuple[str, str]], among: int) -> tuple[str, str]:
        """One of the `among` that were tried least."""
        lot.shuffle(them)
        self.is_long = self.done.total() > LONG_RUN
        return lot.choice(sorted(them, key=self._weight)[:among])

    def _weight(self, one: tuple[str, str]) -> float:
        if self.is_long and self.done[one] < (ENOUGH if one[0] in self.owners else ENOUGH / 2) / self.share[1] + 1:
            return self.done[one] + self.missed[one] / 4 - ENOUGH
        times = (5 if one[0].startswith("save ") else 3 if one[0] in self.often else 1) * (2 if one[0] in self.owners else 1)
        return (self.done[one] + self.missed[one] / 4) / times + (0 if self._is_own(one) else 2)

    @property
    def around(self) -> list[dict[str, Any]]:
        """What can happen beside the page in this walk."""
        return [one for one in self.map.around if not (there := one.get("there")) or self.is_beside and there != "begins"]

    def _is_own(self, one: tuple[str, str]) -> bool:
        number, of = self.share
        return zlib.crc32("|".join(one).encode()) % of == number

    def target(self, lot: random.Random, place: str, here: str) -> tuple[Control, str]:
        """A control that was pressed least, and by whom: one of the view that
        is open rather than one that has to be gone to."""
        them = {(one.k, account): one for one in self.controls if self.is_beside or not one.more.get("there") for account in ("", world.ACCOUNT) if account == "" or one.more.get("who") != "owner"}
        near = [name for name, one in them.items() if name[1] == here and place in one.more["on"]]
        far = self._least(lot, list(them), 12)
        name = self._least(lot, near, 6) if near and lot.random() < 0.6 else far
        if self._weight(name) > self._weight(far) + 1:
            name = far
        return them[name], name[1]

    def aimed(self, lot: random.Random, about: str, place: str, account: str) -> str:
        """What another program can do to exactly this."""
        kinds = around.kinds(about)
        return self.met_least(lot, f"{place} as {account}", [one for one in self.around if any(kind in kinds for kind in one.get("aims", ()))])["what"]

    def trouble(self, lot: random.Random, change: str, about: str) -> dict[str, Any] | None:
        """What stands in the way of a change that a person makes next: what
        this change met least, and mostly nothing once it met them all. Or
        what they act on is another by now, and they saw it as it was."""
        kinds = around.kinds(about)
        aimed = [one for one in self.around if any(kind in kinds for kind in one.get("aims", ()))]
        so_far = sum(self.met[f"{change}, as it was", title(one)] for one in aimed)
        if aimed and lot.random() < (0.35 if so_far < 3 else 0.15):
            return self.met_least(lot, f"{change}, as it was", aimed)
        them = [one for one in self.map.around if one["do"] == "net" and one["of"] in ("write", "all") or one.get("what") in HOLDS or one["do"] == "server" and one["what"] == "is killed"]
        is_new = any(not self.met[change, title(one)] for one in them)
        if lot.random() >= (0.9 if is_new else 0.15):
            return None
        sorts: dict[str, list[dict[str, Any]]] = {}
        for one in them:
            sorts.setdefault(SORTS[one.get("how", one["do"])], []).append(one)
        names = lot.sample(list(sorts), len(sorts))
        least = min(names, key=lambda name: self.met[change, name] + (0 if self._is_own((change, name)) else 1))
        self.met[change, least] += 1
        one = min(sorts[least], key=lambda one: self.met[change, title(one)])  # the map names the plainest of each sort first
        self.met[change, title(one)] += 1
        return one

    def writes_on(self, lot: random.Random, change: str) -> bool:
        """Whether who saves a text goes on writing before it is answered."""
        so_far = self.met[change, "written on"]
        if lot.random() >= (0.5 if so_far < 2 else 0.1):
            return False
        self.met[change, "written on"] += 1
        return True

    def met_least(self, lot: random.Random, what: str, them: list[dict[str, Any]], is_ordered: bool = False) -> dict[str, Any]:
        if not is_ordered:
            lot.shuffle(them)
        one = min(them, key=lambda one: self.met[what, title(one)] + (0 if self._is_own((what, title(one))) else 1))
        self.met[what, title(one)] += 1
        return one

    def outside(self, lot: random.Random, place: str, account: str) -> dict[str, Any]:
        """Something that happens around the page: mostly what matters to the
        view that is open, and of that what happened there least."""
        if lot.random() < 0.65 and (them := self.matters(place)):
            return self.met_least(lot, f"{place} as {account}", them)
        them = [one for one in self.around if one["do"] != "server" or one["what"] != "is killed" or lot.random() < 0.3]
        names = {title(one): one for one in them}
        return names[self._least(lot, [(name, account) for name in names], 8)[0]]

    def matters(self, place: str) -> list[dict[str, Any]]:
        return [one for one in self.around if place in one.get("on", ())]


@dataclass
class Walk:
    """One walk: what it has in mind, and the world it goes through."""

    one: Try
    chooser: Chooser
    number: int
    lot: str
    say: Callable[[dict[str, Any]], None]
    plan: deque[Step] = field(default_factory=deque)
    tab: int = 0
    target: tuple[str, str] | None = None
    straight: bool = False
    """Whether nothing comes between on the way to it: some controls are never
    reached otherwise."""
    new: list[str] = field(default_factory=list)
    """The controls that came with the last step."""
    taken: int = 0
    about: str = ""
    """The draft, note, objective, memory or thread that was in hand last."""
    held: int = 0
    """The step that had it in hand."""
    made: str = ""
    """The control that changed something last."""
    seen: set[tuple[str, str]] = field(default_factory=set)
    leaving: tuple[str, str] = ("", "")
    """How a person is about to leave, by its name, and in what step."""
    due: deque[Step] = field(default_factory=deque)
    """What a person is about to do once its trouble is set, or what happens next beside the page."""

    @property
    def stage(self) -> Stage:
        return self.one.stage

    # --- what to do ----------------------------------------------------------------------

    def tabs(self) -> list[int]:
        return [number for number, tab in enumerate(self.stage.tabs) if tab is not None and not tab.page.is_closed()]

    def lives(self, number: int) -> bool:
        """Whether the tab still shows a view."""
        look = self.one.looks.get(number)
        return look is not None and number not in self.one.judge_of(number).ended and bool(look.controls)

    def is_there(self, number: int) -> bool:
        """Whether the tab shows the paired machine's page."""
        tab = self.stage.tabs[number] if number < len(self.stage.tabs) else None
        return tab is not None and tab.machine != world.HERE

    def account(self, number: int) -> str:
        tab = self.stage.tabs[number] if number < len(self.stage.tabs) else None  # it couldn't be opened
        return tab.account if tab else ""

    def place(self, number: int) -> str:
        look = self.one.looks.get(number)
        found = self.one.map.place_of(look.at) if look else None
        return found["name"] if found else ""

    def begin(self, lot: random.Random) -> list[Step]:
        """The tabs a walk begins with. In every second walk Erudition runs on
        the paired machine too, and one of them goes there."""
        first = lot.choice(("", world.ACCOUNT))
        if self.chooser.is_beside:
            return [*([] if self.stage.there else [{"do": "outside", "what": around.STARTS, "n": 0}]), self._opened(lot, first, is_free=True), *([self._opened(lot, lot.choice(("", world.ACCOUNT)))] if lot.random() < 0.35 else []),
                    {"do": "press", "tab": len(self.stage.tabs), "k": around.GOES_THERE, "how": "click"}]
        steps = [self._opened(lot, first)]
        if lot.random() < 0.35:
            steps.append(self._opened(lot, lot.choice(("", world.ACCOUNT))))
        return steps

    def _opened(self, lot: random.Random, account: str, is_free: bool = False) -> Step:
        """`is_free`: no thread opens it."""
        them: list[str | None] = [thread for thread, bound in self.one.bound.items() if bound == account and not is_free]
        if account == "":
            them += [None, None]
        elif is_free:
            them = [None]
        return {"do": "open", "account": account, "thread": lot.choice(them)} if them else {"do": "wait", "then": 1.0}

    def seek(self, lot: random.Random) -> None:
        """Plan the way to a control that was pressed least."""
        control, account = self.chooser.target(lot, self.place(self.tab), self.account(self.tab) if self.tab < len(self.stage.tabs) else "")
        self.target = (control.k, account)
        self.straight = self.chooser.missed[self.target] > self.chooser.done[self.target] or lot.random() < 0.3
        self.plan.clear()
        is_free = control.more.get("tab") == "free"
        mine = [number for number in self.tabs() if self.account(number) == account and self.lives(number) and not (is_free and self.stage.tabs[number].thread)  # type: ignore[union-attr]
                and not (control.more.get("here") and self.is_there(number))]
        if not mine:
            if len(self.tabs()) >= 2:
                gone = next((number for number in self.tabs() if not self.lives(number)), lot.choice(self.tabs()))
                self.plan.append({"do": "close", "tab": gone, "then": 0})
            if not self.stage.pid:
                self.plan.append({"do": "server", "what": "starts"})
            self.plan.append(self._opened(lot, account, is_free))
            tab = len(self.stage.tabs)
        else:
            tab = self.tab if self.tab in mine else lot.choice(mine)
        self.tab = tab
        more = control.more
        for step in more.get("before", []):
            self.plan.append(self._fitted(lot, step, tab))
        if control.more.get("narrow"):
            self.plan.append({"do": "window", "tab": tab, "width": 390, "then": 0})
        if control.more.get("wide"):
            self.plan.append({"do": "window", "tab": tab, "width": 1500, "then": 0})
        place = lot.choice(more.get("from") or more["on"])
        surely = [more["at"]] if isinstance(more.get("at"), str) else more.get("at", [])
        surely = [at for at in surely if self.one.bound.get(at.removeprefix("#/thread/"), account) == account] or surely[:1]
        if self.place(tab) != place or more.get("before") or "at" in more:
            self.plan.append({"do": "go", "tab": tab, "at": lot.choice(surely) if surely else self.address(lot, place, account)})
        for step in more.get("first", []):
            if step.get("what") == around.STARTS:
                continue  # this walk began with it
            self.plan.append(self._fitted(lot, step, tab))
        if "open" in more:
            self.plan.append({"do": "press", "tab": tab, "k": more["open"], "unless": control.k})
        self.plan.append({"do": "type" if control.kind == "field" else "press", "tab": tab, "k": control.k, "is_target": True})

    def _fitted(self, lot: random.Random, step: Step, tab: int) -> Step:
        """A step of the map with the numbers of this walk."""
        step = dict(step)
        if step["do"] == "outside":
            every, rest = step.pop("fit", (1, 0))
            step["n"] = lot.randrange(10_000) * every + rest
        else:
            step["tab"] = tab
        return step

    def address(self, lot: random.Random, place: str, account: str) -> str:
        at = next(one["at"] for one in self.one.map.places if one["name"] == place)
        threads = [thread for thread, bound in self.one.bound.items() if account in ("", bound)] or [world.SHOP]
        return (at.replace("{thread}", lot.choice(threads)).replace("{project}", lot.choice(PROJECTS[account]))
                .replace("{note}", lot.choice(NOTES[account])))

    def next_of_plan(self, lot: random.Random) -> Step | None:
        """The plan's next step, on a control that is there; the plan ends
        where there is none."""
        while self.plan:
            step = dict(self.plan.popleft())
            is_target = step.pop("is_target", False)
            unless = step.pop("unless", None)
            tab = step.get("tab", self.tab)
            if unless and (self._fitting(tab, unless) or any(pattern(unless).fullmatch(key) for key in self._keys(tab))):
                continue
            if step.get("about") == "shown":
                step["about"] = self.shown(self.tab)
            if step["do"] in ("press", "type"):
                wanted = step["k"]
                keys = self._fitting(tab, wanted) if is_target else [key for one in ([wanted] if isinstance(wanted, str) else wanted) for key in self._keys(tab) if pattern(one).fullmatch(key)]
                if not keys:
                    if self.target:
                        self.chooser.missed[self.target] += 1
                    self.plan.clear()
                    return None
                step["k"] = lot.choice(keys)
                step = self.pressed(lot, tab, step["k"], step) if step["do"] == "press" else self.typed(lot, tab, step["k"], step)
            return step
        return None

    def _keys(self, tab: int) -> list[str]:
        look = self.one.looks.get(tab)
        return [one["k"] for one in look.controls if not one["off"]] if look else []

    def _fitting(self, tab: int, k: str) -> list[str]:
        """The visible controls that are this one of the map."""
        place, found = self.place(tab), []
        for key in self._keys(tab):
            control = self.one.map.find(key, place)
            if control is not None and control.k == k:
                found.append(key)
        return found

    def pressed(self, lot: random.Random, tab: int, key: str, step: Step | None = None) -> Step:
        control = self.one.map.find(key, self.place(tab))
        drawn = next((one for one in self.one.looks[tab].controls if one["k"] == key), {"tag": "button", "on": None})
        ways = ["click"] * 6 + ["Enter"] * 2 + ["Space"]
        if control and "with" in control.more:
            ways = control.more["with"]
        elif drawn["tag"] == "a":
            ways = ["click"] * 6 + ["Enter"] * 2
        elif isinstance(drawn["on"], bool):
            ways = ["click"] * 6 + ["Space"] * 2
        return {**(step or {}), "do": "press", "tab": tab, "k": control.k if control and control.more.get("varies") else key, "how": lot.choice(ways)}

    def typed(self, lot: random.Random, tab: int, key: str, step: Step | None = None) -> Step:
        control = self.one.map.find(key, self.place(tab))
        fills = control.more.get("fills", "words") if control else "words"
        step = {**(step or {}), "do": "type", "tab": tab, "k": key}
        if "text" in step:
            return step
        if fills in FILLS:
            step["text"] = lot.choice(FILLS[fills])
            if fills in ("search", "code") and lot.random() < 0.5:
                step["send"] = True
            return step
        token = f"typedx{self.number}n{self.taken}x"
        shape = lot.choice(("Buy {} flour",) * 3 + (world.LONG_TEXT,) * 4 + ("{} → done", "[[Bakery]] {} **now**", "  {}  ", "- [ ] {} #tag", "{} “ünï” 🍞"))
        step["text"] = shape.format(token)
        if fills == "words" and lot.random() < (0.7 if key == "#capture-text" else 0.2):
            step["send"] = True
        return step

    def _fields(self, keys: list[str]) -> list[str]:
        return [key for key in keys if (control := self.one.map.find(key, self.place(self.tab))) and control.kind == "field"]

    def follow(self, lot: random.Random, fields: list[str]) -> Step | None:
        """Press what came with the last step, as its undo; who opened a form
        mostly writes in it."""
        keys = fields if fields and lot.random() < 0.7 else self.new
        return self._touched(lot, self.tab, [key for key in keys if key in self._keys(self.tab)])

    def touch(self, lot: random.Random) -> Step | None:
        """Press or fill anything that is there."""
        tabs = [number for number in self.tabs() if self.lives(number)]
        if not tabs:
            return None
        self.tab = lot.choice(tabs)
        return self._touched(lot, self.tab, self._keys(self.tab))

    def _touched(self, lot: random.Random, tab: int, keys: list[str]) -> Step | None:
        """One kind of control is as likely as another, however often it stands
        there, and one that was pressed least is likelier."""
        place = self.place(tab)
        kinds: dict[Control, list[str]] = {}
        for key in dict.fromkeys(keys):
            if control := self.one.map.find(key, place):
                kinds.setdefault(control, []).append(key)
        if not kinds:
            return None
        them = {(one.k, self.account(tab)): one for one in sorted(kinds, key=lambda one: one.k)}
        control = them[self.chooser._least(lot, list(them), 2) if lot.random() < 0.6 else lot.choice(list(them))]
        key = lot.choice(kinds[control])
        return self.typed(lot, tab, key) if control.kind == "field" else self.pressed(lot, tab, key)

    def shown(self, tab: int) -> str:
        """The note or the thread that the tab shows."""
        look = self.one.looks.get(tab)
        named = around.subject(unquote(look.at), {}) if look else ""
        return named or self.place(tab) == "thread" and self.stage.tabs[tab].thread or ""  # type: ignore[union-attr]

    def _subject(self, step: Step) -> str:
        """What the control of this step is about, "" when it names nothing."""
        about = around.subject(step["k"], memory_places(self.one.judge_of(step["tab"]).before)) if step["do"] in ("press", "type") else ""
        return f"{about} of {self.one.judge_of(step['tab']).thread_account(step['tab']) or 'personal'}" if "setting" in around.kinds(about) else about

    def in_hand(self, tab: int) -> str:
        """What the person works on: what a control of the last steps was
        about, or else what the tab shows."""
        if self.about and self.taken - self.held <= HELD:
            return self.about
        return self.shown(tab)

    def around(self, lot: random.Random) -> Step:
        """Something happens beside the page."""
        tabs = self.tabs()
        tab = self.tab if self.tab in tabs else (tabs or [0])[0]
        account = self.account(tab) if tabs else ""
        if (about := self.in_hand(tab)) and lot.random() < 0.4:
            return {"do": "outside", "what": self.chooser.aimed(lot, about, self.place(tab), account), "n": lot.randrange(100_000), "about": about}
        one = self.chooser.outside(lot, self.place(tab), account)
        if one["do"] == "net" and one["of"] in ("read", "news"):
            self._news(lot, tab, account)
        return self._beside(lot, tab, one)

    def _news(self, lot: random.Random, tab: int, account: str) -> None:
        """Two things that matter to the view happen next, so that a slow or a
        lost answer is about something and another one comes after it."""
        them = [one for one in self.chooser.matters(self.place(tab)) if one["do"] == "outside"]
        for then in (1.2, 7.0) if them else ():
            self.due.append({**self._beside(lot, tab, self.chooser.met_least(lot, f"{self.place(tab)} as {account}, late", them)), "then": then})

    def _beside(self, lot: random.Random, tab: int, one: dict[str, Any]) -> Step:
        match one["do"]:
            case "outside":
                return {"do": "outside", "what": one["what"], "n": lot.randrange(100_000)}
            case "net":
                return self._net(tab, one)
            case "wait":
                return {"do": "wait", "then": one["then"]}
            case "server":
                return {"do": "server", "what": one["what"]}
            case "bind":
                shown = self.shown(tab)
                thread = shown if shown in self.one.bound and lot.random() < 0.6 else lot.choice(list(self.one.bound))
                return {"do": "bind", "thread": thread, "account": "" if self.one.bound[thread] else world.ACCOUNT}
        return {"do": "night", **({"late": True} if one.get("late") else {})}

    def _net(self, tab: int, one: dict[str, Any]) -> Step:
        return {"do": "net", "tab": tab, "on": one["of"], **{key: one[key] for key in ("how", "ms", "for", "times", "status") if key in one}, "then": 0}

    def _change(self, step: Step, place: str) -> str:
        """The control that this step changes a file with, or "": an Undo is one
        for each change that it takes back."""
        control = self.one.map.find(step["k"], place) if step["do"] in ("press", "type") else None
        if control is None:
            return ""
        fills = control.more.get("fills")
        if control.kind == "undo":
            return f"{control.k} after {self.made}"
        return control.k if control.kind in CHANGES or fills in ("hours", "lines", "percent") or step.get("send") and fills != "search" else ""

    def _in_its_way(self, lot: random.Random, step: Step, change: str, one: dict[str, Any]) -> Step:
        """The trouble, and the change is due after it. A server ends just
        after the change, and the net is away for longer than a change waits
        for its Undo."""
        control = self.one.map.find(step["k"], self.place(step["tab"]))
        is_first = self.chooser.met[change, title(one)] + self.chooser.met[f"{change}, as it was", title(one)] < 2
        lets_be = is_first or lot.random() < 0.3  # what the trouble does by itself is seen before anything comes on top
        is_held = control is not None and (control.kind == "hold" or "asks" in control.more)
        """The change is sent only after its Undo, and its answer comes after that."""
        if one["do"] == "server":
            self.plan.clear()
            self.plan.extend([{"do": "server", "what": "is killed", **({"then": LONG} if lets_be and is_held else {})}, {"do": "server", "what": "starts"}])
            return {**step, "then": lot.choice((0, 1.2) if lets_be else (0, 1.2, 7.0))}
        self.due.append(step)
        if lets_be:
            step["then"] = LONG if is_held or one.get("how") in ("slow", "held") else THEN
        else:
            self._goes_on(lot, step, f"{step['k'].partition(' ')[0]} with {title(one)}")
        if one["do"] == "net":
            if control and "asks" in control.more and one["how"] in ("failed", "lost", "never") and lot.random() < 0.75:
                one = {**one, "times": control.more["asks"]}  # else the second asking hides the first one's end
            return self._net(step["tab"], {**one, "for": one["for"] + UNDO_MS} if "for" in one else one)
        about = self._subject(step) or self.in_hand(step["tab"])
        outside = {"do": "outside", "what": one["what"], "n": lot.randrange(100_000), **({"about": about} if about else {})}
        if is_held and one["what"] in HOLDS:  # it lasts five seconds, and the change is sent after six
            self.due[self.due.index(step)] = {**outside, **({"then": step["then"]} if "then" in step else {})}
            return {**step, "then": 2.0}
        return {**outside, "then": 0}

    def leave(self, lot: random.Random) -> bool:
        """A person changes something and leaves before it is sent, with
        something in its way. Whether there is anything to change."""
        tab, account = self.tab, self.account(self.tab)
        if not self.lives(tab) or not self.stage.pid or self.stage.tabs[tab].hidden:  # type: ignore[union-attr]
            return False
        name = self.chooser._least(lot, [(name, account) for name in self.chooser.leavings], 3)[0]
        way, trouble = self.chooser.leavings[name]
        held = [key for key in self._keys(tab) if (control := self.one.map.find(key, self.place(tab))) and control.kind == "hold" and not key.startswith(("save ", "bulk "))]
        change = {"do": "press", "tab": tab, "k": lot.choice(held), "how": "click"} if held and lot.random() < 0.6 else {"do": "type", "tab": tab, "k": "#capture-text", "text": lot.choice(("Buy {} flour", world.LONG_TEXT)).format(f"typedx{self.number}n{self.taken}x"), "send": True}
        self.due.append({**change, "then": lot.choice((0, 0, 1.2))})
        if way == "sign out":
            self.due.append({"do": "go", "tab": tab, "at": "#/settings/about", "then": 0})
        self.due.append({**self._beside(lot, tab, {**trouble, "for": trouble["for"] + UNDO_MS} if "for" in trouble else trouble), "then": lot.choice((0, 0, 7.0)) if trouble["do"] == "server" else 0})
        last = {"do": "press", "tab": tab, "k": "sign out", "how": "click"} if way == "sign out" else {"do": way, "tab": tab}
        self.due.append({**last, "then": LONG})
        if trouble["do"] == "server":
            self.due.append({"do": "server", "what": "starts"})
        self.leaving = name, way
        return True

    def _goes_on(self, lot: random.Random, step: Step, what: str) -> None:
        """What a person does in the tab before their change is answered, or
        while it still can be undone."""
        then = dict(self.chooser.met_least(lot, what, list(NEXT)))
        if then["do"] == "wait":
            return
        step["then"] = 0
        if then["do"] == "go":
            then["at"] = self.address(lot, lot.choice([place["name"] for place in self.one.map.places if "at" in place]), self.account(step["tab"]))
        self.due.append({**then, "tab": step["tab"]})

    def _unsent(self) -> Typed | None:
        """A text that stands in a field of the tab in hand."""
        look = self.one.looks.get(self.tab)
        return next((one for one in reversed(self.one.judge_of(self.tab).owed()) if look and one.tab == self.tab and any(one.token in value for _, value, _ in look.fields)), None)

    def _written(self, step: Step) -> str:
        """The field whose text this step saves and that stays while it is
        saved, "" when there is none: a draft's form goes at once."""
        if " draft " in step["k"]:
            return ""
        if step["do"] == "type":
            return step["k"] if step.get("send") else ""
        look, edit = self.one.looks.get(step["tab"]), step["k"].partition(" ")[2]
        return next((one.key for one in reversed(self.one.judge_of(step["tab"]).typed) if look and one.tab == step["tab"] and one.edit == edit and any(key == one.key for key, _, _ in look.fields)), "")

    def _undo(self, lot: random.Random) -> Step | None:
        """A person takes back what they have just changed, often after another
        program changed it too."""
        undo = next((key for key in self.new if key.startswith(("undo ", "toast "))), None)
        kinds = around.kinds(self.about) if undo and self.held == self.taken else []
        aimed = [one for one in self.chooser.around if any(kind in kinds for kind in one.get("aims", ()))]
        if not undo or lot.random() > 0.6:
            return None
        if not aimed or lot.random() < 0.4:
            return {"do": "press", "tab": self.tab, "k": undo, "how": "click"}
        self.due.append({"do": "press", "tab": self.tab, "k": undo, "how": "click"})
        what = self.chooser.met_least(lot, f"undo of {' '.join(kinds)} in {self.place(self.tab)}", aimed)["what"]
        return {"do": "outside", "what": what, "n": lot.randrange(100_000), "about": self.about, "then": lot.choice((0, 1.2))}

    def _threat(self, lot: random.Random, typed: Typed) -> Step:
        """Something happens to a text that is typed and not sent: another
        program changes what it is about, or its tab, its server or its day go."""
        control = self.one.map.find(typed.key, self.place(typed.tab))
        name = f"{self.place(typed.tab)}: {control.k if control else typed.key}"
        about = "" if typed.key.startswith("#") else around.subject(typed.key, memory_places(self.one.judge_of(typed.tab).before)) or self.in_hand(typed.tab)
        kinds = around.kinds(about)
        aimed = [one for one in self.chooser.around if any(kind in kinds for kind in one.get("aims", ()))]
        if aimed and lot.random() < 0.5:
            return {"do": "outside", "what": self.chooser.met_least(lot, name, aimed)["what"], "n": lot.randrange(100_000), "about": about}
        step = dict(self.chooser.met_least(lot, "the inbox" if typed.key.startswith("#") else typed.edit.split(" ")[0], list(THREATS), is_ordered=True))
        if step["do"] in ("server", "night") and lot.random() < 0.5:
            return step
        self.plan.clear()
        if step["do"] in ("server", "night"):  # the page waits for who is typing, so the person puts it down first
            self.plan.append({**step, "then": 7.0})
            step = {"do": "go"}
        if step["do"] == "go":
            step["at"] = self.address(lot, lot.choice([place["name"] for place in self.one.map.places if "at" in place]), self.account(typed.tab))
            self.plan.append({"do": "go", "tab": typed.tab, "at": typed.at or "#/"})
        elif step["do"] == "hide":
            self.plan.append({"do": "show", "tab": typed.tab})
        return {**step, "tab": typed.tab}

    def move(self, lot: random.Random) -> Step | None:
        """What a person does with the tab itself."""
        tabs = self.tabs()
        if not tabs:
            return self._opened(lot, lot.choice(("", world.ACCOUNT)))
        tab = self.tab = lot.choice(tabs)
        is_hidden = self.stage.tabs[tab].hidden  # type: ignore[union-attr]
        them = {name: one for one in self.one.map.moves if (name := title(one)) not in ("show" if not is_hidden else "hide", "wait")}
        one = them[self.chooser._least(lot, [(name, self.account(tab)) for name in them], 5)[0]]
        step: Step = {"do": one["do"], "tab": tab}
        match one["do"]:
            case "open":
                return self._opened(lot, lot.choice(("", world.ACCOUNT)))
            case "go":
                places = [place["name"] for place in self.one.map.places if "at" in place]
                step["at"] = self.address(lot, lot.choice(places), self.account(tab))
            case "window":
                step["width"] = lot.choice((390, 700, 1280, 1500))
            case "key":
                step["key"] = one["key"]
            case "select":
                keys = self._keys(tab)
                if not keys:
                    return None
                step["k"] = lot.choice(keys)
            case "unselect" | "back" | "forward" | "reload" | "close" | "hide" | "show":
                pass
        return step

    # --- doing it ------------------------------------------------------------------------------

    def next(self, kind: str, n: int) -> Step | None:
        lot = random.Random(f"{self.lot}/{n}/{self.number}/{self.taken}")
        if self.due:
            return self.due.popleft()
        if self.taken > 2 and lot.random() < A_NIGHT and not any(step["do"] == "night" for step in self.one.steps):
            return {"do": "night"}
        if not self.tabs() and self.stage.pid and not self.plan:
            self.plan.extend(self.begin(lot))
        if self.taken > 2 and self.tabs() and self.tab in self.tabs() and lot.random() < LEAVES and self.leave(lot):
            return self.due.popleft()
        self.straight = self.straight and bool(self.plan)
        if self.straight and (step := self.next_of_plan(lot)):
            return step
        typed = self._unsent()
        if typed and lot.random() < 0.35:
            step = self._threat(lot, typed)
        elif typed and lot.random() < 0.4 and (sends := next((key for key in self._keys(typed.tab) if key == f"save {typed.edit}" or key == typed.edit and key.startswith("compact ")), "")):
            step = self.pressed(lot, typed.tab, sends)
        elif step := self._undo(lot):
            if step["do"] != "press":
                return step
        elif self.plan:
            is_open = self.plan[0]["do"] == "open"
            if not is_open and lot.random() < 0.2 and self.taken > 1:
                step = self.around(lot)
            else:
                step = self.next_of_plan(lot)
        elif self.new and lot.random() < (0.35 if not (fields := self._fields(self.new)) else 0.8):
            step = self.follow(lot, fields)
        else:
            step = None
        if step is None:
            kind = "seek" if kind in ("move", "around") and lot.random() < 0.5 else kind
            step = {"touch": self.touch, "around": self.around, "move": self.move}.get(kind, lambda lot: None)(lot)
        if step is None:
            self.seek(lot)
            step = self.next_of_plan(lot) or {"do": "wait", "then": 1.0}
        if "then" not in step:
            then = lot.choice((0, 0, 0.6, 1.2, None, None, None, None, None, 7.0))
            if then is not None:
                step["then"] = then
        if (change := self._change(step, self.place(step.get("tab", self.tab)))) and (key := self._written(step)) and self.chooser.writes_on(lot, change):
            self.due.extend([{**step, "then": 0}, {"do": "type", "tab": step["tab"], "k": key, "text": f"typedx{self.number}n{self.taken + ANOTHER}x and more"}])
            return self._net(step["tab"], lot.choice([one for one in self.one.map.around if one["do"] == "net" and one["of"] == "write" and one["how"] in ("slow", "held")]))
        if change and (trouble := self.chooser.trouble(lot, change, self._subject(step))):
            return self._in_its_way(lot, step, change, trouble)
        if change and lot.random() < 0.15:
            self._goes_on(lot, step, change)
        return step

    def go(self, kind: str, n: int) -> Iterator[str]:
        """Take one step of this kind, and count it. Yields its name, and
        nothing where it wasn't possible."""
        step = self.next(kind, n)
        if step and "tab" in step and step["tab"] < len(self.stage.tabs) and self.stage.tabs[step["tab"]].hidden and step["do"] not in UNSEEN:  # type: ignore[union-attr]
            self.due.appendleft(step)
            step = {"do": "show", "tab": step["tab"], **({"then": step["then"]} if "then" in step else {})}
        self.taken += 1
        if step and self.chooser.is_beside:
            step = self._at_a_machine(step)
        if step is None or step.get("tab", 0) >= max(1, len(self.stage.tabs)):
            self.plan.clear()
            return
        self.say({"begins": step})
        before = {number: set(look.keys()) for number, look in self.one.looks.items()}
        account = self.account(step["tab"]) if "tab" in step else ""
        place = self.place(step["tab"]) if "tab" in step else ""
        if not self.one.take(step):
            self.plan.clear()
            self.leaving = "", ""
            return
        if about := self._subject(step):
            self.about, self.held = about, self.taken
        self._leads_to(step)
        name, how = self._counted(step, place), step.get("how", "")
        if (change := self._change(step, place)) and not change.startswith(("undo ", "toast ")):
            self.made = change
        there = {self.account(number) for number in self.tabs()} or {"", world.ACCOUNT}  # whoever comes next finds it so
        for one in [account] if "tab" in step else there:
            self.chooser.done[name, one] += 1
            if step["do"] == "press":
                self.chooser.how[name, how] += 1
        if self.leaving[0] and self.leaving[1] in (step["do"], step.get("k")):
            self.chooser.done[self.leaving[0], account] += 1
            self.leaving = "", ""
        if step["do"] == "open":
            self.tab = len(self.stage.tabs) - 1
        look = self.one.looks.get(self.tab)
        self.new = [key for key in look.keys() if key not in before.get(self.tab, set())] if look and step["do"] in ("press", "type", "key") else []
        yield name_of(step, self.one.map)

    def _at_a_machine(self, step: Step) -> Step:
        """What happens beside a tab of the paired machine happens mostly there.
        A server that starts is the one that doesn't run."""
        what, lot = step.get("what"), random.Random(f"{self.lot}/{self.number}/{self.taken}/machine")
        if what in around.THERE:
            return {**step, "machine": world.DESK}
        if step["do"] not in ("outside", "server") or what in {one["what"] for one in self.one.map.around if one.get("aims") == ["machines"]} or not self.stage.there:
            return step
        is_there = self.is_there(self.tab) and lot.random() < 0.8 if what != "starts" else not self.stage.there.pid and (bool(self.stage.pid) or self.is_there(self.tab))
        return {**step, "machine": world.DESK} if is_there else step

    def _leads_to(self, step: Step) -> None:
        """What can only come after this step comes soon after it, often,
        unless the person is on the way to something."""
        if self.plan and step.get("what") != "a subagent begins":
            return
        lot = random.Random(f"{self.lot}/{self.number}/{self.taken}/after")
        after = {"a subagent begins": ("a subagent goes on", "a subagent ends"), "a thread asks": ("a thread is answered",)}.get(step.get("what", ""), ())
        about = step["about"] if step.get("about") in world.THREADS else list(world.THREADS)[step.get("n", 0) % len(world.THREADS)]
        self.due.extend({"do": "outside", "what": what, "n": lot.randrange(100_000), "about": about} for what in after if lot.random() < 0.6)
        if step.get("k") == "machine pages" and lot.random() < 0.6:
            self.due.append({"do": "press", "tab": step["tab"], "k": "code show", "how": "click"})
        if step.get("k") == "code show":
            self.due.extend(of_a_code(lot))
        if step["do"] == "back" and lot.random() < 0.5:
            self.due.append({"do": "forward", "tab": step["tab"]})

    def _counted(self, step: Step, place: str) -> str:
        if step["do"] in ("press", "type"):
            control = self.one.map.find(step["k"], place)
            return control.k if control else step["k"]
        if step["do"] == "net":
            return net_name(self.one.map, step)
        if step["do"] == "wait":
            return next((title(one) for one in self.one.map.around if one["do"] == "wait" and one["then"] == step.get("then")), "wait")
        return title(step)


# --- shortening ---------------------------------------------------------------------------------


def simpler(step: Step) -> Iterator[Step]:
    """The step said more simply, the simplest first."""
    if step.get("then") is not None:
        yield {key: value for key, value in step.items() if key != "then"}
    if step.get("how") in ("Enter", "Space"):
        yield {**step, "how": "click"}
    if step["do"] == "type" and "typedx" in step["text"] and not step["text"].startswith("typedx1x"):
        yield {**step, "text": "typedx1x"}
    if step["do"] == "open" and step.get("thread") and not step["account"]:
        yield {**step, "thread": None}


# --- many walks -----------------------------------------------------------------------------------


@dataclass
class Walker:
    """Walks one after another until it is told to stop."""

    make_stage: Callable[[], Stage]
    seed: str
    is_known: Callable[[Name], Any]
    """Whether a failure of this name has its path already."""
    say: Callable[[dict[str, Any]], None]
    is_over: Callable[[], bool]
    is_late: Callable[[], bool]
    """Whether what was found last may not be shortened any further."""
    walks: int = 0
    """After how many it stops; 0: when it is over."""
    share: tuple[int, int] = (0, 1)
    part: str = ""
    """The part of the map whose controls alone it presses of its own choice; "" for all."""
    map: Map = field(default_factory=Map.load)
    same: dict[Name, Name] = field(default_factory=dict)
    """What the same fault was called on another way."""
    told: set[Name] = field(default_factory=set)
    number: int = 0
    lost: int = 0
    story: Path | None = None

    def __post_init__(self) -> None:
        self.chooser = Chooser(self.map, self.share, self.part)
        self.stage: Stage | None = None

    def has_more(self) -> bool:
        return not self.is_over() and (not self.walks or self.number < self.walks)

    def run(self) -> None:
        chunk = 0
        while self.has_more():
            machine = seed(f"{self.seed}/{chunk}")(self._machine())
            chunk += 1
            run_state_machine_as_test(machine, settings=settings(
                max_examples=WALKS_AT_A_TIME, stateful_step_count=STEPS, deadline=None, database=None, phases=[Phase.generate],
                suppress_health_check=list(HealthCheck)))
        if self.stage:
            self.stage.close()

    def _machine(walker) -> type[RuleBasedStateMachine]:  # noqa: N805
        class Goes(RuleBasedStateMachine):
            def __init__(self) -> None:
                super().__init__()
                self.walk = walker.begin() if walker.has_more() else None

            def step(self, kind: str, n: int) -> None:
                if self.walk is not None and not walker.is_over() and not walker.goes_on(self.walk, kind, n):
                    self.walk = None

            @rule(n=NUMBERS)
            def seek(self, n: int) -> None:
                self.step("seek", n)

            @rule(n=NUMBERS)
            def touch(self, n: int) -> None:
                self.step("touch", n)

            @rule(n=NUMBERS)
            def around(self, n: int) -> None:
                self.step("around", n)

            @rule(n=NUMBERS)
            def move(self, n: int) -> None:
                self.step("move", n)

            def teardown(self) -> None:
                if self.walk is not None and not walker.is_over():
                    walker.goes_on(self.walk, "end", 0)

        return Goes

    def begin(self) -> Walk | None:
        self.number += 1
        for _ in range(3):
            try:
                self.stage = self.stage or self.make_stage()
                self.chooser.is_beside = random.Random(f"{self.seed}/{self.number}/beside").random() < BESIDE
                return Walk(Try(self.stage, self.map), self.chooser, self.number, self.seed, self.say)
            except Exception as error:  # noqa: BLE001
                self._lose(error)
        raise Lost("no world can be set up")

    def _lose(self, error: Exception) -> None:
        """The stage itself broke: a new one, and it is said how often."""
        self.lost += 1
        self.say({"lost": "".join(traceback.format_exception(error))[-3000:] + str(getattr(error, "stderr", ""))[-500:]})
        if self.stage:
            self.stage.close()
        self.stage = None

    def goes_on(self, walk: Walk, kind: str, n: int) -> bool:
        """One step more, or the end; False when the walk is over."""
        started = time.monotonic()
        try:
            for last in walk.one.finish() if kind == "end" else walk.go(kind, n):
                found = [one.after(last) for one in walk.one.judge.found]
                walk.one.judge.found.clear()
                self.say({"step": walk.one.steps[-1], "walk": self.number, "took": time.monotonic() - started, "found": [one.name for one in found]})
                started = time.monotonic()
                if not self._goes_on_after(walk, found):
                    return False
        except Exception as error:  # noqa: BLE001 — a walk that breaks is told of, and the next one begins
            self._lose(error)
            return False
        if kind == "end":
            self.say({"walked": self.number, "done": [[*name, count] for name, count in self.chooser.done.items()],
                      "missed": [[*name, count] for name, count in self.chooser.missed.items()], "how": [[*name, count] for name, count in self.chooser.how.items()]})
        return True

    def _goes_on_after(self, walk: Walk, found: list[Finding]) -> bool:
        """Tell what was found; what is new ends the walk."""
        for one in found:
            if (one.rule, one.place) in walk.seen:
                self.say({"again": self.same.get(one.name, one.name)})
                continue
            walk.seen.add((one.rule, one.place))
            if not self._is_known(one):
                self._new(one, list(walk.one.steps), list(walk.one.at))
                return False
        return True

    def _is_known(self, one: Finding) -> bool:
        name = self.same.get(one.name, one.name)
        if name in self.told or self.is_known(name):
            self.say({"again": name})
            return True
        return False

    def _new(self, one: Finding, steps: list[Step], at: list[dict[int, str]]) -> None:
        """Shorten it, and play the short path three times more."""
        assert self.stage
        short, held = None, 0
        try:
            whole = self.stage

            def tell(number: int) -> None:
                self.say({"tries": number})

            def plays(them: list[Step], name: Name) -> tuple[list[Step], Finding] | None:
                found, played = play(whole, self.map, them, name, tell=tell)
                return (played.steps, found) if found else None

            begins = (from_here(steps, at, last) for last in (1, 2, 3, 5, 8) if last < len(steps))
            if short := shorten(plays, one.name, steps, begins, simpler, self.is_late):
                held = sum(play(whole, self.map, short[0], short[1].name, tell=tell)[0] is not None for _ in range(3))
        except Exception as error:  # noqa: BLE001
            self._lose(error)
        if short is None:
            self.told.add(one.name)
            self.say({"once": one.__dict__, "steps": steps})
            return
        path, found = short
        self.same[one.name] = found.name
        is_known = found.name in self.told or self.is_known(found.name)
        self.told.add(found.name)
        self.say({"again": found.name} if is_known else {"new": found.__dict__, "steps": path, "held": held, "walk": self.number, "of": len(steps)})
