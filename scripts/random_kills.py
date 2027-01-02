"""Kills an installed Erudition at random instants while it writes, and looks with a list of its own whether all that was
answered with "done" is there, once:

    python -I scripts/random_kills.py --wheel dist/erudition_mcp-<version>-py3-none-any.whl
    python -I scripts/random_kills.py --program <an installed erudition> --kills 100 --seed 7
    python -I scripts/random_kills.py --program <an installed erudition> --seed 7 --calls

It knows nothing of Erudition's code: it takes only Python's standard library, calls the program as a client, a hook or a
person in a terminal does, and reads the notes with its own few lines. It needs git and Python 3.11, and for a wheel and
for the calls of `erudition pin` the network (PyPI).

**Its world** is a new folder in the home folder (`--folder` names another one) with two clones of a made-up vault, a home
for each, and the remote between them. What it starts is told of nothing else, and the folder stays for whoever judges a
fault: delete it afterwards.

**What it ends:** programs that hold this run's own long random word in their environment, and no other. On Windows, where
nobody can look into another program's environment, the job that it started them in.

**A kill** comes at a random instant between the call and a little after its usual end, which the first 20 runs of each kind
tell. In one of five it ends the program alone. A call counts as done only when its answer was given before the kill. Three
things are as a person or an agent sees them: a draft whose decision was cut off is decided when the note shows it so; a
memory whose saving was cut off is saved again before the next look; what a look has found once has to stay.

**A look,** after every 25 kills, lets one Stop run to its end in each clone and then reads all files. A fault is told once,
and what is wrong is put right by hand or left out from then on, so that it doesn't hide the next one. Every other look
commits by plain git before its Stop, so that the Stop has only a push to do, as after a kill between the two. The others
renew a draft and write a Log line first. What a call is about to build on (a draft, the pin) is held against the answers
before it, and looked at on the spot when it isn't as they said, since the call would cover it up. What is wrong before a
look and right after its Stop is no fault. It is counted, and named in `plays.jsonl`.

`--same-day` lets the other machine write into today's Daily too, so that git has to merge two machines' Logs and drafts.
Without it a fault that shows is none of a merged Daily. Few of those merges come after a decision, so a run without a
fault says little about merged decisions.

The same seed gives the same calls in the same order, and the same share of each call's usual time until the kill. Times
differ from run to run, so a fault shows again when its seed is played again, or a few times. It ends with 0 without a
fault, with 1 with one, and with 2 when it was stopped.
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import datetime as dt
import fnmatch
import functools
import itertools
import json
import os
import random
import re
import secrets
import shutil
import signal
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import traceback
import uuid
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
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
    """A session's draft. `texts` has one for each time that the session went on, by its word; `text` is the one that was
    answered or seen last. `state`: "maybe", "waiting", "approved", "discarded"."""

    play: int
    project: str
    texts: dict[str, str]
    state: str = "maybe"
    text: str = ""
    session: str = ""
    edits: list[str] = field(default_factory=list)
    """The words of the texts that an edit gave it, or may have."""

    def words(self) -> tuple[str, ...]:
        return (*self.texts, *self.edits)

    def may_wait_as(self) -> list[str]:
        """The text that was answered or seen last, or one of a later digest that nobody heard of."""
        texts = list(self.texts.values())
        return texts[texts.index(self.text):] if self.text in texts else texts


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
    of: tuple[str, ...] = ()
    """The words or the files that it is about, which are left out from then on: one fault is told once."""


def _ours(vault: Path) -> Iterator[Path]:
    for folder, folders, names in os.walk(vault):
        folders[:] = [name for name in folders if name not in (".git", ".erudition")]
        yield from (Path(folder, name) for name in names)


def _places(lines: Sequence[str], block: Sequence[str]) -> list[int]:
    """Where a block of whole lines begins."""
    return [n for n, line in enumerate(lines) if line == block[0] and list(lines[n:n + len(block)]) == list(block)]


class Seen:
    """A vault's files as they are on the disk, and which of their lines somebody on the list answers for."""

    def __init__(self, vault: Path, listed: Listed, only: Sequence[str] = ()):
        self.vault, self.listed = vault, listed
        paths = [vault / name for name in only if (vault / name).is_file()] if only else _ours(vault)
        self.raw = {path.relative_to(vault).as_posix(): path.read_bytes() for path in paths}
        self.lines = {path: raw.decode("utf-8", errors="replace").replace("\r\n", "\n").split("\n") for path, raw in self.raw.items()}
        self.words: Counter[str] = Counter()
        for path, raw in self.raw.items():
            if not self.is_rendered(path) and b"zq" in raw:
                self.words.update(WORD.findall("\n".join(self.lines[path])))
        self.accounted: dict[str, set[int]] = {}
        self.broken: set[str] = set()

    def is_rendered(self, path: str) -> bool:
        return any(fnmatch.fnmatchcase(path, pattern) for pattern in self.listed.rendered)

    def find(self, path: str, text: str) -> list[int]:
        block = text.split("\n")
        found = _places(self.lines.get(path, []), block)
        for n in found:
            self.accounted.setdefault(path, set()).update(range(n, n + len(block)))
        return found

    def is_in_the_log(self, path: str, n: int) -> bool:
        return next((line for line in reversed(self.lines[path][:n]) if line.startswith("## ")), "") == LOG

    def thing(self, thing: Thing) -> str:
        """"absent", "present", "out of place" (a Log line that isn't in the Log), "twice" or "in part"."""
        places = [self.find(path, text) for path, text in thing.parts]
        counts = [len(found) for found in places]
        others = self.words[thing.word] - sum(count * text.count(thing.word) for count, (_, text) in zip(counts, thing.parts, strict=True))
        if not any(counts) and not others:
            return "absent"
        if set(counts) == {1} and not others:
            strays = [path for (path, _), (n,) in zip(thing.parts, places, strict=True) if path.startswith("Daily/") and not self.is_in_the_log(path, n)]
            return "out of place" if strays else "present"
        if min(counts) >= 1:
            return "twice"
        self.broken.update(path for path, _ in thing.parts)
        return "in part"

    def drafts(self, draft: Draft) -> tuple[list[str], list[str], int]:
        """The texts of its lines that wait and that are in a Log, and how many lines hold one of its words elsewhere or
        in another form."""
        waiting, logged, others = [], [], 0
        words = set(draft.words())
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
        if found in ("twice", "in part", "out of place"):
            yield Fault(thing.play, found, f"{where} is there {found}", of=(thing.word,))
        elif need == "once" and found == "absent":
            yield Fault(thing.play, "lost", f"{where} was answered and isn't there", of=(thing.word,))
        elif need == "never" and found == "present":
            yield Fault(thing.play, "came back", f"{where} has to be gone and is there", of=(thing.word,))
        elif need == "maybe" and thing.instead and thing.instead.need == "maybe" and seen.thing(thing.instead) == found and found in ("absent", "present"):
            yield Fault(thing.play, "lost" if found == "absent" else "twice", f"{where}: {'neither' if found == 'absent' else 'both'} of the old text and the new one", of=(thing.word, thing.instead.word))


def _of_drafts(seen: Seen) -> Iterator[Fault]:
    for draft in seen.listed.drafts:
        waiting, logged, others = seen.drafts(draft)
        if seen.listed.written_off.intersection(draft.words()):
            continue
        found = f"{len(waiting)} waiting, {len(logged)} in a Log, {others} in another form"
        point = says = ""
        if others:
            point, says = "in part", f"is {draft.state}: {found}"
        elif draft.state in ("approved", "discarded"):
            if waiting or logged != [draft.text] * (draft.state == "approved"):
                point, says = draft.state, f"was {draft.state}: {found}"
        elif logged or len(waiting) > 1:
            point, says = "twice" if waiting else "undecided", f"waits for a decision: {found}"
        elif draft.state == "waiting" and not waiting:
            point, says = "lost", "was answered and doesn't wait"
        elif waiting and waiting[0] not in draft.may_wait_as():
            point, says = "in part", f"waits with the text {waiting[0]!r}, and not as {draft.may_wait_as()}"
        if point:
            yield Fault(draft.play, point, f"the draft {'/'.join(draft.words())} {says}", of=draft.words())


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
            yield Fault(0, "name", f"{path}: nobody knows this file", of=(path,))
        elif path == PINS:
            if _pin(raw) not in listed.pins:
                yield Fault(0, "pin", f"{path} names {_pin(raw)!r}, and not one of {sorted(listed.pins)}", of=(path,))
        elif raw is None:
            if base is not None:
                yield Fault(0, "untouched", f"{path} is gone", of=(path,))
        elif path in touched or path == listed.daily:
            yield from _around(seen, path, listed.daily_template if path == listed.daily else (base or b"").decode("utf-8"), is_new=base is None)
        elif raw != base:
            yield Fault(0, "untouched", f"{path} isn't what it was", of=(path,))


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
        yield Fault(0, "untouched", f"{path}: lines that nobody wrote {list(more)[:3]}, lines that are gone {list(less)[:3]}", of=(path,))


def _pin(raw: bytes | None) -> str | None:
    try:
        return tomllib.loads((raw or b"").decode("utf-8"))["erudition"]["version"]
    except (ValueError, KeyError, TypeError):
        return None


def git(folder: Path, *args: str, env: dict[str, str] | None = None, check: bool = True) -> str:
    program = shutil.which("git", path=env["PATH"] if env else None)
    if program is None:
        raise SystemExit("git isn't on the PATH")
    # platform: after a commit git tidies up in the background, and holds a lock that would be taken for one left behind
    at_once = ("-c", "maintenance.autoDetach=false", "-c", "gc.autoDetach=false")
    try:
        done = subprocess.run([program, "--no-optional-locks", *at_once, "-C", str(folder), *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60, check=False)
    except subprocess.TimeoutExpired as exc:
        raise GitFailed(f"git {' '.join(args)} in {folder.name} had no end in {exc.timeout:.0f} seconds") from exc
    if check and done.returncode:
        raise GitFailed(f"git {' '.join(args)} in {folder.name}: {(done.stderr or done.stdout).strip()[:500]}")
    return done.stdout


class GitFailed(Exception):
    pass


def locks(vault: Path) -> list[Path]:
    return sorted(path for path in (vault / ".git").rglob("*.lock") if path.is_file())


def own_locks(vault: Path) -> list[Fault]:
    """Those of the program's own that are left after each that takes one has run to its end."""
    return [Fault(0, "lock", f"{path.relative_to(vault).as_posix()} is left: {path.read_bytes()[:80]!r}", vault.name) for path in sorted((vault / ".erudition").glob("*.lock"))]


OPEN = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")


def _of_git(seen: Seen, env: dict[str, str] | None) -> Iterator[Fault]:
    vault, listed = seen.vault, seen.listed
    for lock in locks(vault):
        yield Fault(0, "lock", f"{lock.relative_to(vault).as_posix()} is left")
    for name in OPEN:
        if (vault / ".git" / name).exists():
            yield Fault(0, "git", f"{name}: something of git's is open")
            return
    if changed := git(vault, "status", "--porcelain", env=env).splitlines():
        unknown = [line for line in changed if line[3:].strip('"') in listed.written_off]
        if len(unknown) < len(changed):
            yield Fault(0, "git", f"{len(changed)} changes aren't committed: {changed[:3]}")
    known = {*listed.base, *(path for thing in listed.things for path, _ in thing.parts), listed.daily, PINS, *listed.written_off}
    # `-m`: also what a merge brought that neither side had
    for path in sorted(set(git(vault, "-c", "core.quotePath=false", "log", "-m", "--no-renames", "--diff-filter=A", "--name-only", "--format=", env=env).split("\n")) - {""} - known):
        if not seen.is_rendered(path) and path not in seen.raw:
            yield Fault(0, "name", f"{path} was committed, and nobody knows this file", of=(path,))


def look(vault: Path, listed: Listed, env: dict[str, str] | None = None) -> list[Fault]:
    """All that is wrong in a vault, by the list, when nothing is at work in it."""
    seen = Seen(vault, listed)
    faults = [*_of_things(seen), *_of_drafts(seen), *_of_the_rest(seen), *_of_git(seen, env)]
    return [replace(fault, clone=vault.name) for fault in faults]


def apart(here: Path, other: Path, listed: Listed, env: dict[str, str] | None = None) -> list[Fault]:
    """What two clones disagree about, but for what the other one has pushed and this one hasn't pulled."""
    def files(vault: Path) -> dict[str, str]:
        lines = git(vault, "-c", "core.quotePath=false", "ls-tree", "-r", "HEAD", env=env).splitlines()
        return {path: about for about, _, path in (line.partition("\t") for line in lines)}

    ours, theirs = files(here), files(other)
    on_their_way = {path for thing in listed.things if thing.on_its_way for path, _ in thing.parts}
    return [Fault(0, "apart", f"{path} isn't the same in both clones", other.name, (path,)) for path in sorted({*ours, *theirs} - on_their_way - listed.written_off)
            if ours.get(path) != theirs.get(path) and not any(fnmatch.fnmatchcase(path, pattern) for pattern in listed.rendered)]


def doctors_faults(before: dict[str, Any], after: dict[str, Any]) -> list[Fault]:
    def those(said: dict[str, Any]) -> dict[tuple[Any, ...], str]:
        return {(check["id"], check["subject"], check["status"]): check["detail"] for check in said["checks"] if check["status"] in ("warn", "fail")}

    known = those(before)
    return [Fault(0, "doctor", f"doctor says {status} for {name}{f' ({subject})' if subject else ''}: {detail}")
            for (name, subject, status), detail in those(after).items() if (name, subject, status) not in known]


# --- the calls, from the seed alone -----------------------------------------------------------------------

KINDS = {
    "log line": 12, "log line of the account": 4, "new note": 9, "new note of the account": 3, "text added": 8, "text added by the account": 3, "text replaced": 8,
    "memory": 8, "draft approved": 6, "draft edited": 4, "draft discarded": 9, "digest": 12, "session's start": 4, "start elsewhere": 2, "Stop": 5, "Stop elsewhere": 3,
    "Stop of the account": 2, "session's end": 4, "pin": 2,
}
"""Each kind of call, and how often it comes among a hundred or so."""

DECISIONS = {"draft approved", "draft edited", "draft discarded"}
DRAFTING = {"digest", "session's end"}
STARTS = {"session's start", "start elsewhere"}
STOPS = {"Stop", "Stop elsewhere", "Stop of the account"}

LATER = 1.3
"""How far past its usual end a call can be killed."""


@dataclass(frozen=True)
class Call:
    number: int
    kind: str
    words: tuple[str, ...]
    """Its own, and one for what the other machine writes."""
    target: int | None
    """The session of a draft, the row that is replaced, or the number of the pin."""
    place: int
    instant: float
    alone: bool
    """Whether the kill ends the program alone, so that what it had started goes on."""
    other: str
    """What the other machine does: nothing, or a push "before" the call or "during" it."""


class Words:
    def __init__(self, chance: random.Random, first: str):
        self.chance, self.first, self.given = chance, first, set[str]()

    def one(self) -> str:
        while (word := f"zq{self.first}" + "".join(self.chance.choices("abcdefghijklmnoprstuvwxy", k=7))) in self.given:
            pass
        self.given.add(word)
        return word


def calls(seed: int) -> Iterator[Call]:
    """Without end, and without a look at what happened: the same seed gives the same calls."""
    chance = random.Random(f"calls {seed}")
    words, rows, pins = Words(chance, "k"), itertools.count(), itertools.count()
    sessions, undecided, decided = itertools.count(1000), list[int](), list[int]()
    for number in itertools.count(1):
        kind = chance.choices(list(KINDS), list(KINDS.values()))[0]
        if kind in DECISIONS and not undecided:
            kind = "digest"
        target = None
        if kind in DECISIONS:
            target = undecided.pop(chance.randrange(len(undecided)))
            decided.append(target)
        elif kind in DRAFTING:
            goes_on = decided[-12:] + undecided[-6:] if chance.random() < 0.6 else []
            target = chance.choice(goes_on) if goes_on else next(sessions)
            if target not in undecided and target not in decided:
                undecided.append(target)
        elif kind == "text replaced":
            target = next(rows)
        elif kind == "pin":
            target = next(pins)
        other = "before" if kind in STARTS else chance.choices(["", "before", "during"], [70, 15, 15])[0]
        yield Call(number, kind, (words.one(), words.one()), target, chance.randrange(10**6), chance.random(), chance.random() < 0.2, other)


def first_calls(seed: int, times: int) -> Iterator[Call]:
    """Each kind so many times, to be run to their end before the first kill. Their numbers are below zero."""
    chance = random.Random(f"first {seed}")
    words, sessions = Words(chance, "f"), itertools.count()
    number, rows = itertools.count(-10_000), itertools.count(100_000)
    for turn in range(times):
        for drafting, decision in zip((("digest", "digest"), ("session's end", "digest"), ("digest", "session's end")), sorted(DECISIONS), strict=True):
            session = next(sessions)  # drafted, renewed, decided
            for kind in (*drafting, decision):
                yield Call(next(number), kind, (words.one(), words.one()), session, chance.randrange(10**6), 1, False, "")
        for kind in [kind for kind in KINDS if kind not in DECISIONS | DRAFTING]:
            target = next(rows) if kind == "text replaced" else turn if kind == "pin" else None
            yield Call(next(number), kind, (words.one(), words.one()), target, chance.randrange(10**6), 1, False, "before" if kind in STARTS else "")


class Times:
    """How long each kind takes when nobody interrupts it, and how many kills came while it still had something to write:
    before half of its first runs had changed their last file."""

    def __init__(self) -> None:
        self.last_changes: dict[str, list[float]] = {}
        self.ends: dict[str, list[float]] = {}
        self.kills: Counter[str] = Counter()
        self.met: Counter[str] = Counter()

    def first(self, kind: str, last_change: float, end: float) -> None:
        self.last_changes.setdefault(kind, []).append(last_change)
        self.ends.setdefault(kind, []).append(end)

    def usual_end(self, kind: str) -> float:
        return statistics.median(self.ends[kind])

    def killed(self, kind: str, after: float) -> bool:
        self.kills[kind] += 1
        met = after < statistics.median(self.last_changes[kind])
        self.met[kind] += met
        return met


# --- what it starts and ends ------------------------------------------------------------------------------

MARK = "RANDOM_KILLS_RUN"
"""The name in the environment of all that a run starts. Only what holds the run's own word under it is ever ended."""

MOST_SAID = 1_000_000


def a_word() -> str:
    return secrets.token_hex(24)


class Program:
    """A started program, and the first megabyte of what it says. Its last line can be waited for."""

    def __init__(self, process: subprocess.Popen[bytes]):
        self.process, self._said, self._news = process, bytearray(), threading.Condition()
        self.communicated = threading.Event()
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self) -> None:
        assert self.process.stdout
        while piece := os.read(self.process.stdout.fileno(), 65536):
            with self._news:
                self._said += piece[:MOST_SAID - len(self._said)]
                self._news.notify_all()
        self.process.stdout.close()
        self.communicated.set()

    def tell(self, text: str, and_close: bool = False) -> None:
        assert self.process.stdin
        with contextlib.suppress(BrokenPipeError, OSError):
            self.process.stdin.write(text.encode("utf-8"))
            self.process.stdin.flush()
        if and_close:
            self.close()

    def close(self) -> None:
        assert self.process.stdin
        with contextlib.suppress(BrokenPipeError, OSError):
            self.process.stdin.close()

    def said(self) -> str:
        with self._news:
            return self._said.decode("utf-8", errors="replace")

    def line_with(self, text: str, until: float) -> str | None:
        """The first whole line that holds `text`, when it is there by then."""
        with self._news:
            while True:
                for line in self._said.split(b"\n")[:-1]:
                    if text.encode() in line:
                        return line.decode("utf-8", errors="replace")
                left = until - time.perf_counter()
                if left <= 0 or self.communicated.is_set():
                    return None
                self._news.wait(min(left, 0.05))

    def poll(self) -> int | None:
        return self.process.poll()

    def wait(self, seconds: float) -> int:
        return self.process.wait(seconds)


class Family:
    """All that one run started, also what gave itself a session of its own."""

    def __init__(self, word: str):
        self.word = word
        self._jobs: list[Any] = []

    def start(self, argv: Sequence[str], env: dict[str, str], cwd: Path | None = None) -> Program:
        env = {**env, MARK: self.word}
        pipes: dict[str, Any] = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "env": env, "cwd": cwd}
        if sys.platform != "win32":
            return Program(subprocess.Popen(list(argv), start_new_session=True, **pipes))
        # platform: a program is put into its job before it runs its first line, or what it starts could be outside
        suspended, no_window = 0x4, 0x08000000
        process = subprocess.Popen(list(argv), creationflags=suspended | no_window | subprocess.CREATE_NEW_PROCESS_GROUP, **pipes)
        self._jobs.append(Job(process))
        return Program(process)

    def running(self) -> int:
        if sys.platform != "win32":
            return len(holders(self.word))
        self._jobs = [job for job in self._jobs if job.running()]
        return len(self._jobs)

    def end(self, program: Program, alone: bool = False) -> None:
        """Without a word. `alone`: what the program started goes on."""
        if sys.platform != "win32":
            if program.poll() is None:  # its number is its group's, and nobody else's as long as nobody has asked for its end
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    (os.kill if alone else os.killpg)(program.process.pid, signal.SIGKILL)
        elif alone:
            program.process.kill()
        if not alone:
            self.end_all()
        program.wait(30)
        program.close()

    def end_all(self) -> None:
        """Until two looks in a row find nothing: one that is being started has no environment yet."""
        if sys.platform == "win32":
            for job in self._jobs:
                job.end()
            self._jobs = []
            return
        quiet, until = 0, time.monotonic() + 30
        while quiet < 2:
            found = holders(self.word)
            for number in found:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(number, signal.SIGKILL)
            quiet = 0 if found else quiet + 1
            if time.monotonic() > until:
                raise SystemExit(f"these programs can't be ended: {found}")
            time.sleep(0.002)

    def wait(self, program: Program | None, limit: float) -> bool:
        """Until the program and all that it started have ended by themselves. What takes longer is ended, and counts as hung."""
        until = time.monotonic() + limit
        while (program is not None and program.poll() is None) or self.running():
            if time.monotonic() > until:
                self.end(program) if program else self.end_all()
                return False
            time.sleep(0.002)
        if program:
            program.communicated.wait(5)
            program.close()
        return True


def holders(word: str) -> list[int]:
    """The programs of this user that hold exactly this word in the environment they were started with, but never this
    one. macOS shows nobody the environment of its own programs (`/bin/sleep`), so those are never among them."""
    mark = f"{MARK}={word}".encode()
    return [number for number in _numbers() if number != os.getpid() and mark in _environment(number)]


if sys.platform == "darwin":
    _system = ctypes.CDLL(None, use_errno=True)

    def _numbers() -> list[int]:
        room = _system.proc_listallpids(None, 0) + 200
        numbers = (ctypes.c_int * room)()
        return [number for number in numbers[:_system.proc_listallpids(numbers, ctypes.sizeof(numbers))] if number > 1]

    def _environment(number: int) -> list[bytes]:
        about = ctypes.create_string_buffer(136)
        if _system.proc_pidinfo(number, 3, ctypes.c_uint64(0), about, 136) != 136 or struct.unpack_from("I", about, 20)[0] != os.getuid():
            return []
        raw, size = ctypes.create_string_buffer(1 << 20), ctypes.c_size_t(1 << 20)
        if _system.sysctl((ctypes.c_int * 3)(1, 49, number), 3, raw, ctypes.byref(size), None, ctypes.c_size_t(0)) or size.value < 4:
            return []
        # platform: KERN_PROCARGS2 is the number of arguments, the program's path, zeros, the arguments, the environment
        argc, rest = struct.unpack_from("i", raw)[0], raw.raw[4:size.value]
        return rest[rest.find(b"\0"):].lstrip(b"\0").split(b"\0")[argc:]

elif sys.platform != "win32":
    def _numbers() -> list[int]:
        return [int(name) for name in os.listdir("/proc") if name.isdigit()]

    def _environment(number: int) -> list[bytes]:
        try:
            place = Path("/proc", str(number))
            return (place / "environ").read_bytes().split(b"\0") if place.stat().st_uid == os.getuid() else []
        except OSError:
            return []

else:
    def _numbers() -> list[int]:
        return []

    def _environment(number: int) -> list[bytes]:
        return []


class Job:
    """platform: on Windows a job holds a program and all that it starts, and ends them together. Where the program can't
    be put into one, `taskkill /T` ends its tree, which misses what has lost its parent."""

    def __init__(self, process: subprocess.Popen[bytes]):
        self.process = process
        self.kernel: Any = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        for name, gives in (("CreateJobObjectW", ctypes.c_void_p), ("AssignProcessToJobObject", ctypes.c_int), ("TerminateJobObject", ctypes.c_int),
                            ("QueryInformationJobObject", ctypes.c_int), ("CloseHandle", ctypes.c_int)):
            getattr(self.kernel, name).restype = gives
        handle = ctypes.c_void_p(int(process._handle))  # type: ignore[attr-defined]
        self.job: Any = ctypes.c_void_p(self.kernel.CreateJobObjectW(None, None))
        if not self.job or not self.kernel.AssignProcessToJobObject(self.job, handle):
            print("this program can't be put into a job: what it starts may outlive a kill", file=sys.stderr)
            self.job = None
        ctypes.WinDLL("ntdll").NtResumeProcess(handle)  # type: ignore[attr-defined]

    def running(self) -> bool:
        if not self.job:
            return self.process.poll() is None
        said = (ctypes.c_uint32 * 12)()  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION: four times of 8 bytes, then faults, all, active, ended
        if not self.kernel.QueryInformationJobObject(self.job, 1, ctypes.byref(said), ctypes.sizeof(said), None):
            raise SystemExit("Windows doesn't say what runs in the job")
        return said[10] > 0

    def end(self) -> None:
        if not self.job:
            subprocess.run([str(Path(os.environ["SYSTEMROOT"], "System32", "taskkill.exe")), "/T", "/F", "/PID", str(self.process.pid)],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)
            return
        self.kernel.TerminateJobObject(self.job, 1)
        until = time.monotonic() + 30
        while self.running() and time.monotonic() < until:
            time.sleep(0.001)
        self.kernel.CloseHandle(self.job)
        self.job = None


# --- its world --------------------------------------------------------------------------------------------

NOTES, DAILIES, PROJECTS, MEMORIES = 1500, 90, 12, 60
WORKED_ON, ROWS = 40, 40
"""The notes that calls write to, and the rows of each that wait to be replaced. Every fifth is the account's."""

RENDERED = {"CURRENT.md", "Dashboard.md", "System/Installed.md", "System/health/*.json"}
REPOS = {"bakery": "Bakery", "garden": "Garden", "library": "Library"}
OTHERS = ("Boat", "Choir", "House", "Kitchen", "Music", "Orchard", "Travel", "Workshop")
VERSIONS = ("0.22.0", "0.23.0", "0.24.0", "0.24.1", "0.25.0", "0.26.0", "0.26.1", "0.26.2", "0.26.3", "0.26.4", "0.27.0", "0.27.1", "0.28.0", "0.29.0", "0.30.0")
"""What a vault can pin: PyPI has them, and no version under test is older."""

TEMPLATE = "---\ntype: daily\n---\n\n## Goals\n\n## Log\n"
FILLER = ("the oven stays warm until noon and the dough rests beside it while somebody writes down what was sold and which shelf is empty "
          "so that the next morning begins with a list and not with a question about flour salt or the small blue boxes near the door").split()

INTERFACE = """[folders]
projects = "01-Projects"
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"
memory = "Memory"

[locations]
"01-Projects/*/{folder}.md" = "project"

[log]
sources = ["manual", "auto:git", "auto:session@*"]
"""

MANIFEST = """erudition_version = "0.20.0"

[notes]
interface = "System/note-interface.toml"

[hosts.here]
projects_root = "%(code)s"

[hosts.other]
projects_root = "%(code)s"

[git_sync]
enabled = true

[automation]
enabled = true
summarizer = '%(summarizer)s'

[automation.projects]
%(repos)s

[access]
schema = 2

[accounts.personal]
github = ["someone"]

[accounts.acme]
config_dir = "~/.claude-acme/.claude"
grants = [{ zone = "professional/acme", allow = ["read", "write", "log"] }]

[zones."professional/acme"]
notes = ["01-Projects/Acme"]
repos = ["acme-app"]
"""

SUMMARISER = r"""import json, re, sys, time
word = re.findall("zq[a-z]{8}", sys.stdin.buffer.read().decode("utf-8", "replace"))[-1]
time.sleep(0.1)
print(json.dumps({"what": f"Fixed the oven {word}", "outcome": f"{word} works"}))
"""
"""Stands in for `claude -p`: it names the last thing that the session did."""


def the_zone() -> tuple[str, dt.timezone]:
    """UTC or UTC+8, whichever is at least four hours before midnight, so that no run meets one."""
    return ("UTC0", dt.timezone.utc) if dt.datetime.now(dt.timezone.utc).hour < 20 else ("PHT-8", dt.timezone(dt.timedelta(hours=8)))


class World:
    """Two clones of a vault with a home each, as on two machines, and the remote between them, all below one folder."""

    def __init__(self, root: Path):
        self.root = Path(os.path.abspath(root))
        self.vaults = {"here": self.root / "vault", "other": self.root / "other"}
        self.homes = {"here": self.root / "home", "other": self.root / "home-other"}
        self.remote, self.tmp, self.code, self.bin, self.program = (self.root / name for name in ("remote.git", "tmp", "code", "bin", "program"))
        self.tz, self.zone = the_zone()

    def paths(self) -> list[Path]:
        return [*self.vaults.values(), *self.homes.values(), self.remote, self.tmp, self.code, self.bin, self.program,
                *(home / name for home in self.homes.values() for name in (".claude", ".claude-acme", ".config")), *(vault / ".git" for vault in self.vaults.values())]

    def env(self, machine: str = "here", account: bool = False) -> dict[str, str]:
        """All that a program of this run is told."""
        home = str(self.homes[machine])
        env = {"ERUDITION_HOST": machine, "TZ": self.tz, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
        if account:
            env["CLAUDE_CONFIG_DIR"] = str(self.homes[machine] / ".claude-acme" / ".claude")
        if sys.platform == "win32":
            windows = {name: os.environ[name] for name in ("SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE") if name in os.environ}
            found = [str(Path(program).parent)] if (program := shutil.which("git")) else []
            return {**windows, **env, "USERPROFILE": home, "HOME": home, "APPDATA": str(Path(home, "AppData", "Roaming")), "LOCALAPPDATA": str(Path(home, "AppData", "Local")),
                    "TEMP": str(self.tmp), "TMP": str(self.tmp), "PATH": os.pathsep.join([str(self.bin), *found, str(Path(os.environ["SYSTEMROOT"], "System32"))])}
        return {**env, "HOME": home, "TMPDIR": str(self.tmp), "LANG": "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8", "PATH": f"{self.bin}:/usr/bin:/bin"}

    def today(self) -> dt.date:
        return dt.datetime.now(self.zone).date()

    def make(self) -> None:
        if self.root.exists() and any(self.root.iterdir()):
            raise SystemExit(f"{self.root} isn't empty: name a new folder")
        refuse_what_leads_out(self)
        self.root.mkdir(parents=True, exist_ok=True)
        for folder in (*self.homes.values(), self.tmp, self.bin, *(self.code / name for name in (*REPOS, "acme-app"))):
            folder.mkdir(parents=True)
        for home in self.homes.values():
            (home / ".claude" / "projects").mkdir(parents=True)
            (home / ".claude-acme" / ".claude").mkdir(parents=True)
            write(home / ".gitconfig", "[user]\n\tname = Someone\n\temail = someone@example.com\n[init]\n\tdefaultBranch = main\n[core]\n\tautocrlf = false\n")
        if sys.platform != "win32":
            found = shutil.which("git")
            if not found:
                raise SystemExit("git isn't on the PATH")
            (self.bin / "git").symlink_to(found)
        write(self.bin / "summarise.py", SUMMARISER)
        for path, text in self.content().items():
            write(self.vaults["here"] / path, text)
        (self.vaults["here"] / ".obsidian").mkdir()

    def content(self) -> dict[str, str]:
        """The same in every run, whatever its seed, but for the days."""
        chance = random.Random("my-vault")

        def text(lines: int) -> str:
            return "\n".join(" ".join(chance.choices(FILLER, k=chance.randrange(6, 20))) for _ in range(lines))

        python, script = Path(sys.executable).as_posix(), (self.bin / "summarise.py").as_posix()
        notes = {
            "System/note-interface.toml": INTERFACE,
            "System/machines.toml": MANIFEST % {"code": self.code.as_posix(), "summarizer": f'"{python}" -I "{script}"', "repos": "\n".join(f'"{repo}" = "{name}"' for repo, name in REPOS.items())},
            PINS: f'[erudition]\nversion = "{VERSIONS[0]}"\n',
            "Templates/Daily.md": TEMPLATE,
            ".gitattributes": "Daily/** merge=union\n",
            ".gitignore": "CURRENT.md\nDashboard.md\nSystem/Installed.md\n.obsidian/\n",
        }
        for name in (*REPOS.values(), "Acme", *OTHERS):
            notes[f"01-Projects/{name}/{name}.md"] = f"---\ntype: project\nstatus: building\nblocked: false\n---\n\n## Why\n\n{text(3)}\n\n## Objectives\n\n### Now\n\n- [ ] {text(1)}\n"
        names = [f"feedback_about-{n:02}" for n in range(MEMORIES)]
        for name in names:
            notes[f"Memory/{name}.md"] = f"---\nname: {name}\ndescription: {text(1)}\nmetadata:\n  type: feedback\nsessions: 2026-10-01\nupdated: 2026-10-01\n---\n\n{text(4)} (stated 2026-10-01)\n"
        notes["Memory/MEMORY.md"] = "# Memories\n\n" + "".join(f"- [{name}]({name}.md): {text(1)}\n" for name in names)
        for day in (self.today() - dt.timedelta(days=n) for n in range(1, DAILIES + 1)):
            notes[daily(day)] = TEMPLATE + "".join(f"- [[{chance.choice(OTHERS)}]] {text(1)[:80]} → {text(1)[:40]} (manual)\n" for _ in range(6))
        words = Words(chance, "r")
        for n in range(WORKED_ON):
            notes[worked_on(n)] = f"# Work {n}\n\n{text(8)}\n\n" + "".join(f"- row {words.one()} {text(1)[:60]}\n" for _ in range(ROWS))
        for n in range(NOTES - len([path for path in notes if path.endswith(".md")])):
            notes[f"Notes/{n % 20:02}/note-{n:04}.md"] = f"# Note {n}\n\n{text(chance.randrange(4, 40))}\n"
        return notes


def worked_on(n: int) -> str:
    return f"01-Projects/Acme/work-{n:02}.md" if n % 5 == 0 else f"Notes/Work/work-{n:02}.md"


def daily(day: dt.date) -> str:
    return f"Daily/{day:%Y-%m}/{day:%Y-%m-%d}.md"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def refuse_what_leads_out(world: World) -> None:
    """Before anything is written or started: a link, a real home or a real vault in its place ends the run."""
    root = world.root.resolve()
    for path in world.paths():
        if not path.resolve().is_relative_to(root):
            raise SystemExit(f"{path} leads out of {root}: {path.resolve()}")
    home = Path.home().resolve()
    if home.is_relative_to(root):
        raise SystemExit(f"{root} holds the real home")
    for real in (".claude", ".claude-work", ".config", ".local", ".t3"):
        if root.is_relative_to(home / real):
            raise SystemExit(f"{root} lies in the real {home / real}")
    for above in root.parents:
        if (above / ".git").exists() or (above / ".obsidian").exists():
            raise SystemExit(f"{root} lies in {above}, which is a repo or a vault")


# --- a run ------------------------------------------------------------------------------------------------

LIMIT = 90.0
"""The seconds after which an undisturbed call counts as hung, and is ended."""
LOOK_EVERY = 25
FIRST_TIMES = 20
SAVED = r"^(?!.*; not indexed)(Written: .*(; indexed|\(it was there already\))|Note already exists)"
"""What a memory's saving answers when the note and its line in the index are there, as it says. The last two are for one
that is saved again."""
NAMELESS = 31.0
"""The seconds after which a writer's lock is free whose holder was killed before its name was in it. Until then each
writer says that it is held, and a Stop leaves its work to the next one."""


@dataclass
class Play:
    """One call, ready to be made, and what its answer or its kill means for the list."""

    call: Call
    argv: tuple[str, ...] = ()
    tool: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    account: bool = False
    cwd: Path | None = None
    stdin: str = ""
    good: str = ""
    """What an answer that says "done" holds, as a pattern."""
    done: Callable[[], None] = lambda: None
    killed: Callable[[], None] = lambda: None
    ended: Callable[[], None] = lambda: None
    """What it means when nobody interrupts it and all that it started has ended too."""


@dataclass
class Outcome:
    is_done: bool
    is_refused: bool
    """It was answered, and not with "done"."""
    said: str
    after: float = 0
    """When the kill came, or how long all took, in seconds since the call."""
    called_at: float = 0
    """By the clock that files are dated with."""


def judged(play: Play, line: str | None, code: int | None) -> Outcome:
    """`line` is a tool's answer, or all that a command said before it ended with `code`; None when a kill came first."""
    if line is None:
        return Outcome(False, False, "")
    is_well = code == 0
    if play.tool:
        try:
            result = json.loads(line)["result"]
            line, is_well = result["content"][0]["text"], not result["isError"]
        except (ValueError, KeyError, IndexError):
            is_well = False
    is_done = is_well and re.search(play.good, line) is not None
    return Outcome(is_done, not is_done, line)


class Hung(Exception):
    pass


class Other:
    """The other machine, played by plain git: it pushes a note, or a Log line, and no kill reaches it."""

    def __init__(self, world: World, listed: Listed, same_day: bool):
        self.world, self.listed, self.same_day = world, listed, same_day
        self.vault, self.env = world.vaults["other"], world.env("other")
        self._thread: threading.Thread | None = None
        self.failed = ""

    def writes(self, call: Call, word: str) -> None:
        if call.place % 2:
            thing = Thing(call.number, "note of the other machine", word, [(f"Notes/Other/{word}.md", f"# From the other machine {word}\n\nand its end {word}")])
            write(self.vault / thing.parts[0][0], thing.parts[0][1] + "\n")
        else:
            path = self.listed.daily if self.same_day else daily(self.world.today() - dt.timedelta(days=1 + call.place // 2 % DAILIES))
            thing = Thing(call.number, "Log line of the other machine", word, [(path, f"- [[Boat]] {word} on the other machine → {word} works (manual)")])
            self._log(path, thing.parts[0][1])
        thing.on_its_way = True
        self.listed.things.append(thing)

    def _log(self, path: str, line: str) -> None:
        file = self.vault / path
        lines = (file.read_text(encoding="utf-8") if file.exists() else TEMPLATE).rstrip("\n").split("\n")
        at = lines.index(LOG) + 1
        while at < len(lines) and lines[at].startswith("- "):
            at += 1
        write(file, "\n".join([*lines[:at], line, *lines[at:]]) + "\n")

    def push(self) -> None:
        """As obsidian-git does: commit, pull, push. What the kills on this side left at the remote is the remote's own to
        clear, and GitHub does it."""
        for turn in range(8):
            try:
                git(self.vault, "add", "-A", env=self.env)
                if git(self.vault, "status", "--porcelain", env=self.env):
                    git(self.vault, "commit", "-q", "-m", "from the other machine", env=self.env)
                git(self.vault, "pull", "-q", "--no-rebase", "--no-edit", env=self.env)
                git(self.vault, "push", "-q", env=self.env)
                self.failed = ""
                return
            except GitFailed as exc:
                self.failed = str(exc)
                if turn > 1:
                    self.clear_the_remote()
                time.sleep(0.05 * turn)

    def clear_the_remote(self) -> None:
        for lock in self.world.remote.rglob("*.lock"):
            with contextlib.suppress(OSError):
                lock.unlink()

    def begin(self) -> None:
        self._thread = threading.Thread(target=self.push)
        self._thread.start()

    def finish(self) -> None:
        if self._thread:
            self._thread.join()
            self._thread = None


class Run:
    def __init__(self, world: World, program: Sequence[str], seed: int, kills: int, every: int, first_times: int, same_day: bool):
        self.world, self.program, self.seed, self.most, self.every, self.first_times = world, program, seed, kills, every, first_times
        self.family, self.times = Family(a_word()), Times()
        self.vault, self.home = world.vaults["here"], world.homes["here"]
        self.listed = Listed({}, daily(world.today()), TEMPLATE, set(RENDERED), {VERSIONS[0]})
        self.other = Other(world, self.listed, same_day)
        self.drafts: dict[int, Draft] = {}
        self.rows: list[Thing] = []
        self.again: list[tuple[Thing, dict[str, Any]]] = []
        """Memories whose saving was interrupted: an agent saves them again."""
        self.faults: list[Fault] = []
        self.doctor: dict[bool, dict[str, Any]] = {}
        self.looked_at: Counter[str] = Counter()
        self.longest_refusal = 0.0
        self.void = 0
        self.last_look = 0
        self.began = time.monotonic()
        self.ready = self.began
        self.patience = 45.0
        self.log = (world.root / "plays.jsonl").open("a", encoding="utf-8")

    # - starting things

    def hook(self, call: Call, name: str, event: str, cwd: Path, account: bool = False, session: str = "", transcript: Path | None = None) -> Play:
        said = {"session_id": session or self.session(f"hook {call.number}"), "transcript_path": str(transcript or self.home / ".claude" / "projects" / "none" / "none.jsonl"),
                "cwd": str(cwd), "hook_event_name": event, "source": "startup", "reason": "other", "stop_hook_active": False}
        return Play(call, ("hook", name, *(("--scope", "acme") if account else ())), account=account, cwd=cwd, stdin=json.dumps(said))

    def session(self, of: str) -> str:
        return str(uuid.UUID(int=random.Random(f"{self.seed} {of}").getrandbits(128), version=4))

    def serve(self, account: bool, machine: str = "here") -> Program:
        server = self.family.start(self.program, self.world.env(machine, account), self.world.vaults[machine])
        server.tell(json.dumps({"jsonrpc": "2.0", "id": "begin", "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "random-kills", "version": "1"}}}) + "\n")
        if server.line_with('"id":"begin"', time.perf_counter() + LIMIT) is None:
            self.family.end(server)
            raise Hung(f"the MCP server didn't begin: {server.said()[-500:]!r}")
        server.tell(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        return server

    def make(self, play: Play, kill_after: float | None = None, alone: bool = False, machine: str = "here") -> Outcome:
        """Make the call, and kill it so many seconds later, or let it run to its end."""
        server = self.serve(play.account, machine) if play.tool else None
        if play.call.other == "during" and kill_after is not None:
            self.other.writes(play.call, play.call.words[1])
            self.other.begin()
        began, called_at = time.perf_counter(), time.time()
        if server:
            program = server
            program.tell(json.dumps({"jsonrpc": "2.0", "id": "call", "method": "tools/call", "params": {"name": play.tool, "arguments": play.arguments}}) + "\n")
        else:
            program = self.family.start([*self.program, *play.argv], self.world.env(machine, play.account), play.cwd or self.world.vaults[machine])
            program.tell(play.stdin, and_close=True)
        if kill_after is None:
            return replace(self._to_its_end(play, program, began), called_at=called_at)
        line = None
        while (now := time.perf_counter()) < began + kill_after:
            if server:
                line = line or program.line_with('"id":"call"', min(began + kill_after, now + 0.01))
                if line is None:
                    continue
            elif program.poll() is not None and program.communicated.is_set():
                line = line if line is not None else program.said()
            time.sleep(min(0.001, max(0.0, began + kill_after - time.perf_counter())))
        after = time.perf_counter() - began
        self.family.end(program, alone=alone and server is None and program.poll() is None)
        if server and line is None:  # an answer that it had given, and that lay in the pipe when the kill came
            program.communicated.wait(1)
            line = program.line_with('"id":"call"', 0)
        return replace(judged(play, line, program.poll()), after=after, called_at=called_at, said=line or program.said()[-300:])

    def _to_its_end(self, play: Play, program: Program, began: float) -> Outcome:
        line, after = None, 0.0
        if play.tool:
            line = program.line_with('"id":"call"', began + LIMIT)
            after = time.perf_counter() - began
            program.close()
        if not self.family.wait(program, LIMIT) or (play.tool and line is None):
            raise Hung(f"{' '.join(play.argv) or play.tool} gave no answer or had no end in {LIMIT:.0f} seconds: {program.said()[-500:]!r}")
        return replace(judged(play, line or program.said(), program.poll()), after=after or time.perf_counter() - began)

    # - the calls, each with what it means for the list

    def play_of(self, call: Call) -> Play | None:
        """None when there is nothing to call it on."""
        kind, word = call.kind, call.words[0]
        if kind in DECISIONS:
            return self._decision(call, self.drafts[call.target or 0])
        if kind in DRAFTING:
            self.hold(call.number, self.drafts.get(call.target or 0))
            return self._digest(call, self._goes_on(call))
        if kind in STOPS:
            path = f"Notes/By hand/{word}.md" if kind != "Stop of the account" else f"01-Projects/Acme/by-hand-{word}.md"
            self._thing(call, [(path, f"# By hand {word}\n\nand its end {word}")])
            write(self.vault / path, f"# By hand {word}\n\nand its end {word}\n")
        match kind:
            case "log line" | "log line of the account":
                account = kind != "log line"
                project, by = ("Acme", "manual, acme") if account else (OTHERS[call.place % len(OTHERS)], "manual")
                thing = self._thing(call, [(self.listed.daily, f"- [[{project}]] {word} happened → {word} works ({by})")])
                return self._tool(call, thing, "append_log_line", {"project": project, "what": f"{word} happened", "outcome": f"{word} works"}, "^Logged to ", account)
            case "new note" | "new note of the account":
                account = kind != "new note"
                path = f"01-Projects/Acme/{word}.md" if account else f"Notes/New/{word}.md"
                body = f"# New {word}\n\n" + "\n".join(f"- line {n}: {' '.join(FILLER[n % 20:n % 20 + 9])}" for n in range(call.place % 600)) + f"\n\nits end {word}"
                return self._tool(call, self._thing(call, [(path, body)]), "write_note", {"path": path, "content": body + "\n"}, "^Written: ", account)
            case "text added" | "text added by the account":
                account = kind != "text added"
                path = worked_on(call.place % (WORKED_ON // 5) * 5 if account else call.place % WORKED_ON)
                text = f"- added {word}\n  with more below it\n- and its end {word}"
                return self._tool(call, self._thing(call, [(path, text)]), "append_to_note", {"path": path, "content": text + "\n"}, "^Written: ", account)
            case "text replaced":
                row = self.rows[(call.target or 0) % len(self.rows)]
                path, old = row.parts[0]
                thing = self._thing(call, [(path, f"- instead {word} of a row, {word}")], instead=row)
                row.need = "maybe"
                return self._tool(call, thing, "str_replace_in_note", {"path": path, "old_string": old, "new_string": thing.parts[0][1]}, "^Written: ", False)
            case "memory":
                about, body = f"{word} says one thing", f"Keep {word} in mind (stated 2027-01-01).\n\n" + "\n".join(FILLER[:call.place % 30]) + f"\nIts end {word}"
                file = f"feedback_{word}.md"
                thing = self._thing(call, [(f"Memory/{file}", body), (f"Memory/{file}", f"name: {word}"), (f"Memory/{file}", f"description: {about}"),
                                           ("Memory/MEMORY.md", f"- [{word}]({file}): {about}")])
                arguments = {"type": "feedback", "name": word, "description": about, "content": body, "sessions": "2027-01-01"}
                play = self._tool(call, thing, "save_memory", arguments, SAVED, False)
                answered = play.done

                def done() -> None:
                    answered()
                    self.again = [one for one in self.again if one[0] is not thing]  # else a look would put right what isn't there
                play.done, play.killed = done, lambda: self.again.append((thing, arguments))
                return play
            case "session's start":
                return self.hook(call, "session-start", "SessionStart", self.vault)
            case "start elsewhere":
                return self.hook(call, "repo-start", "SessionStart", self.code(call))
            case "Stop":
                return self.hook(call, "stop", "Stop", self.vault)
            case "Stop elsewhere":
                return self.hook(call, "repo-stop", "Stop", self.code(call))
            case "Stop of the account":
                return self.hook(call, "stop", "Stop", self.world.code / "acme-app", account=True)
            case "pin":
                return self._pin(call)
        raise AssertionError(kind)

    def code(self, call: Call) -> Path:
        return self.world.code / list(REPOS)[(call.place if call.target is None else call.target) % len(REPOS)]

    def _thing(self, call: Call, parts: list[tuple[str, str]], instead: Thing | None = None) -> Thing:
        thing = Thing(call.number, call.kind, call.words[0], parts, "once" if call.kind in STOPS else "maybe", instead)
        self.listed.things.append(thing)
        return thing

    def _tool(self, call: Call, thing: Thing, tool: str, arguments: dict[str, Any], good: str, account: bool) -> Play:
        def done() -> None:
            thing.need = "once"
            if thing.instead:
                thing.instead.need = "never"
        return Play(call, tool=tool, arguments=arguments, account=account, good=good, done=done)

    def pinned(self) -> str:
        return _pin(path.read_bytes() if (path := self.vault / PINS).is_file() else None) or ""

    def _pin(self, call: Call) -> Play:
        if wrong := self.wrong_pin():
            self.look(call.number, before=wrong)
        turn = (call.target or 0) % len(VERSIONS)
        if turn == 0:  # a pin is only raised by the command; lowering it is a person's edit
            write(self.vault / PINS, f'[erudition]\nversion = "{VERSIONS[0]}"\n')
        now, wanted = self.pinned(), VERSIONS[max(1, turn)]
        self.listed.pins = {now, wanted}
        return Play(call, ("pin", wanted), good="is pinned|already", done=lambda: setattr(self.listed, "pins", {wanted}))

    # - drafts

    def wrong_pin(self) -> list[Fault]:
        return [Fault(0, "pin", f"{PINS} names {self.pinned()!r}, and not one of {sorted(self.listed.pins)}", of=(PINS,))] * (self.pinned() not in self.listed.pins)

    def wrongs(self, *drafts: Draft) -> list[Fault]:
        """What the day's note says of these drafts against what was answered."""
        return list(_of_drafts(Seen(self.vault, replace(self.listed, drafts=list(drafts)), only=[self.listed.daily])))

    def hold(self, number: int, draft: Draft | None) -> None:
        """Before a call builds on a draft. Afterwards nobody could tell what was wrong before, since the call takes the
        text that it finds, or writes one in its place."""
        if draft and (wrong := self.wrongs(draft)):
            self.look(number, before=wrong)

    def _transcript(self, call: Call) -> Path:
        folder = re.sub(r"[^A-Za-z0-9]", "-", str(self.code(call)))
        return self.home / ".claude" / "projects" / folder / f"{self.session(f'session {call.target}')}.jsonl"

    def _goes_on(self, call: Call) -> Draft:
        """The session says one thing more, and its draft gets another text when it is digested."""
        word, transcript = call.words[0], self._transcript(call)
        draft = self.drafts.get(call.target or 0)
        if draft is None:
            draft = self.drafts[call.target or 0] = Draft(call.number, REPOS[self.code(call).name], {}, session=transcript.stem)
            self.listed.drafts.append(draft)
        draft.texts[word] = f"Fixed the oven {word} → {word} works"
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        transcript.parent.mkdir(parents=True, exist_ok=True)
        with transcript.open("a", encoding="utf-8", newline="\n") as file:
            for kind, text in (("user", f"Please fix the oven {word}"), ("assistant", f"Fixed the oven, {word}")):
                file.write(json.dumps({"parentUuid": None, "isSidechain": False, "userType": "external", "cwd": str(self.code(call)), "sessionId": draft.session, "version": "2.1.0",
                                       "gitBranch": "main", "type": kind, "message": {"role": kind, "content": text if kind == "user" else [{"type": "text", "text": text}]},
                                       "uuid": str(uuid.uuid4()), "timestamp": now}) + "\n")
        return draft

    def _digest(self, call: Call, draft: Draft) -> Play:
        transcript, newest = self._transcript(call), list(draft.texts.values())[-1]

        def done() -> None:
            if draft.state in ("maybe", "waiting"):
                draft.state, draft.text = "waiting", newest
        if call.kind == "session's end":
            return replace(self.hook(call, "session-end", "SessionEnd", self.code(call), session=draft.session, transcript=transcript), ended=done)
        return Play(call, ("digest", "--session", draft.session, "--transcript", str(transcript)), done=done,
                    good=r"[1-9]\d* (pending|updated|unchanged)" if draft.state in ("maybe", "waiting") else "")

    def _waiting(self, draft: Draft) -> tuple[str, str] | None:
        """Text and id of its line that waits in the day's note."""
        return next(((text, number) for section, text, number in self._lines_of(draft) if section == PENDING), None)

    def _lines_of(self, draft: Draft) -> Iterator[tuple[str, str, str]]:
        """Section, text and id of each line that the draft has in the day's note."""
        section, day = "", self.vault / self.listed.daily
        for line in day.read_text(encoding="utf-8").split("\n") if day.is_file() else ():
            section = line if line.startswith("## ") else section
            if any(word in line for word in draft.words()) and (form := re.fullmatch(r"- \[\[[^\]]*\]\] (.*) \(.*\) \^(\w+)", line)):
                yield section, form[1], form[2]

    def _decision(self, call: Call, draft: Draft) -> Play | None:
        self.hold(call.number, draft)
        if self._waiting(draft) is None and draft.state == "maybe":  # nobody was told that it waits, so it is digested again
            again = self._digest(replace(call, kind="digest"), draft)
            self.after(again, self.make(again), None, None)
            self.hold(call.number, draft)
        waits = self._waiting(draft)
        if waits is None or draft.state not in ("maybe", "waiting"):
            return None
        text, number = waits
        if text in draft.may_wait_as():
            draft.state, draft.text = "waiting", text  # the decision is about what was seen here
        kept = text
        arguments: dict[str, Any] = {"approve" if call.kind == "draft approved" else "discard": [number]}
        if call.kind == "draft edited":
            draft.edits.append(call.words[0])
            kept = f"Rebuilt the oven {call.words[0]} → {call.words[0]} holds"
            arguments = {"edits": {number: kept}}
        outcome = "discarded" if call.kind == "draft discarded" else "approved"

        def done() -> None:
            draft.state, draft.text = outcome, kept if outcome == "approved" else ""

        def killed() -> None:
            """What the note shows now is what a person goes by, and an agent that asks again is told that there is no such
            draft. So a decision that took effect there has to hold, and without one the draft waits as it did."""
            sections = {section for section, _, _ in self._lines_of(draft)}
            if PENDING not in sections or LOG in sections:
                done()
        return Play(call, tool="resolve_pending", arguments=arguments, good="^(Approved|Discarded) 1: ", done=done, killed=killed)

    # - the run

    def go(self) -> int:
        number = 0
        try:
            self.set_up()
            first = list(first_calls(self.seed, self.first_times))
            for n, call in enumerate(first, 1):
                self.play_first(call)
                if n == 10:
                    each = (time.monotonic() - self.ready) / 10
                    print(f"about {(each * (len(first) + self.most) + 5 * self.most / self.every) / 60:.0f} minutes for {len(first)} first calls and {self.most} kills", flush=True)
            self.look(0)
            for call in calls(self.seed):
                if sum(self.times.kills.values()) == self.most:
                    break
                number = call.number
                self.play(call)
                if number % self.every == 0:
                    self.look(number)
                if number % 100 == 0:
                    print(f"{number} kills, {sum(self.times.met.values())} came while something was still to be written, {len(self.faults)} faults, {(time.monotonic() - self.began) / 60:.1f} minutes", flush=True)
            if number % self.every:
                self.look(number)
            self.last_words(number)
        except Hung as exc:
            self.told([Fault(number, "hung", str(exc))], number)
        except Exception as exc:  # noqa: BLE001  whatever it is, the faults found so far are reported, and it is one more
            traceback.print_exc()
            self._say(Fault(number, "broke off", f"the script itself fell over: {type(exc).__name__}: {exc}"), number)
        finally:
            self.other.finish()
            self.family.end_all()
            self.log.close()
        return self.report(number)

    def set_up(self) -> None:
        world, here = self.world, self.world.env("here")
        for argv in (("bootstrap", "--yes", "--vault", str(self.vault)), ("access", "approve", "--yes"), ("bootstrap", "--yes", "--scope", "acme"), ("doctor",)):
            if argv[0] == "access":
                git(self.vault, "init", "-q", "-b", "main", env=here)
            self.command(*argv)
        git(world.root, "init", "-q", "--bare", "-b", "main", str(world.remote), env=here)
        for args in (("add", "-A"), ("commit", "-q", "-m", "start"), ("remote", "add", "origin", str(world.remote)), ("push", "-q", "-u", "origin", "main")):
            git(self.vault, *args, env=here)
        git(world.root, "clone", "-q", str(world.remote), str(self.other.vault), env=self.other.env)
        for argv in (("bootstrap", "--yes", "--vault", str(self.other.vault)), ("bootstrap", "--yes", "--scope", "acme")):
            self.command(*argv, machine="other")
        for machine, vault in world.vaults.items():
            self.stop(machine, vault)
        self.other.push()
        self.stop("here", self.vault)
        self.listed.base = {path.relative_to(self.vault).as_posix(): path.read_bytes() for path in _ours(self.vault)}
        changed = [path for path, text in world.content().items() if self.listed.base.get(path) != text.encode()]
        self.told([Fault(0, "untouched", f"{path} isn't what it was before the first call", "vault", (path,)) for path in changed], 0)
        for path, raw in sorted(self.listed.base.items()):
            for line in raw.decode("utf-8").split("\n") if "/work-" in path else ():
                if found := WORD.search(line):
                    self.rows.append(Thing(0, "row", found[0], [(path, line)]))
        random.Random("rows").shuffle(self.rows)
        self.listed.things += self.rows
        self.doctor = {account: self.doctors_word(account) for account in (False, True)}
        if known := doctors_faults({"checks": []}, {"checks": [check for said in self.doctor.values() for check in said["checks"]]}):
            print("before the first call, and not told again: " + "; ".join(fault.says[:150] for fault in known), flush=True)
        self.ready = time.monotonic()
        server = self.serve(False)
        if not self.family.running():
            raise SystemExit("a program that was started isn't found by the word in its environment, so nothing could be ended safely")
        self.family.end(server)

    def command(self, *argv: str, machine: str = "here", account: bool = False) -> str:
        return self.make(Play(Call(0, argv[0], (), None, 0, 1, False, ""), argv, account=account), machine=machine).said

    def stop(self, machine: str, vault: Path) -> str:
        play = self.hook(Call(0, "Stop", (), None, 0, 1, False, ""), "stop", "Stop", vault)
        return self.make(play, machine=machine).said

    def doctors_word(self, account: bool) -> dict[str, Any]:
        said = self.command("doctor", "--json", *(("--scope", "acme") if account else ()))
        try:
            return json.loads(said[said.index("{"):])
        except ValueError:
            return {"checks": [{"id": "doctor", "status": "fail", "subject": None, "detail": said[-300:]}]}

    def play_first(self, call: Call) -> None:
        self.before(call)
        if play := self.play_of(call):
            outcome = self.make(play)
            self.times.first(call.kind, max(0.0, self.last_change() - outcome.called_at), outcome.after)
            self.after(play, outcome, None, None)
            play.ended()

    def last_change(self) -> float:
        newest = 0.0
        for top in (self.vault, self.world.remote, self.home):
            for folder, _, names in os.walk(top):
                for path in (folder, *(os.path.join(folder, name) for name in names)):
                    with contextlib.suppress(OSError):
                        there = os.lstat(path)
                        newest = max(newest, there.st_mtime if sys.platform == "win32" else there.st_ctime)
        return newest

    def before(self, call: Call) -> None:
        self.other.finish()
        if call.other == "before":
            self.other.writes(call, call.words[1])
            self.other.push()

    def play(self, call: Call) -> None:
        self.before(call)
        play = self.play_of(call)
        if play is None:
            self.void += 1
            self.write_down(call, {"void": True})
            return
        kill_after = call.instant * LATER * self.times.usual_end(call.kind)
        outcome = self.make(play, kill_after, call.alone)
        met = self.times.killed(call.kind, outcome.after)
        self.after(play, outcome, kill_after, met)

    def after(self, play: Play, outcome: Outcome, kill_after: float | None, met: bool | None) -> None:
        (play.done if outcome.is_done else play.killed)()
        call = play.call
        self.write_down(call, {"kill_after": kill_after, "after": round(outcome.after, 4), "done": outcome.is_done, "met": met, "said": outcome.said[-300:]})
        if outcome.is_refused:
            self.insist(play)

    def insist(self, play: Play) -> None:
        """A call that was refused is made again, as the answer says ("Try again"), once all is quiet: a real holder has
        ended by then, and the lock of one that was killed is taken over within half a minute. Only what still refuses
        is a fault."""
        number, began = play.call.number, time.monotonic()
        while True:
            if not self.family.wait(None, LIMIT):
                raise Hung(f"what the call before {number} left went on for {LIMIT:.0f} seconds")
            outcome = self.make(play)
            if outcome.is_done:
                self.looked_at["refused calls that went through when made again"] += 1
                self.longest_refusal = max(self.longest_refusal, time.monotonic() - began)
                play.done()
                return
            if not re.search(r"(?i)try again|log\.lock held", outcome.said) or time.monotonic() > began + self.patience:
                break
            time.sleep(0.5)
        self.told([Fault(number, "refused", f"{play.call.kind}, and nothing that could hold it runs: {outcome.said[-300:]!r}")], number)
        for lock in (self.vault / ".erudition").glob("*.lock"):
            lock.unlink()  # by hand, or the same would be told of each call that follows

    def write_down(self, call: Call, more: dict[str, Any]) -> None:
        self.log.write(json.dumps({"number": call.number, "kind": call.kind, "words": call.words, "target": call.target, "alone": call.alone, "other": call.other, **more}, ensure_ascii=False) + "\n")
        self.log.flush()

    # - the look

    def look(self, number: int, is_last: bool = False, before: Sequence[Fault] = ()) -> None:
        """`before`: what a call saw wrong that was to build on it."""
        self.other.finish()
        if not self.family.wait(None, LIMIT):
            self.told([Fault(number, "hung", f"something that was started went on for {LIMIT:.0f} seconds")], number)
        wrong = {fault.says: fault for fault in (*before, *self.wrongs(*self.listed.drafts), *self.wrong_pin()) if not self.listed.written_off.intersection(fault.of)}
        told = len(self.faults)
        self.other.push()
        for thing, arguments in self.again:
            once_more = Play(Call(thing.play, "memory", (thing.word,), None, 0, 1, False, ""), tool="save_memory", arguments=arguments,
                        good=SAVED, done=functools.partial(setattr, thing, "need", "once"))
            self.after(once_more, self.make(once_more), None, None)
            self.looked_at["memories saved again"] += 1
        self.again = []
        is_fresh = is_last or (number // self.every) % 2 == 0
        if is_fresh:
            word = self.look_words.one()
            play = self.play_of(Call(number, "log line", (word, word), None, 0, 1, False, ""))
            assert play
            self.after(play, self.make(play), None, None)
            self.renew(number)
        self.let_nameless_locks_age()
        for lock in locks(self.vault):  # eleven minutes pass for it: no git runs here that could own it
            os.utime(lock, (time.time() - 11 * 60,) * 2)
        if not is_fresh:
            self.leave_a_push()
        self.log.write(json.dumps({"look_after": number, "stop_said": self.stop("here", self.vault)[-500:]}, ensure_ascii=False) + "\n")
        is_level, at_the_stop = is_fresh, len(self.faults)
        faults = self.eyes("here", is_level)
        if blocked := [fault for fault in faults if fault.point in ("git", "lock")]:
            self.told(blocked, number)  # the others may only follow from it, and are told after it is mended
            self.mend()
            is_level, stay = True, self.eyes("here", True)
            if gone := {fault.says for fault in faults} - {fault.says for fault in (*blocked, *stay)}:
                self.looked_at["things that only a lock or an open merge made look wrong"] += len(gone)
                self.log.write(json.dumps({"look_after": number, "gone_once_mended": sorted(gone)}, ensure_ascii=False) + "\n")
            faults = stay
        self.told(faults, number)
        self.settle()  # before the other clone is looked at, so that it can't disagree about what nobody answered for
        word = self.look_words.one()
        thing = Thing(number, "note of the other machine", word, [(f"Notes/Other/{word}.md", f"# At a look {word}")])
        write(self.other.vault / thing.parts[0][0], thing.parts[0][1] + "\n")
        self.listed.things.append(thing)
        self.stop("other", self.other.vault)
        self.told(self.eyes("other", True), number)
        thing.on_its_way = True
        if len(self.faults) == at_the_stop:  # else it would only follow
            self.told(apart(self.vault, self.other.vault, self.listed, self.world.env("here")), number)
        for account in (False, True):
            word_of = self.doctors_word(account)
            self.told(doctors_faults(self.doctor[account], word_of), number)
            self.doctor[account] = {"checks": [*self.doctor[account]["checks"], *word_of["checks"]]}
            self.looked_at["checks of doctor's"] += len(word_of["checks"])
        named = {word for fault in self.faults[told:] for word in fault.of}
        if right := [says for says, fault in wrong.items() if not named.intersection(fault.of)]:
            self.looked_at["things that were wrong before a look and right after it"] += len(right)
            self.log.write(json.dumps({"look_after": number, "right_after_a_look": right}, ensure_ascii=False) + "\n")
        self.log.flush()
        self.last_look = number

    def leave_a_push(self) -> None:
        """A commit by plain git of what the calls left, as when a kill came between a Stop's commit and its push. What a
        killed git has left open stays for the Stop to see to, and so does a file that nobody knows."""
        env, mark = self.world.env("here"), self.vault / ".git"
        if locks(self.vault) or any((mark / name).exists() for name in OPEN):
            return
        known = {*self.listed.base, *(path for thing in self.listed.things for path, _ in thing.parts), self.listed.daily, PINS}
        with contextlib.suppress(GitFailed):
            changed = git(self.vault, "-c", "core.quotePath=false", "status", "--porcelain", "-uall", "--no-renames", env=env).splitlines()
            if paths := [path for line in changed if (path := line[3:].strip('"')) in known]:
                git(self.vault, "add", "--", *paths, env=env)
                git(self.vault, "commit", "-q", "-m", "not pushed yet", "--", *paths, env=env)  # not what a killed Stop had staged
                self.looked_at["commits that only waited for their push"] += 1

    def renew(self, number: int) -> None:
        """The session of a draft that waits goes on, and its digest runs to its end, whatever the kills have left."""
        waiting = [(target, draft) for target, draft in self.drafts.items() if draft.state == "waiting" and not self.listed.written_off.intersection(draft.words()) and not self.wrongs(draft)]
        if waiting:
            target, draft = waiting[-1]
            word = self.look_words.one()
            call = Call(number, "digest", (word, word), target, 0, 1, False, "")
            play = self._digest(call, self._goes_on(call))
            self.after(play, self.make(play), None, None)
            self.looked_at["drafts renewed at a look"] += 1

    def let_nameless_locks_age(self) -> None:
        """Not the digest's: that one holds up the next ten minutes, and a call that it refuses tells of it."""
        for name in ("log.lock", "sync.lock", "catch-up.lock"):
            lock = self.vault / ".erudition" / name
            if lock.exists() and not lock.read_bytes():
                self.looked_at["waits for a writer's lock without a name"] += 1
                time.sleep(max(0.0, lock.stat().st_mtime + NAMELESS - time.time()))

    def last_words(self, number: int) -> None:
        """A start, a digest and a Stop to their ends: they harm nothing, and no lock of the program's own may be left."""
        nobody = Call(number, "session's start", (), None, 0, 1, False, "")
        self.make(self.hook(nobody, "session-start", "SessionStart", self.vault))
        self.command("digest", "--backfill")
        self.look(number, is_last=True)
        self.told(own_locks(self.vault), number)

    look_words = Words(random.Random("looks"), "l")

    def eyes(self, machine: str, is_level: bool) -> list[Fault]:
        """`is_level`: this clone's Stop had something to commit, so it has pulled all that the other one pushed."""
        vault = self.world.vaults[machine]
        on_their_way = [thing for thing in self.listed.things if thing.on_its_way]
        for thing in on_their_way:
            thing.on_its_way = not is_level
        env = self.world.env(machine)
        try:
            faults = look(vault, self.listed, env)
            # asked of the remote, which says nothing of a commit that it doesn't have
            if not faults and git(self.world.remote, "rev-list", "--count", f"main..{git(vault, 'rev-parse', 'HEAD', env=env).strip()}", env=env, check=False).strip() != "0":
                faults = [Fault(0, "git", "the newest commit wasn't pushed", vault.name)]
        except GitFailed as exc:
            faults = [Fault(0, "git", f"git can't look at it: {exc}", vault.name)]
        for thing in on_their_way:
            thing.on_its_way = machine == "other" or not is_level
        self.looked_at["files"] += len(self.listed.base)
        self.looked_at["things"] += len(self.listed.things) + len(self.listed.drafts)
        self.looked_at["clones"] += 1
        return faults

    def mend(self) -> None:
        """What a person would do by hand, so that one fault doesn't hide those after it."""
        env = self.world.env("here")
        for lock in locks(self.vault):
            lock.unlink()
        if (self.vault / ".git" / "MERGE_HEAD").exists():
            git(self.vault, "merge", "--abort", env=env, check=False)
        self.stop("here", self.vault)
        try:
            git(self.vault, "add", "-A", env=env)
            if git(self.vault, "status", "--porcelain", env=env):
                git(self.vault, "commit", "-q", "-m", "by hand", env=env)
            self.other.clear_the_remote()
            git(self.vault, "pull", "-q", "--no-rebase", "--no-edit", env=env)
            git(self.vault, "push", "-q", env=env)
        except GitFailed as exc:
            raise Hung(f"the vault can't be mended: {exc}") from exc

    def told(self, faults: Sequence[Fault], number: int) -> None:
        for fault in faults:
            self._say(fault, number)
            self.listed.written_off.update(fault.of)
        if faults:
            self.keep(number)

    def _say(self, fault: Fault, number: int) -> None:
        self.faults.append(fault)
        print(f"FAULT {fault.point} [{fault.clone or 'here'}] play {fault.play}, seen after {number} (looked before after {self.last_look}): {fault.says}", flush=True)

    def keep(self, number: int) -> None:
        """What the vault looked like, for whoever judges the fault."""
        folder = self.world.root / "faults" / f"after-{number}"
        for machine, vault in self.world.vaults.items():
            place = folder / machine
            if place.exists():
                continue
            place.mkdir(parents=True)
            for path in (self.listed.daily, "Memory/MEMORY.md", PINS, ".erudition/digest-state.json", ".erudition/sync.json", ".erudition/verdicts.jsonl", ".erudition/digest.log"):
                if (vault / path).is_file():
                    shutil.copy2(vault / path, place / Path(path).name)
            env = self.world.env(machine)
            write(place / "git.txt", "\n".join([*(f"{lock.relative_to(vault)}: {lock.stat().st_size} bytes" for lock in (*locks(vault), *(vault / ".erudition").glob("*.lock*"))), git(vault, "status", "--short", env=env, check=False), git(vault, "log", "--stat", "--format=%h %ad %p %s", "--date=iso", "-60", env=env, check=False)]))

    def settle(self) -> None:
        """What was seen once has to stay, and what wasn't there can't come any more: nothing that could write it runs."""
        seen = Seen(self.vault, self.listed)
        for thing in self.listed.things:
            if thing.need == "maybe" and thing.word not in self.listed.written_off:
                thing.need = "once" if seen.thing(thing) == "present" else "never"
        for draft in self.listed.drafts:
            waiting = seen.drafts(draft)[0]
            if draft.state in ("maybe", "waiting") and len(waiting) == 1 and waiting[0] in draft.may_wait_as():
                draft.state, draft.text = "waiting", waiting[0]
        self.listed.pins = {self.pinned()} & self.listed.pins or self.listed.pins

    def report(self, number: int) -> int:
        times = self.times
        print(f"\nseed {self.seed}: {sum(times.kills.values())} kills in {(time.monotonic() - self.began) / 60:.1f} minutes, {sum(times.met.values())} came while something was still to be written, {self.void} calls had nothing to work on")
        for kind in KINDS:
            if times.ends.get(kind):
                share = f"{100 * times.met[kind] / times.kills[kind]:3.0f} %" if times.kills[kind] else "  –  "
                print(f"  {kind:26} {times.kills[kind]:4} kills, {share} with something still to write; to its end {1000 * times.usual_end(kind):5.0f} ms, its last change after {1000 * statistics.median(times.last_changes[kind]):5.0f} ms")
        print("looked at: " + ", ".join(f"{count} {what}" for what, count in self.looked_at.items()))
        if self.longest_refusal:
            print(f"the longest time for which a call was refused, and then went through: {self.longest_refusal:.1f} seconds")
        for fault in self.faults:
            print(f"FAULT {fault.point} [{fault.clone or 'here'}] play {fault.play}: {fault.says}")
        if self.faults:
            again = f"--seed {self.seed} --kills {sum(times.kills.values())} --first {self.first_times} --every {self.every}{' --same-day' if self.other.same_day else ''}"
            print(f"{len(self.faults)} faults. To play them again: {again}; each call is in {self.world.root / 'plays.jsonl'}, what was found in {self.world.root / 'faults'}")
        else:
            print("no fault")
        return 1 if self.faults else 0


def installed(world: World, wheel: Path) -> Path:
    """The wheel in a folder of its own, with what it needs from PyPI."""
    env = world.env()
    places = world.program / ("Scripts" if sys.platform == "win32" else "bin")
    for argv in ([sys.executable, "-m", "venv", str(world.program)], [str(places / "python"), "-m", "pip", "install", "-q", "--disable-pip-version-check", str(wheel.resolve())]):
        done = subprocess.run(argv, env=env, cwd=world.tmp, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=900, check=False)
        if done.returncode:
            raise SystemExit(f"{wheel.name} can't be installed: {(done.stderr or done.stdout)[-1000:]}")
    return places / ("erudition.exe" if sys.platform == "win32" else "erudition")


def _stopped(number: int, frame: object) -> None:
    raise KeyboardInterrupt


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0], formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--program", type=Path, help="an installed erudition")
    which.add_argument("--wheel", type=Path, help="a wheel, which is installed into the run's own folder")
    parser.add_argument("--kills", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=None, help="without one it takes one and prints it")
    parser.add_argument("--every", type=int, default=LOOK_EVERY, help="look after so many kills")
    parser.add_argument("--first", type=int, default=FIRST_TIMES, help="how often each kind runs to its end before the first kill")
    parser.add_argument("--same-day", action="store_true", help="the other machine writes into today's Daily too, which has to be merged then")
    parser.add_argument("--folder", type=Path, default=None, help="a new folder for all that it makes; else one in the home folder")
    parser.add_argument("--calls", action="store_true", help="print the calls of this seed and start nothing")
    args = parser.parse_args()
    seed = secrets.randbelow(10**6) if args.seed is None else args.seed
    if args.calls:
        for call in itertools.islice(calls(seed), args.kills):
            print(call)
        return 0
    world = World(args.folder or Path.home() / "erudition-random-kills" / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{seed}")
    if any(world.root.is_relative_to(Path(place).resolve()) for place in {tempfile.gettempdir(), "/tmp", "/private/tmp"} if sys.platform != "win32"):
        raise SystemExit(f"{world.root} lies in the system's temp folder, which macOS empties at night")
    print(f"seed {seed}, in {world.root}", flush=True)
    world.make()
    for name in (signal.SIGTERM, *([signal.SIGHUP] if sys.platform != "win32" else [])):
        signal.signal(name, _stopped)
    program = installed(world, args.wheel) if args.wheel else Path(os.path.abspath(args.program.expanduser()))
    run = Run(world, [str(program)], seed, args.kills, args.every, args.first, args.same_day)
    print(f"{run.command('--version').strip()} at {program}", flush=True)
    try:
        return run.go()
    except KeyboardInterrupt:
        run.family.end_all()
        print("stopped by hand; nothing that it started runs any more")
        return 2


if __name__ == "__main__":
    sys.exit(main())
