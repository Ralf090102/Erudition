"""The page's walker: random steps over the whole map, from a seed.

A walk is a Hypothesis state machine. Its rules only draw numbers; what a
number means is decided by the map, by what the tabs show at that moment and by
what this walker did least so far, so a walk reaches the rare controls too. The
same seed takes the same steps.

What breaks a rule ends the walk, unless it is known already, and is shortened:
each try begins in a new world and has to end in the same finding, told by its
rule, its place and its last step."""

from __future__ import annotations

import json
import random
import re
import time
import traceback
from collections import Counter, deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hypothesis import HealthCheck, Phase, seed, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, rule, run_state_machine_as_test

from walks import world
from walks.mapping import Control, Map, pattern
from walks.oracle import Finding
from walks.play import Step, Try, name_of, net_name, play
from walks.stage import Lost, Stage

NUMBERS = st.integers(0, 2**48)
STEPS = 30
WALKS_AT_A_TIME = 16
TRIES = 90
"""How many new worlds one finding may cost to shorten."""
Name = tuple[str, str, str]

PROJECTS = {"": (world.BAKERY, world.GARDEN, world.MENU), world.ACCOUNT: (world.BAKERY, world.MENU)}
NOTES = {"": (world.OVEN, world.BAKERY, world.GARDEN, world.BEDS, world.DAILY), world.ACCOUNT: (world.OVEN, world.BAKERY, world.OVEN, world.MENU)}
FILLS = {
    "search": ("oven", "Bakery", "cake", "zzz", "a", "baker"), "project": ("Bakery", "Menu", "zzz"), "filter": ("hose", "oven", "zzz", "labels"),
    "colour": ("#336699", "#00ff88", "#12", "red"), "hours": ("1", "8", "24", "0", "999"), "lines": ("5", "12", "1", "0", "500"), "percent": ("60", "85", "99", "0", "101"),
}


class Chooser:
    """What one walker did how often, which decides what it does next."""

    def __init__(self, whole: Map):
        self.map = whole
        self.done: Counter[tuple[str, str]] = Counter()
        self.missed: Counter[tuple[str, str]] = Counter()
        self.how: Counter[tuple[str, str]] = Counter()
        self.controls = [one for one in whole.controls if not one.more.get("generic")]

    def _least(self, lot: random.Random, them: list[tuple[str, str]], among: int) -> tuple[str, str]:
        """One of the `among` that were tried least."""
        lot.shuffle(them)
        return lot.choice(sorted(them, key=lambda one: self.done[one] + self.missed[one] / 2)[:among])

    def target(self, lot: random.Random) -> tuple[Control, str]:
        them = {(one.k, account): one for one in self.controls for account in ("", world.ACCOUNT) if account == "" or one.more.get("who") != "owner"}
        name = self._least(lot, list(them), 12)
        return them[name], name[1]

    def outside(self, lot: random.Random, place: str, account: str) -> dict[str, Any]:
        """Something that happens around the page: mostly what matters to the
        view that is open."""
        them = [one for one in self.map.around if one["do"] != "server" or one["what"] != "is killed" or lot.random() < 0.3]
        if lot.random() < 0.65:
            them = [one for one in them if place in one.get("on", ())] or them
        names = {title(one): one for one in them}
        return names[self._least(lot, [(name, account) for name in names], 8)[0]]


def title(one: dict[str, Any]) -> str:
    """What an entry of `around` or `moves` is counted by."""
    if one["do"] == "server":
        return f"the server {one['what']}"
    return one.get("name") or one.get("what") or (f"key {one['key']}" if one["do"] == "key" else one["do"])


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
    new: list[str] = field(default_factory=list)
    """The controls that came with the last step."""
    taken: int = 0
    seen: set[tuple[str, str]] = field(default_factory=set)

    @property
    def stage(self) -> Stage:
        return self.one.stage

    # --- what to do ----------------------------------------------------------------------

    def tabs(self) -> list[int]:
        return [number for number, tab in enumerate(self.stage.tabs) if tab is not None and not tab.page.is_closed()]

    def lives(self, number: int) -> bool:
        """Whether the tab still shows a view."""
        look = self.one.looks.get(number)
        return look is not None and number not in self.one.judge.ended and bool(look.controls)

    def account(self, number: int) -> str:
        tab = self.stage.tabs[number]
        return tab.account if tab else ""

    def place(self, number: int) -> str:
        look = self.one.looks.get(number)
        found = self.one.map.place_of(look.at) if look else None
        return found["name"] if found else ""

    def begin(self, lot: random.Random) -> list[Step]:
        """The tabs a walk begins with."""
        first = lot.choice(("", world.ACCOUNT))
        steps = [self._opened(lot, first)]
        if lot.random() < 0.35:
            steps.append(self._opened(lot, lot.choice(("", world.ACCOUNT))))
        return steps

    def _opened(self, lot: random.Random, account: str) -> Step:
        them: list[str | None] = [thread for thread, bound in self.one.bound.items() if bound == account]
        if account == "":
            them += [None, None]
        return {"do": "open", "account": account, "thread": lot.choice(them)} if them else {"do": "wait", "then": 1.0}

    def seek(self, lot: random.Random) -> None:
        """Plan the way to a control that was pressed least."""
        control, account = self.chooser.target(lot)
        self.target = (control.k, account)
        self.plan.clear()
        mine = [number for number in self.tabs() if self.account(number) == account and self.lives(number)]
        if not mine:
            if len(self.tabs()) >= 2:
                gone = next((number for number in self.tabs() if not self.lives(number)), lot.choice(self.tabs()))
                self.plan.append({"do": "close", "tab": gone, "then": 0})
            if not self.stage.pid:
                self.plan.append({"do": "server", "what": "starts"})
            self.plan.append(self._opened(lot, account))
            tab = len(self.stage.tabs)
        else:
            tab = self.tab if self.tab in mine else lot.choice(mine)
        self.tab = tab
        more = control.more
        for step in more.get("before", []):
            self.plan.append(self._fitted(lot, step, tab))
        if control.more.get("narrow"):
            self.plan.append({"do": "window", "tab": tab, "width": 390, "then": 0})
        place = lot.choice(more.get("from") or more["on"])
        if self.place(tab) != place or more.get("before"):
            self.plan.append({"do": "go", "tab": tab, "at": self.address(lot, place, account)})
        for step in more.get("first", []):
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
            if unless and self._fitting(tab, unless):
                continue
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
        return {**(step or {}), "do": "press", "tab": tab, "k": key, "how": lot.choice(ways)}

    def typed(self, lot: random.Random, tab: int, key: str, step: Step | None = None) -> Step:
        control = self.one.map.find(key, self.place(tab))
        fills = control.more.get("fills", "words") if control else "words"
        step = {**(step or {}), "do": "type", "tab": tab, "k": key}
        if fills in FILLS:
            step["text"] = lot.choice(FILLS[fills])
            if fills == "search" and lot.random() < 0.5:
                step["send"] = True
            return step
        token = f"typedx{self.number}n{self.taken}x"
        shape = lot.choice(("Buy {} flour",) * 6 + ("{} → done", "[[Bakery]] {} **now**", "  {}  ", "- [ ] {} #tag", "{} “ünï” 🍞", "{} " + "and more of it " * 12))
        step["text"] = shape.format(token)
        if fills == "words" and lot.random() < (0.7 if key == "#capture-text" else 0.2):
            step["send"] = True
        return step

    def follow(self, lot: random.Random) -> Step | None:
        """Press or fill what came with the last step: its undo, its form."""
        keys = [key for key in self.new if key in self._keys(self.tab)]
        return self._touched(lot, self.tab, keys)

    def touch(self, lot: random.Random) -> Step | None:
        """Press or fill anything that is there."""
        tabs = [number for number in self.tabs() if self.lives(number)]
        if not tabs:
            return None
        self.tab = lot.choice(tabs)
        return self._touched(lot, self.tab, self._keys(self.tab))

    def _touched(self, lot: random.Random, tab: int, keys: list[str]) -> Step | None:
        """One kind of control is as likely as another, however often it stands there."""
        place, kinds = self.place(tab), {}
        for key in dict.fromkeys(keys):
            if control := self.one.map.find(key, place):
                kinds.setdefault(control, []).append(key)
        if not kinds:
            return None
        control = lot.choice(sorted(kinds, key=lambda one: one.k))
        key = lot.choice(kinds[control])
        return self.typed(lot, tab, key) if control.kind == "field" else self.pressed(lot, tab, key)

    def around(self, lot: random.Random) -> Step:
        """Something happens beside the page."""
        tabs = self.tabs()
        tab = self.tab if self.tab in tabs else (tabs or [0])[0]
        one = self.chooser.outside(lot, self.place(tab), self.account(tab) if tabs else "")
        match one["do"]:
            case "outside":
                return {"do": "outside", "what": one["what"], "n": lot.randrange(100_000)}
            case "net":
                return {"do": "net", "tab": tab, "on": one["of"], **{key: one[key] for key in ("how", "ms", "for") if key in one}, "then": 0}
            case "server":
                return {"do": "server", "what": one["what"]}
            case "bind":
                thread = lot.choice(list(self.one.bound))
                return {"do": "bind", "thread": thread, "account": "" if self.one.bound[thread] else world.ACCOUNT}
        return {"do": "night"}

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
                step["width"] = lot.choice((390, 700, 1280))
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
        if not self.tabs() and self.stage.pid and not self.plan:
            self.plan.extend(self.begin(lot))
        if self.plan:
            is_open = self.plan[0]["do"] == "open"
            if not is_open and lot.random() < 0.3 and self.taken > 1:
                step: Step | None = self.around(lot)
            else:
                step = self.next_of_plan(lot)
        elif self.new and lot.random() < 0.35:
            step = self.follow(lot)
        else:
            step = None
        if step is None:
            step = {"touch": self.touch, "around": self.around, "move": self.move}.get(kind, lambda lot: None)(lot)
        if step is None:
            self.seek(lot)
            step = self.next_of_plan(lot) or {"do": "wait", "then": 1.0}
        if "then" not in step:
            then = lot.choice((0, 0, 0.6, 1.2, None, None, None, None, None, 7.0))
            if then is not None:
                step["then"] = then
        return step

    def go(self, kind: str, n: int) -> None:
        """Take one step of this kind, and count it."""
        step = self.next(kind, n)
        self.taken += 1
        if step is None or step.get("tab", 0) >= max(1, len(self.stage.tabs)):
            self.plan.clear()
            return
        self.say({"begins": step})
        before = {number: set(look.keys()) for number, look in self.one.looks.items()}
        account = self.account(step["tab"]) if "tab" in step else ""
        place = self.place(step["tab"]) if "tab" in step else ""
        if not self.one.take(step):
            self.plan.clear()
            return
        name, how = self._counted(step, place), step.get("how", "")
        there = {self.account(number) for number in self.tabs()}
        for one in [account] if "tab" in step else there:
            self.chooser.done[name, one] += 1
            if step["do"] == "press":
                self.chooser.how[name, how] += 1
        if step["do"] == "open":
            self.tab = len(self.stage.tabs) - 1
        look = self.one.looks.get(self.tab)
        self.new = [key for key in look.keys() if key not in before.get(self.tab, set())] if look and step["do"] in ("press", "type", "key") else []

    def _counted(self, step: Step, place: str) -> str:
        if step["do"] in ("press", "type"):
            control = self.one.map.find(step["k"], place)
            return control.k if control else step["k"]
        if step["do"] == "net":
            return net_name(self.one.map, step)
        return title(step)


# --- shortening ---------------------------------------------------------------------------------


def without(steps: list[Step], out: set[int]) -> list[Step]:
    """The steps without those at `out`. What was done in a tab that isn't
    opened any more goes with it, and the tabs left keep their order."""
    left, tabs, opened = [], {}, 0
    for at, step in enumerate(steps):
        is_out = at in out
        if step["do"] == "open":
            if not is_out:
                tabs[opened] = len(tabs)
            opened += 1
        if is_out or "tab" in step and step["tab"] not in tabs:
            continue
        left.append({**step, "tab": tabs[step["tab"]]} if "tab" in step else step)
    return left


def from_here(steps: list[Step], at: list[dict[int, str]], last: int) -> list[Step]:
    """Only the last steps, begun with the tabs where they were then."""
    first = len(steps) - last
    begun: list[Step] = []
    for step in steps[:first]:
        if step["do"] == "open":
            begun.append({**step, "then": 0})
    count = len(begun)
    begun += [{"do": "go", "tab": tab, "at": where, "then": 0} for tab, where in at[first].items() if tab < count and where not in ("", "#/")] if first < len(at) else []
    whole = begun + steps[first:]
    used = {step["tab"] for step in steps[first:] if "tab" in step}
    return without(whole, {at for at, step in enumerate(begun) if step.get("tab", at) not in used}) if used else whole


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


def shorten(stage: Stage, whole: Map, steps: list[Step], at: list[dict[int, str]], wanted: Name,
            is_over: Callable[[], bool] = lambda: False, say: Callable[[dict[str, Any]], None] = lambda one: None) -> tuple[list[Step], Finding] | None:
    """The fewest steps that still end in `wanted`; None when the walk itself
    doesn't end in it again."""
    left = TRIES

    def ends(them: list[Step]) -> tuple[list[Step], Finding] | None:
        nonlocal left
        if left <= 0 or is_over():
            return None
        left -= 1
        say({"tries": len(them)})
        found, one = play(stage, whole, them, wanted)
        return (one.steps, found) if found else None

    best = None
    for last in (1, 2, 3, 5, 8):
        if last < len(steps) and (best := ends(from_here(steps, at, last))):
            break
    best = best or ends(steps)
    if best is None:
        return None
    size = max(1, len(best[0]) // 2)
    while size:
        start, was = 0, len(best[0])
        while start < len(best[0]):
            fewer = without(best[0], set(range(start, start + size)))
            if fewer and (found := ends(fewer)):
                best = found
            else:
                start += size
        size = size // 2 if size > 1 else 1 if len(best[0]) < was else 0
    for number in range(len(best[0])):
        if number < len(best[0]):
            for one in simpler(best[0][number]):
                if found := ends([*best[0][:number], one, *best[0][number + 1:]]):
                    best = found
                    break
    return best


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
    map: Map = field(default_factory=Map.load)
    same: dict[Name, Name] = field(default_factory=dict)
    """What the same fault was called on another way."""
    told: set[Name] = field(default_factory=set)
    number: int = 0
    lost: int = 0
    story: Path | None = None

    def __post_init__(self) -> None:
        self.chooser = Chooser(self.map)
        self.stage: Stage | None = None

    def run(self) -> None:
        chunk = 0
        while not self.is_over():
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
                self.walk = None if walker.is_over() else walker.begin()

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
        """One step more; False when the walk is over."""
        started = time.monotonic()
        try:
            if kind == "end":
                walk.one.finish()
            else:
                walk.go(kind, n)
        except Exception as error:  # noqa: BLE001 — a walk that breaks is told of, and the next one begins
            self._lose(error)
            return False
        steps = walk.one.steps
        last = "going back" if kind == "end" else name_of(steps[-1], self.map) if steps else ""
        found = [Finding(one.rule, one.place, one.expected, one.seen, "" if ", until " in one.place else last) for one in walk.one.judge.found]
        walk.one.judge.found.clear()
        self.say({"step": steps[-1] if steps and kind != "end" else None, "walk": self.number, "took": time.monotonic() - started, "found": [one.name for one in found]})
        for one in found:
            if (one.rule, one.place) in walk.seen:
                self.say({"again": self.same.get(one.name, one.name)})
                continue
            walk.seen.add((one.rule, one.place))
            if not self._is_known(one):
                self._new(one, list(steps), list(walk.one.at))
                return False
        if kind == "end":
            self.say({"walked": self.number, "done": [[*name, count] for name, count in self.chooser.done.items()],
                      "missed": [[*name, count] for name, count in self.chooser.missed.items()], "how": [[*name, count] for name, count in self.chooser.how.items()]})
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
            if short := shorten(self.stage, self.map, steps, at, one.name, self.is_late, self.say):
                held = sum(play(self.stage, self.map, short[0], short[1].name)[0] is not None for _ in range(3))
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


def save(folder: Path, found: Finding, steps: list[Step]) -> Path:
    """Write a path as `<rule>-<number>.json`: small and for people to read."""
    folder.mkdir(parents=True, exist_ok=True)
    taken = [int(match[1]) for path in folder.parent.rglob(f"{found.rule}-*.json") if (match := re.fullmatch(rf"{found.rule}-(\d+)", path.stem))]
    path = folder / f"{found.rule}-{max(taken, default=0) + 1}.json"
    path.write_text(written(found, steps), encoding="utf-8")
    return path


def written(found: Finding, steps: list[Step]) -> str:
    lines = ",\n".join(f"    {json.dumps(step, ensure_ascii=False)}" for step in steps)
    return (f'{{\n  "name": {json.dumps(found.name, ensure_ascii=False)},\n  "world": "scripts/walks/world.py",\n  "steps": [\n{lines}\n  ],\n'
            f'  "expected": {json.dumps(found.expected, ensure_ascii=False)},\n  "seen": {json.dumps(found.seen, ensure_ascii=False)}\n}}\n')
