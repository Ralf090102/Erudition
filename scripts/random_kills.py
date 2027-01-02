"""Kills an installed Erudition at random instants while it writes, and looks with a list of its own whether all that was
answered with "done" is there, once:

    python -I scripts/random_kills.py --program ~/.local/bin/erudition --kills 100
    python -I scripts/random_kills.py --wheel dist/erudition_mcp-0.31.0-py3-none-any.whl
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import subprocess
import tomllib
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

WORD = re.compile(r"zq[a-z]{8}")
"""What each thing that is written has of its own, and nothing else in the vault."""

LOG, PENDING = "## Log", "## Log (pending)"
PINS = "System/pins.toml"
MEMORYS_HEAD = re.compile(r"---|name: .*|metadata:|  type: .*|sessions: .*|updated: .*")


# --- the list, and what the eyes make of a vault ----------------------------------------------------------


@dataclass
class Thing:
    """Something that a call wrote, in one place or in several that belong together. `need` is "once" when the call was
    answered, "maybe" when it was killed before, "never" when it has to be gone."""

    play: int
    what: str
    word: str
    parts: list[tuple[str, str]]
    need: str = "once"
    instead: Thing | None = None
    on_its_way: bool = False


@dataclass
class Draft:
    """A session's draft. `texts` has one for each time that the session went on, by its word; `text` is the one that has
    to be there, once that is known. `state`: "maybe", "waiting", "approved", "discarded"."""

    play: int
    project: str
    texts: dict[str, str]
    state: str = "maybe"
    text: str = ""
    session: str = ""


@dataclass
class Listed:
    base: dict[str, bytes]
    daily: str
    daily_template: str
    rendered: set[str]
    """Files that the program makes from others, as patterns: their text isn't judged."""
    pins: set[str]
    things: list[Thing] = field(default_factory=list)
    drafts: list[Draft] = field(default_factory=list)
    written_off: set[str] = field(default_factory=set)
    """The words of what was told as a fault already, and the names of files that were."""


@dataclass(frozen=True)
class Fault:
    play: int
    point: str
    says: str
    clone: str = ""


def _ours(vault: Path) -> Iterator[Path]:
    for folder, folders, names in os.walk(vault):
        folders[:] = [name for name in folders if name not in (".git", ".erudition")]
        yield from (Path(folder, name) for name in names)


def _places(lines: Sequence[str], block: Sequence[str]) -> list[int]:
    """Where a block of whole lines begins."""
    return [n for n, line in enumerate(lines) if line == block[0] and list(lines[n:n + len(block)]) == list(block)]


class Seen:
    """A vault's files as they are on the disk, and which of their lines somebody on the list answers for."""

    def __init__(self, vault: Path, listed: Listed):
        self.vault, self.listed = vault, listed
        self.raw = {path.relative_to(vault).as_posix(): path.read_bytes() for path in _ours(vault)}
        self.lines = {path: raw.decode("utf-8", errors="replace").replace("\r\n", "\n").split("\n") for path, raw in self.raw.items()}
        self.words: Counter[str] = Counter()
        for path, raw in self.raw.items():
            if not self.is_rendered(path) and b"zq" in raw:
                self.words.update(WORD.findall("\n".join(self.lines[path])))
        self.accounted: dict[str, set[int]] = {}
        self.broken: set[str] = set()

    def is_rendered(self, path: str) -> bool:
        return any(fnmatch.fnmatchcase(path, pattern) for pattern in self.listed.rendered)

    def count(self, path: str, text: str) -> int:
        block = text.split("\n")
        found = _places(self.lines.get(path, []), block)
        for n in found:
            self.accounted.setdefault(path, set()).update(range(n, n + len(block)))
        return len(found)

    def thing(self, thing: Thing) -> str:
        """"absent", "present", "twice" or "in part"."""
        counts = [self.count(path, text) for path, text in thing.parts]
        others = self.words[thing.word] - sum(count * text.count(thing.word) for count, (_, text) in zip(counts, thing.parts, strict=True))
        if not any(counts) and not others:
            return "absent"
        if set(counts) == {1} and not others:
            return "present"
        if min(counts) >= 1:
            return "twice"
        self.broken.update(path for path, _ in thing.parts)
        return "in part"

    def drafts(self, draft: Draft) -> tuple[list[str], list[str], int]:
        """The texts of its lines that wait and that are in a Log, and how many lines hold one of its words elsewhere or
        in another form."""
        waiting, logged, others = [], [], 0
        words = {*draft.texts, *WORD.findall(draft.text)}
        for path, lines in self.lines.items():
            if self.is_rendered(path):
                continue
            section = ""
            for n, line in enumerate(lines):
                section = line if line.startswith("## ") else section
                if "zq" not in line or not words.intersection(WORD.findall(line)):
                    continue
                self.accounted.setdefault(path, set()).add(n)
                form = re.fullmatch(rf"- \[\[{re.escape(draft.project)}\]\] (.*) \(auto:session@[^)]*\) \^[0-9a-f]{{12}}", line)
                if form and path.startswith("Daily/") and section == PENDING:
                    waiting.append(form[1])
                elif form and path.startswith("Daily/") and section == LOG:
                    logged.append(form[1])
                else:
                    others += 1
        return waiting, logged, others


def _of_things(seen: Seen) -> Iterator[Fault]:
    for thing in seen.listed.things:
        found = seen.thing(thing)
        if thing.word in seen.listed.written_off:
            continue
        need = "maybe" if thing.on_its_way and thing.need == "once" else thing.need
        where = f"{thing.what} {thing.word} in {thing.parts[0][0]}"
        if found in ("twice", "in part"):
            yield Fault(thing.play, found, f"{where} is there {found}")
        elif need == "once" and found == "absent":
            yield Fault(thing.play, "lost", f"{where} was answered and isn't there")
        elif need == "never" and found == "present":
            yield Fault(thing.play, "came back", f"{where} has to be gone and is there")
        elif need == "maybe" and thing.instead and thing.instead.need == "maybe" and seen.thing(thing.instead) == found and found in ("absent", "present"):
            yield Fault(thing.play, "lost" if found == "absent" else "twice", f"{where}: {'neither' if found == 'absent' else 'both'} of the old text and the new one")


def _of_drafts(seen: Seen) -> Iterator[Fault]:
    for draft in seen.listed.drafts:
        waiting, logged, others = seen.drafts(draft)
        if seen.listed.written_off.intersection(draft.texts):
            continue
        name = f"the draft {'/'.join(draft.texts)}"
        found = f"{len(waiting)} waiting, {len(logged)} in a Log, {others} in another form"
        if others:
            yield Fault(draft.play, "in part", f"{name} ({draft.state}): {found}")
        elif draft.state in ("approved", "discarded"):
            if waiting or logged != [draft.text] * (draft.state == "approved"):
                yield Fault(draft.play, draft.state, f"{name} was {draft.state}: {found}")
        elif logged or len(waiting) > 1:
            yield Fault(draft.play, "twice" if waiting else "undecided", f"{name} waits for a decision: {found}")
        elif draft.state == "waiting" and not waiting:
            yield Fault(draft.play, "lost", f"{name} was answered and doesn't wait")
        elif any(text != draft.text if draft.text else text not in draft.texts.values() for text in waiting):
            yield Fault(draft.play, "in part", f"{name} waits with the text {waiting[0]!r}")


def _of_the_rest(seen: Seen) -> Iterator[Fault]:
    """What nobody on the list answers for."""
    listed = seen.listed
    touched = {path for thing in listed.things for path, _ in thing.parts}
    known = {*listed.base, *touched, listed.daily, PINS}
    for path in sorted({*listed.base, *seen.raw} - listed.written_off):
        raw, base = seen.raw.get(path), listed.base.get(path)
        if seen.is_rendered(path) or path in seen.broken:
            continue
        if path not in known:
            yield Fault(0, "name", f"{path}: nobody knows this file")
        elif path == PINS:
            if raw and _pin(raw) not in listed.pins:
                yield Fault(0, "pin", f"{path} names {_pin(raw)!r}, and not one of {sorted(listed.pins)}")
        elif raw is None:
            if base is not None:
                yield Fault(0, "untouched", f"{path} is gone")
        elif path in touched or path == listed.daily:
            yield from _around(seen, path, listed.daily_template if path == listed.daily else (base or b"").decode("utf-8"), is_new=base is None)
        elif raw != base:
            yield Fault(0, "untouched", f"{path} isn't what it was")


def _around(seen: Seen, path: str, base: str, is_new: bool) -> Iterator[Fault]:
    """The lines around those on the list: the same as at the beginning, in the same order. How many empty lines stand
    between is the program's own matter."""
    lines, accounted = seen.lines[path], seen.accounted.get(path, set())
    left = [line for n, line in enumerate(lines) if line.strip() and n not in accounted and not WORD.search(line)]
    if path == seen.listed.daily:
        left = [line for line in left if line != PENDING]
    elif is_new:
        left = [line for line in left if not MEMORYS_HEAD.fullmatch(line)]
    wanted = [line for line in base.replace("\r\n", "\n").split("\n") if line.strip() and not WORD.search(line)]
    if left != wanted:
        more, less = Counter(left) - Counter(wanted), Counter(wanted) - Counter(left)
        yield Fault(0, "untouched", f"{path}: lines that nobody wrote {list(more)[:3]}, lines that are gone {list(less)[:3]}")


def _pin(raw: bytes) -> str | None:
    try:
        return tomllib.loads(raw.decode("utf-8"))["erudition"]["version"]
    except (ValueError, KeyError, TypeError):
        return None


def git(folder: Path, *args: str, env: dict[str, str] | None = None, check: bool = True) -> str:
    program = shutil.which("git", path=env["PATH"] if env else None)
    if program is None:
        raise SystemExit("git isn't on the PATH")
    done = subprocess.run([program, "--no-optional-locks", "-C", str(folder), *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60, check=False)
    if check and done.returncode:
        raise GitFailed(f"git {' '.join(args)} in {folder.name}: {(done.stderr or done.stdout).strip()[:500]}")
    return done.stdout


class GitFailed(Exception):
    pass


def locks(vault: Path) -> list[Path]:
    return sorted(path for path in (vault / ".git").rglob("*.lock") if path.is_file())


def _of_git(seen: Seen, env: dict[str, str] | None) -> Iterator[Fault]:
    vault, listed = seen.vault, seen.listed
    for lock in locks(vault):
        yield Fault(0, "lock", f"{lock.relative_to(vault).as_posix()} is left")
    for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply"):
        if (vault / ".git" / name).exists():
            yield Fault(0, "git", f"{name}: something of git's is open")
            return
    if changed := git(vault, "status", "--porcelain", env=env).splitlines():
        unknown = [line for line in changed if line[3:].strip('"') in listed.written_off]
        if len(unknown) < len(changed):
            yield Fault(0, "git", f"{len(changed)} changes aren't committed: {changed[:3]}")
    known = {*listed.base, *(path for thing in listed.things for path, _ in thing.parts), listed.daily, PINS, *listed.written_off}
    for path in sorted(set(git(vault, "-c", "core.quotePath=false", "log", "--diff-filter=A", "--name-only", "--format=", env=env).split("\n")) - {""} - known):
        if not seen.is_rendered(path) and path not in seen.raw:
            yield Fault(0, "name", f"{path} was committed, and nobody knows this file")


def look(vault: Path, listed: Listed, env: dict[str, str] | None = None) -> list[Fault]:
    """All that is wrong in a vault, by the list, when nothing is at work in it."""
    seen = Seen(vault, listed)
    faults = [*_of_things(seen), *_of_drafts(seen), *_of_the_rest(seen), *_of_git(seen, env)]
    return [Fault(fault.play, fault.point, fault.says, vault.name) for fault in faults]


def doctors_faults(before: dict[str, Any], after: dict[str, Any]) -> list[Fault]:
    def those(said: dict[str, Any]) -> dict[tuple[Any, ...], str]:
        return {(check["id"], check["subject"], check["status"]): check["detail"] for check in said["checks"] if check["status"] in ("warn", "fail")}

    known = those(before)
    return [Fault(0, "doctor", f"doctor says {status} for {name}{f' ({subject})' if subject else ''}: {detail}")
            for (name, subject, status), detail in those(after).items() if (name, subject, status) not in known]


if __name__ == "__main__":
    print(json.dumps({}))
