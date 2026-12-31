"""The map a walk goes by: every place, every control, everything that can happen
around them, kept as data in `maps/*.json`, one file a part of the page.

A part holds
- `places`: `{name, at, what, follows}`. `follows` is false for a view that is
  read again only when its tab is shown again, `owner` for one that only the
  owner's tab hears of, and `once` names the sections that are read only when
  the view is entered, `late` those that may take longer than others, with the
  seconds;
- `controls`: `{k, does, kind, on, …}`. `k` is the `data-k` with `*` for what
  differs, `kind` one of `KINDS`, `on` the places it stands on. `of` names the
  key as the script writes it, when that says less (`save *` for `save draft
  *`). `open` is the control that has to be pressed to see it, `after` what has
  to have happened, `who` whom it is there for, `tab` is `free` where no thread
  may have opened the tab, `with` the keys that work it,
  `fills` what is typed in it, `takes` what it accepts of that (anything else
  stays the person's own text), `at` the address where it surely stands, or some, and
  `from` the places to look for it. `asks` is how often the page sends it before it
  says that it failed. One that `varies` has another name in each world, so
  a step says its `k` and presses the one that is there. `before` and `first`
  are the steps that bring it about, before the view is come to and after: `fit` is `[every,
  rest]`, the numbers of an event that will do, `about: "shown"` aims it at
  what the tab shows, and `unless` leaves a press out where that is there
  already. `narrow` and `wide` name the window that it stands in alone. A
  `generic` one is walked by its exact ones;
- `left_out`: `{k, why}`, the controls no walk presses;
- `named`: `{in, by, k}`: where a script gives a control a key by a name and
  not by a text, the keys that this name can be;
- `moves` and `around`: `{do, does, …}`, what a person does with the tab, and
  what happens beside it;
- `alone`: `{k, why}`, `{says, why}` or `{section, why}`, the controls, sentences
  and sections that only their own tab knows.

`drawn` reads the page's scripts and tells every key that they can give a
control, so a test can hold the map to them. `specs/v22/map.md` is `render()`."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SCRIPTS = REPO / "erudition" / "ui_static"
RENDERED = REPO / "specs" / "v22" / "map.md"

KINDS = {
    "lead": "leads to another view",
    "show": "opens, closes or sorts something on the view",
    "ask": "asks the server for something",
    "write": "changes a file",
    "hold": "is done after its time to undo",
    "undo": "takes back what was just done",
    "edit": "opens a form or a question",
    "drop": "closes a form without saving",
    "field": "takes text",
    "leave": "ends the login",
}
HELPERS = {"btn": (2, "{}"), "copyButton": (1, "{}"), "cut": (0, "more {}"), "showAll": (0, "all {}"), "limited": (0, "all {}"),
           "fold": (0, "fold {}"), "twisty": (0, "{}")}
"""The calls that give a control its key: the place of the key, and what they make of it."""
FORM = ("save {}", "cancel {}", "drop {}", "keep {}")


@dataclass(frozen=True)
class Control:
    k: str
    does: str
    kind: str
    part: str
    more: dict[str, Any] = field(default_factory=dict, hash=False, compare=False)

    @cached_property
    def pattern(self) -> re.Pattern[str]:
        return pattern(self.k)


def pattern(k: str) -> re.Pattern[str]:
    return re.compile(".*".join(re.escape(piece) for piece in k.split("*")), re.DOTALL)


def _exact(k: str) -> int:
    """How much a pattern says: the longer its own words, the more."""
    return len(k.replace("*", ""))


@dataclass
class Map:
    parts: list[dict[str, Any]]

    @classmethod
    def load(cls, folder: Path = HERE / "maps") -> Map:
        return cls([{"part": path.stem, **json.loads(path.read_text(encoding="utf-8"))} for path in sorted(folder.glob("*.json"))])

    def _all(self, name: str) -> list[dict[str, Any]]:
        return [one for part in self.parts for one in part.get(name, [])]

    @cached_property
    def controls(self) -> list[Control]:
        """The most exact pattern first."""
        found = [Control(one["k"], one["does"], one["kind"], part["part"], {k: v for k, v in one.items() if k not in ("k", "does", "kind")})
                 for part in self.parts for one in part.get("controls", [])]
        return sorted(found, key=lambda one: -_exact(one.k))

    @cached_property
    def left_out(self) -> dict[str, str]:
        return {one["k"]: one["why"] for one in self._all("left_out")}

    @cached_property
    def places(self) -> list[dict[str, Any]]:
        return self._all("places")

    @cached_property
    def around(self) -> list[dict[str, Any]]:
        return self._all("around")

    @cached_property
    def without_a_page(self) -> list[dict[str, Any]]:
        """What can happen while a server is asked and no browser shows its page:
        no tab is there then, and Erudition runs on no other machine."""
        return [one for one in self.around if one["do"] in ("outside", "server", "night", "bind") and not one.get("late") and not one.get("there")]

    @cached_property
    def alone(self) -> list[dict[str, Any]]:
        return self._all("alone")

    @cached_property
    def moves(self) -> list[dict[str, Any]]:
        return self._all("moves")

    @cached_property
    def named(self) -> dict[tuple[str, str], list[str]]:
        return {(one["in"], one["by"]): one["k"] for one in self._all("named")}

    def find(self, key: str, place: str = "") -> Control | None:
        """The control that `key` is one of, at `place` where two parts have
        one of that name; None when it is left out, or isn't on the map."""
        fits = [one for one in self.controls if one.pattern.fullmatch(key)]
        if not fits:
            return None
        best = _exact(fits[0].k)
        if any(_exact(k) >= best for k in self.left_out if pattern(k).fullmatch(key)):
            return None
        same = [one for one in fits if _exact(one.k) == best]
        return next((one for one in same if place in one.more.get("on", ())), same[0])

    def place_of(self, at: str) -> dict[str, Any] | None:
        """The place that an address belongs to."""
        for place in self.places:
            if re.fullmatch(place["is"], at):
                return place
        return None


# --- what the scripts can draw --------------------------------------------------------------


def _argument(text: str, start: int) -> int:
    """Where the expression that begins at `start` ends: at a comma or a
    closing bracket of its own level."""
    depth, at = 0, start
    while at < len(text):
        char = text[at]
        if char in "\"'`":
            at = _string(text, at)
            continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            if depth == 0:
                return at
            depth -= 1
        elif char in ",;" and depth == 0:
            return at
        at += 1
    return at


def _string(text: str, start: int) -> int:
    """The place after the string that begins at `start`."""
    quote, at = text[start], start + 1
    while text[at] != quote:
        if text[at] == "\\":
            at += 1
        elif quote == "`" and text.startswith("${", at):
            at += 2
            while text[at] != "}":
                at = _string(text, at) if text[at] in "\"'`" else at + 1
        at += 1
    return at + 1


def _arguments(text: str, start: int) -> list[str]:
    found = []
    while start < len(text) and text[start - 1] != ")":
        end = _argument(text, start)
        found.append(text[start:end].strip())
        start = end + 1
        if text[end:end + 1] == ")":
            break
    return found


def _texts(expression: str) -> list[str] | None:
    """The texts an expression can be, `*` for what a script fills in; None
    when that can't be read off it."""
    expression = expression.strip()
    if expression and expression[0] in "\"'`" and _string(expression, 0) == len(expression):
        return [re.sub(r"\*+", "*", re.sub(r"\$\{(?:[^{}`]|`[^`]*`|\{[^}]*\})*\}", "*", expression[1:-1]))]
    depth, at, mark = 0, 0, None
    while at < len(expression):
        if expression[at] in "\"'`":
            at = _string(expression, at)
            continue
        depth += (expression[at] in "([{") - (expression[at] in ")]}")
        if depth == 0 and expression[at] == "?" and expression[at:at + 2] not in ("?.", "??") and expression[at - 1] != "?" and mark is None:
            mark = at
        elif depth == 0 and expression[at] == ":" and mark is not None:
            one, other = _texts(expression[mark + 1:at]), _texts(expression[at + 1:])
            return None if one is None or other is None else one + other
        at += 1
    return None


@dataclass(frozen=True)
class Drawn:
    """A key that a script can give a control: `k` with `*` for what differs,
    or, when it is given by name, None with the name in `by`."""

    script: str
    line: int
    k: str | None
    by: str = ""


def _uncommented(text: str) -> str:
    return re.sub(r"/\*.*?\*/", lambda found: re.sub(r"[^\n]", " ", found[0]), text, flags=re.DOTALL)


def drawn(folder: Path = SCRIPTS) -> list[Drawn]:
    """Every key that the scripts in `folder` can give a control."""
    found: list[Drawn] = []
    for path in sorted(folder.glob("*.js")):
        text = _uncommented(path.read_text(encoding="utf-8"))

        def add(at: int, expression: str, shape: str = "{}", script: str = path.name, text: str = text) -> None:
            line, texts = text.count("\n", 0, at) + 1, _texts(expression)
            if texts is None:
                found.append(Drawn(script, line, None, shape.format(re.sub(r"\s+", " ", expression))))
            else:
                found.extend(Drawn(script, line, re.sub(r"\*+", "*", shape.format(one))) for one in texts)

        for match in re.finditer(r"[\"']data-k[\"']\s*:\s*", text):
            add(match.start(), text[match.end():_argument(text, match.end())])
        for match in re.finditer(r"\.dataset\.k\s*=(?!=)\s*|setAttribute\(\s*[\"']data-k[\"']\s*,\s*", text):
            add(match.start(), text[match.end():_argument(text, match.end())])
        for match in re.finditer(rf"(?<![\w.])({'|'.join(HELPERS)}|field|editForm)\(", text):
            if re.search(r"function\s+$", text[:match.start()]):
                continue
            given, name = _arguments(text, match.end()), match[1]
            if name in HELPERS:
                place, shape = HELPERS[name]
                if len(given) > place:
                    add(match.start(), given[place], shape)
            elif name == "field":
                add(match.start(), given[1], "{} *")
            else:
                for shape in FORM:
                    add(match.start(), "`${key}`", shape)
    return found


def unmapped(whole: Map, keys: list[Drawn]) -> list[str]:
    """What is wrong between the map and the scripts, a line each."""
    known = {_shape(one.k): one.k for one in whole.controls} | {_shape(k): k for k in whole.left_out}
    said, seen, names = [], set(), set()
    for one in keys:
        by = one.by if one.k is None else one.k
        if one.k is None or (one.script, by) in whole.named:
            names.add((one.script, by))
            if (one.script, by) not in whole.named:
                said.append(f"{one.script}:{one.line} gives a control the key `{one.by}`: say in `named` of a file in scripts/walks/maps/ which keys that can be")
            continue
        seen.add(_shape(one.k))
        if _shape(one.k) not in known:
            said.append(f"{one.script}:{one.line} draws `{one.k}`, which is neither a control in scripts/walks/maps/ nor left out there with a reason")
    for name, them in whole.named.items():
        if name not in names:
            said.append(f"the map names `{name[1]}` in {name[0]}, which gives no control its key any more")
        for k in them:
            seen.add(_shape(k))
            if _shape(k) not in known:
                said.append(f"the map says that `{name[1]}` in {name[0]} can be `{k}`, which is neither a control there nor left out")
    fixed = {f"#{found}" for found in re.findall(r'<(?:a|input|button)\b[^>]* id="([\w-]+)"', (SCRIPTS / "index.html").read_text(encoding="utf-8"))}
    said += [f"index.html has the control `{k}`, which isn't on the map" for k in sorted(fixed - known.keys())]
    of = {_shape(one.k): _shape(one.more["of"]) for one in whole.controls if "of" in one.more}
    said += [f"the map has `{k}`, which no script draws" for shape, k in known.items() if of.get(shape, shape) not in seen | fixed]
    return said


def _shape(k: str) -> str:
    """What differs in a key counts once, however many parts it is made of."""
    return re.sub(r"\*( \*)+", "*", k)


# --- the map to read ----------------------------------------------------------------------------


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _code(k: str) -> str:
    return f"`{_cell(k)}`"


def _table(heads: tuple[str, ...], rows: list[tuple[str, ...]]) -> list[str]:
    return [f"| {' | '.join(heads)} |", f"|{'---|' * len(heads)}", *(f"| {' | '.join(row)} |" for row in rows), ""]


def _said(step: dict[str, Any]) -> str:
    """A step that makes a control appear, in a few words."""
    if step["do"] == "outside":
        return step["what"]
    if step["do"] == "net":
        return f"a question for {step['on']} {step['how']}"
    k = step.get("k", step.get("key", step.get("at", "")))
    return f"{step['do']} {' or '.join(map(_code, [k] if isinstance(k, str) else k))}"


def _seen_when(one: Control) -> str:
    said = [one.more["after"]] if "after" in one.more else []
    if "open" in one.more:
        said.append(f"open {_code(one.more['open'])}")
    said += [_said(step) for name in ("before", "first") for step in one.more.get(name, ())]
    if one.more.get("who") == "owner":
        said.append("only the owner has it")
    if one.more.get("tab") == "free":
        said.append("in a tab that no thread opened")
    if one.more.get("here"):
        said.append("at the machine itself")
    if one.more.get("there"):
        said.append("in a walk with the paired machine")
    if one.more.get("narrow"):
        said.append("in a narrow window")
    if one.more.get("wide"):
        said.append("in a wide window")
    return "; ".join(dict.fromkeys(said))


def title(one: dict[str, Any]) -> str:
    """What an entry of `around` or `moves` in the map is counted by."""
    if one["do"] == "server":
        return f"the server {one['what']}"
    if one.get("late"):
        return "it is late in the evening"
    return one.get("name") or one.get("what") or (f"key {one['key']}" if one["do"] == "key" else one["do"])


def stays_current(place: dict[str, Any], account: str) -> bool:
    """Whether a tab of `account`, "" for the owner, hears by itself that this view changed."""
    return place["follows"] is True or place["follows"] == "owner" and not account


def render(whole: Map) -> str:
    """`specs/v22/map.md`."""
    lines = ["# The map", "", "<!-- Rendered from scripts/walks/maps/ by `python scripts/walks/mapping.py`. Change the data there, not this file. -->", "",
             "What a walk goes through (ticket 03, R1): every place of the page, every control by its `data-k`, what a person does with the tab, and what happens beside it. "
             "`*` stands for what differs in a key. A test holds it to the page's scripts (`tests/test_walk_map.py`).", "", "## Places", ""]
    lines += _table(("Place", "Address", "What it is", "Read again"), [
        (one["name"], _code(one["at"]) if "at" in one else "", _cell(one["what"]),
         ("while it is open" if one["follows"] is True else "the owner's while it is open, a work account's when its tab is shown again" if one["follows"] else "when its tab is shown again") +"".join(f"; {name.split('/')[1]} only when it is entered" for name in one.get("once", ())))
        for one in whole.places])
    lines += ["Over them lie the peeked note, a menu, the questions before something is deleted or dropped, a message with its Undo, and an open edit: each comes and goes by a control below.", ""]
    for part in whole.parts:
        them = [one for one in part.get("controls", []) if not one.get("generic")]
        if not them:
            continue
        lines += [f"## Controls: {part['part']}", ""]
        controls = [Control(one["k"], one["does"], one["kind"], part["part"], one) for one in them]
        lines += _table(("Control", "What it does", "Kind", "Where", "What it needs"), [
            (_code(one.k), _cell(one.does), one.kind, ", ".join(one.more["on"]), _cell(_seen_when(one))) for one in controls])
    lines += ["Kinds: " + "; ".join(f"*{name}* {what}" for name, what in KINDS.items()) + ".", "",
              "Each is pressed with the mouse and with the keyboard; a field is typed in, sent and left unsent.", "", "## What a person does with the tab", ""]
    lines += _table(("Step", "What it is"), [(one["do"] if one["do"] != "key" else f"key {one['key']}", one["does"]) for one in whole.moves])
    lines += ["Up to three tabs are open, of the owner and of a work account. In every second walk Erudition runs on the paired machine as well, and a tab goes to its page and back; "
              "there it may do all of the above but what is marked *at the machine itself*, and most of what happens beside the page happens on that machine.", "", "## What happens beside the page", ""]
    lines += _table(("What", "In other words", "Matters most to", "Aimed at"), [
        (title(one), _cell(one["does"]), ", ".join(one.get("on", ())), ", ".join(one.get("aims", ()))) for one in whole.around])
    lines += ["## Left out", ""]
    lines += _table(("Control", "Why"), [(_code(k), _cell(why)) for k, why in sorted(whole.left_out.items())])
    lines += ["## What only one tab knows", "", "Rule 4 leaves these out when it compares an open tab with a new one, besides the focus, the scroll place, what is folded and open edits.", ""]
    lines += _table(("What", "Why"), [(_code(one["k"]) if "k" in one else f"“{_cell(one['says'])}”" if "says" in one else f"the section {_cell(one['section'])}", _cell(one["why"])) for one in whole.alone])
    return "\n".join(lines).rstrip("\n") + "\n"


if __name__ == "__main__":
    RENDERED.write_text(render(Map.load()), encoding="utf-8", newline="\n")
    print(f"{RENDERED.relative_to(REPO)} is as the maps are")
