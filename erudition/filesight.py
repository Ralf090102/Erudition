"""Which files outside the vault a viewer may know of, and what the page
calls the folder one lies in.

The Story names the notes a session read there, and "How it got here" each
file. An account may know of one only by where it lies, as its path is written
and with the links on it followed: of none that the disk can't be asked for,
since its path isn't whole here or its folder is gone. The personal account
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

from erudition import changes, projectnote, roadmap, sessionrepo, shellfiles
from erudition.access import AccountView
from erudition.changes import Sources
from erudition.config import EruditionConfig
from erudition.interface import InterfaceError
from erudition.manifest import ManifestError, folded
from erudition.sessions import Record, followed
from erudition.transcript import _inside, _pure
from erudition.vault import Vault
from erudition.vaultscan import Stamp, _entries, _is_link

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
    `config_dir`. All it looks at is named on `sources`. A folder that isn't
    whole here, as one on another machine, isn't asked about: the page would
    wait for that machine."""
    sources = sources or Sources()
    declared = sources.scan.setup.declared if sources.scan else Vault.of(config)
    folders = tuple(filter(shellfiles.is_whole, dict.fromkeys((record.cwd, *record.cwds))))
    on = _version(sources), tuple((sources.value(("is there", folder), partial(os.path.isdir, folder)), _above(folder, sources))
                                  for folder in folders)

    def own() -> _Repo:
        found = sessionrepo.of(config, record.cwd, view) if record.cwd in folders else None
        return _Repo(found.repo, sessionrepo.roots(config, found.repo, folders)) if found else _NO_REPO

    try:
        repo = sources.parts.once(("own repo", folders), on, own)
    except UNREADABLE as exc:
        sources.part_failed(exc)
        repo = _NO_REPO
    return FileSight(declared, view, str(config_dir), repo.roots, repo.name, sources)


class _Folder:
    """Where a folder leads and where each link in it does. It is seen at
    each look, and listed again only once something came or went in it."""

    def __init__(self, path: str) -> None:
        self.path = path
        self._listed: tuple[Stamp | None, tuple[str, ...] | None] | None = None

    def seen(self) -> tuple[Stamp | None, str, tuple[tuple[str, str], ...] | None]:
        """Its stamp, its real path, and each link's name, in the form names
        are compared in, with its target; None for a folder that can't be listed."""
        stamp = changes.stamp(Path(self.path))
        if self._listed is None or self._listed[0] != stamp:
            self._listed = stamp, self._links() if stamp else ()
        links = self._listed[1]
        return stamp, stamp.place if stamp else followed(self.path), None if links is None else tuple(
            (folded(name), followed(os.path.join(self.path, name))) for name in links)

    def _links(self) -> tuple[str, ...] | None:
        try:
            return tuple(entry.name for entry in _entries(self.path) if _is_link(entry))
        except (OSError, ValueError):
            return None


class FileSight:
    """What one viewer sees of the files outside the vault: an account those
    under `roots`, where the session's own `repo` lies, those in its config
    folder, and those in a repo of a zone it may read. All it looks at is
    named on `sources`, by folder and by repo: a thread has read a thousand
    files, and a kept document asks at each look."""

    def __init__(self, declared: Vault, view: AccountView | None, config_dir: str, roots: tuple[str, ...], repo: str = "",
                 sources: Sources | None = None) -> None:
        self.declared, self.view, self.config_dir = declared, view, config_dir
        self.own, self.sources = _Repo(repo, roots), sources or Sources()
        self._repos: dict[str, _Repo] = {}
        self._places: dict[str, tuple[bool, str, dict[str, str] | None]] = {}
        self._open: dict[str, bool] = {}
        self._hidden: dict[str, bool] = {}

    def may_see(self, path: str) -> bool:
        if self.view is None:
            return True
        if ".." in re.split(r"[\\/]", path):
            return False
        folder, real = os.path.dirname(path), self.real(path)
        return (real is not None and self._look(folder)[0] and self._is_open(folder, self.view)
                and self._is_open(os.path.dirname(real), self.view) and self._names_nothing_hidden(folder, self.view))

    def _names_nothing_hidden(self, folder: str, view: AccountView) -> bool:
        """Whether no folder on the way, wherever it leads, lies in a repo
        that is hidden from the account."""
        while not self._is_hidden(folder, view):
            above = os.path.dirname(folder)
            if above == folder:
                return True
            folder = above
        return False

    def _is_hidden(self, folder: str, view: AccountView) -> bool:
        """The folders above the session's own files aren't: it runs there."""
        if folder not in self._hidden:
            real = self._leads_to(folder)
            self._hidden[folder] = (
                self._repo_of(self._from_the_projects_root(real)) is not _NO_REPO and not self._is_open(real, view)
                and not any(_inside(root, folder) is not None for root in self._own_roots()))
        return self._hidden[folder]

    def real(self, path: str) -> str | None:
        """Where a file really lies, None when its folder can't be listed and
        for a path that isn't whole."""
        if not shellfiles.is_whole(path):
            return None
        folder, name = os.path.split(path)
        _, place, targets = self._look(folder)
        if targets is None:
            return None
        # platform: Windows also opens a file by its short name (`HIDDEN~1.MD`), which no list of the folder holds.
        return targets.get(folded(name)) or (followed(path) if "~" in name else os.path.join(place, name))

    def _look(self, folder: str) -> tuple[bool, str, dict[str, str] | None]:
        """Whether the folder is there, where it leads, and its links."""
        if folder not in self._places:
            seen = self.sources.parts.once(("folder", folder), None, lambda: _Folder(folder)).seen
            stamp, place, links = self.sources.value(("links in", folder), seen)
            self._places[folder] = stamp is not None, place, None if links is None else dict(links)
        return self._places[folder]

    def is_top(self, folder: str, top: str) -> bool:
        """Whether git, run in `folder`, takes `top` for its repo's top: the
        nearest `.git` above it lies there."""
        return shellfiles.is_whole(folder) and _above(folder, self.sources)[0] == top

    def _is_open(self, folder: str, view: AccountView) -> bool:
        """Whether the account may know of the files right in this folder."""
        if folder not in self._open:
            self._open[folder] = any(_inside(folder, root) is not None for root in self._own_roots()) or self._is_in_a_repo_of(folder, view)
        return self._open[folder]

    def _own_roots(self) -> list[str]:
        """Both as they are written and where they lead."""
        return [spelling for root in (*self.own.roots, self.config_dir) for spelling in (root, self._leads_to(root))]

    def _is_in_a_repo_of(self, folder: str, view: AccountView) -> bool:
        repo = self._repo_of(self._from_the_projects_root(folder))
        return repo is not _NO_REPO and self._may_read(repo.name, view)

    def _from_the_projects_root(self, folder: str) -> str:
        """A real path below what the projects_root leads to, as the manifest
        spells it."""
        def spell() -> str:
            named = (self.declared.manifest.current_host()[1] or {}).get("projects_root")
            root = str(Path(named).expanduser()) if named else ""
            below = _inside(folder, self._leads_to(root)) if root else None
            return folder if below is None else os.path.join(root, *below)

        return self._readable(spell, folder)

    def _leads_to(self, path: str) -> str:
        return self.sources.value(("leads to", path), partial(followed, path))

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
    """All on the disk that says which repo `folder` is in: the folder of
    the nearest `.git` above it, and what a linked worktree's says. Each
    folder on the way is named on `sources` for itself, since most share it.
    `projectnote.repo_of` takes ten times as long, and a kept document asks
    at each look."""
    here, above = "", folder
    while here != above:
        here, above = above, os.path.dirname(above)
        said = sources.value(("git in", here), partial(_git_in, here))
        if said is not None:
            return here, said
    return "", ""


def _git_in(folder: str) -> str | None:
    """What the `.git` file in a folder says, "" for a `.git` folder, None
    without either."""
    dotgit = os.path.join(folder, ".git")
    try:
        is_file = stat.S_ISREG(os.stat(dotgit).st_mode)
        return Path(dotgit).read_text(encoding="utf-8", errors="replace") if is_file else ""
    except (OSError, ValueError):
        return None


def _settle_the_origin(repo: Path) -> list[Path]:
    """The files that say what the repo's origin is: its own settings, and
    the person's, with their rewrites of it."""
    # platform: git reads both of the person's files, and the second one's folder can be named by a variable.
    persons = [Path.home() / ".gitconfig", Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "git" / "config"]
    # platform: a `.git` file names the folder that has the settings, as a submodule's does; a linked worktree's lies two below it.
    elsewhere = (_git_in(str(repo)) or "").removeprefix("gitdir:").strip()
    own = repo / elsewhere if elsewhere else repo / ".git"
    return [own / "config", *([repo / ".git", own.parent.parent / "config"] if elsewhere else []), *persons]


def _short(folder: str) -> str:
    parts = folder.split("/")
    return folder if len(folder) <= FOLDER_LIMIT or len(parts) < 3 else "/".join(("…", *parts[-2:]))
