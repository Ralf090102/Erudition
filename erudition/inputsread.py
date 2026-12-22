"""A project's declared inputs against what its sessions read (v20/05). No
HTTP here, and nothing is written to disk."""

from __future__ import annotations

import contextlib
import os
import re
import sys
import threading
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from erudition import access, inputs, lint, project, reader, roadmap, search_index, sessionrepo, sessions, threadpage
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.manifest import folded, path_under
from erudition.vault import Vault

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


def _general(name: Name) -> Name:
    """A repo path with `vN` for each version's folder, a note as it is."""
    kind, path = name
    return kind, "/".join("vN" if _VERSION.fullmatch(part) else part for part in path.split("/")) if kind == "repo" else path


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
    stamp: tuple[int, int]


@dataclass(frozen=True)
class _Kept:
    """What a transcript held at `stamp`, looked at in round `turn`:
    `folder` is the one its session started in, None when it lists none.
    Without a `stamp` it is looked at again in the next round.
    `read` is what it read under `place`, None until it was read whole: the
    paths in the vault, whether or not a note is there, and in the repo."""

    stamp: tuple[int, int] | None
    turn: int
    folder: str | None
    place: Place | None = None
    words: set[str] = field(default_factory=set)
    read: list[Name] | None = None


@dataclass
class _Placed:
    """Which project's note and repo each folder of a session is, None for
    neither, as one viewer's table and the files of the vault have it."""

    table: access.AccessTable | None
    files: dict[str, float]
    folders: dict[str, Place | None] = field(default_factory=dict)


@dataclass(frozen=True)
class _Look:
    """One transcript to look at: without a `folder` only for the one its
    session started in, else whole, its files placed in the repo at `place`."""

    transcript: _Transcript
    folder: str | None = None
    place: Place | None = None


class Comparison:
    """What the projects' sessions read, kept for as long as the page's
    process runs. One thread beside the server reads the transcripts, each
    whole and only when it changed. A question that finds more to read than
    `WAIT` seconds take answers `reading` with what is known by then."""

    def __init__(self, config: EruditionConfig):
        self.config = config
        self.vault = sessions._Vault(Path(config.vault_path))
        self.kept: dict[Path, _Kept] = {}
        self.queue: dict[Path, _Look] = {}
        self.news = threading.Condition()
        self.worker: threading.Thread | None = None
        self.stopped = False
        self.turn = 0
        self.rounds: dict[tuple[str, str], tuple[int, float]] = {}
        self.placed: dict[str, _Placed] = {}

    def document(self, path: str, view: AccountView | None) -> dict[str, Any] | None:
        """The inputs that the project note at `path` declares and how often
        each was read, and what was read often without being declared, as
        `view` may see them; None when there is neither. Raises as
        `project.document` does."""
        asked = _Question(self.config, path, view)
        asked.placed = self._placed(asked)
        read, total, is_reading = self._sessions(asked)
        return asked.answer(read, total, is_reading)

    def stop(self) -> None:
        """Read no further transcript: the server is ending."""
        with self.news:
            self.stopped = True
            self.news.notify_all()

    def _placed(self, asked: _Question) -> _Placed:
        """What earlier questions of the viewer placed, while no file of the
        vault changed: placing a folder walks the vault."""
        table, files = asked.view.table if asked.view else None, asked.files.known
        kept = self.placed.get(asked.viewer)
        if kept is None or kept.table != table or kept.files != files:
            kept = self.placed[asked.viewer] = _Placed(table, files)
        return kept

    def _sessions(self, asked: _Question) -> tuple[list[tuple[str, _Kept]], int, bool]:
        """The project's sessions that were read, each with its repo's name,
        the newest first; how many there are; and whether any is still to be
        read."""
        since, until = self._round((asked.rel, asked.viewer)), time.monotonic() + WAIT
        written, is_late = self._written(asked.view), False
        while True:
            read, total, missing = self._known(asked, written, since)
            if not missing or is_late or not self._want(missing):
                break
            is_late = not self._wait(missing, until)
        if not missing:
            with self.news:
                self.rounds.pop((asked.rel, asked.viewer), None)
        return read, total, bool(missing)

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

    def _written(self, view: AccountView | None) -> list[_Transcript]:
        """The transcripts of the last `DAYS` days that the viewer may see,
        the newest first."""
        oldest, found = time.time() - DAYS * 86400, dict[Path, _Transcript]()
        for provider in sessions.PROVIDERS.values():
            for folder in threadpage.config_dirs(Path(self.config.vault_path), view).values():
                for path in provider.transcripts(folder):
                    try:
                        status = path.stat()
                    except OSError:
                        continue
                    if status.st_mtime < oldest:
                        break
                    if access.inside(path, folder):
                        real = path.resolve()
                        found.setdefault(real, _Transcript(provider, path, real, (status.st_mtime_ns, status.st_size)))
        return sorted(found.values(), key=lambda transcript: transcript.stamp, reverse=True)

    def _known(self, asked: _Question, written: list[_Transcript], since: int) -> tuple[list[tuple[str, _Kept]], int, list[_Look]]:
        read, total, missing = list[tuple[str, _Kept]](), 0, list[_Look]()
        for transcript in written:
            if self.stopped:
                missing.append(_Look(transcript))
                break
            kept = self.kept.get(transcript.path)
            is_known = kept is not None and (kept.stamp == transcript.stamp or kept.turn >= since)
            if kept is None or (kept.folder is None and not is_known):
                missing.append(_Look(transcript))
                continue
            repo = asked.repo_of(kept.folder) if kept.folder is not None else None
            if repo is None:
                continue
            total += 1
            if is_known and kept.read is not None and kept.place == (repo, asked.projects_root):
                read.append((repo, kept))
            else:
                missing.append(_Look(transcript, kept.folder, (repo, asked.projects_root)))
            if total == MOST:
                break
        return read, total, missing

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
            record = transcript.provider.open(transcript.listed_as).read()
            roots = sessionrepo.roots(self.config, look.place[0], record.cwds)
            if not record.cwds or os.path.join(str(Path(look.place[1]).expanduser()), look.place[0]) not in roots:
                return _Kept(None, turn, None)
            return _Kept(stamp, turn, look.folder, look.place, record.words, [
                name for path in record.reads if (name := self._name(path, roots))])
        except Exception as exc:  # noqa: BLE001
            with contextlib.suppress(OSError, ValueError):
                print(f"erudition ui: a session couldn't be read for a project's inputs ({type(exc).__name__}); it isn't counted.",
                      file=sys.stderr, flush=True)
            return _Kept(None, turn, None)

    def _name(self, path: str, roots: tuple[str, ...]) -> Name | None:
        """The file a session named by `path`; None for one in neither the
        vault nor its repo. No project's repo holds the vault, nor the
        vault a project's repo (`threadpage.project_of`)."""
        rel = self.vault.relative(path)
        if rel is not None:
            return "note", rel
        in_repo = sessionrepo.repo_path(path, roots)
        return ("repo", in_repo) if in_repo else None


class _Question:
    """One question about a project's inputs: the note, the vault and the
    repo as its viewer may see them now."""

    def __init__(self, config: EruditionConfig, path: str, view: AccountView | None):
        self.config, self.view, self.vault = config, view, Path(config.vault_path)
        self.files = project._files(self.vault, view)
        self.rel, file = self.files.locate(path, (".md",))
        try:
            text = reader._read(file)
        except OSError:
            raise reader.NoNote from None
        self.note = lint.parse_note(self.rel, text, len(text))
        declared = Vault.of(config)
        self.interface = declared.interface
        project._refuse_other_types(self.rel, self.note, self.interface)
        self.projects_root = str((declared.manifest.current_host()[1] or {}).get("projects_root") or "")
        named = self.note.frontmatter.get("repo")
        self.named = named if isinstance(named, str) else ""
        self.repo = self._told_repo(self.named)
        self.is_here = self.repo is not None and self.repo.is_dir()
        self.viewer = view.account if view else access.PERSONAL
        self.placed = _Placed(None, {})
        self.notes: dict[str, str | None] = {}
        self.sizes: dict[Name, dict[str, int]] = {}
        self.may_name: dict[str, bool] = {}

    def _told_repo(self, name: str) -> Path | None:
        """The folder of a repo of which the viewer may be told anything;
        judged by its path, before it is looked for."""
        repo = roadmap.repo_folder(name, self.projects_root)
        return repo if repo and roadmap._may_read(repo, Path(self.projects_root), self.vault, self.view) else None

    def repo_of(self, folder: str) -> str | None:
        """The repo's name when a session that started in `folder` worked on
        this project."""
        folders = self.placed.folders
        if folder not in folders:
            found = sessionrepo.of(self.config, folder, self.view)
            folders[folder] = (found.repo, found.note.rel) if found else None
        repo, note = folders[folder] or (None, "")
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
        if rel not in self.notes:
            try:
                self.notes[rel] = self.files.locate(rel, (".md",))[0]
            except reader.NoNote:
                self.notes[rel] = None
        return self.notes[rel]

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
        if self.is_here and self._file(("repo", target.path)) is None:
            return {**said, "missing": True}
        return {**said, **self._size(("repo", target.path))}

    def _file(self, name: Name) -> Path | None:
        """Where a file lies now: in the repo the newest version's for `vN`,
        and none while the repo isn't here."""
        kind, path = name
        if kind == "note":
            return self.vault / path
        found = inputs.versioned(path, self.repo) if self.repo and self.is_here else None
        return self.repo / found if self.repo and found else None

    def _size(self, name: Name) -> dict[str, int]:
        """`tokens`, as the file is now; nothing for one that can't be read."""
        if name not in self.sizes:
            file = self._file(name)
            try:
                self.sizes[name] = {"tokens": round(len(reader._read(file)) / sessions.CHARS_A_TOKEN)} if file else {}
            except OSError:
                self.sizes[name] = {}
        return self.sizes[name]
