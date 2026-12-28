"""What a walk found, the steps that lead there, and how both are made short
and written down. The page's walker and the server's share this."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from walks import around

Step = dict[str, Any]
Name = tuple[str, str, str]
WHOLE = re.compile(r", (until|before|while|refused|after|as|which|though|only) ")
"""A place that says by itself when it is so: the last step adds nothing."""
TRIES = 90
"""How many new worlds one finding may cost to shorten."""


@dataclass(frozen=True)
class Finding:
    rule: str
    place: str
    expected: str
    seen: str
    last: str = ""
    """What the last step was, by its name on the map."""

    @property
    def name(self) -> tuple[str, str, str]:
        return self.rule, self.place, self.last

    def after(self, last: str) -> Finding:
        """The finding with the step that it came with."""
        return replace(self, last="" if WHOLE.search(self.place) else last)


def save(folder: Path, found: Finding, steps: list[Step]) -> Path:
    """Write a path as `<rule>-<number>.json`: small and for people to read."""
    folder.mkdir(parents=True, exist_ok=True)
    taken = [int(match[1]) for path in folder.parent.rglob(f"{found.rule}-*.json") if (match := re.fullmatch(rf"{found.rule}-(\d+)", path.stem))]
    path = folder / f"{found.rule}-{max(taken, default=0) + 1}.json"
    path.write_text(written(found, steps), encoding="utf-8")
    return path


def written(found: Finding, steps: list[Step]) -> str:
    walker = "server" if found.place.startswith("server: ") else "page"
    lines = ",\n".join(f"    {json.dumps(step, ensure_ascii=False)}" for step in steps)
    return (f'{{\n  "name": {json.dumps(found.name, ensure_ascii=False)},\n  "walker": "{walker}",\n  "steps": [\n{lines}\n  ],\n'
            f'  "expected": {json.dumps(found.expected, ensure_ascii=False)},\n  "seen": {json.dumps(found.seen, ensure_ascii=False)}\n}}\n')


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


Ends = Callable[[list[Step], Name], tuple[list[Step], Finding] | None]
"""Takes steps in a new world: those that could be taken and what they end in,
None when that isn't what is looked for (`is_it`)."""
ANY = "*"


def is_it(found: Name, wanted: Name) -> bool:
    """Whether this is what is looked for, `ANY` last step being good enough."""
    return found[:2] == wanted[:2] and wanted[2] in (ANY, found[2])


def from_here(steps: list[Step], at: list[dict[int, str]], last: int) -> list[Step]:
    """Only the last steps, begun with the tabs where they were then."""
    first = len(steps) - last
    begun: list[Step] = [{**step, "then": 0} for step in steps[:first] if step["do"] == "open"]
    count = len(begun)
    leads = {step["tab"]: step["k"] for step in steps[:first] if step["do"] == "press" and step["k"] in (around.GOES_THERE, around.COMES_BACK)}
    """Who went to the paired machine's page last, and who came back."""
    begun += [step for step in steps[:first] if step.get("what") == around.STARTS]
    begun += [{"do": "press", "tab": tab, "k": k, "then": 1.2} for tab, k in leads.items() if k == around.GOES_THERE and tab < count]
    begun += [{"do": "go", "tab": tab, "at": where, "then": 0} for tab, where in at[first].items() if tab < count and where not in ("", "#/")] if first < len(at) else []
    whole = begun + steps[first:]
    used = {step["tab"] for step in steps[first:] if "tab" in step}
    return without(whole, {at for at, step in enumerate(begun) if step["do"] != "outside" and step.get("tab", at) not in used}) if used else whole


def shorten(plays: Ends, name: Name, steps: list[Step], begins: Iterable[list[Step]] = (), simpler: Callable[[Step], Iterable[Step]] = lambda step: (),
            is_over: Callable[[], bool] = lambda: False) -> tuple[list[Step], Finding] | None:
    """The fewest steps that still end in what is looked for; None when `steps`
    don't end in it again. `begins`: shorter ones to try first. Where it comes
    without the last step too, which only let time go by, it is named after the
    one before."""
    left = TRIES

    def ends(them: list[Step], last: str | None = None) -> tuple[list[Step], Finding] | None:
        nonlocal left
        if left <= 0 or is_over():
            return None
        left -= 1
        wanted = (*name[:2], name[2] if last is None else last)
        found = plays(them, wanted)
        return found if found and is_it(found[1].name, wanted) else None

    def fewest(them: list[Step], last: str | None = None) -> tuple[list[Step], Finding] | None:
        """The end of a walk can put on again what was left out."""
        found = ends(them, last)
        return found if found and len(found[0]) < len(best[0]) else None  # type: ignore[index]

    best = next(filter(None, map(ends, begins)), None) or ends(steps)
    if best is None:
        return None
    size = max(1, len(best[0]) // 2)
    while size:
        start, was = 0, len(best[0])
        while start < len(best[0]):
            fewer = without(best[0], set(range(start, start + size)))
            if fewer and (found := fewest(fewer)):
                best = found
            else:
                start += size
        size = size // 2 if size > 1 else 1 if len(best[0]) < was else 0
        if not size and len(best[0]) > 1:
            *before, last = best[0][:-1]
            if found := fewest([*before, {key: value for key, value in last.items() if key != "then"}], ANY):
                best, name, size = found, found[1].name, 1
    for number in range(len(best[0])):
        if number < len(best[0]):
            for one in simpler(best[0][number]):
                if found := ends([*best[0][:number], one, *best[0][number + 1:]]):
                    best = found
                    break
    return best
