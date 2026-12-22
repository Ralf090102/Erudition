"""Which project a past session worked on, and which of the paths it named
are that project's repo's.

A session's records name every folder its shell went to, other repos and the
home folder among them, so only the checkouts of the project's own repo count.
A worktree is often deleted by the time its session is looked at: such a
folder is known by its path alone.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from erudition import lint, projectnote
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.manifest import Manifest, folded
from erudition.threadpage import project_of
from erudition.transcript import _inside, _pure
from erudition.vault import Vault


@dataclass(frozen=True)
class SessionRepo:
    """`note` is the project's, as the viewer read it; `repo` the folder name
    of its repo under this machine's projects_root."""

    note: lint.Note
    repo: str


def of(config: EruditionConfig, folder: str, view: AccountView | None) -> SessionRepo | None:
    """The project a session that started in `folder` worked on, as
    `threadpage.project_of` finds it. For a folder that is gone and in no
    repo's path, the project whose repo's folder name is one of the parts of
    its path below the home folder."""
    manifest = Vault.of(config).manifest
    repo, _ = projectnote.repo_of(manifest, folder)
    if repo is None and not os.path.isdir(folder):
        root = _projects_root(manifest)
        for name in _inside(folder, str(Path.home())) or [] if root else []:
            note = project_of(config, os.path.join(str(root), name), view)
            if note is not None:
                return SessionRepo(note, name)
        return None
    note = project_of(config, folder, view) if repo else None
    return SessionRepo(note, repo) if note is not None and repo else None


def roots(config: EruditionConfig, repo: str, folders: Iterable[str]) -> tuple[str, ...]:
    """Where `repo`'s files lie for a session that was in `folders`: the
    checkouts of `repo` among them, and its folder under projects_root. The
    longest is first, so a worktree inside the repo's folder is its own."""
    manifest = Vault.of(config).manifest
    found, gone = set(), []
    for folder in folders:
        name, checkout = projectnote.repo_of(manifest, folder)
        there = os.path.isdir(folder)
        if name is not None and folded(name) == folded(repo):
            found.add(str(checkout))
        if not there and (tree := _worktree(folder, repo)):
            found.add(tree)
        elif not there and name is None and folded(repo) in map(folded, _inside(folder, str(Path.home())) or []):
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
