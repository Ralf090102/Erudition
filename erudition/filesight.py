"""Which files outside the vault a viewer may know of, and what the page
calls the folder one lies in.

The Story names the notes a session read there, and "How it got here" each
file. An account may know of one only by where it lies; the personal account
may know of each. A path in the vault is the caller's to judge, however it is
spelled: it is a note's.
"""

from __future__ import annotations

import ntpath
import os
import posixpath
import re
import stat
from collections.abc import Callable
from functools import partial
from pathlib import Path, PureWindowsPath
from typing import NamedTuple, TypeVar

from erudition import projectnote, roadmap, sessionrepo
from erudition.access import AccountView
from erudition.changes import Sources
from erudition.config import EruditionConfig
from erudition.interface import InterfaceError
from erudition.manifest import ManifestError
from erudition.sessions import Record
from erudition.transcript import _inside, _pure
from erudition.vault import Vault

FOLDER_LIMIT = 40
UNREADABLE = (ManifestError, InterfaceError, OSError, UnicodeDecodeError)

T = TypeVar("T")


class _Repo(NamedTuple):
    """A repo's folder name, and where its files lie."""

    name: str
    roots: tuple[str, ...]


_NO_REPO = _Repo("", ())


def of(config: EruditionConfig, record: Record, view: AccountView | None, config_dir: Path,
       sources: Sources | None = None) -> FileSight:
    """What `view` sees of the files of the session `record`, which ran with
    `config_dir`. All it looks at is named on `sources`."""
    sources = sources or Sources()
    declared = sources.scan.setup.declared if sources.scan else Vault.of(config)
    folders = tuple(dict.fromkeys((record.cwd, *record.cwds)))
    on = _version(sources), tuple((sources.value(("is there", folder), partial(os.path.isdir, folder)), _above(folder, sources))
                                  for folder in folders)

    def own() -> _Repo:
        found = sessionrepo.of(config, record.cwd, view)
        return _Repo(found.repo, sessionrepo.roots(config, found.repo, record.cwds)) if found else _NO_REPO

    try:
        repo = sources.parts.once(("own repo", folders), on, own)
    except UNREADABLE as exc:
        sources.part_failed(exc)
        repo = _NO_REPO
    return FileSight(declared, view, str(config_dir), repo.roots, repo.name, sources)


class FileSight:
    """What one viewer sees of the files outside the vault: an account those
    under `roots`, where the session's own `repo` lies, those in its config
    folder, and those in a repo of a zone it may read."""

    def __init__(self, declared: Vault, view: AccountView | None, config_dir: str, roots: tuple[str, ...], repo: str = "",
                 sources: Sources | None = None) -> None:
        self.declared, self.view, self.config_dir = declared, view, config_dir
        self.own, self.sources = _Repo(repo, roots), sources or Sources()
        self._repos: dict[str, _Repo] = {}

    def may_see(self, path: str) -> bool:
        if self.view is None:
            return True
        if ".." in re.split(r"[\\/]", path):
            return False
        if sessionrepo.repo_path(path, self.own.roots) or _inside(path, self.config_dir):
            return True
        repo = self._repo_of(os.path.dirname(path))
        return repo is not _NO_REPO and self._may_read(repo.name, self.view)

    def folder(self, path: str) -> str:
        """The folder of a file `may_see` lets through: below its repo, the
        repo's name for one at its top, else from the home folder. A long one
        is its last two parts."""
        path = (ntpath if isinstance(_pure(path), PureWindowsPath) else posixpath).normpath(path)
        for repo in (self.own, self._repo_of(os.path.dirname(path))):
            if below := sessionrepo.repo_path(path, repo.roots):
                return _short(below.rpartition("/")[0] or repo.name)
        folder = _pure(path).parent
        home = _inside(str(folder), str(Path.home()))
        return _short(folder.as_posix() if home is None else "/".join(("~", *home)))

    def _repo_of(self, folder: str) -> _Repo:
        if folder not in self._repos:
            self._repos[folder] = self._found(folder)
        return self._repos[folder]

    def _found(self, folder: str) -> _Repo:
        def find() -> _Repo:
            name, checkout = projectnote.repo_of(self.declared.manifest, folder)
            return _Repo(name, (str(checkout),)) if name else _NO_REPO

        on = _version(self.sources), _above(folder, self.sources)
        return self._readable(lambda: self.sources.parts.once(("repo at", folder), on, find), _NO_REPO)

    def _may_read(self, repo: str, view: AccountView) -> bool:
        def judge() -> bool:
            root = Path((self.declared.manifest.current_host()[1] or {})["projects_root"]).expanduser()
            on = _version(self.sources), tuple(map(self.sources.stamp, _settle_the_origin(root / repo)))
            return self.sources.parts.once(("may read", repo), on, lambda: roadmap._may_read(root / repo, root, self.declared.path, view))

        return self._readable(judge, False)

    def _readable(self, find: Callable[[], T], unread: T) -> T:
        try:
            return find()
        except UNREADABLE as exc:
            self.sources.part_failed(exc)
            return unread


def _version(sources: Sources) -> int | None:
    return sources.scan.version if sources.scan else None


def _above(folder: str, sources: Sources) -> tuple[str, str]:
    """All on the disk that says which repo `folder` is in, named on
    `sources`: the nearest `.git` above it. `projectnote.repo_of` takes ten
    times as long, and a kept document asks at each look."""
    return sources.value(("git above", folder), partial(_git_above, folder))


def _git_above(folder: str) -> tuple[str, str]:
    """The folder of the nearest `.git`, and what a linked worktree's says."""
    here, above = "", folder
    while here != above:
        here, above = above, os.path.dirname(above)
        dotgit = os.path.join(here, ".git")
        try:
            is_link = stat.S_ISREG(os.stat(dotgit).st_mode)
            return here, Path(dotgit).read_text(encoding="utf-8", errors="replace") if is_link else ""
        except (OSError, ValueError):
            continue
    return "", ""


def _settle_the_origin(repo: Path) -> list[Path]:
    """The files that say what the repo's origin is: its own settings, and
    the person's, with their rewrites of it."""
    # platform: git reads both of the person's files, and the second one's folder can be named by a variable.
    persons = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return [repo / ".git" / "config", Path.home() / ".gitconfig", persons / "git" / "config"]


def _short(folder: str) -> str:
    parts = folder.split("/")
    return folder if len(folder) <= FOLDER_LIMIT or len(parts) < 3 else "/".join(("…", *parts[-2:]))
