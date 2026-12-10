"""Which repo a path belongs to when it sits in a linked git worktree.

A linked worktree (`git worktree add`, T3 Code's `~/.t3/worktrees/...`, a
repo's own `.worktrees/`) is the same repo as its main checkout, but its
folder can live anywhere and be named anything. Everything that maps a path
to a repo by its folder under `projects_root` asks `in_projects_root` first, so
a session in a worktree gets the project, zone and access of its main
checkout. Git's own files are read instead of running git, because the
ticket gate asks on every edit.
"""

from __future__ import annotations

import os
from pathlib import Path


def linked_worktree(path: str | Path) -> tuple[Path, Path] | None:
    """(worktree root, main checkout) when the absolute `path` is inside a
    linked worktree of a repo that has a main checkout; None for a relative
    path, a main checkout, a submodule, a worktree of a bare repo, a path
    outside git, or a `.git` file that can't be read."""
    given = Path(path).expanduser()
    if not given.is_absolute():
        return None
    here = Path(os.path.normpath(given))
    for folder in (here, *here.parents):
        dotgit = folder / ".git"
        if dotgit.is_dir():
            return None
        if dotgit.is_file():
            return _main_of(folder, dotgit)
    return None


def in_projects_root(path: str | Path, projects_root: str | Path) -> tuple[Path, Path | None]:
    """(the path to judge `path` by, its linked worktree's root or None).
    A path in a linked worktree whose main checkout is under
    `projects_root` moves to the same place in that checkout, spelled from
    `projects_root` even when git recorded it through resolved symlinks;
    any other path, including a worktree of a repo outside `projects_root`,
    is judged as given."""
    found = linked_worktree(path)
    if found is None:
        return Path(path), None
    worktree, main = found
    moved = main / Path(os.path.normpath(Path(path).expanduser())).relative_to(worktree)
    root = Path(os.path.abspath(Path(projects_root).expanduser()))
    for spelling in (root, Path(os.path.realpath(root))):
        if _below(moved, spelling):
            return root / moved.relative_to(spelling), worktree
    return Path(path), None


def _below(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return path != root


def _main_of(folder: Path, dotgit: Path) -> tuple[Path, Path] | None:
    # platform: git, a linked worktree's `.git` file holds `gitdir: <repo>/.git/worktrees/<name>`
    # platform: git, that folder's `commondir` names the shared `.git`; a submodule's gitdir has none
    try:
        line = dotgit.read_text(encoding="utf-8").strip()
        if not line.startswith("gitdir:"):
            return None
        gitdir = Path(os.path.normpath(folder / line[len("gitdir:"):].strip()))
        common = (gitdir / "commondir").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    shared = Path(os.path.normpath(gitdir / common))
    if shared.name != ".git" or not shared.is_dir():
        return None
    return folder, shared.parent
