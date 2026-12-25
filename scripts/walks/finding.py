"""What a walk found, the steps that lead there, and how both are made short
and written down. The page's walker and the server's share this."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

Step = dict[str, Any]
Name = tuple[str, str, str]
WHOLE = re.compile(r", (until|before) ")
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


Ends = Callable[[list[Step]], tuple[list[Step], Finding] | None]
"""Takes steps in a new world: those that could be taken and what they end in,
None when that isn't what is looked for."""


def shorten(plays: Ends, steps: list[Step], begins: Iterable[list[Step]] = (), simpler: Callable[[Step], Iterable[Step]] = lambda step: (),
            is_over: Callable[[], bool] = lambda: False) -> tuple[list[Step], Finding] | None:
    """The fewest steps that still end in what is looked for; None when `steps`
    don't end in it again. `begins`: shorter ones to try first."""
    left = TRIES

    def ends(them: list[Step]) -> tuple[list[Step], Finding] | None:
        nonlocal left
        if left <= 0 or is_over():
            return None
        left -= 1
        return plays(them)

    best = next(filter(None, map(ends, begins)), None) or ends(steps)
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
