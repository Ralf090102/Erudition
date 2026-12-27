"""A project's declared inputs against what its sessions read (v20/05). No
HTTP here, and nothing is written to disk.

An answer is kept as `changes.Documents` keeps the page's documents (v21/03):
it is given again while the vault, the sessions' files and what the note names
in its repo are as they were. Of a session only what its transcript holds
outlives an answer: whose it is, and which of the files it named lie in the
repo, follows each time from the vault's notes and from what the disk says of
its folders then (`sessionrepo.Projects`).

What a session's subagents read (`subagents.py`) is counted apart from its own
reads (v21 D13): an input that only a subagent read never came into the
session's context.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import math
import re
import sys
import threading
import time
import zlib
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache, partial
from pathlib import Path
from stat import S_ISREG
from typing import Any, NamedTuple

from erudition import (
    access,
    changes,
    inputs,
    lint,
    project,
    reader,
    roadmap,
    search_index,
    sessionrepo,
    sessions,
    subagents,
    threadpage,
)
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.manifest import folded, path_under
from erudition.vault import Vault
from erudition.vaultscan import Derived, Scan, Stamp

Name = tuple[str, str]

DAYS = 30
MOST = 200
OFTEN = 3
SHOWN = 8
WAIT = 0.5
ROUND = 60.0
READ_ON = 8
_PART = 1 << 20
NAMES_KEPT = 20_000
_LOADED = ("claude.md", "agents.md")
_VERSION = re.compile(r"v[0-9]{1,6}")


@dataclass(frozen=True)
class Reading:
    """What one session was asked and read: the words of its prompts, and
    each file as a target's `kind` and `path` name it, its own and those of
    its subagents."""

    words: set[str]
    files: frozenset[Name]
    by_subagents: frozenset[Name] = frozenset()


@dataclass(frozen=True)
class Counts:
    """`inputs`: for each declared input how many sessions called for it, and
    how many of those read each of its targets. `alone`: in how many more of
    them only a subagent read each. `often`: each note and Markdown file that
    `OFTEN` sessions or more read themselves and no input names, with how
    many did, the most read first. What the program itself loads is never
    one."""

    inputs: list[tuple[int, list[int]]]
    alone: list[list[int]]
    often: list[tuple[Name, int]]


def compare(declared: Sequence[inputs.Input], sessions: Iterable[Reading]) -> Counts:
    """How often sessions that called for an input read it. A note target's
    `path` is its vault path here."""
    wanted = [[_key((target.kind, target.path)) for target in one.targets] for one in declared]
    named = {key for keys in wanted for key in keys}
    matched, read, alone = [0] * len(wanted), [[0] * len(keys) for keys in wanted], [[0] * len(keys) for keys in wanted]
    listed: dict[Name, Name] = {}
    undeclared = Counter[Name]()
    for session in sessions:
        held = _spellings(session.files)
        theirs = _spellings(session.by_subagents) - held
        for at, one in enumerate(declared):
            if one.label == "always" or inputs.matched(one, session.words):
                matched[at] += 1
                read[at] = [count + (key in held) for count, key in zip(read[at], wanted[at], strict=True)]
                alone[at] = [count + (key in theirs) for count, key in zip(alone[at], wanted[at], strict=True)]
        others = {_key(_general(name)): _general(name) for name in session.files
                  if _is_a_text(name) and _key(name) not in named and _key(_general(name)) not in named}
        undeclared.update(others.keys())
        for key, name in others.items():
            listed.setdefault(key, name)
    often = [(listed[key], count) for key, count in undeclared.items() if count >= OFTEN]
    return Counts(list(zip(matched, read, strict=True)), alone, sorted(often, key=lambda found: (-found[1], found[0][1].casefold(), found[0])))


def _spellings(files: Iterable[Name]) -> set[Name]:
    """The keys an input can name these files by."""
    return {key for name in files for key in (_key(name), _key(_general(name)))}


def _is_a_text(name: Name) -> bool:
    kind, path = name
    file = path.rsplit("/", 1)[-1].casefold()
    return (kind == "note" or file.endswith(".md")) and file not in _LOADED


@lru_cache(NAMES_KEPT)
def _general(name: Name) -> Name:
    """A repo path with `vN` for each version's folder, a note as it is."""
    kind, path = name
    return kind, "/".join("vN" if _VERSION.fullmatch(part) else part for part in path.split("/")) if kind == "repo" else path


@lru_cache(NAMES_KEPT)
def _key(name: Name) -> Name:
    """What two spellings of one file share."""
    kind, path = name
    return kind, folded(path)


@dataclass(frozen=True)
class _Transcript:
    """A session file as it is now, by its path with links followed, of the
    account with this config folder."""

    provider: sessions.Provider
    listed_as: Path
    path: Path
    stamp: Stamp
    config_dir: Path


@dataclass
class _Held:
    """What a session's transcript holds: the `words` it was asked with, the
    `folders` it was in and the `paths` it read; or what those of all its
    subagents do, without words."""

    words: set[str]
    folders: tuple[str, ...]
    paths: tuple[str, ...]
    _named: tuple[tuple[str, ...], list[Name]] | None = None

    def names(self, roots: tuple[str, ...], vault: sessions._Vault) -> list[Name]:
        """The files it read: those in the vault, whether or not a note is
        there, and those in the repo that lies at `roots`. No project's repo
        holds the vault, nor the vault a project's repo (`sessionrepo.of`)."""
        named = self._named
        if named is None or named[0] != roots:
            named = self._named = roots, [name for path in self.paths if (name := _name(path, roots, vault))]
        return named[1]


def _name(path: str, roots: tuple[str, ...], vault: sessions._Vault) -> Name | None:
    rel = vault.relative(path)
    if rel is not None:
        return "note", rel
    in_repo = sessionrepo.repo_path(path, roots)
    return ("repo", in_repo) if in_repo else None


Stamps = dict[Path, Stamp | None]


@dataclass(frozen=True)
class _Kept:
    """What a transcript held at `stamp`, looked at in round `turn`:
    `folder` is the one its session started in, None when it lists none.
    Without a `stamp` it couldn't be read, and is looked at again in the next
    round. `held` is None until it was read whole, and with it what its
    subagents' files held (`theirs`), at the stamps `beside`; None for those
    when one couldn't be read."""

    stamp: Stamp | None
    turn: int
    folder: str | None
    held: _Held | None = None
    beside: Stamps | None = None
    theirs: _Held | None = None

    def went_on(self, now: Stamp) -> bool:
        """Whether the file only grew, as far as can be told (`_Readers`)."""
        return self.stamp is not None and now.size > self.stamp.size


@dataclass(frozen=True)
class _Look:
    """One transcript to look at: without a `folder` only for the one its
    session started in, else whole, with its subagents' files, which had the
    stamps `beside`."""

    transcript: _Transcript
    folder: str | None = None
    beside: Stamps | None = None


@dataclass(frozen=True)
class _Found:
    """The project's sessions that were read, each with its repo's name and
    what its subagents' files held, the newest first; how many there are;
    which are still to be read; and the transcripts of which another state
    than the listed one is known, or of a subagent of theirs."""

    read: list[tuple[str, _Held, _Held | None]]
    total: int
    missing: list[_Look]
    passing: list[_Transcript]


class _Sum(NamedTuple):
    """A file's first `size` bytes, told apart from others by `sum`."""

    size: int
    sum: int

    @classmethod
    def of(cls, path: Path, start: int) -> tuple[_Sum, _Sum]:
        """That of the first `start` bytes, or of all when there are fewer,
        and that of all."""
        with path.open("rb") as file:
            begun = whole = cls(0, 0)
            while part := file.read(min(start - whole.size, _PART) if whole.size < start else _PART):
                whole = cls(whole.size + len(part), zlib.crc32(part, whole.sum))
                if whole.size <= start:
                    begun = whole
        return begun, whole

    def and_more(self, path: Path) -> _Sum:
        """With what the file has after these bytes."""
        whole = self
        with path.open("rb") as file:
            file.seek(self.size)
            while part := file.read(_PART):
                whole = _Sum(whole.size + len(part), zlib.crc32(part, whole.sum))
        return whole


class _Readers:
    """Reads sessions whole, the `READ_ON` written last on from where they
    ended. A file is read on only while its bytes up to there are the ones
    that were read, by their sum: one that was changed in place is read from
    its start, however it ends. The sum is taken before the reading, so that
    a change under it shows the next time; what was added meanwhile joins it
    afterwards, and a session that runs is read on all the same."""

    def __init__(self) -> None:
        self._kept: dict[tuple[Path, Path], tuple[int, _Sum, sessions.Reader]] = {}

    def read(self, transcript: _Transcript) -> sessions.Record | None:
        """All the session holds; None when its file can't be opened: its
        reader then says what it knew before."""
        name = transcript.path, transcript.listed_as
        _, was, session = self._kept.pop(name, (0, _Sum(0, 0), None))
        try:
            start, whole = _Sum.of(transcript.listed_as, was.size)
            if session is None or start != was:
                session = transcript.provider.open(transcript.listed_as)
            record = session.read()
            whole = whole.and_more(transcript.listed_as)
        except OSError:
            return None
        if not record.cwds:
            return None
        self._kept[name] = transcript.stamp.mtime, whole, session
        while len(self._kept) > READ_ON:
            del self._kept[min(self._kept, key=lambda one: self._kept[one][0])]
        return record


class Comparison:
    """What the projects' sessions read, kept for as long as the page's
    process runs. One thread beside the server reads the transcripts, each
    only when it changed. A question that finds more to read than `WAIT`
    seconds take answers `reading` with what is known by then. `documents`
    keeps the answers, with the page's documents when the server gives its
    own."""

    def __init__(self, config: EruditionConfig, documents: changes.Documents | None = None):
        self.config = config
        self.documents = documents or changes.Documents(config.vault_path, config.manifest_path)
        self.vault = sessions._Vault(Path(config.vault_path))
        self.kept: dict[Path, _Kept] = {}
        self.queue: dict[Path, _Look] = {}
        self.news = threading.Condition()
        self.worker: threading.Thread | None = None
        self.stopped = False
        self.turn = 0
        self.rounds: dict[tuple[str, str], tuple[int, float]] = {}
        self.readers = _Readers()

    def document(self, path: str, view: AccountView | None) -> dict[str, Any] | None:
        """The inputs that the project note at `path` declares and how often
        each was read, and what was read often without being declared, as
        `view` may see them; None when there is neither. Raises as
        `project.document` does, and `changes.NotBuilt` for another failure."""
        def build(sources: changes.Sources) -> dict[str, Any]:
            try:
                return {"inputs": self._answer(path, view, sources)}
            except reader.NoNote:
                sources.beside["refused"] = reader.NoNote
            except project.NotAProject as exc:
                sources.beside["refused"] = partial(project.NotAProject, *exc.args)
            return {}

        kept = self.documents.ask(view.account if view else access.PERSONAL, f"inputs:{path}", view.table if view else None, build)
        if refused := kept.beside.get("refused"):
            raise refused()
        answer: dict[str, Any] | None = kept.content["inputs"]
        return answer

    def _answer(self, path: str, view: AccountView | None, sources: changes.Sources) -> dict[str, Any] | None:
        assert sources.scan is not None and sources.asked is not None
        asked = _Question(self.config, path, view, sources, sources.scan)
        found = self._sessions(asked)
        for transcript in (*(look.transcript for look in found.missing), *found.passing):
            sources.asked.lost("file", str(transcript.listed_as))
        return asked.answer([asked.reading(repo, held, theirs, self.vault) for repo, held, theirs in found.read], found.total, bool(found.missing))

    def stop(self) -> None:
        """Read no further transcript: the server is ending."""
        with self.news:
            self.stopped = True
            self.news.notify_all()

    def _sessions(self, asked: _Question) -> _Found:
        since, until = self._round((asked.rel, asked.viewer)), time.monotonic() + WAIT
        written, is_late = self._written(asked), False
        while True:
            found = self._known(asked, written, since)
            if not found.missing or is_late or not self._want(found.missing):
                break
            is_late = not self._wait(found.missing, until)
        if not found.missing:
            with self.news:
                self.rounds.pop((asked.rel, asked.viewer), None)
        return found

    def _round(self, key: tuple[str, str]) -> int:
        """The round this question belongs to. The questions of one round are
        the page asking again until the answer is ready: what was read in it
        isn't read again, or a session that goes on would never let it be."""
        now = time.monotonic()
        with self.news:
            turn, asked_at = self.rounds.get(key, (0, float("-inf")))
            if now - asked_at > ROUND:
                self.turn += 1
                turn = self.turn
            self.rounds[key] = turn, now
            return turn

    def _written(self, asked: _Question) -> list[_Transcript]:
        """The transcripts of the last `DAYS` days that the viewer may see,
        the newest first."""
        sources, found, leaves = asked.sources, dict[Path, _Transcript](), math.inf
        now, vault, lock = sources.now.timestamp(), Path(self.config.vault_path), sources.lock
        folders = sources.value("config folders", partial(threadpage.config_dirs, vault, asked.asker, lock))
        for name, provider in sessions.PROVIDERS.items():
            for folder in folders.values():
                place = sources.place(folder)
                for path in sources.value(("transcripts", name, folder), partial(_transcripts, provider, folder)):
                    stamp = sources.stamp(path)
                    if stamp is None or not S_ISREG(stamp.kind):
                        continue
                    ends = stamp.mtime / 1e9 + DAYS * 86400
                    if ends <= now:
                        break
                    if sources.parts.once(("inside", path, folder), (stamp.place, place), partial(access.inside, path, folder)):
                        leaves, real = min(leaves, ends), Path(stamp.place)
                        found.setdefault(real, _Transcript(provider, path, real, stamp, folder))
        if leaves < now + 86400:
            sources.changes_at(dt.datetime.fromtimestamp(math.ceil(leaves), dt.timezone.utc))
        return sorted(found.values(), key=lambda transcript: transcript.stamp, reverse=True)

    def _known(self, asked: _Question, written: list[_Transcript], since: int) -> _Found:
        found = _Found([], 0, [], [])
        total = 0
        for transcript in written:
            if self.stopped:
                found.missing.append(_Look(transcript))
                break
            kept = self.kept.get(transcript.path)
            is_now = kept is not None and kept.stamp == transcript.stamp and not (
                kept.folder is None and asked.has_a_session(transcript))
            is_known = kept is not None and (is_now or kept.turn >= since)
            repo = asked.repo_of(kept.folder) if kept and kept.folder is not None else None
            if kept is None or not is_known and not (repo and kept.went_on(transcript.stamp)):
                found.missing.append(_Look(transcript))
                continue
            beside = asked.beside(transcript) if repo else {}
            if repo and kept.held is not None and kept.beside != beside:
                is_now, is_known = False, kept.turn >= since
            if not is_now:
                found.passing.append(transcript)
            if repo is None:
                continue
            total += 1
            if is_known and kept.held is not None:
                found.read.append((repo, kept.held, kept.theirs))
            else:
                found.missing.append(_Look(transcript, kept.folder, beside))
            if total == MOST:
                break
        return replace(found, total=total)

    def _want(self, looks: list[_Look]) -> bool:
        """Have the thread look at these first, so that nobody waits for all
        that another viewer's question has it read, and place each session
        before any is read whole, so that the answer soon counts them all;
        False once the server is ending."""
        with self.news:
            if self.stopped:
                return False
            asked = {look.transcript.path: self.queue.get(look.transcript.path, look)
                     for look in sorted(looks, key=lambda look: look.folder is not None)}
            self.queue = {**asked, **{path: look for path, look in self.queue.items() if path not in asked}}
            if self.worker is None:
                self.worker = threading.Thread(target=self._run, name="inputs", daemon=True)
                self.worker.start()
            self.news.notify_all()
            return True

    def _wait(self, looks: list[_Look], until: float) -> bool:
        """Whether all of `looks` were taken by `until`."""
        with self.news:
            return self.news.wait_for(lambda: self.stopped or not any(look.transcript.path in self.queue for look in looks),
                                      max(until - time.monotonic(), 0)) and not self.stopped

    def _run(self) -> None:
        while True:
            with self.news:
                self.news.wait_for(lambda: self.stopped or self.queue)
                if self.stopped:
                    return
                path, look = next(iter(self.queue.items()))
                turn = self.turn
            kept = self._look(look, turn)
            with self.news:
                self.kept[path] = kept
                del self.queue[path]
                self.news.notify_all()

    def _look(self, look: _Look, turn: int) -> _Kept:
        """A transcript that can't be read lists no session until the next
        round."""
        transcript, stamp = look.transcript, look.transcript.stamp
        try:
            if look.folder is None:
                glanced = transcript.provider.glance(transcript.listed_as)
                return _Kept(stamp, turn, glanced.cwd if glanced else None)
            before = self.kept.get(transcript.path)
            if before is None or before.stamp != stamp or before.held is None:
                record = self.readers.read(transcript)
                if record is None:
                    return _Kept(None, turn, None)
                before = _Kept(stamp, turn, record.cwd, _Held(record.words, tuple(record.cwds), tuple(record.reads)))
            found = subagents.look(transcript.path, transcript.config_dir)
            return replace(before, turn=turn, beside=None if found.one_is_unread else look.beside, theirs=_held_by(found.subagents))
        except Exception as exc:  # noqa: BLE001
            with contextlib.suppress(OSError, ValueError):
                print(f"erudition ui: a session couldn't be read for a project's inputs ({type(exc).__name__}); it isn't counted.",
                      file=sys.stderr, flush=True)
            return _Kept(None, turn, None)


def _held_by(found: list[subagents.Subagent]) -> _Held:
    return _Held(set(), tuple(dict.fromkeys(folder for one in found for folder in one.folders)),
                 tuple(dict.fromkeys(path for one in found for path in one.reads)))


def _transcripts(provider: sessions.Provider, folder: Path) -> tuple[Path, ...]:
    return tuple(provider.transcripts(folder))


def _has_a_session(transcript: _Transcript) -> bool:
    return transcript.provider.glance(transcript.listed_as) is not None


def _told_repo(name: str, projects_root: str, vault: Path, view: AccountView | None) -> Path | None:
    """The folder of a repo of which the viewer may be told anything; judged
    by its path, before it is looked for."""
    repo = roadmap.repo_folder(name, projects_root)
    return repo if repo and roadmap._may_read(repo, Path(projects_root), vault, view) else None


def _tokens(file: Path) -> dict[str, int]:
    try:
        return {"tokens": round(len(reader._read(file)) / sessions.CHARS_A_TOKEN)}
    except OSError:
        return {}


@dataclass(frozen=True)
class _Viewer(AccountView):
    """An account whose rights are asked for again at each look. A right is
    judged by where a path leads, and is refused when the disk can't say."""

    ask: sessionrepo.Ask = field(kw_only=True, compare=False, repr=False)

    def decision(self, rel: str | Path, action: access.Action) -> access.Decision:
        found: access.Decision = self.ask(("may", str(rel), action), partial(
            access.decide, self.table, self.account, rel, action, self.vault_path))
        return found


class _Question:
    """One question about a project's inputs: the note, the vault and the
    repo as its viewer may see them now. `asker` is the viewer without the
    scan: what `sources` asks again later outlives this state of the vault.
    `made` is what was made of that state for the viewer: for an account in
    this question alone, since what it may isn't the state's."""

    def __init__(self, config: EruditionConfig, path: str, view: AccountView | None, sources: changes.Sources, scan: Scan):
        self.asker = view and replace(view, scan=None)
        self.view = view and _Viewer(view.account, view.table, view.vault_path, scan, ask=sources.value)
        self.vault, self.sources, self.scan = Path(config.vault_path), sources, scan
        self.files = project._files(self.vault, self.view, scan)
        self.rel, _ = self.files.locate(path, (".md",))
        try:
            text = self.files.text(self.rel)
        except OSError as exc:
            raise reader.unreadable(exc) from None
        self.note = lint.parse_note(self.rel, text, len(text))
        declared: Vault = scan.setup.declared
        self.interface, self.manifest = declared.interface, declared.manifest
        project._refuse_other_types(self.rel, self.note, self.interface)
        self.projects_root = str((self.manifest.current_host()[1] or {}).get("projects_root") or "")
        named = self.note.frontmatter.get("repo")
        self.named = named if isinstance(named, str) else ""
        self.repo = self._told_repo(self.named)
        self.is_here = self.repo is not None and sources.value(("is a folder", self.repo), self.repo.is_dir)
        self.viewer = view.account if view else access.PERSONAL
        self.made = Derived() if view else scan.derived
        self.projects = self.made.once("the projects that sessions work on", None, partial(sessionrepo.Projects, scan, self.view))
        self.places: dict[str, tuple[str, str] | None] = {}
        self.sizes: dict[Name, dict[str, int]] = {}
        self.may_name: dict[str, bool] = {}

    def _told_repo(self, name: str) -> Path | None:
        return self.sources.value(("told of the repo", name), partial(_told_repo, name, self.projects_root, self.vault, self.asker))

    def repo_of(self, folder: str) -> str | None:
        """The repo's name when a session that started in `folder` worked on
        this project."""
        if folder not in self.places:
            self.places[folder] = self.projects.of(folder, self.sources.value)
        repo, note = self.places[folder] or (None, "")
        return repo if note == self.rel else None

    def has_a_session(self, transcript: _Transcript) -> bool:
        """Asked again of one that listed none: a file that couldn't be opened
        lists none either."""
        return self.sources.value(("lists a session", transcript.listed_as), partial(_has_a_session, transcript))

    def beside(self, transcript: _Transcript) -> Stamps:
        """The stamps of what lies in the folder of the session's subagents,
        which isn't looked into when it leads out of the account's."""
        folder, sources = subagents.folder_of(transcript.path), self.sources
        on = sources.place(folder), sources.place(transcript.config_dir)
        is_the_accounts = sources.parts.once(("inside", folder, transcript.config_dir), on, partial(access.inside, folder, transcript.config_dir))
        return sources.stamps(folder) if is_the_accounts else {}

    def answer(self, read: list[Reading], total: int, is_reading: bool) -> dict[str, Any] | None:
        declared = self._declared()
        counts = compare([one for one, _ in declared], read)
        often = [found for found in counts.often if self._is_listed(found[0])]
        if not is_reading and not declared and not often:
            return None
        return {
            "state": "reading" if is_reading else "ready", "done": len(read), "of": total, "days": DAYS, "sessions": len(read),
            **({"repo": "here" if self.is_here else "away"} if self.repo else {}),
            "inputs": [{"label": one.label, "why": one.why, "matched": matched, "targets": [
                self._target(target, count, more, target in missing) for target, count, more in zip(one.targets, times, alone, strict=True)]}
                for (one, missing), (matched, times), alone in zip(declared, counts.inputs, counts.alone, strict=True)],
            "undeclared": [{**self._named(name), "sessions": count, **self._size(name)} for name, count in often[:SHOWN]],
            "more": max(len(often) - SHOWN, 0),
        }

    def _declared(self) -> list[tuple[inputs.Input, list[inputs.Target]]]:
        """The note's inputs with each note target's `path` its vault path,
        and the targets that name no note. A target the viewer may not be
        told of is left out, and an input that named only such ones."""
        found = []
        for one in inputs.declared(self.note):
            targets, missing = [], []
            for target in one.targets:
                if target.kind == "note":
                    rel = self.files.find(target.path, self.rel, (".md",))
                    if rel is None and not self._may_be_missed(target.path):
                        continue
                    if rel is None:
                        missing.append(target)
                    target = replace(target, path=rel or target.path)
                targets.append(target)
            if targets or not one.targets:
                found.append((replace(one, targets=tuple(targets)), missing))
        return found

    def _may_be_missed(self, link: str) -> bool:
        """Whether the viewer may hear that a link names no note. An account
        can write the link itself, so it hears that only of a path in what it
        may read, never of a bare name: a note it may not read could have it."""
        path = access.normalise(link if link.lower().endswith(".md") else f"{link}.md")
        return self.view is None or (path is not None and self.view.may(path, "read"))

    def reading(self, repo: str, held: _Held, theirs: _Held | None, vault: sessions._Vault) -> Reading:
        """A session as the viewer may see it. A subagent can have a worktree
        of its own, which says nothing of where the session's files lie."""
        return Reading(held.words, self._seen(repo, held, held.folders, vault),
                       self._seen(repo, theirs, (*held.folders, *theirs.folders), vault) if theirs and theirs.paths else frozenset())

    def _seen(self, repo: str, held: _Held, folders: tuple[str, ...], vault: sessions._Vault) -> frozenset[Name]:
        names = held.names(self.projects.roots(repo, folders, self.sources.value), vault)
        found = [("note", self._note(path)) if kind == "note" else (kind, path) for kind, path in names
                 if kind == "note" or self._may_name(repo)]
        return frozenset((kind, path) for kind, path in found if path)

    def _may_name(self, repo: str) -> bool:
        """Whether the viewer may be told which files of `repo` its sessions
        read, when the machine's settings give the project a second one."""
        if repo not in self.may_name:
            self.may_name[repo] = self.view is None or folded(repo) == folded(self.named) or self._told_repo(repo) is not None
        return self.may_name[repo]

    def _note(self, rel: str) -> str | None:
        """The note a session's vault path means, None for one that isn't
        there or that the viewer may not read."""
        return self.made.once(("note a session named", rel), None, partial(self._located, rel))

    def _located(self, rel: str) -> str | None:
        try:
            return self.files.locate(rel, (".md",))[0]
        except reader.NoNote:
            return None

    def _is_listed(self, name: Name) -> bool:
        """Whether a file read often is one the note could declare."""
        kind, path = name
        if kind == "repo":
            return self.view is None or self.repo is not None
        if path == self.rel or self.interface is None:
            return path != self.rel
        return self.interface.daily_date(path) is None and not path_under(path, self.interface.folders.archive.strip("/"))

    def _named(self, name: Name) -> dict[str, Any]:
        kind, path = name
        return {"name": search_index.stem(path), "path": path} if kind == "note" else {"name": path}

    def _target(self, target: inputs.Target, count: int, alone: int, is_missing: bool) -> dict[str, Any]:
        said = {"said": target.said, "kind": target.kind, "read": count, "by_subagent": alone}
        if is_missing:
            return {**said, "missing": True}
        if target.kind == "note":
            return {**said, "path": target.path, **self._size(("note", target.path))}
        if self.is_here and self._file(target.path) is None:
            return {**said, "missing": True}
        return {**said, **self._size(("repo", target.path))}

    def _file(self, path: str) -> Path | None:
        """Where a file of the repo lies now, for `vN` the newest version's;
        none while the repo isn't here."""
        if self.repo is None or not self.is_here:
            return None
        found = self.sources.value(("in the repo", self.repo, path), partial(inputs.versioned, path, self.repo))
        return self.repo / found if found else None

    def _size(self, name: Name) -> dict[str, int]:
        """`tokens`, as the file is now; nothing for one that can't be read."""
        if name not in self.sizes:
            self.sizes[name] = self._size_now(*name)
        return self.sizes[name]

    def _size_now(self, kind: str, path: str) -> dict[str, int]:
        if kind == "note":
            try:
                return {"tokens": round(len(self.files.text(path)) / sessions.CHARS_A_TOKEN)}
            except OSError:
                return {}
        file = self._file(path)
        return self.sources.made(("size", file), {file: self.sources.stamp(file)}, partial(_tokens, file)) if file else {}
