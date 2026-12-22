"""What a project note declares a session on it should read: the `### Inputs`
block under its `## Links` (v20 D2, D9).

    ## Links
    ### Inputs
    - always: [[my-app-Gotchas]], the traps
    - when planning, version: `specs/board.md`, `specs/vN/plan.md`, what is open

A target is a wikilink or a path in backticks, from the repo's top. `vN` in
a path stands for the newest version's folder. Lint's L16 says what in a
block can't be read as this.
"""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from erudition.lint import Note

MAX_HINT = 300

_ITEM = re.compile(r"(?:[-*+]|\d+[.)])\s+(?P<said>\S.*)")
_HEAD = re.compile(r"(?:always\s*|when(?P<words>(?:\s[^:]*)?)):", re.IGNORECASE)
_SPAN = re.compile(r"(?<!`)`++(?P<code>[^`]+)`+|\[\[(?P<link>[^\[\]]+)\]\]")
_FILE_NAME = re.compile(r".+\.\d*[^\W\d]\w*|Makefile|Dockerfile|LICENSE")
_OUTSIDE = re.compile(r"[/~]|[A-Za-z]:")
_WORD = re.compile(r"\w+(?:-\w+)*")
_VERSION = re.compile(r"v[0-9]{1,6}")
_HEADING = re.compile(r"#{1,6}\s")
_HEADING_NOISE = re.compile(r"[\s`*#^|:%\[\]]+")
_HINT = re.compile(r"^\[\[[^\[\]\n]+\]\] declares for \"[^\"\n]+\": (.+)\. Read what you need\.\r?$", re.MULTILINE)


@dataclass(frozen=True)
class Target:
    """One note or repo file. `path`: the note as the link names it, or the
    repo path with `/`. `heading`: the part meant, without its `#`. `said`:
    the target as the note spells it."""

    kind: Literal["note", "repo"]
    path: str
    heading: str
    said: str


@dataclass(frozen=True)
class Input:
    """One line of the block, at the note's line index `line`. `label` is
    `always`, or `when` with its words as written; it tells the two apart,
    since a `when` without a usable word has no `words` either."""

    line: int
    words: tuple[str, ...]
    targets: tuple[Target, ...]
    why: str
    label: str


@dataclass(frozen=True)
class Item:
    """A list item of the block with what lint says of it: `input` is None
    when it is neither `always:` nor `when …:`, `phrases` are the entries
    that match nothing and `unusable` the paths that can't be a target."""

    said: str
    input: Input | None
    phrases: tuple[str, ...] = ()
    unusable: tuple[str, ...] = ()


@dataclass(frozen=True)
class Block:
    """`is_misplaced`: the note has a `### Inputs` that isn't read, since it
    isn't directly under `## Links`."""

    items: tuple[Item, ...] = ()
    is_misplaced: bool = False


def declared(note: Note) -> list[Input]:
    """The inputs of a project note in order, none for any other note. One
    that names nothing usable has no `targets`."""
    return [item.input for item in block(note).items if item.input]


def block(note: Note) -> Block:
    """The top-level list items under `### Inputs`, code fences left out."""
    if note.frontmatter.get("type") != "project" or not any(title == "Inputs" for _, _, title in note.headings):
        return Block()
    lines, headings = note.lines, {index: (level, title) for index, level, title in note.headings}
    items: list[Item] = []
    parent, is_inside, is_misplaced = (0, ""), False, False
    for index, _ in note.prose:
        level, title = headings.get(index, (0, ""))
        if level in (1, 2):
            parent, is_inside = (level, title), False
        elif level == 3:
            is_inside = title == "Inputs" and parent == (2, "Links")
            is_misplaced |= title == "Inputs" and not is_inside
        elif is_inside and (item := _ITEM.match(lines[index])):
            items.append(_item(index, item["said"].rstrip()))
    return Block(tuple(items), is_misplaced)


def _item(index: int, said: str) -> Item:
    head = _HEAD.match(said)
    if head is None:
        return Item(said, None)
    written = (head["words"] or "").strip()
    entries = [entry for part in written.split(",") if (entry := part.strip())]
    phrases = tuple(entry for entry in entries if not _is_word(entry))
    label = "always" if head["words"] is None else f"when {written}".rstrip()
    targets: list[Target] = []
    unusable: list[str] = []
    end = head.end()
    for span in _SPAN.finditer(said, end):
        target = _note_target(span) if span["link"] else _repo_target(span["code"], unusable)
        if target:
            targets.append(target)
            end = span.end()
    words = tuple(unicodedata.normalize("NFC", entry).casefold() for entry in entries if _is_word(entry))
    return Item(said, Input(index, words, tuple(targets), said[end:].lstrip(" \t,:"), label), phrases, tuple(unusable))


def _note_target(span: re.Match[str]) -> Target | None:
    path, _, heading = span["link"].split("|", 1)[0].rstrip("\\").partition("#")
    return Target("note", path.strip(), _last_part(heading), span[0]) if path.strip() else None


def _repo_target(code: str, unusable: list[str]) -> Target | None:
    """The target a text in backticks names, None for one that is just
    words. A path that can't be used goes to `unusable`."""
    path, _, heading = code.partition("#")
    path, said = path.strip().replace("\\", "/"), f"`{code}`"
    if "/" not in path and not _FILE_NAME.fullmatch(path):
        return None
    parts = [part for part in path.split("/") if part not in ("", ".")]
    if not parts or ".." in parts or _OUTSIDE.match(path) or _has_space(path):
        unusable.append(said)
        return None
    return Target("repo", "/".join(parts), heading.strip(), said)


def _is_word(entry: str) -> bool:
    """Whether a prompt can hold it: `prompt_words` finds no phrase, and no
    word with other punctuation than a hyphen."""
    return _WORD.fullmatch(unicodedata.normalize("NFC", entry)) is not None


def _has_space(text: str) -> bool:
    return len(text.split()) > 1


def _last_part(heading: str) -> str:
    """The heading a note's link means by `Part#Smaller part`, nothing for a
    block's `^id`."""
    last = heading.rsplit("#", 1)[-1].strip()
    return "" if last.startswith("^") else last


def matched(input: Input, words: set[str]) -> str | None:
    """The first of a `when` input's words that a prompt holds, whose words
    `prompt_words` gives. None for `always:`."""
    return next((word for word in input.words if word in words), None)


def prompt_words(text: str) -> set[str]:
    """The words of a prompt, casefolded. A hyphened one counts whole and by
    its parts: `pre-release` is also `pre` and `release`."""
    whole = {word.casefold() for word in _WORD.findall(unicodedata.normalize("NFC", text))}
    return whole | {part for word in whole if "-" in word for part in word.split("-")}


def versioned(path: str, folder: Path) -> str | None:
    """`path` when it is a file inside `folder` once links are followed. A
    part that is exactly `vN` stands for the highest `v<number>` for which
    the file is there. None when there is none."""
    if _is_file_in(folder, path):
        return path
    parts = path.split("/")
    if "vN" not in parts:
        return None
    try:
        names = os.listdir(folder.joinpath(*parts[:parts.index("vN")]))
    except (OSError, ValueError):
        return None
    versions = sorted(filter(_VERSION.fullmatch, names), key=lambda name: int(name[1:]), reverse=True)
    spelled = ("/".join(version if part == "vN" else part for part in parts) for version in versions)
    return next((found for found in spelled if _is_file_in(folder, found)), None)


def _is_file_in(folder: Path, path: str) -> bool:
    """Whether a file lies in a folder. A file's real path that starts with
    the folder's as given proves it, and spares following the folder's own
    links; else those are followed too."""
    file = os.path.join(folder, path)
    try:
        if not os.path.isfile(file):
            return False
        real = os.path.normcase(os.path.realpath(file))
        return real.startswith(_inside(folder)) or real.startswith(_inside(os.path.realpath(folder)))
    except (OSError, ValueError):
        return False


def _inside(folder: str | Path) -> str:
    """How the path of whatever lies in a folder starts."""
    return os.path.normcase(os.path.join(folder, ""))


def holds_heading(text: str, heading: str) -> bool:
    """Whether a markdown text has the heading a target names outside code
    fences, letter case, spaces, markup and what Obsidian drops from a
    heading's link aside."""
    wanted, fence = _heading_key(heading), ""
    for line in text.removeprefix("\ufeff").split("\n") if wanted else ():
        if line.startswith("#"):
            if not fence and _HEADING.match(line) and _heading_key(line) == wanted:
                return True
        elif (start := line.lstrip()[:3]) in ("```", "~~~"):
            fence = "" if fence == start else fence or start
    return False


def _heading_key(text: str) -> str:
    return _HEADING_NOISE.sub(" ", text).strip().casefold()


def hint_line(project: str, word: str, targets: Sequence[str], why: str) -> str:
    """The line that names an input's targets, each as it is to be read, to a
    session whose prompt holds `word`. At most `MAX_HINT` characters: the why
    is cut first, then whole targets from the end. Empty when not even the
    first target fits."""
    start, end = f'[[{project}]] declares for "{word}": ', ". Read what you need."
    shown = list(targets)
    while shown and len(start + ", ".join(shown) + end) > MAX_HINT:
        shown.pop()
        why = ""
    if not shown:
        return ""
    line = start + ", ".join(shown)
    room = MAX_HINT - len(line + " ()" + end)
    if len(why) > room:
        why = why[:room - 1].rstrip() + "…" if room > 1 else ""
    return f"{line} ({why}){end}" if why else line + end


def hinted(text: str) -> str:
    """The targets and whys of the lines `hint_line` wrote in a hook's text,
    a line each. Empty when it holds none."""
    return "\n".join(_HINT.findall(text))
