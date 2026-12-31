"""Which steps a run of `erudition upgrade` has done, written down for a page to
show: `steps.json`, beside `state.json` in the folder of the versions
(`erudition/versions.py`). It holds one run and is replaced as a whole.

    states          each `at` that the run gives to `state.json`, in here
                    before it is there: a record that doesn't name the one
                    which `state.json` has is of another run
    from, to, back  the version before, the one the run is for, and whether
                    it goes back
    at              when the command began; the seconds count from there
    plan            the steps of this run in their order, by key
    done            each finished one's `key` and the `seconds` it took
    again           whether the version is made a second time, without uv's cache

`state.json` alone decides what is in use and how a run ended. This file is
only shown, so writing it never stops an install or holds one up: each write is
tried once, and one that fails is left out in silence, since the next step
writes all that it would have said. What it says is read by later versions too,
and by an older one after going back: keys and steps are added, never changed.
The window that a person sees during an install is that of the version they had
before it.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import secrets
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from erudition.dailynote import read_json
from erudition.pins import is_version

if TYPE_CHECKING:
    from erudition.versions import State, Versions

NAME = "steps.json"
ENDS = {"swept": "published", "fetched": "fetched", "compared": "installed", "checked": "checked", "launcher": "in use",
        "page started": "page", "ended": "tidied"}
"""The steps of an install in their order, each by the step of the installer
that ends it. `erudition` runs the new version only from `launcher` on: where
that can't be put in its place, `switched` is taken back."""
BACK = ("checked", "in use", "page", "tidied")
Step = dict[str, Any]
"""One for a page: its `key`, whether it is `done`, and the `seconds` it took,
None while it isn't or where nobody knows."""


def plan_of(goes_back: bool) -> tuple[str, ...]:
    return BACK if goes_back else tuple(ENDS.values())


def as_steps(plan: Iterable[str], done: Mapping[str, float]) -> list[Step]:
    return [{"key": key, "done": key in done, "seconds": done.get(key)} for key in plan]


@dataclass(frozen=True)
class Record:
    """What `steps.json` says, `from` as `was`, with the steps alone that this
    version knows."""

    states: tuple[str, ...]
    was: str | None
    to: str
    back: bool
    at: datetime
    plan: tuple[str, ...]
    done: dict[str, float]
    again: bool

    def steps(self) -> list[Step]:
        return as_steps(self.plan, self.done)


def read(home: Path) -> Record | None:
    """The record beside the versions in `home`. None when there is none, and
    for one that is cut off or has a value of another form: they are shown on
    a page. What a later version has written beside them is left out."""
    said = read_json(home / NAME)
    known = frozenset(ENDS.values())
    try:
        states, plan = ([_of(str, one) for one in _of(list, said[name])] for name in ("states", "plan"))
        done = {one["key"]: _seconds(one["seconds"]) for one in _of(list, said["done"]) if _of(str, one["key"]) in known}
        record = Record(tuple(states), said["from"], said["to"], _of(bool, said["back"]), datetime.fromisoformat(said["at"]),
                        tuple(dict.fromkeys(key for key in plan if key in known)), done, _of(bool, said["again"]))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    return record if is_version(record.to) and (record.was is None or is_version(record.was)) and record.at.tzinfo else None


def _of(kind: type, said: Any) -> Any:
    if type(said) is not kind:
        raise TypeError
    return said


def _seconds(said: object) -> float:
    if type(said) not in (int, float) or not math.isfinite(said) or said < 0:  # type: ignore[arg-type,operator]
        raise ValueError
    return said  # type: ignore[return-value]


class Steps:
    """The record of one run, made as its command begins. The installer tells
    each of its own steps to `step`, which hands it on to `then` once the
    record has it. Nothing is written before `begin`: what the installer does
    until then can be the end of an earlier run, which was cut short."""

    def __init__(self, then: Callable[[str], None]) -> None:
        self.at, self.began, self.then = datetime.now().astimezone(), time.monotonic(), then
        self.versions: Versions | None = None
        self.begun: State | None = None
        self.states: list[str] = []
        self.plan: list[str] = []
        self.ended: dict[str, float] = {}
        self.again, self.said = False, ""

    def begin(self, versions: Versions, begun: State, is_here: bool = False, is_published: bool = True) -> None:
        """The run is the one that `begun` tells of. With `is_here` its version
        needs no install, as far as anybody knows yet."""
        self.versions, self.begun = versions, begun
        self.plan = [key for key in plan_of(begun.goes_back) if key != "installed" or not is_here]
        if not is_published:
            self.ended.clear()

    def tells(self, state: State) -> None:
        """Before this `state` is written. One from before `begin` is that of
        an earlier run, which this one finishes."""
        if self.begun is not None:
            self.states.append(state.at)
            self._write()

    def step(self, name: str) -> None:
        now = time.monotonic()
        if name == "swept":
            self.ended.clear()
        if name in ("venv", "past the cache") and self.plan and "installed" not in self.plan:
            self.plan.insert(self.plan.index("checked"), "installed")
        if name == "past the cache":
            self.again = True
            self.ended.pop("installed", None)
        if name in ENDS:
            self.ended[ENDS[name]] = now
        if name == "ended":
            self._write_unless_another_began()
        else:
            self._write()
        self.then(name)

    def _write_unless_another_began(self) -> None:
        """The run has let go of the lock before its last step."""
        if self.versions is None or self.begun is None:
            return
        with contextlib.suppress(Exception), self.versions.locked(wait=0):
            state = self.versions.state()
            if state is not None and state.at in self.states and state.to == self.begun.to:
                self._write()

    def _write(self) -> None:
        """Try it once, when there is anything that the file doesn't say yet:
        what a write couldn't is tried by the next step, also by one that has
        nothing new."""
        if self.versions is None or self.begun is None:
            return
        with contextlib.suppress(Exception):
            text = json.dumps({
                "states": self.states, "from": self.begun.was, "to": self.begun.to, "back": self.begun.goes_back,
                "at": self.at.isoformat(timespec="milliseconds"), "plan": self.plan, "done": self._done(), "again": self.again}) + "\n"
            if text != self.said:
                _put_once(self.versions.home / NAME, text.encode())
                self.said = text

    def _done(self) -> list[dict[str, str | float]]:
        done: list[dict[str, str | float]] = []
        before = self.began
        for key in self.plan:
            if (ended := self.ended.get(key)) is not None:
                done.append({"key": key, "seconds": round(ended - before, 3)})
                before = ended
        return done


def _put_once(path: Path, data: bytes) -> None:
    """Replace the file in one step, as `versions.put` does, but without a wait
    for a program that holds it, and without a wait for the disk."""
    temp = path.with_name(f".{path.name}-{secrets.token_hex(4)}.new")
    try:
        with open(temp, "xb") as file:
            file.write(data)
        os.replace(temp, path)
    finally:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)
