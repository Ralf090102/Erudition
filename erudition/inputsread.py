"""A project's declared inputs against what its sessions read (v20/05). No
HTTP here, and nothing is written to disk.

An answer is kept as `changes.Documents` keeps the page's documents (v21/03):
it is given again while the vault, the sessions' files and what the note names
in its repo are as they were. Where each session's folder belongs outlives a
change of the vault that no project's repo is part of, and a session that went
on is read on from where it was.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import math
import os
import re
import sys
import threading
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache, partial
from pathlib import Path
from stat import S_ISREG
from typing import Any

from erudition import (
    access,
    changes,
    inputs,
    lint,
    project,
    projectnote,
    reader,
    roadmap,
    search_index,
    sessionrepo,
    sessions,
    threadpage,
)
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.manifest import Manifest, folded, path_under
from erudition.transcript import _inside
from erudition.vault import Vault
from erudition.vaultscan import Disk, Scan, Stamp

Name = tuple[str, str]
Place = tuple[str, str]
"""A repo's folder name, with the projects folder it was looked for in or
the project's note."""

DAYS = 30
MOST = 200
OFTEN = 3
SHOWN = 8
WAIT = 0.5
ROUND = 60.0
READ_ON = 8
NAMES_KEPT = 20_000
_LOADED = ("claude.md", "agents.md")
_VERSION = re.compile(r"v[0-9]{1,6}")


@dataclass(frozen=True)
class Reading:
    """What one session was asked and read: the words of its prompts, and
    each file as a target's `kind` and `path` name it."""

    words: set[str]
    files: frozenset[Name]


@dataclass(frozen=True)
class Counts:
    """`inputs`: for each declared input how many sessions called for it, and
    how many of those read each of its targets. `often`: each note and
    Markdown file that `OFTEN` sessions or more read and no input names,
    with how many did, the most read first. What the program itself loads
    is never one."""

    inputs: list[tuple[int, list[int]]]
    often: list[tuple[Name, int]]


def compare(declared: Sequence[inputs.Input], sessions: Iterable[Reading]) -> Counts:
    """How often sessions that called for an input read it. A note target's
    `path` is its vault path here."""
    wanted = [[_key((target.kind, target.path)) for target in one.targets] for one in declared]
    named = {key for keys in wanted for key in keys}
    matched, read = [0] * len(wanted), [[0] * len(keys) for keys in wanted]
    listed: dict[Name, Name] = {}
    undeclared = Counter[Name]()
    for session in sessions:
        held = {key for name in session.files for key in (_key(name), _key(_general(name)))}
        for at, one in enumerate(declared):
            if one.label == "always" or inputs.matched(one, session.words):
                matched[at] += 1
                read[at] = [count + (key in held) for count, key in zip(read[at], wanted[at], strict=True)]
        others = {_key(_general(name)): _general(name) for name in session.files
                  if _is_a_text(name) and _key(name) not in named and _key(_general(name)) not in named}
        undeclared.update(others.keys())
        for key, name in others.items():
            listed.setdefault(key, name)
    often = [(listed[key], count) for key, count in undeclared.items() if count >= OFTEN]
    return Counts(list(zip(matched, read, strict=True)), sorted(often, key=lambda found: (-found[1], found[0][1].casefold(), found[0])))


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
    """A session file as it is now, by its path with links followed."""

    provider: sessions.Provider
    listed_as: Path
    path: Path
    stamp: Stamp


@dataclass(frozen=True)
class _Kept:
    """What a transcript held at `stamp`, looked at in round `turn`:
    `folder` is the one its session started in, None when it lists none.
    Without a `stamp` it is looked at again in the next round.
    `read` is what it read under `place`, None until it was read whole: the
    paths in the vault, whether or not a note is there, and in the repo."""

    stamp: Stamp | None
    turn: int
    folder: str | None
    place: Place | None = None
    words: set[str] = field(default_factory=set)
    read: list[Name] | None = None


@dataclass(frozen=True)
class _Projects:
    """What places a session's folder: the machine's settings, and each
    project the viewer may log to with its note and the repo that names.
    `written`: when each of these notes was."""

    manifest: Manifest
    repos: tuple[tuple[str, str | None, object], ...]
    written: tuple[float | None, ...] = field(compare=False)

    @classmethod
    def of(cls, scan: Scan, view: AccountView | None) -> _Projects:
        interface = scan.setup.declared.interface
        root = interface.folders.projects if interface else access.DEFAULT_PROJECTS_NOTES
        names = view.projects(root) if view else [Path(rel).stem for rel in access._project_notes(scan.vault, root, scan)]
        repos: list[tuple[str, str | None, object]] = []
        for name in names:
            try:
                note = threadpage._project_note(scan, view, root, name)
                repos.append((name, note.rel if note else None, note.frontmatter.get("repo") if note else None))
            except OSError:
                repos.append((name, None, object()))
        return cls(scan.setup.declared.manifest, tuple(repos), tuple(scan.files.get(rel or "") for _, rel, _ in repos))


@dataclass
class _Placed:
    """Which project's note and repo each folder of a session is, None for
    neither, as one viewer's table and the `projects` have it, each with what
    the disk said of the folder (`_lies`). `vault`: the version of the scan
    that the projects were looked up in."""

    table: access.AccessTable | None
    vault: int
    projects: _Projects
    folders: dict[str, tuple[object, Place | None]] = field(default_factory=dict)


def _lies(manifest: Manifest, folder: str) -> tuple[object, ...]:
    """What the disk says of a session's folder: the repo it is a checkout of,
    where it leads and whether it is there; and the first two of each repo it
    can belong to, by its path when it is gone."""
    repo, place = _checkout(manifest, folder)
    is_here, root = os.path.isdir(folder), sessionrepo._projects_root(manifest)
    names = [repo] if repo else [] if is_here or root is None else _inside(folder, str(Path.home())) or []
    could_be = [os.path.join(str(root), name) for name in names]
    return (repo, place, is_here, *(_checkout(manifest, path) if os.path.lexists(path) else None for path in could_be))


def _checkout(manifest: Manifest, folder: str) -> tuple[str | None, str]:
    return projectnote.repo_of(manifest, folder)[0], Disk().at("folder place", folder)


@dataclass(frozen=True)
class _Look:
    """One transcript to look at: without a `folder` only for the one its
    session started in, else whole, its files placed in the repo at `place`."""

    transcript: _Transcript
    folder: str | None = None
    place: Place | None = None


@dataclass(frozen=True)
class _Found:
    """The project's sessions that were read, each with its repo's name, the
    newest first; how many there are; which are still to be read; and the
    transcripts of which another state than the listed one is known."""

    read: list[tuple[str, _Kept]]
    total: int
    missing: list[_Look]
    passing: list[_Transcript]


class Comparison:
    """What the projects' sessions read, kept for as long as the page's
    process runs. One thread beside the server reads the transcripts, each
    only when it changed, and the `READ_ON` written last on from where it
    ended. A question that finds more to read than `WAIT` seconds take
    answers `reading` with what is known by then. `documents` keeps the
    answers, with the page's documents when the server gives its own."""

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
        self.placed: dict[str, _Placed] = {}
        self.readers: dict[tuple[Path, Path], tuple[int, sessions.Reader]] = {}

    def document(self, path: str, view: AccountView | None) -> dict[str, Any] | None:
        """The inputs that the project note at `path` declares and how often
        each was read, and what was read often without being declared, as
        `view` may see them; None when there is neither. Raises as
        `project.document` does, and `changes.NotBuilt` for another failure."""
        def build(sources: changes.Sources) -> dict[str, Any]:
            try:
                return {"inputs": self._answer(path, view, sources)}
            except (reader.NoNote, project.NotAProject) as exc:
                sources.beside["refused"] = exc.with_traceback(None)
                return {}

        kept = self.documents.ask(view.account if view else access.PERSONAL, f"inputs:{path}", view.table if view else None, build)
        if refused := kept.beside.get("refused"):
            raise refused.with_traceback(None)
        answer: dict[str, Any] | None = kept.content["inputs"]
        return answer

    def _answer(self, path: str, view: AccountView | None, sources: changes.Sources) -> dict[str, Any] | None:
        scan = sources.scan
        assert scan is not None and sources.asked is not None
        asked = _Question(self.config, path, view and replace(view, scan=scan), sources, scan)
        asked.placed = self._placed(asked)
        found = self._sessions(asked)
        for transcript in (*(look.transcript for look in found.missing), *found.passing):
            sources.asked.lost("file", str(transcript.listed_as))
        self._keep_places(asked)
        return asked.answer(found.read, found.total, bool(found.missing))

    def stop(self) -> None:
        """Read no further transcript: the server is ending."""
        with self.news:
            self.stopped = True
            self.news.notify_all()

    def _placed(self, asked: _Question) -> _Placed:
        """What earlier questions of the viewer placed, while each project is
        the same repo's: placing a folder reads the projects' notes."""
        table, vault = asked.view.table if asked.view else None, asked.scan.version
        kept = self.placed.get(asked.viewer)
        if kept is None or kept.table != table or kept.vault != vault:
            projects = _Projects.of(asked.scan, asked.view)
            is_as_it_was = kept is not None and kept.table == table and kept.projects == projects
            kept = self.placed[asked.viewer] = _Placed(table, vault, projects, kept.folders if kept and is_as_it_was else {})
        return kept

    def _keep_places(self, asked: _Question) -> None:
        """Keep where this question placed folders. It read the disk for
        that, later than the vault was looked at: what isn't the same
        afterwards may have been away meanwhile, and is placed again."""
        if not asked.placed_now:
            return
        try:
            scan = self.documents.vault.scan()
            projects = _Projects.of(scan, asked.view and replace(asked.view, scan=scan))
            before = asked.placed.projects
            if (projects, projects.written) == (before, before.written):
                asked.placed.folders.update({folder: placed for folder, placed in asked.placed_now.items()
                                             if placed[0] == _lies(projects.manifest, folder)})
        except Exception:  # noqa: BLE001
            return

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
        folders = sources.value("config folders", lambda: threadpage.config_dirs(vault, asked.view, lock))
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
                        found.setdefault(real, _Transcript(provider, path, real, stamp))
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
            is_now = kept is not None and kept.stamp == transcript.stamp
            is_known = kept is not None and (is_now or kept.turn >= since)
            if kept is None or (kept.folder is None and not is_known):
                found.missing.append(_Look(transcript))
                continue
            if not is_now:
                found.passing.append(transcript)
            repo = asked.repo_of(kept.folder) if kept.folder is not None else None
            if repo is None:
                continue
            total += 1
            if is_known and kept.read is not None and kept.place == (repo, asked.projects_root):
                found.read.append((repo, kept))
            else:
                found.missing.append(_Look(transcript, kept.folder, (repo, asked.projects_root)))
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
        round. The provider reads one it can't open as empty, and the
        machine's settings say nothing while they are away: a session
        without a folder, or without the repo's, is one that wasn't read."""
        transcript, stamp = look.transcript, look.transcript.stamp
        try:
            if look.folder is None or look.place is None:
                glanced = transcript.provider.glance(transcript.listed_as)
                return _Kept(stamp, turn, glanced.cwd) if glanced else _Kept(None, turn, None)
            record = self._read(transcript)
            roots = sessionrepo.roots(self.config, look.place[0], record.cwds) if record else ()
            if not record or not record.cwds or os.path.join(str(Path(look.place[1]).expanduser()), look.place[0]) not in roots:
                return _Kept(None, turn, None)
            return _Kept(stamp, turn, look.folder, look.place, record.words, [
                name for path in record.reads if (name := self._name(path, roots))])
        except Exception as exc:  # noqa: BLE001
            with contextlib.suppress(OSError, ValueError):
                print(f"erudition ui: a session couldn't be read for a project's inputs ({type(exc).__name__}); it isn't counted.",
                      file=sys.stderr, flush=True)
            return _Kept(None, turn, None)

    def _read(self, transcript: _Transcript) -> sessions.Record | None:
        """All the session holds; None when its file can't be opened: its
        reader then says what it knew before."""
        name, file = (transcript.path, transcript.listed_as), str(transcript.listed_as)
        kept = self.readers.pop(name, None)
        session = kept[1] if kept else transcript.provider.open(transcript.listed_as)
        record = session.read() if changes._opens(file) else None
        if record is None or not changes._opens(file):
            return None
        self.readers[name] = transcript.stamp.mtime, session
        while len(self.readers) > READ_ON:
            del self.readers[min(self.readers, key=lambda one: self.readers[one][0])]
        return record

    def _name(self, path: str, roots: tuple[str, ...]) -> Name | None:
        """The file a session named by `path`; None for one in neither the
        vault nor its repo. No project's repo holds the vault, nor the
        vault a project's repo (`threadpage.project_of`)."""
        rel = self.vault.relative(path)
        if rel is not None:
            return "note", rel
        in_repo = sessionrepo.repo_path(path, roots)
        return ("repo", in_repo) if in_repo else None


def _transcripts(provider: sessions.Provider, folder: Path) -> tuple[Path, ...]:
    return tuple(provider.transcripts(folder))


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


class _Question:
    """One question about a project's inputs: the note, the vault and the
    repo as its viewer may see them now."""

    placed: _Placed

    def __init__(self, config: EruditionConfig, path: str, view: AccountView | None, sources: changes.Sources, scan: Scan):
        self.config, self.view, self.vault, self.sources, self.scan = config, view, Path(config.vault_path), sources, scan
        self.files = project._files(self.vault, view, scan)
        self.rel, _ = self.files.locate(path, (".md",))
        try:
            text = self.files.text(self.rel)
        except OSError:
            raise reader.NoNote from None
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
        self.placed_now: dict[str, tuple[object, Place | None]] = {}
        self.places: dict[str, Place | None] = {}
        self.sizes: dict[Name, dict[str, int]] = {}
        self.may_name: dict[str, bool] = {}

    def _told_repo(self, name: str) -> Path | None:
        return self.sources.value(("told of the repo", name), partial(_told_repo, name, self.projects_root, self.vault, self.view))

    def repo_of(self, folder: str) -> str | None:
        """The repo's name when a session that started in `folder` worked on
        this project."""
        if folder not in self.places:
            lies = self.sources.value(("lies", folder), partial(_lies, self.manifest, folder))
            kept = self.placed.folders.get(folder)
            if kept is None or kept[0] != lies:
                found = sessionrepo.of(self.config, folder, self.view)
                kept = self.placed_now[folder] = lies, (found.repo, found.note.rel) if found else None
            self.places[folder] = kept[1]
        repo, note = self.places[folder] or (None, "")
        return repo if note == self.rel else None

    def answer(self, read: list[tuple[str, _Kept]], total: int, is_reading: bool) -> dict[str, Any] | None:
        declared = self._declared()
        counts = compare([one for one, _ in declared], [self._reading(repo, kept) for repo, kept in read])
        often = [found for found in counts.often if self._is_listed(found[0])]
        if not is_reading and not declared and not often:
            return None
        return {
            "state": "reading" if is_reading else "ready", "done": len(read), "of": total, "days": DAYS, "sessions": len(read),
            **({"repo": "here" if self.is_here else "away"} if self.repo else {}),
            "inputs": [{"label": one.label, "why": one.why, "matched": matched, "targets": [
                self._target(target, count, target in missing) for target, count in zip(one.targets, times, strict=True)]}
                for (one, missing), (matched, times) in zip(declared, counts.inputs, strict=True)],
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

    def _reading(self, repo: str, kept: _Kept) -> Reading:
        """A session as the viewer may see it."""
        found = [("note", self._note(path)) if kind == "note" else (kind, path) for kind, path in kept.read or []
                 if kind == "note" or self._may_name(repo)]
        return Reading(kept.words, frozenset((kind, path) for kind, path in found if path))

    def _may_name(self, repo: str) -> bool:
        """Whether the viewer may be told which files of `repo` its sessions
        read, when the machine's settings give the project a second one."""
        if repo not in self.may_name:
            self.may_name[repo] = self.view is None or folded(repo) == folded(self.named) or self._told_repo(repo) is not None
        return self.may_name[repo]

    def _note(self, rel: str) -> str | None:
        """The note a session's vault path means, None for one that isn't
        there or that the viewer may not read."""
        of_viewer = self.scan.derived_for(self.view) if self.view else self.scan.derived
        return of_viewer.once(("note a session named", rel), None, partial(self._located, rel))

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

    def _target(self, target: inputs.Target, count: int, is_missing: bool) -> dict[str, Any]:
        said = {"said": target.said, "kind": target.kind, "read": count}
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
