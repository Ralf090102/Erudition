"""Which memories nearly repeat each other and which no session opened, for a
person to tidy (v21/15). No HTTP here."""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import math
import re
import sys
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from stat import S_ISREG
from typing import Any

from erudition import access, changes, lint, logline, memories, sessions, threadpage
from erudition.access import AccountView
from erudition.bootstrap import _remove_link
from erudition.config import EruditionConfig
from erudition.dailynote import WORKDIR, _retrying, write_atomic
from erudition.interface import Interface
from erudition.manifest import folded
from erudition.vaultscan import Stamp

File = tuple[str, str]
"""A Markdown file a session opened: its name, folded, and its path as the
session named it."""

ALIKE = 60
FEW_WORDS = 12
DAYS = 60
WAIT = 0.5
ROUND = 60.0
READ_ON = 8
TRIES = 3
KEPT = "memory-keep"
KEEP = dt.timedelta(days=180)
_KEPT_FILE = re.compile(r"([0-9a-f]{16}|[0-9a-f]{32})\.json")
_DAY = 86400
_USED = dt.timedelta(days=DAYS)
_AHEAD = dt.timedelta(minutes=1)
_WORD = re.compile(r"[^\W_]\w*(?:'[^\W_]\w*)*")
_UNSEEN = dict.fromkeys(map(ord, "\u00ad\u200c\u200d\u2060"))
"""The signs that join or part letters inside a word and are never seen."""


def _plain(text: str) -> str:
    """`text` in one Unicode form and one case."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", text).casefold()).translate(_UNSEEN)


def _words(text: str) -> list[str]:
    """Its words. A mark (a vowel sign, a point, an accent; category M)
    belongs to the word it stands in, and is none by itself."""
    plain = _plain(text).replace("’", "'").replace("_", " ")
    marks = {ord(char): "_" for char in set(plain) if unicodedata.category(char).startswith("M")}
    if not marks:
        return _WORD.findall(plain)
    return [plain[word.start():word.end()] for word in _WORD.finditer(plain.translate(marks))]


def _same_title(title: str) -> str:
    """What two titles share that read the same on the page."""
    return " ".join(re.split(r"[\s_-]+", _plain(title))).strip() or title


def _runs(text: str) -> frozenset[int]:
    """The runs of three words of a memory's text, each by its hash; none for
    a text of so few words that its title alone counts."""
    begins = lint.parse_frontmatter(text.removeprefix("\ufeff"))[1]
    words = _words("\n".join(text.split("\n")[begins:]))
    return frozenset(map(hash, zip(words, words[1:], words[2:], strict=False))) if len(words) >= FEW_WORDS else frozenset()


class _Together:
    """Numbers joined into groups."""

    def __init__(self, count: int):
        self.leads = list(range(count))

    def lead(self, one: int) -> int:
        while self.leads[one] != one:
            self.leads[one] = one = self.leads[self.leads[one]]
        return one

    def join(self, one: int, other: int) -> None:
        self.leads[self.lead(one)] = self.lead(other)

    def groups(self) -> list[list[int]]:
        found = defaultdict[int, list[int]](list)
        for one in range(len(self.leads)):
            found[self.lead(one)].append(one)
        return [group for group in found.values() if len(group) > 1]


def _alike(texts: Sequence[frozenset[int]], together: _Together) -> None:
    """Join the texts that have `ALIKE` percent of their runs in common.

    Not every pair is compared. Of two such texts of n runs and more, all but
    `ALIKE` percent of the n, plus one, can't be missing from the other: so
    they share one of that many of their rarest runs, and only the texts met
    there are compared. A run is a bit, the most frequent the lowest, and one
    that a single text has is none."""
    times = Counter(run for runs in texts for run in runs)
    bit = {run: at for at, (run, count) in enumerate(times.most_common()) if count > 1}
    bits, met = [0] * len(texts), defaultdict[int, list[int]](list)
    for one in sorted((at for at, runs in enumerate(texts) if runs), key=lambda at: len(texts[at])):
        size, shared = len(texts[one]), sorted((bit[run] for run in texts[one] if run in bit), reverse=True)
        rarest = shared[:max(len(shared) - (ALIKE * size + 99) // 100 + 1, 0)]
        if not rarest:
            continue
        held = bytearray(shared[0] // 8 + 1)
        for at in shared:
            held[at // 8] |= 1 << at % 8
        bits[one] = int.from_bytes(held, "little")
        for other in set[int]().union(*(met[at] for at in rarest)):
            both = (bits[one] & bits[other]).bit_count()
            if both * 100 >= ALIKE * (size + len(texts[other]) - both):
                together.join(one, other)
        for at in rarest:
            met[at].append(one)


def repeating(held: Sequence[memories.Held]) -> list[list[str]]:
    """The ids of the memories that nearly repeat each other, in groups, in
    the order of their titles."""
    held = sorted(held, key=lambda one: (one.title.casefold(), one.id))
    together, titled = _Together(len(held)), dict[str, int]()
    for at, one in enumerate(held):
        together.join(at, titled.setdefault(_same_title(one.title), at))
    _alike([_runs(one.text) for one in held], together)
    return [[held[at].id for at in group] for group in together.groups()]


def _turns_old(one: memories.Held) -> dt.datetime:
    """When the memory is `DAYS` days old, by its `created` (a day alone is
    over when it ends), or by its file's time without a readable one."""
    said = str(lint.parse_frontmatter(one.text.removeprefix("\ufeff"))[0].get("created"))
    with contextlib.suppress(ValueError, OverflowError, OSError):
        made = dt.datetime.combine(dt.date.fromisoformat(said), dt.time.max) if len(said) == 10 else dt.datetime.fromisoformat(said)
        return (made if made.tzinfo else made.astimezone()) + _USED
    return dt.datetime.fromisoformat(one.modified) + _USED


def _lies(one: memories.Held, sources: changes.Sources) -> str:
    return folded(str(Path(sources.place(one.place.folder)) / one.name))


class _Lying:
    """Where the memories of one viewer lie, to know each by the path a
    session named. A copy that the mirror made counts for the vault's."""

    def __init__(self, vault: Path, held: Sequence[memories.Held], copies: Iterable[tuple[Path, str]], sources: changes.Sources):
        self.vault, self.sources, self.named = vault, sources, defaultdict[str, list[tuple[str, str]]](list)
        in_vault = {folded(one.name): one.id for one in held if one.place.rel is not None}
        for folder, name, id in (*((one.place.folder, one.name, one.id) for one in held),
                                 *((folder, name, in_vault[folded(name)]) for folder, name in copies if folded(name) in in_vault)):
            self.named[folded(name)].append((folded(sources.place(folder)), id))

    def opened(self, files: Iterable[File]) -> set[str]:
        return {id for name, path in files if name in self.named
                for lies, folder in [(self.named[name], self._folder(path))] for place, id in lies if place == folder}

    def _folder(self, path: str) -> str:
        """The folder of a file a session named: from Erudition's own tools
        the path is one in the vault."""
        rel = None if sessions._pure(path).is_absolute() else access.normalise(path)
        return folded(self.sources.place((self.vault / rel if rel else Path(path)).parent))


@dataclass(frozen=True)
class _Transcript:
    """A session's file as it is now, `path` with links followed."""

    provider: sessions.Provider
    listed_as: Path
    path: Path
    stamp: Stamp


@dataclass(frozen=True)
class _Kept:
    """What a session had opened when its transcript was read in round `turn`
    and had this `stamp`. None: it couldn't be read, `failed` times by now,
    and `opened` is what was known before."""

    stamp: Stamp | None
    turn: int
    opened: frozenset[File] = frozenset()
    failed: int = 0


@dataclass(frozen=True)
class _Known:
    """What some transcripts say: the files `opened` in them; those still to
    be read; and those of which another state than the present one is known."""

    opened: set[File]
    missing: list[_Transcript]
    passing: list[_Transcript]


class _Sessions:
    """Which Markdown files each session opened, kept as long as the page's
    process runs. One thread beside the server reads the transcripts, each
    only when it changed, and the `READ_ON` written last on from where it
    ended."""

    def __init__(self) -> None:
        self.kept: dict[Path, _Kept] = {}
        self.queue: dict[Path, _Transcript] = {}
        self.news = threading.Condition()
        self.worker: threading.Thread | None = None
        self.stopped = False
        self.turn = 0
        self.rounds: dict[str, tuple[int, float]] = {}
        self.listed: dict[str, set[Path]] = {}
        self.readers: dict[tuple[Path, Path], tuple[int, sessions.Reader]] = {}

    def stop(self) -> None:
        with self.news:
            self.stopped = True
            self.news.notify_all()

    def round(self, viewer: str) -> int:
        """The round this question of the viewer belongs to. The questions of
        one round are the page asking again until the answer is ready: what
        was read in it isn't read again, or a session that goes on would
        never let it be."""
        now = time.monotonic()
        with self.news:
            turn, asked_at = self.rounds.get(viewer, (0, float("-inf")))
            if now - asked_at > ROUND:
                turn = self.turn = self.turn + 1
            self.rounds[viewer] = turn, now
            return turn

    def answered(self, viewer: str) -> None:
        with self.news:
            self.rounds.pop(viewer, None)

    def of(self, viewer: str, written: Iterable[_Transcript]) -> None:
        """These are the viewer's sessions now. What was read of one that is
        nobody's any longer is forgotten."""
        with self.news:
            self.listed[viewer] = {transcript.path for transcript in written}
            held = set[Path]().union(*self.listed.values())
            self.kept = {path: kept for path, kept in self.kept.items() if path in held}
            self.readers = {name: reader for name, reader in self.readers.items() if name[0] in held}

    def known(self, written: Iterable[_Transcript], since: int) -> _Known:
        found = _Known(set(), [], [])
        for transcript in written:
            kept = self.kept.get(transcript.path)
            if kept is None or not (kept.stamp == transcript.stamp or kept.turn >= since and (kept.stamp or kept.failed >= TRIES)):
                found.missing.append(transcript)
            elif kept.stamp != transcript.stamp:
                found.passing.append(transcript)
            found.opened.update(kept.opened if kept else ())
        return found

    def read(self, wanted: Sequence[_Transcript], until: float) -> bool:
        """Have the thread read these first, so that nobody waits for all
        that another viewer's question has it read. Whether it was done by
        `until`."""
        with self.news:
            if self.stopped:
                return False
            asked = {transcript.path: transcript for transcript in wanted}
            self.queue = {**asked, **{path: other for path, other in self.queue.items() if path not in asked}}
            if self.worker is None or not self.worker.is_alive():
                worker = threading.Thread(target=self._run, name="memory-tidy", daemon=True)
                worker.start()
                self.worker = worker
            self.news.notify_all()
            return self.news.wait_for(lambda: self.stopped or not asked.keys() & self.queue.keys(),
                                      max(until - time.monotonic(), 0)) and not self.stopped

    def _run(self) -> None:
        while True:
            with self.news:
                self.news.wait_for(lambda: self.stopped or self.queue)
                if self.stopped:
                    return
                path, transcript = next(iter(self.queue.items()))
                turn = self.turn
            kept = self._look(transcript, turn)
            with self.news:
                self.kept[path] = kept
                del self.queue[path]
                self.news.notify_all()

    def _look(self, transcript: _Transcript, turn: int) -> _Kept:
        """Whatever a reader raises, even what ends a thread: with the thread
        gone nobody would get an answer any more."""
        before = self.kept.get(transcript.path) or _Kept(None, turn)
        try:
            record = self._record(transcript)
            return _Kept(transcript.stamp, turn, frozenset((folded(name), path) for path in record.reads
                                                           for name in [sessions._pure(path).name] if name.lower().endswith(".md")))
        except BaseException as exc:  # noqa: BLE001
            failed = before.failed + 1 if before.stamp is None else 1
            if failed == TRIES:
                with contextlib.suppress(OSError, ValueError):
                    print(f"erudition ui: a session couldn't be read for the memories it opened ({type(exc).__name__}); it isn't counted.",
                          file=sys.stderr, flush=True)
            return _Kept(None, turn, before.opened, failed)

    def _record(self, transcript: _Transcript) -> sessions.Record:
        """All the session holds. A reader says of a file it can't open what
        it knew before, so the file is opened here before and after."""
        name = transcript.path, transcript.listed_as
        with self.news:
            kept = self.readers.pop(name, None)
        session = kept[1] if kept else transcript.provider.open(transcript.listed_as)
        transcript.listed_as.open("rb").close()
        record = session.read()
        transcript.listed_as.open("rb").close()
        with self.news:
            self.readers[name] = transcript.stamp.mtime, session
            while len(self.readers) > READ_ON:
                del self.readers[min(self.readers, key=lambda one: self.readers[one][0])]
        return record


def _transcripts(provider: sessions.Provider, folder: Path) -> tuple[Path, ...]:
    return tuple(provider.transcripts(folder))


def _written(folders: Iterable[Path], sources: changes.Sources) -> tuple[list[_Transcript], int]:
    """The transcripts of the last `DAYS` days in these accounts' folders,
    the newest first, and for how many days back, `DAYS` at most, each of
    the accounts has sessions: none is counted that a link leads out to."""
    found, now, begins = dict[Path, _Transcript](), sources.now.timestamp(), list[float]()

    def transcript(provider: sessions.Provider, path: Path, folder: Path) -> _Transcript | None:
        stamp = sources.stamp(path)
        if stamp is None or not S_ISREG(stamp.kind) or not sources.parts.once(
                ("inside", path, folder), (stamp.place, sources.place(folder)), partial(access.inside, path, folder)):
            return None
        return _Transcript(provider, path, Path(stamp.place), stamp)

    for name, provider in sessions.PROVIDERS.items():
        for folder in folders:
            listed = sources.value(("transcripts", name, folder), partial(_transcripts, provider, folder))
            if oldest := next(filter(None, (transcript(provider, path, folder) for path in reversed(listed))), None):
                begins.append(oldest.stamp.mtime / 1e9)
            for one in (transcript(provider, path, folder) for path in listed):
                leaves = one.stamp.mtime / 1e9 + DAYS * _DAY if one else math.inf
                if leaves <= now:
                    break
                if one:
                    found.setdefault(one.path, one)
                    sources.changes_at(_moment(leaves))
    days = min(max(int((now - max(begins)) // _DAY), 0), DAYS) if begins else 0
    if begins and days < DAYS:
        sources.changes_at(_moment(max(begins) + (days + 1) * _DAY))
    return sorted(found.values(), key=lambda one: one.stamp, reverse=True), days


def _moment(seconds: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(math.ceil(seconds), dt.timezone.utc)


def group_id(ids: Iterable[str]) -> str:
    return hashlib.sha256("".join(sorted(ids)).encode()).hexdigest()[:16]


def _texts(held: Iterable[memories.Held], groups: Iterable[Sequence[str]]) -> dict[str, str]:
    """What each memory and each group says now, by its id: another when a
    text in it changed."""
    texts = {one.id: one.version for one in held}
    return texts | {group_id(group): memories.digest(" ".join(f"{id} {texts[id]}" for id in sorted(group)).encode()) for group in groups}


@dataclass(frozen=True)
class _Keep:
    """What a file in the viewer's folder keeps out of its list: the memory
    or group while it says `text`, "" for a broken file, for `KEEP` from `at`
    on."""

    text: str
    at: dt.datetime

    @classmethod
    def read(cls, path: Path, modified: float, now: dt.datetime) -> _Keep:
        """A broken file ends as if it had been written whole. One that
        can't be read keeps nothing, and isn't over."""
        with contextlib.suppress(ValueError, TypeError, KeyError, OverflowError, RecursionError):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except OSError:
                return cls("", now)
            at = dt.datetime.fromisoformat(record["at"])
            if (record["schema"], record["id"]) == (1, path.stem) and isinstance(record["text"], str) and at.tzinfo:
                return cls(record["text"], at)
        return cls("", dt.datetime.fromtimestamp(modified, dt.timezone.utc))


def _is_link(path: Path) -> bool:
    return path.is_symlink() or lint.is_junction(str(path))


class Tidying:
    """The memories of each viewer to tidy. A question that finds more
    sessions to read than `WAIT` seconds take answers `reading`, with the
    groups. `documents` keeps the answers, with the page's documents when the
    server gives its own."""

    def __init__(self, config: EruditionConfig, documents: changes.Documents | None = None):
        self.config, self.vault = config, Path(config.vault_path)
        self.documents = documents or changes.Documents(config.vault_path, config.manifest_path)
        self.sessions = _Sessions()

    def document(self, view: AccountView | None) -> dict[str, Any]:
        """`same`: the ids of the memories that nearly repeat each other, in
        groups; `unopened`: those older than `DAYS` days that no session of
        the viewer's accounts opened in them; `days`: for how many, `DAYS` at
        most, there are sessions here; `kept`: how many memories and groups
        the viewer keeps out of the two."""
        document = self._ask(view)
        if document.beside["over"] or document.beside["ahead"]:
            with contextlib.suppress(OSError), self._alone(view, 0.5):
                beside, mine = self._ask(view).beside, self._mine(view)
                for id in beside["over"] & mine.keys():
                    _remove(mine[id])
                for id in beside["ahead"].keys() & mine.keys():
                    self._write(mine[id], beside["ahead"][id])
        return document.content

    def keep(self, view: AccountView | None, id: str, keep: bool) -> dict[str, Any]:
        """Keep the memory or group out of the viewer's list for `KEEP` or
        until its text changes, or no longer. Raises `memories.NoMemory` for
        one the viewer hasn't got."""
        with self._alone(view):
            text = self._ask(view).beside["texts"].get(id)
            if text is None:
                raise memories.NoMemory
            if keep:
                path = self._kept(view) / f"{id}.json"
                for link in filter(_is_link, (path.parent.parent, path.parent, path)):
                    _remove_link(link)
                self._write(path, text)
            elif mine := self._mine(view).get(id):
                _remove(mine)
        return self.document(view)

    def bring_back(self, view: AccountView | None) -> dict[str, Any]:
        """Keep nothing out of the viewer's list any longer."""
        with self._alone(view):
            for path in self._mine(view).values():
                _remove(path)
        return self.document(view)

    def stop(self) -> None:
        """Read no further transcript: the server is ending."""
        self.sessions.stop()

    def _kept(self, view: AccountView | None) -> Path:
        return self.vault / WORKDIR / KEPT / _viewer(view)

    def _mine(self, view: AccountView | None) -> dict[str, Path]:
        """The viewer's kept files as they lie there now, by id: none that is
        a link, or that one leads to."""
        folder = self._kept(view)
        if _is_link(folder.parent) or _is_link(folder):
            return {}
        return {path.stem: path for path in folder.glob("*.json")
                if _KEPT_FILE.fullmatch(path.name) and not _is_link(path) and path.is_file()}

    def _write(self, path: Path, text: str) -> None:
        at = dt.datetime.now(dt.timezone.utc).isoformat()
        write_atomic(self.vault, path, json.dumps({"schema": 1, "id": path.stem, "text": text, "at": at}) + "\n")

    def _alone(self, view: AccountView | None, wait: float | None = None) -> contextlib.AbstractContextManager[None]:
        """What the viewer keeps is changed by one at a time."""
        return logline.file_lock(self.vault / WORKDIR / f"{KEPT}-{_viewer(view)}.lock", wait)

    def _ask(self, view: AccountView | None) -> changes.Document:
        return self.documents.ask(_viewer(view), "memory-tidy", view.table if view else None, partial(self._answer, view))

    def _answer(self, view: AccountView | None, sources: changes.Sources) -> dict[str, Any]:
        view, lock = view and replace(view, scan=sources.scan), sources.lock
        folders = sources.value("config folders", lambda: threadpage.config_dirs(self.vault, view, lock))
        found = memories.Memories(self.config, folders, view, sources=sources)
        held = list(found.held())
        same = sources.parts.once("same", frozenset((one.id, one.version) for one in held), partial(repeating, held))
        texts = _texts(held, same)
        kept = self._keeps(view, texts, sources)
        written, days = _written(folders.values(), sources)
        given = self._given(sources)
        old = [one.id for one in held if self._is_old(one, sources) and _lies(one, sources) not in given] if days == DAYS else []
        lying = _Lying(self.vault, held, found.copies(), sources)
        unopened = self._unopened([id for id in old if id not in kept], lying, written, _viewer(view), sources)
        sources.beside["texts"] = texts
        return {"state": "reading" if unopened is None else "ready", "same": [group for group in same if group_id(group) not in kept],
                "unopened": unopened or [], "days": days, "kept": len(kept)}

    def _given(self, sources: changes.Sources) -> set[str]:
        """Where the notes lie that Erudition gives every session at its
        start (`hook_start`): no transcript says that one was opened."""
        try:
            interface = sources.scan.setup.declared.interface if sources.scan else None
        except Exception as exc:  # noqa: BLE001
            sources.part_failed(exc)
            interface = Interface(self.vault)
        named = [interface.render.current, interface.folders.threads] if interface else []
        return {folded(sources.place(self.vault / note)) for note in (self.config.session_start_note, *named)}

    def _keeps(self, view: AccountView | None, texts: dict[str, str], sources: changes.Sources) -> set[str]:
        """The ids of what the viewer keeps now. Beside the answer goes what
        its files need: those that are `over`, and those of a clock that was
        `ahead`, which count from now, with the text of each. One for what
        isn't there now stays: a deleted memory can come back."""
        kept, over, ahead, folder = set[str](), set[str](), dict[str, str](), self._kept(view)
        sources.beside.update(over=over, ahead=ahead)
        if folded(sources.place(folder)) != folded(str(Path(sources.place(self.vault / WORKDIR)) / KEPT / folder.name)):
            return kept
        for path, stamp in sources.folder(folder).items():
            if stamp is None or stamp.place or not S_ISREG(stamp.kind) or not _KEPT_FILE.fullmatch(path.name):
                continue
            keep = sources.made(("kept", path), {path: stamp}, partial(_Keep.read, path, stamp.mtime / 1e9, sources.now))
            ends = min(keep.at, sources.now) + KEEP
            if ends <= sources.now or keep.text and texts.get(path.stem, keep.text) != keep.text:
                over.add(path.stem)
                continue
            sources.changes_at(ends)
            if keep.text and keep.at > sources.now + _AHEAD:
                ahead[path.stem] = keep.text
            if keep.text and path.stem in texts:
                kept.add(path.stem)
        return kept

    def _is_old(self, one: memories.Held, sources: changes.Sources) -> bool:
        old_at = _turns_old(one)
        sources.changes_at(old_at)
        return old_at <= sources.now

    def _unopened(self, old: list[str], lying: _Lying, written: list[_Transcript], viewer: str, sources: changes.Sources) -> list[str] | None:
        """Those of `old` that no session opened; None while that isn't known."""
        self.sessions.of(viewer, written)
        since, until, tried, is_late = self.sessions.round(viewer), time.monotonic() + WAIT, set[Path](), False
        while True:
            known = self.sessions.known(written, since)
            opened = lying.opened(known.opened)
            left = [id for id in old if id not in opened]
            wanted = [transcript for transcript in known.missing if transcript.path not in tried]
            if not left or not wanted or is_late:
                break
            tried.update(transcript.path for transcript in wanted)
            is_late = not self.sessions.read(wanted, until)
        if left and sources.asked is not None:
            for transcript in (*known.missing, *known.passing):
                sources.asked.lost("file", str(transcript.listed_as))
        if left and known.missing:
            return None
        self.sessions.answered(viewer)
        return left


def _viewer(view: AccountView | None) -> str:
    return view.account if view else access.PERSONAL


def _remove(path: Path) -> None:
    _retrying(lambda: path.unlink(missing_ok=True), path)
