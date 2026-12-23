"""Which project a past session worked on, and which of the paths it named
are that project's repo's.

A session's records name every folder its shell went to, other repos and the
home folder among them, so only the checkouts of the project's own repo count.
A worktree is often deleted by the time its session is looked at: such a
folder is known by its path alone.

`of` and `roots` are for one session, and read the vault and the disk as they
are. `Projects` is for many: it goes by the notes the caller has read, and
has each thing that only the disk can say (`Lies`) asked for by its name.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Hashable, Iterable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from erudition import access, hook_account, lint, projectnote, threadpage
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.manifest import Manifest, folded
from erudition.threadpage import project_of
from erudition.transcript import _inside, _pure
from erudition.vault import Vault
from erudition.vaultscan import Scan

Ask = Callable[[Hashable, Callable[[], Any]], Any]
"""`changes.Sources.value`: what the second gives, under a name by which it is
asked for again at the next look."""


@dataclass(frozen=True)
class SessionRepo:
    """`note` is the project's, as the viewer read it; `repo` the folder name
    of its repo under this machine's projects_root."""

    note: lint.Note
    repo: str


class Lies(NamedTuple):
    """What the disk says of a folder: the repo that git's files there make
    it a part of, with the top of that checkout, None for both outside the
    projects folder; and whether the folder is there. Where git's files can't
    be read it says what it says where there are none, so nothing that lasts
    may be made of it: it is asked for anew each time."""

    repo: str | None
    checkout: str | None
    is_here: bool


def lies(manifest: Manifest, folder: str) -> Lies:
    repo, checkout = projectnote.repo_of(manifest, folder)
    return Lies(repo, str(checkout) if repo else None, os.path.isdir(folder))


def of(config: EruditionConfig, folder: str, view: AccountView | None) -> SessionRepo | None:
    """The project a session that started in `folder` worked on, as
    `threadpage.project_of` finds it. For a folder that is gone and in no
    repo's path, the project whose repo's folder name is one of the parts of
    its path below the home folder."""
    manifest = Vault.of(config).manifest
    for name, path in _looked_for(manifest, folder, lies(manifest, folder)):
        note = project_of(config, path, view)
        if note is not None:
            return SessionRepo(note, name)
    return None


def _looked_for(manifest: Manifest, folder: str, found: Lies) -> list[tuple[str, str]]:
    """The folders whose project a session in `folder` can have worked on, the
    first that has one counts, each after its repo's name."""
    if found.repo:
        return [(found.repo, folder)]
    root = None if found.is_here else _projects_root(manifest)
    return [(name, os.path.join(str(root), name)) for name in _inside(folder, str(Path.home())) or []] if root else []


class Projects:
    """The projects of one state of the vault that a viewer may log to: `of`
    and `roots` for many sessions, with nothing read from the vault again.
    What it says follows from the notes and the settings of that state and
    from what `ask` gives, and it keeps nothing of the latter."""

    def __init__(self, scan: Scan, view: AccountView | None):
        """`view` has the same `scan`."""
        declared = scan.setup.declared
        self.vault, self.manifest = scan.vault, declared.manifest
        folder = declared.interface.folders.projects if declared.interface else access.DEFAULT_PROJECTS_NOTES
        names = view.projects(folder) if view else [Path(rel).stem for rel in access._project_notes(scan.vault, folder, scan)]
        self._notes = {name: _note_in(scan, view, folder, name) for name in names}
        self._by_repo: dict[str, str | None] = {}

    @classmethod
    def in_scan(cls, scan: Scan, view: AccountView | None) -> Projects:
        """Made once for a state of the vault and an account."""
        derived = scan.derived_for(view) if view else scan.derived
        return derived.once("the projects that sessions work on", None, partial(cls, scan, view))

    def of(self, folder: str, ask: Ask) -> tuple[str, str] | None:
        """The repo's name and the path of the project's note, as `of` above
        finds them for a session that started in `folder`."""
        here = self._lies(folder, ask)
        for name, path in _looked_for(self.manifest, folder, here):
            repo = (here if path == folder else self._lies(path, ask)).repo
            note = self._note_of(repo) if repo else None
            if repo and note and ask(("apart from the vault", path), partial(_is_apart, self.manifest, self.vault, path, repo)):
                return name, note
        return None

    def roots(self, repo: str, folders: Iterable[str], ask: Ask) -> tuple[str, ...]:
        return _roots(self.manifest, repo, {folder: self._lies(folder, ask) for folder in folders})

    def _lies(self, folder: str, ask: Ask) -> Lies:
        found: Lies = ask(("lies", folder), partial(lies, self.manifest, folder))
        return found

    def _note_of(self, repo: str) -> str | None:
        """The path of the note `threadpage.project_of` takes for a repo."""
        if repo not in self._by_repo:
            mapped = self.manifest.automation.project_for(repo)
            self._by_repo[repo] = self._notes[mapped][0] if mapped in self._notes else next(
                (rel for rel, named in self._notes.values() if rel and threadpage._names_repo(named, repo)), None)
        return self._by_repo[repo]


def _note_in(scan: Scan, view: AccountView | None, folder: str, name: str) -> tuple[str | None, object]:
    """The path of a project's note and its `repo:`. A note that can't be read
    makes another state of the vault as soon as it can."""
    try:
        note = threadpage._project_note(scan, view, folder, name)
    except OSError:
        note = None
    return (note.rel, note.frontmatter.get("repo")) if note else (None, None)


def _is_apart(manifest: Manifest, vault: Path, folder: str, repo: str) -> bool:
    """Neither the folder in the vault nor the vault in the repo."""
    root = _projects_root(manifest)
    return root is not None and not hook_account.inside(folder, vault) and not hook_account.inside(str(vault), root / repo)


def roots(config: EruditionConfig, repo: str, folders: Iterable[str]) -> tuple[str, ...]:
    """Where `repo`'s files lie for a session that was in `folders`: the
    checkouts of `repo` among them, and its folder under projects_root. The
    longest is first, so a worktree inside the repo's folder is its own."""
    manifest = Vault.of(config).manifest
    return _roots(manifest, repo, {folder: lies(manifest, folder) for folder in folders})


def _roots(manifest: Manifest, repo: str, folders: Mapping[str, Lies]) -> tuple[str, ...]:
    found, gone = set(), []
    for folder, (name, checkout, is_here) in folders.items():
        if name is not None and folded(name) == folded(repo):
            found.add(str(checkout))
        if not is_here and (tree := _worktree(folder, repo)):
            found.add(tree)
        elif not is_here and name is None and folded(repo) in map(folded, _inside(folder, str(Path.home())) or []):
            gone.append(folder)
    found |= {folder for folder in gone if not any(folder != other and _inside(folder, other) is not None for other in gone)}
    root = _projects_root(manifest)
    if root:
        found.add(os.path.join(str(root), repo))
    return tuple(sorted(found, key=lambda path: (-len(_pure(path).parts), path)))


def repo_path(path: str, roots: Iterable[str]) -> str | None:
    """`path` as the repo has it, with `/`; None outside every root."""
    below = next((parts for root in roots if (parts := _inside(path, root)) is not None), None)
    return "/".join(below) if below and ".." not in below else None


def _projects_root(manifest: Manifest) -> Path | None:
    raw = (manifest.current_host()[1] or {}).get("projects_root")
    return Path(raw).expanduser() if raw else None


def _worktree(folder: str, repo: str) -> str | None:
    """The top of the worktree of `repo` that `folder` was in, by where the
    programs put them."""
    # platform: T3 Code makes a worktree at `<its home>/worktrees/<repo>/<name>`, Claude Code at `<repo>/.claude/worktrees/<name>`.
    parts = _pure(folder).parts
    for at, part in enumerate(parts):
        if part != "worktrees":
            continue
        t3, claude = parts[at + 1 : at + 2], parts[max(at - 2, 0) : at]
        if t3 and folded(t3[0]) == folded(repo) and len(parts) > at + 2:
            return str(_pure(folder).__class__(*parts[: at + 3]))
        if len(claude) == 2 and claude[1] == ".claude" and folded(claude[0]) == folded(repo) and len(parts) > at + 1:
            return str(_pure(folder).__class__(*parts[: at + 2]))
    return None
