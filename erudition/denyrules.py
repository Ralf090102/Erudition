"""Claude Code deny rules for non-personal accounts.

`regenerate` rewrites the `permissions.deny` entries Erudition owns in each
non-personal account's `settings.json` on this host, from the approved
access table, so a work account can't read the vault or a repo it has no
grant on with Claude Code's own tools. No other module defines deny rules.

An account is denied `Read` and `Edit` on the vault, and on every folder
under the host's `projects_root` whose `access.repo_zone` is `personal` or a
zone the account can't read; a folder in a zone it can read but not write is
denied `Edit` only (v6/11), which Claude Code applies to every file-editing
tool. Outside the vault and the repos it is denied every other account's
saved conversations, T3 Code's database, logs, backups and page captures,
T3 Code's worktrees of repos it can't read, and the personal account's copy
of the vault's memories (v14/05); its own config folder never gets a rule.
What is reached by a link, a junction or a short name of Windows' is denied
where that leads as well as it is written (v21/19); see
`_Worktrees.keeps_open` for a link that any account can make.
Claude Code applies a changed deny list to a session that is already
running (v6/06 spike).

Which rules are Erudition's lives in the vault, at
`.erudition/deny-<account>.json`, out of the account's reach: a rule that
was in `settings.json` before Erudition first wanted it is the user's and is
never removed. Rules that are added are in the record first, so a run cut off
between the two files leaves none that nobody owns. The record also holds the folders only some processes can
see (a T3 Code home or memory folder set by variable), so a hook without the
variable doesn't drop their rules, and a fingerprint of the lock, of the
repos under `projects_root` (folder and origin), of the live hints below and
of the rules outside both; a run whose fingerprint matches, with every wanted rule still in place,
changes nothing. `RULES_VERSION` is part of the fingerprint, so a release
that changes which rules a table yields regenerates once on upgrade.

The rules come from the table the caller passes, which is always the
approved lock, never the live manifest, or the table an approval is about to
write there. A rule is dropped only while the lock holds that table: a run
that is late, or early, can add rules and takes none away. The live manifest's
`[automation.projects]` map is read only to find personal repos, so it can
add a deny rule but never drop one. While it can't be read no rule is dropped
at all: the repo of any rule may be a personal one that only it names. A repo
that only the map names is personal here while its project note can't be found
(v21/19); such a repo is judged anew by every run, since a note can come back.
"""

from __future__ import annotations

import codecs
import contextlib
import errno
import functools
import hashlib
import json
import math
import os
import queue
import re
import stat
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import NamedTuple, TypeVar

from erudition import access, config, dailynote, logline, programs
from erudition.access import PERSONAL, AccessTable
from erudition.git_utils import git_output, in_projects_root, linked_worktree
from erudition.manifest import DEFAULT_MANIFEST_PATH, Manifest, folded, host_key, same_path_key
from erudition.vault import Vault

_Read = TypeVar("_Read")

# platform: Windows refuses to open a file in the moment another program replaces it.
HELD_SECONDS = 5.0 if sys.platform == "win32" else 0.0

RULES_VERSION = 5
"""1: 0.7.0–0.7.1. 2: read-only repos keep their `Edit` rule (0.7.2).
3: other accounts' conversations and T3 Code's records (0.14.0). 4 and 5:
all of them also where links lead to them, spelled as ranges (0.23.0)."""

_OVERTAKEN_AT_MOST = 5

CONVERSATIONS = ("projects/**", "history.jsonl", "file-history/**", "plans/**", "tasks/**", "todos/**",
                 "paste-cache/**", "image-cache/**", "debug/**")
"""What Claude Code saves of an account's sessions, in its config folder. The
rest (skills, settings) stays readable: shared skills are linked from there."""

T3_RECORDS = ("userdata/*.sqlite*", "userdata/logs/**", "userdata/db-backup/**", "userdata/browser-artifacts/**")
"""What T3 Code saves of every account's threads, in its home. Its
`attachments/` stays readable: pasted images are opened from it."""


@dataclass(frozen=True)
class Change:
    """One rule added to or removed from one account's settings."""

    account: str
    settings: Path
    rule: str
    added: bool


class Rewritten(NamedTuple):
    """`skipped`: why, for each account whose rules aren't all in line."""

    changes: list[Change]
    skipped: dict[str, str]


class DenyRulesError(RuntimeError):
    """A settings or record file Erudition won't rewrite (unreadable, not a
    JSON object), or something the rules depend on that can't be read."""


_given_up: dict[Path, float] = {}
_AT_MOST: ContextVar[float] = ContextVar("at most", default=math.inf)


@contextmanager
def waiting_at_most(seconds: float) -> Iterator[None]:
    """For a caller that has to answer in time: no file is waited for longer."""
    token = _AT_MOST.set(seconds)
    try:
        yield
    finally:
        _AT_MOST.reset(token)


def when_free(read: Callable[[], _Read], path: Path) -> _Read:
    """`read()` of `path`, again for a moment while another program holds it.
    Right after a wait in vain it is tried once: the guard asks anew for each
    push of a command."""
    waited = time.monotonic() - _given_up.get(path, -math.inf) <= HELD_SECONDS
    try:
        return dailynote._retrying(read, path, 0 if waited else min(HELD_SECONDS, _AT_MOST.get()))
    except PermissionError:
        if not waited:
            _given_up[path] = time.monotonic()
        raise


def approved_now(vault: Path) -> AccessTable | None:
    """The table the lock holds now, waited for while another program has the
    file; None when there is none or it can't be read."""
    path = vault / access.LOCK_PATH
    try:
        lock = access.parse_lock(when_free(lambda: path.read_text(encoding="utf-8"), path))
    except (OSError, UnicodeError):
        return None
    return lock if isinstance(lock, AccessTable) else None


def record_path(vault: Path, account_id: str) -> Path:
    return vault / dailynote.WORKDIR / f"deny-{account_id}.json"


class _Setting(NamedTuple):
    """One line of a git config: the scope it was read in, its name as git
    writes it, its value."""

    scope: str
    key: str
    value: str

    @property
    def is_an_include(self) -> bool:
        return self.key.startswith(("include.", "includeif."))


_ORIGIN_SETTINGS = r"^(remote\.origin\.url|url\..*\.insteadof|include(if\..*)?\.path|core\.repositoryformatversion)$"
"""What decides a repo's origin URL. The last is in every repo's config, so
a repo without the others still gets an answer."""

_REPOS_OWN = ("local", "worktree")

ASKED_AT_ONCE = 10
REPO_SECONDS = 10.0
"""What all the questions to one repo of a survey have together: what one question has elsewhere."""


class _Survey:
    """The gits that ask for the origins of many repos at once. Whoever waits
    for them can end them all. Each repo has a time of its own from its turn
    on: one that hangs takes none from those that come after it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: set[subprocess.Popen] = set()
        self._is_over = False
        self._turn = threading.local()
        self._closes_files = programs.closes_files()

    def begins(self) -> None:
        """This thread asks its next repo."""
        self._turn.until = time.monotonic() + REPO_SECONDS

    def git_output(self, folder: Path, *args: str) -> str | None:
        """git's answer, None when it has none by the end of the repo's time."""
        left = self._turn.until - time.monotonic()
        return git_output(folder, *args, timeout=left, run=self._run) if left > 0 else None

    def _run(self, argv: list[str], *, input: str, timeout: float, capture_output: bool, **options) -> subprocess.CompletedProcess:
        """As `subprocess.run`, for a git that `end` reaches. They are started
        one at a time, so none is given what another is being made with."""
        with self._lock:
            if self._is_over:
                raise subprocess.TimeoutExpired(argv, 0)
            git = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **{**options, "close_fds": self._closes_files})
            self._running.add(git)
        with git:
            try:
                out, err = git.communicate(input, timeout=timeout)
            except BaseException:
                git.kill()
                raise
            finally:
                with self._lock:
                    self._running.discard(git)
        return subprocess.CompletedProcess(argv, git.returncode, out, err)

    def end(self) -> None:
        with self._lock:
            self._is_over = True
            for git in self._running:
                git.kill()


_SURVEY: ContextVar[_Survey | None] = ContextVar("survey", default=None)


def _config(folder: Path, *args: str) -> str | None:
    survey = _SURVEY.get()
    return (survey.git_output if survey else git_output)(folder, "config", *args)


def _origins_of(folders: list[Path]) -> list[str | None]:
    """`origin_of` each, in their order. They are asked at once, by as many
    threads as the machine has cores and `ASKED_AT_ONCE` at most, or by fewer
    when it gives no more. A repo that didn't answer within `REPO_SECONDS` has
    no origin, as one that can't be asked. No git is left when this ends, also
    by Ctrl-C; only a signal that ends this process at once leaves some.
    Raises what the first of them raised."""
    origins: list[str | None] = [None] * len(folders)
    failed: list[BaseException] = []
    gits = _Survey()
    waiting: queue.SimpleQueue[int] = queue.SimpleQueue()
    for n in range(len(folders)):
        waiting.put(n)

    def ask() -> None:
        while not failed:
            try:
                n = waiting.get_nowait()
            except queue.Empty:
                return
            try:
                gits.begins()
                origins[n] = origin_of(folders[n])
            except BaseException as exc:  # noqa: BLE001
                failed.append(exc)
                gits.end()

    token = _SURVEY.set(gits)
    others = [threading.Thread(target=copy_context().run, args=(ask,), daemon=True)
              for _ in range(min(os.cpu_count() or 1, ASKED_AT_ONCE, len(folders)) - 1)]
    try:
        with contextlib.suppress(RuntimeError):  # platform: "can't start new thread"
            for other in others:
                other.start()
        ask()
        for other in others:
            if other.ident is not None:
                other.join()
    finally:
        _SURVEY.reset(token)
        gits.end()
        for other in others:
            if other.ident is not None:
                other.join()
    if failed:
        raise failed[0]
    return origins


def _origin_settings(folder: Path, *options: str) -> list[_Setting] | None:
    """`folder`'s settings of that kind in git's order; None when git fails."""
    said = _config(folder, *options, "--show-scope", "-z", "--get-regexp", _ORIGIN_SETTINGS)
    if said is None:
        return None
    fields = said.split("\0")
    return [_Setting(scope, *named.partition("\n")[::2]) for scope, named in zip(fields[::2], fields[1::2], strict=False)]


def _asked_apart(folder: Path) -> list[_Setting]:
    """The same with the person's includes followed and the repo's not, from
    a git that can't say where a setting stands."""
    # platform: git has no `--show-scope` before 2.26.
    said = ((scope, _config(folder, f"--{scope}", f"--{includes}", "-z", "--get-regexp", _ORIGIN_SETTINGS) or "")
            for scope, includes in (("system", "includes"), ("global", "includes"), ("local", "no-includes")))
    return [_Setting(scope, *named.partition("\n")[::2]) for scope, settings in said for named in settings.split("\0")[:-1]]


def _without_the_repos_includes(folder: Path) -> list[_Setting]:
    """The same settings when the repo's config includes a file, or can't be
    read for one: only the person's config has its includes followed. Each
    is read on its own, since a file the repo includes can change which of
    the person's conditional includes apply."""
    plain = _origin_settings(folder, "--no-includes")
    if plain is None:
        return _asked_apart(folder)
    persons: list[_Setting] = []
    for scope in ("system", "global"):
        own = [setting for setting in plain if setting.scope == scope]
        followed = _origin_settings(folder, f"--{scope}", "--includes") if any(s.is_an_include for s in own) else None
        persons += followed or own
    return persons + [setting for setting in plain if setting.scope not in ("system", "global")]


def _rewritten(url: str, settings: list[_Setting]) -> str:
    """`url` after the person's `url.<base>.insteadOf`, as git applies it:
    the longest match, once, and of two alike the base named first."""
    written: dict[str, list[str]] = {}
    for scope, key, value in settings:
        if key.startswith("url.") and scope not in _REPOS_OWN:
            written.setdefault(key.removeprefix("url.").removesuffix(".insteadof"), []).append(value)
    matches = [(prefix, base) for base, prefixes in written.items() for prefix in prefixes if url.startswith(prefix)]
    prefix, base = max(matches, key=lambda match: len(match[0]), default=("", ""))
    return base + url.removeprefix(prefix)


def origin_of(folder: Path) -> str | None:
    """The `origin` URL of the repo at `folder` itself (not a parent repo),
    or None when it has no `.git` or no origin. It is git's own answer, with
    the person's rewrites and includes, except that a repo's own config can't
    claim another repo's: its includes aren't followed and its `insteadOf`
    isn't applied, since a session can write that file (v21/05). Whoever
    judges a repo by its origin asks here."""
    if not _kind(folder / ".git"):
        return None
    settings = _origin_settings(folder)
    if settings is None or any(s.is_an_include and s.scope in _REPOS_OWN for s in settings):
        settings = _without_the_repos_includes(folder)
    urls: list[str] = []
    for setting in settings:
        if setting.key == "remote.origin.url":
            urls = [*urls, setting.value] if setting.value else []
    return _rewritten(urls[0], settings) if urls else None


_NOWHERE = 0


def _asked(path: Path) -> int:
    """The kind of file `path` leads to, as `stat.S_IFMT` names it; `_NOWHERE`
    when nothing is there, which goes for a loop of links too. Raises for one
    that can't be asked about."""
    try:
        return stat.S_IFMT(path.stat().st_mode)
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return _NOWHERE
    except OSError as exc:
        # platform: Windows says 1921 of a loop of links, and gives it the errno of any bad argument.
        if exc.errno == errno.ELOOP or getattr(exc, "winerror", None) == 1921:
            return _NOWHERE
        raise DenyRulesError(f"can't read {path}: {exc}") from exc


def _kind(path: Path) -> int | None:
    """`_asked`, or None for what can't be asked about."""
    try:
        return _asked(path)
    except DenyRulesError:
        return None


def _real(path: Path) -> Path:
    """Where links, junctions and short names on the way to `path` lead;
    `path` itself when only the letters' case differs, or when no file can
    have such a path."""
    try:
        real = Path(os.path.realpath(path))
    except ValueError:
        return path
    return path if same_path_key(str(real)) == same_path_key(str(path)) else real


def _linked_repo(folder: Path) -> Path | None:
    """The repo that `folder`, right in `projects_root`, is a link to; None
    when it is no link, or one to a folder that is no repo."""
    real = _real(folder)
    return None if real in (folder, _real(folder.parent) / folder.name) or _kind(real / ".git") == _NOWHERE else real


def repo_folders(root: Path | None) -> list[Path]:
    """The folders in `root`, but for a program's own, which are named with a
    dot and hold no `.git`; none when `root` isn't there. Raises when it can't
    be asked about: it may hold repos. So may an entry, which counts as a
    folder then: it has no origin that can be read, so it is personal, and it
    keeps nobody's other rules back."""
    return [p for p in _folders(root) if not _is_dotted(p) or _kind(p / ".git") != _NOWHERE]


def _folders(root: Path | None) -> list[Path]:
    if root is None or _asked(root) != stat.S_IFDIR:
        return []
    return sorted(p for p in root.iterdir() if _kind(p) in (stat.S_IFDIR, None))


Survey = list[tuple[Path, "str | None"]]
Hints = tuple[Mapping[str, str], str]


class HintsUnread(DenyRulesError):
    """The live hints can't all be read; `known` is what can, and `hides_repos`
    whether the rest may say of a repo that it is personal."""

    def __init__(self, known: Hints, hides_repos: bool, why: Exception | str) -> None:
        super().__init__(f"can't read which repos the live manifest calls personal: {why}")
        self.known = known
        self.hides_repos = hides_repos


@dataclass(frozen=True)
class _Live:
    """The live hints, what a repo that no zone claims counts as, and the
    `noteless` repos, which only the deny rules ask for. Good for one run: it
    keeps the answers of `note_of`, each a search through all projects."""

    projects: Mapping[str, str]
    notes: str
    unclaimed: str | None = None
    noteless: frozenset[str] = frozenset()
    _notes_of: dict[str, str | None] = field(default_factory=dict, compare=False)

    def note_of(self, table: AccessTable, vault: Path, project: str) -> str | None:
        if project not in self._notes_of:
            self._notes_of[project] = access.project_note(table, vault, project, self.notes)
        return self._notes_of[project]


def survey(root: Path | None) -> Survey:
    """Every folder under `root` with its `origin` URL: how many repos are
    judged at once (`_origins_of`). Its threads see the context variables of
    whoever asks."""
    folders = repo_folders(root)
    return list(zip(folders, _origins_of(folders), strict=True))


def _asked_again(repos: Survey, root: Path | None, stale: set[str]) -> Survey:
    """`repos` as they are now, as far as the `stale` rules hang on them: git
    takes its time for each origin and the vault's lock is held meanwhile, so
    only a folder that is new or that one of those rules names is asked."""
    known = {folder: origin for folder, origin in repos if stale.isdisjoint(_repo_rules(folder))}
    folders = repo_folders(root)
    unknown = [folder for folder in folders if folder not in known]
    known |= zip(unknown, _origins_of(unknown), strict=True)
    return [(folder, known[folder]) for folder in folders]


def live_manifest(vault: Path, approved: Collection[str] | None) -> Manifest:
    """The live manifest. Raises whatever keeps it from being read, also when
    it is missing or empty, or names no account and no project any more as a
    bad merge leaves it, though accounts were `approved` from it: those of
    the table that the caller judges by (None: there is none), since the lock,
    read again, may be gone in the same checkout."""
    path = vault / DEFAULT_MANIFEST_PATH

    def read() -> Manifest:
        with contextlib.suppress(FileNotFoundError):
            path.stat()
        manifest = Vault(vault).manifest
        if set(approved or ()) - {PERSONAL} and not manifest.access_source.get("accounts") and not manifest.automation.projects:
            is_bare = manifest == Manifest() and not manifest.access_source
            raise DenyRulesError(f"{DEFAULT_MANIFEST_PATH} " + (
                "is missing or empty" if is_bare else "names no account and no project any more"))
        return manifest

    return when_free(read, path)


def live_hints(vault: Path, approved: Collection[str] | None = None) -> Hints:
    """The live manifest's `[automation.projects]` and the note interface's
    projects folder. Raises HintsUnread when either can't be read: without
    them a personal repo may look like one nobody claims. `approved` as in
    `live_manifest`."""
    known: Hints = {}, access.DEFAULT_PROJECTS_NOTES
    hides_repos = True
    try:
        manifest = live_manifest(vault, approved)
        known = manifest.automation.projects, access.DEFAULT_PROJECTS_NOTES
        hides_repos = bool(manifest.automation.projects)
        interface = when_free(lambda: Vault.with_manifest(vault, manifest).interface, vault / (manifest.notes_interface or ""))
    except Exception as exc:  # noqa: BLE001
        raise HintsUnread(known, hides_repos, not_utf8(vault, exc) if isinstance(exc, UnicodeError) else exc) from exc
    return known[0], interface.folders.projects.strip("/") if interface else known[1]


def not_utf8(vault: Path, exc: UnicodeError) -> str:
    """`exc` doesn't say which file it is about. PowerShell 5 and older
    editors on Windows save in UTF-16 or in the machine's code page."""
    named = []
    for path in sorted((vault / access.LOCK_PATH).parent.glob("*.toml")):
        try:
            path.read_bytes().decode()
        except UnicodeDecodeError:
            named.append(path.relative_to(vault).as_posix())
        except OSError:
            continue
    return f"{' and '.join(named) or 'A file of the vault'} isn't UTF-8 text ({exc}). Save it as UTF-8."


def _repo_hints(vault: Path, table: AccessTable) -> _Live:
    """`live_hints` for judging repos. The projects folder is where a mapped
    repo's note is looked for: with no repo mapped, none hangs on it."""
    try:
        return _Live(*live_hints(vault, table.accounts))
    except HintsUnread as exc:
        if exc.hides_repos:
            raise
        return _Live(*exc.known)


def _hints_or_closed(vault: Path, table: AccessTable) -> _Live:
    try:
        return _repo_hints(vault, table)
    except HintsUnread as exc:
        return _Live(*exc.known, unclaimed=PERSONAL)


def folder_zone(table: AccessTable, folder: Path, root: Path, vault: Path) -> str | None:
    """`access.repo_zone` of the repo at `folder` under `root`, judged with
    its origin and the vault's live hints. While those can't be read, a repo
    that no zone claims is personal: they may be what says so."""
    return _survey_zone(table, folder, origin_of(folder), root, vault, _hints_or_closed(vault, table))


def repo_zones(table: AccessTable, vault: Path, repos: Survey) -> dict[str, str | None]:
    """By name the zone that the deny rules judge each repo of this machine by."""
    live = _with_noteless(table, vault, repos, _hints_or_closed(vault, table))
    return {folder.name: PERSONAL if folder.name in live.noteless else _survey_zone(
        table, folder, origin, folder.parent, vault, live) for folder, origin in repos}


def judged_root(vault: Path, table: AccessTable, host: str | None) -> Path | None:
    """The projects folder whose repos the rules on this machine deny now, by
    the approved `table`; where that knows none for `host`, by an account's
    record: the machine had another name then."""
    if root := table.projects_root(host):
        return root
    for account_id in _recorded(vault):
        with contextlib.suppress(DenyRulesError):
            if isinstance(known := _read_json(record_path(vault, account_id)).get("projects_root"), str):
                return Path(known)
    return None


def noteless(table: AccessTable, vault: Path, repos: Survey, live: _Live) -> dict[Path, str]:
    """The repos that nothing but `[automation.projects]` names, each with
    the project it is mapped to, where that project's note can't be found.
    Whose they are isn't known, so their deny rules are a personal repo's;
    the guards leave them unjudged."""
    return {folder: project for folder, project in _by_the_map_alone(table, repos, live).items()
            if live.note_of(table, vault, project) is None}


def _by_the_map_alone(table: AccessTable, repos: Survey, live: _Live) -> dict[Path, str]:
    mapped = {same_path_key(repo): project for repo, project in live.projects.items() if project}
    return {folder: project for folder, origin in repos if (project := mapped.get(same_path_key(folder.name)))
            and access.repo_zone(table, folder, origin, folder.parent) is None}


def _fileless(table: AccessTable, vault: Path, repos: Survey, live: _Live) -> frozenset[str]:
    """Those of the `noteless` repos whose project has no file where its note
    would lie. None is read for that, and such a project gets its note only
    with one."""
    alone = _by_the_map_alone(table, repos, live)
    mapped, there = {folded(project.strip()) for project in alone.values()}, set()
    if alone:
        with contextlib.suppress(OSError):
            for first in _folders_in(vault / live.notes.strip("/")):
                there |= {folded(folder.name) for folder in (first, *_folders_in(first))
                          if folded(folder.name) in mapped and _kind(folder / f"{folder.name}.md") != _NOWHERE}
            return frozenset(folder.name for folder, project in alone.items() if folded(project.strip()) not in there)
    return frozenset()


def _folders_in(folder: Path) -> list[Path]:
    with os.scandir(folder) as entries:
        return [Path(entry.path) for entry in entries if entry.is_dir()]


def closed_by_map(table: AccessTable, vault: Path, host: str | None) -> dict[Path, str]:
    """`noteless` on this machine; none while the live hints can't be read,
    since every repo that nobody claims is closed then."""
    try:
        live = _repo_hints(vault, table)
    except HintsUnread:
        return {}
    mapped = {same_path_key(repo) for repo in live.projects}
    folders = [folder for folder in repo_folders(table.projects_root(host)) if same_path_key(folder.name) in mapped]
    return noteless(table, vault, [(folder, origin_of(folder)) for folder in folders], live)


# platform: Claude Code (2.1.356) reads a rule's path as a gitignore pattern, but gitignore's backslash fails in it.
_AS_ITSELF = {"[": "[[]", "?": "[>-@]", "*": "[)-+]", "\\": "[[-^]", " ": "[ ]"}


def vault_rule(vault: Path | str, windows: bool | None = None) -> str:
    """The vault in Claude Code's permission-rule form: an absolute path
    written `//path`, with a Windows drive as a lowercase first segment
    (`D:\\GitHub\\my-notes` → `//d/GitHub/my-notes`, `/Users/me/my-notes` → `//Users/me/my-notes`),
    and a sign that means something in such a rule as a range around it, which
    matches the sign and at most its neighbours. With a backslash before it
    `?` would match nothing, a backslash itself would be gone, and a folder
    named `*` would match every other one."""
    return re.sub(r"[\\*?\[]|(?<=/) | (?=/|$)", lambda sign: _AS_ITSELF.get(sign[0], sign[0]), _rule_path(vault, windows))


def _rule_path(vault: Path | str, windows: bool | None = None) -> str:
    windows = os.name == "nt" if windows is None else windows
    path = str(vault).replace("\\", "/") if windows else Path(vault).as_posix()
    drive = re.match(r"^([A-Za-z]):(/|$)", path)
    if windows and drive:
        path = f"/{drive.group(1).lower()}/{path[3:]}".rstrip("/") or "/"
    return "/" + path


def path_rules(path: Path | str, inside: str = "**") -> list[str]:
    """`Read` and `Edit` denied on `path`, or on what `inside` names in it."""
    rule = vault_rule(path)
    return [f"Read({rule}/{inside})", f"Edit({rule}/{inside})"]


@dataclass(frozen=True)
class Seen:
    """Folders that this process or this table may no longer name: kept in the
    account's record once seen, and not dropped. `t3_homes` and `memory_dirs`
    are named by a variable, `config_dirs` are the other accounts'."""

    t3_homes: tuple[str, ...] = ()
    memory_dirs: tuple[str, ...] = ()
    config_dirs: tuple[str, ...] = ()

    @classmethod
    def from_record(cls, record: Mapping[str, object]) -> Seen:
        def texts(key: str) -> tuple[str, ...]:
            value = record.get(key)
            return tuple(v for v in value if isinstance(v, str)) if isinstance(value, list) else ()

        return cls(texts("t3_homes"), texts("memory_dirs"), texts("config_dirs"))

    def with_this_process(self, vault: Path) -> Seen:
        home = Path(os.environ.get("T3CODE_HOME") or "~/.t3").expanduser()
        homes = [str(home)] if home.is_absolute() and not access.same_folder(home, _default_t3_home()) else []
        memory = _personal_memory_dir(vault)
        return Seen(_merged(self.t3_homes, homes), _merged(self.memory_dirs, [str(memory)] if memory else []), self.config_dirs)

    def with_others(self, account_id: str, host: str | None, *tables: AccessTable | None) -> Seen:
        folders = [access.account_config_dir(table, other, host) for table in tables if table
                   for other in sorted(table.accounts) if other != account_id]
        return replace(self, config_dirs=_merged(self.config_dirs, [str(folder) for folder in folders if folder]))


def _merged(known: Iterable[str], new: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*known, *new)))


def _default_t3_home() -> Path:
    return Path.home() / ".t3"


def _personal_memory_dir(vault: Path) -> Path | None:
    """The personal account's `local_memory_dir`. A work process's own
    `ERUDITION_LOCAL_MEMORY_DIR` is that account's folder and doesn't count."""
    env = access.env_config_dir()
    personal = env is None or access.same_folder(env, access.personal_config_dir())
    if not personal and os.environ.get("ERUDITION_LOCAL_MEMORY_DIR"):
        return None
    try:
        return config.from_machine(vault).local_memory_dir
    except (config.EruditionConfigError, OSError, ValueError):
        return None


def _saved_rules(judge: _Worktrees, folder: Path, entries: Iterable[str]) -> list[str]:
    """On what a program saves in `folder`, and where links in there lead."""
    rules: list[str] = []
    for entry in entries:
        inner, _, names = entry.rpartition("/")
        rules += path_rules(folder, entry)
        if inner:
            rules += [rule for place in judge.leads_elsewhere(folder / inner) for rule in path_rules(place, names)]
    return rules


def _conversation_rules(judge: _Worktrees, seen: Seen) -> list[str]:
    """In every other account's config folder, and in those `seen` that one of
    them had before, as long as they exist."""
    table, account_id, host = judge.table, judge.account_id, judge.host
    own = access.account_config_dir(table, account_id, host)
    others = [folder for other in sorted(table.accounts)
              if other != account_id and (folder := access.account_config_dir(table, other, host)) is not None]
    others += [folder for folder in map(Path, seen.config_dirs) if folder not in others and _kind(folder) != _NOWHERE]
    rules: list[str] = []
    for folder in others:
        if own is not None and access.same_folder(own, folder):
            continue
        real = _real(folder)
        for place in (folder,) if own is not None and access.inside(real, own) else (folder, real):
            rules += _saved_rules(judge, place, CONVERSATIONS)
    return rules


@dataclass
class _Worktrees:
    """Judges repos for one account: those in `projects_root`, and T3 Code's
    checkouts, `worktrees/<repo>/<branch>`, by the repo each belongs to."""

    table: AccessTable
    account_id: str
    vault: Path
    host: str | None
    repos: Survey
    live: _Live
    t3_homes: tuple[Path, ...] = ()
    root: Path | None = field(init=False)
    _known: dict[Path, tuple[str, ...]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.root = self.table.projects_root(self.host)

    def rules(self, t3_home: Path) -> list[str]:
        """One rule for a repo's folder when all its checkouts are judged
        alike, so a new thread's checkout changes nothing; else one each. A
        checkout that can't be asked about is denied, as is the whole folder
        when that is what can't be, and all of `worktrees`. A checkout that a
        link in that folder leads to has a rule there."""
        found: list[str] = []
        try:
            groups = _checkouts(t3_home)
        except (DenyRulesError, OSError):
            return self._at_both_places(t3_home / "worktrees", ("Read", "Edit"))
        for group, checkouts in groups.items():
            denied = {folder: self._denied(folder) for folder in checkouts}
            if len(set(denied.values())) == 1:
                there = _real(group)
                denied = {group: next(iter(denied.values())),
                          **{folder: tools for folder, tools in denied.items() if not _holds(there, _real(folder))}}
            for folder, tools in denied.items():
                found += self._at_both_places(folder, tools)
        return found

    def _at_both_places(self, folder: Path, tools: tuple[str, ...]) -> list[str]:
        places = (folder, *self.leads_elsewhere(folder, tools)) if tools else ()
        return [rule for place in places for rule in path_rules(place) if rule.startswith(tools)]

    def leads_elsewhere(self, folder: Path, tools: tuple[str, ...] = ("Read", "Edit")) -> list[Path]:
        """Where links lead from a folder of a program's that `tools` are
        denied, to be denied them too; nowhere when that would close an
        account's own."""
        real = _real(folder)
        return [] if real == folder or self.keeps_open(real, tools) or self._granted(real, tools) else [real]

    def _denied(self, checkout: Path) -> tuple[str, ...]:
        try:
            linked = linked_worktree(checkout)
        except OSError:
            return ("Read", "Edit")
        repo = linked[1] if linked else checkout
        if repo not in self._known:
            self._known[repo] = ("Read", "Edit") if access.same_folder(repo, self.vault) else _denied_tools(
                self.table, self.account_id, self._zone(checkout, repo))
        return self._known[repo]

    def _zone(self, checkout: Path, repo: Path) -> str | None:
        """Like the top folder under `projects_root` that holds the repo, by
        whatever path git has for it; else by origin alone, since a folder's
        name is a claim only in there. For an origin that nobody claims that
        is the name of a link to the repo, the one that denies most."""
        if top := self._top(checkout) or self._top(repo):
            return self.zone(*top)
        if zone := access.repo_zone(self.table, repo / ".git", origin_of(repo), repo):
            return zone
        named = [self.zone(*link) for link, real in self._links.items() if access.same_folder(real, repo)]
        return max(named, key=lambda zone: len(_denied_tools(self.table, self.account_id, zone)), default=None)

    def _top(self, checkout: Path) -> tuple[Path, str | None] | None:
        """The repo in `projects_root` that holds the checkout, which one
        that can't be asked about tells by its path alone."""
        if self.root is None:
            return None
        with contextlib.suppress(OSError):
            checkout = in_projects_root(checkout, self.root)[0]
        top = access._top_folder(checkout, self.root)
        return next((repo for repo in self.repos if repo[0].name == top), None)

    def zone(self, folder: Path, origin: str | None) -> str | None:
        """Of a folder right in `projects_root`."""
        assert self.root is not None
        zone = _survey_zone(self.table, folder, origin, self.root, self.vault, self.live)
        return PERSONAL if zone is None and folder.name in self.live.noteless else zone

    def linked(self) -> list[str]:
        """The rules on the repos that links in `projects_root` lead to. Any
        account can have made such a link, so its repo is denied only as far
        as it is by itself: a zone that claims it, by the name or origin it
        has there or as part of another repo, goes before the link. And never
        when that would close what is an account's own: `keeps_open`."""
        found: list[str] = []
        for (folder, origin), real in self._links.items():
            tools = _denied_tools(self.table, self.account_id, self.zone(folder, origin))
            by_itself = _denied_tools(self.table, self.account_id, self._zone_there(real, origin) or PERSONAL) if tools else ()
            tools = tuple(tool for tool in tools if tool in by_itself)
            if tools and not self.keeps_open(real, tools):
                found += [rule for rule in path_rules(real) if rule.startswith(tools)]
        return found

    @functools.cached_property
    def _links(self) -> dict[tuple[Path, str | None], Path]:
        return {repo: real for repo in self.repos if (real := _linked_repo(repo[0]))}

    def _zone_there(self, place: Path, origin: str | None) -> str | None:
        """By what is at `place` alone, whatever leads to it."""
        if top := self._top(place):
            return self.zone(*top)
        return access.repo_zone(self.table, place / place.name, origin, place)

    def _granted(self, place: Path, tools: tuple[str, ...]) -> bool:
        """Whether denying `tools` would take a right from the account that it
        has on the repo at `place`, by what is there."""
        zone = self._zone_there(place, origin_of(place))
        return zone not in (None, PERSONAL) and self.table.accounts[self.account_id].allows(
            zone, "read" if "Read" in tools else "write")

    def keeps_open(self, real: Path, tools: tuple[str, ...]) -> bool:
        """Whether a link to the repo at `real` denies no `tools` there: it
        holds the projects folder, the home folder or an account's config
        folder, or is in the account's own; it is T3 Code's home or in it; or
        it holds a repo where that would take a granted right. No link and no
        variable that an account can make counts: T3 Code's home only where it
        is without one, a repo only by what is at its own place, and not one
        around `real`.
        A clone of a granted repo in it does count, also one that the account
        made: a deny rule has no exception, so the person's own would close.
        Not one that is named with a dot, or that only such a link leads to: it
        isn't worth the whole of `real`."""
        own = access.account_config_dir(self.table, self.account_id, self.host)
        configs = [access.account_config_dir(self.table, account, self.host) for account in self.table.accounts]
        if (own is not None and access.inside(real, own)) or any(
                access.inside(place, real) for place in (self.root, Path.home(), *configs) if place is not None):
            return True
        if _holds(_real(Path.home()) / _default_t3_home().name, real):
            return True
        places = {*(there for (link, _), there in self._links.items() if not _is_dotted(link)), *self._t3_checkouts}
        with contextlib.suppress(DenyRulesError, OSError):
            places |= {folder for folder in repo_folders(real) if not _is_dotted(folder) and _kind(folder / ".git") != _NOWHERE}
        return any(self._granted(place, tools) for place in places if place != real and _holds(real, place))

    @functools.cached_property
    def _t3_checkouts(self) -> set[Path]:
        """But for those that are named with a dot, or of a repo that is."""
        found: set[Path] = set()
        for home in self.t3_homes:
            with contextlib.suppress(DenyRulesError, OSError):
                found |= {_real(checkout) for repo, checkouts in _checkouts(home).items() for checkout in checkouts
                          if not _is_dotted(repo) and not _is_dotted(checkout)}
        return found


def _is_dotted(folder: Path) -> bool:
    return folder.name.startswith(".")


def _checkouts(t3_home: Path) -> dict[Path, list[Path]]:
    """T3 Code's checkouts by the folder of their repo, which has its name,
    also one with a dot. Raises when its `worktrees` can't be looked through."""
    return {group: [group] if _kind(group / ".git") != _NOWHERE else [
        f for f in repo_folders(group) if _kind(f / ".git") != _NOWHERE] for group in _folders(t3_home / "worktrees")}


def _holds(folder: Path, place: Path) -> bool:
    """Whether `place` is `folder` or in it, by the text of both, which have
    their links resolved."""
    return same_path_key(f"{place.as_posix()}/").startswith(same_path_key(f"{folder.as_posix()}/"))


def _survey_zone(table: AccessTable, folder: Path, origin: str | None, root: Path, vault: Path,
                 live: _Live) -> str | None:
    zone = access.repo_zone(table, folder, origin, root, automation_projects=live.projects, vault=vault,
                            projects_notes=live.notes, note_of=functools.partial(live.note_of, table, vault))
    return zone or live.unclaimed


def _denied_tools(table: AccessTable, account_id: str, zone: str | None) -> tuple[str, ...]:
    """The tools denied on a repo in `zone`: both when it is personal or the
    account can't read it, `Edit` when it can't write it, none when it is
    writable or unclaimed."""
    account = table.accounts[account_id]
    if zone is None:
        return ()
    if zone == PERSONAL or not account.allows(zone, "read"):
        return ("Read", "Edit")
    return () if account.allows(zone, "write") else ("Edit",)


def outside_rules(table: AccessTable, account_id: str, vault: Path, host: str | None, repos: Survey,
                  seen: Seen, live: _Live) -> list[str]:
    """The rules on what lies outside the vault and `projects_root`: repos
    that links lead to, other accounts' conversations, T3 Code's records and
    worktrees, the personal account's copy of the vault's memories. The last
    three are written whether or not the folders exist yet, but for a config
    folder that nobody has any more."""
    homes = (_default_t3_home(), *map(Path, seen.t3_homes))
    judge = _Worktrees(table, account_id, vault, host, repos, live, homes)
    rules = judge.linked() + _conversation_rules(judge, seen)
    for home in dict.fromkeys(place for named in homes for place in (named, _real(named))):
        rules += _saved_rules(judge, home, T3_RECORDS) + judge.rules(home)
    own = access.account_config_dir(table, account_id, host)
    for folder in map(Path, seen.memory_dirs):
        if own is None or not access.inside(folder, own):
            rules += path_rules(folder)
    return rules


def deny_rules(table: AccessTable, account_id: str, vault: Path, host: str | None) -> list[str]:
    """Every rule Erudition wants in the account's `permissions.deny`, once
    each: `Read` and `Edit` on the vault and on each folder under
    `projects_root` that is personal or in a zone the account can't read,
    `Edit` alone on a folder in a zone it can read but not write, then
    `outside_rules`. Unclaimed folders and writable zones get no rule; while
    the live hints can't be read, an unclaimed folder counts as personal."""
    repos = survey(table.projects_root(host))
    live = _with_noteless(table, vault, repos, _hints_or_closed(vault, table))
    return _wanted(table, account_id, vault, host, repos, Seen().with_this_process(vault), live)


def _with_noteless(table: AccessTable, vault: Path, repos: Survey, live: _Live) -> _Live:
    return replace(live, noteless=frozenset(folder.name for folder in noteless(table, vault, repos, live)))


def _repo_rules(folder: Path) -> list[str]:
    """On a folder in `projects_root`, as it is written and where that leads."""
    return [*path_rules(folder), *path_rules(_real(folder.parent) / folder.name)]


def _wanted(table: AccessTable, account_id: str, vault: Path, host: str | None, repos: Survey, seen: Seen,
            live: _Live) -> list[str]:
    rules, judge = path_rules(vault), _Worktrees(table, account_id, vault, host, repos, live)
    for folder, origin in repos:
        rules += [rule for rule in _repo_rules(folder) if rule.startswith(_denied_tools(table, account_id, judge.zone(folder, origin)))]
    rules += outside_rules(table, account_id, vault, host, repos, seen, live)
    return list(dict.fromkeys(rules))


def fingerprint(lock_sha: str, host: str | None, repos: Survey, live: _Live, vault: Path, outside: list[str]) -> str:
    """sha256 of the lock, this machine's name, every folder with its origin and where `projects_root` leads, the live
    hints, the `noteless` repos in `live`, the `outside_rules`, the rules version and the vault's
    path (the record moves with the vault, and a moved vault needs its new path denied)."""
    pairs = []
    for folder, url in repos:
        remote = access.normalise_remote(url)
        origin = f"{remote.host}/{remote.owner}/{remote.repo}" if remote else (url or "")
        pairs.append((same_path_key(folder.name), origin, str(_real(folder.parent))))
    hints = sorted((same_path_key(k), v) for k, v in live.projects.items())
    body = [lock_sha, host, sorted(pairs), hints, live.notes, sorted(live.noteless), RULES_VERSION]
    return hashlib.sha256(json.dumps([*body, str(vault), outside]).encode("utf-8")).hexdigest()


def _read_json(path: Path) -> dict:
    return _read_object(path)[0]


def _read_object(path: Path) -> tuple[dict, bytes]:
    """The JSON object in `path` and its bytes; both empty when it isn't there."""
    try:
        raw = when_free(path.read_bytes, path)
        data = json.loads(raw.decode("utf-8-sig"))
    except FileNotFoundError:
        return {}, b""
    except (OSError, ValueError, RecursionError) as exc:
        raise DenyRulesError(f"can't read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise DenyRulesError(f"{path} isn't a JSON object")
    return data, raw


def _strings(record: dict, key: str) -> set[str]:
    return {r for r in record.get(key, []) if isinstance(r, str)}


def _by_settings(record: dict) -> dict[str, dict]:
    """What the record knows of each settings file the account ever had: the
    rules in it that are Erudition's."""
    before = record.get("elsewhere")
    known = {path: of for path, of in before.items() if isinstance(of, dict)} if isinstance(before, dict) else {}
    if isinstance(settings := record.get("settings"), str):
        known[settings] = {key: record[key] for key in ("owned", "adding", "home") if key in record}
    return known


def _owned(record: dict, deny: list[str]) -> set[str]:
    """The rules of `deny` that are Erudition's. A `record` with `adding` is
    from a run that was cut off: it was about to write those rules, all in one
    rename. With all of them in `deny` it did. Else it never got there, and
    what is there of them is the person's own."""
    owned, adding = _strings(record, "owned"), _strings(record, "adding")
    return owned if adding <= set(deny) else owned - adding


def _spelled(known: dict[str, dict], settings: Path) -> dict[str, dict]:
    """`known` with one entry for `settings`, however the manifest spelled its
    folder before."""
    same = {path: of for path, of in known.items() if access.same_folder(Path(path).parent, settings.parent)}
    if not set(same) - {str(settings)}:
        return known
    one: dict[str, object] = {"owned": sorted({r for of in same.values() for r in _strings(of, "owned")})}
    if any("adding" in of for of in same.values()):
        one["adding"] = sorted({r for of in same.values() for r in _strings(of, "adding")})
    if homes := [of["home"] for of in same.values() if "home" in of]:
        one["home"] = homes[0]
    return {str(settings): one} | {path: of for path, of in known.items() if path not in same}


def _earlier(table: AccessTable, account_id: str, host: str | None, record: dict, was: AccessTable | None) -> list[Path]:
    """The settings files in the config folders that the account had before,
    by its record and by the table `was` approved, where those still exist: a
    session can be started on one all the same. A folder that is an account's
    now has that account's rules."""
    now = [folder for other in table.accounts if (folder := access.account_config_dir(table, other, host)) is not None]
    before = access.account_config_dir(was, account_id, host) if was else None
    known = [*map(Path, _by_settings(record)), *([before / "settings.json"] if before else [])]
    return [settings for settings in dict.fromkeys(known) if _kind(settings.parent) in (stat.S_IFDIR, None)
            and not any(access.same_folder(settings.parent, folder) for folder in now)]


class _Settings:
    """One settings file of an account: what is in it, and which of its deny
    rules are Erudition's as far as `known`, the record's entry, tells."""

    def __init__(self, path: Path, known: dict) -> None:
        self.path, home = path, known.get("home")
        if isinstance(home, str) and not access.same_folder(Path(home), Path.home()) and _kind(Path(home)) != _NOWHERE:
            raise DenyRulesError(f"its rules in {path} are of the home folder {home}, and this run has {Path.home()}")
        self.data, self.was = _read_object(path)
        perms = self.data.get("permissions")
        self.perms = dict(perms) if isinstance(perms, dict) else {}
        self.deny = [r for r in self.perms["deny"] if isinstance(r, str)] if isinstance(self.perms.get("deny"), list) else []
        self.owned, self.cut_off = _owned(known, self.deny), "adding" in known
        self.stale: set[str] = set()
        self.drop: list[str] = []
        self.add: list[str] = []

    def turn(self, want: list[str], stale: set[str]) -> None:
        self.stale = stale
        self.drop = [r for r in self.deny if r in stale and r in self.owned]
        self.add = [r for r in want if r not in self.deny]

    def begun(self) -> dict:
        """The record's entry until the file is written, and the one after."""
        return {"owned": sorted(self.owned | set(self.add)), "adding": self.add, "home": str(Path.home())}

    def done(self) -> dict:
        """Without a rule that a run dropped and was cut off before it said so."""
        return {"owned": sorted((self.owned - self.stale) | set(self.add)), "home": str(Path.home())}

    def write(self, vault: Path) -> None:
        deny = [r for r in self.deny if r not in self.drop] + self.add
        text = json.dumps({**self.data, "permissions": {**self.perms, "deny": deny}}, indent=2, ensure_ascii=False) + "\n"
        mark = "\ufeff" if self.was.startswith(codecs.BOM_UTF8) else ""
        dailynote.write_atomic(vault, self.path, mark + text, newline="\n", was=self.was)


class _Found(NamedTuple):
    """What the rules of every account are made from besides the approved
    table. `live` knows the `_fileless` repos. `unread`: why it isn't all of
    the live hints. `held`: looked up while the vault's lock is held."""

    repos: Survey
    live: _Live
    unread: HintsUnread | None
    held: bool = False

    @classmethod
    def on(cls, host: str | None, vault: Path, table: AccessTable, repos: Survey | None = None) -> _Found:
        repos = survey(table.projects_root(host)) if repos is None else repos
        try:
            live = _repo_hints(vault, table)
            return cls(repos, replace(live, noteless=_fileless(table, vault, repos, live)), None)
        except HintsUnread as exc:
            return cls(repos, _Live(*exc.known), exc)


def regenerate_account(vault: Path, table: AccessTable, account_id: str, settings: Path | None, lock_sha: str,
                       host: str | None, found: _Found | None = None, was: AccessTable | None = None) -> list[Change]:
    """Bring one account's `settings` in line with `table`, approved as
    `lock_sha`, and with them those in the config folders it had `_earlier`
    (None: there is no folder but those); returns what changed. Raises what
    `_in_line` couldn't do, once the rest is done."""
    changes, problem = _in_line(vault, table, account_id, settings, lock_sha, host, found, was)
    if problem:
        raise problem
    return changes


def _in_line(vault: Path, table: AccessTable, account_id: str, settings: Path | None, lock_sha: str, host: str | None,
             found: _Found | None, was: AccessTable | None, overtaken: int = 0) -> tuple[list[Change], DenyRulesError | OSError | None]:
    """`regenerate_account`: what it changed, and what kept it from the rest,
    such as a file it can't read, while the others are written. When
    those are the live hints or the lock, the rules it is sure of are added
    first and none dropped. Nor is one dropped while the lock doesn't hold
    `table`: not yet, or another was approved since. The repos in `found` were
    looked through before the vault's lock was held; another run may have
    closed one since, so what a rule to be dropped hangs on is looked at again.
    A file that another program saved since it was read is read again, unless
    it was `overtaken` so often that this one gives up. A run that only sees
    less drops nothing for it: the `projects_root` that the rules are of is
    away, or, which is an error then, another one is, `host` has none and the
    rules were made under another name, or the run has another home folder
    than the one that wrote the file's rules."""
    record_file = record_path(vault, account_id)
    unread: DenyRulesError | None
    found = found or _Found.on(host, vault, table)
    repos, live, unread, held = found
    changes: list[Change] = []
    failed: list[DenyRulesError | OSError] = []
    with logline.vault_lock(vault):
        record = _read_json(record_file)
        seen = Seen.from_record(record).with_this_process(vault).with_others(account_id, host, was, table)
        stamp = None if unread else fingerprint(
            lock_sha, host, repos, live, vault, outside_rules(table, account_id, vault, host, repos, seen, live))
        known = _spelled(_by_settings(record), settings) if settings else _by_settings(record)
        earlier = [path for path in _earlier(table, account_id, host, record, was)
                   if settings is None or not access.same_folder(path.parent, settings.parent)]
        files: list[_Settings] = []
        first_seen = [path for path in earlier if str(path) not in known]
        known |= {str(path): {"owned": []} for path in first_seen}
        for path in [*([settings] if settings else []), *earlier]:
            try:
                access.refuse_anothers(table, account_id, host, path)
                files.append(_Settings(path, known.get(str(path), {})))
            except (DenyRulesError, access.AnothersFile) as exc:
                failed.append(_in_earlier(path, settings, exc))
        main = str(settings or record.get("settings") or earlier[0])
        if (stamp and not failed and record.get("settings") == main and record.get("fingerprint") == stamp and "wanted" in record
                and all(_strings(record, "wanted") <= set(file.deny) for file in files)):
            return [], None
        if not unread:
            fileless, live = live.noteless, _with_noteless(table, vault, repos, live)
            stamp = stamp if live.noteless == fileless else None
        want = _wanted(table, account_id, vault, host, repos, seen, live)
        root = table.projects_root(host)
        root_before = was.projects_root(host) if was else root
        judged_by = record.get("projects_root", str(root_before) if root_before else None)
        made_as = record.get("host", host if root_before else None)
        made_for: tuple[object, object] = (judged_by, made_as)
        projects: tuple[object, object] = (str(root) if root else None, host)
        stale = set() if unread else {r for file in files for r in file.owned} - set(want)
        if stale and isinstance(judged_by, str) and (made_as != host if root is None else _kind(root) == _NOWHERE):
            if root is None or not access.same_folder(Path(judged_by), root):
                why = f"{root} isn't there" if root else f"the rules were made as {made_as}, and {host} has no projects_root"
                unread, stamp = DenyRulesError(f"{why}, so no rule was taken away"), None
            stale = set()
        approved = approved_now(vault)
        if approved is None or hashlib.sha256(access.canonical(approved)).hexdigest() != lock_sha:
            if stale and approved is None:
                unread = DenyRulesError(f"can't read {access.LOCK_PATH}, so no rule was taken away")
            stale, stamp, projects = set(), None, made_for
        if stale and not held:
            now = _Found.on(host, vault, table, _asked_again(repos, root, stale))._replace(held=True)
            return _in_line(vault, table, account_id, settings, lock_sha, host, now, was, overtaken)
        for file in files:
            file.turn(want, stale)

        def write_record(stamp: str | None, entries: dict[str, dict], projects: tuple[object, object]) -> None:
            here, elsewhere = entries.get(main, {"owned": []}), {path: of for path, of in entries.items() if path != main}
            _write_record(vault, record_file, {
                "settings": main, "fingerprint": stamp, "owned": here["owned"], "wanted": want, "t3_homes": seen.t3_homes,
                "memory_dirs": seen.memory_dirs, "config_dirs": seen.config_dirs, "projects_root": projects[0], "host": projects[1],
                "home": here.get("home", str(Path.home())),
                **({"elsewhere": elsewhere} if elsewhere else {}),
                **({"adding": here["adding"]} if "adding" in here else {})})

        begun = known | {str(file.path): file.begun() for file in files}
        cut_off = any(file.cut_off for file in files)
        if cut_off or any(file.add for file in files):
            write_record(None, begun, made_for)
        done = known | {str(file.path): file.done() for file in files}
        busy = False
        for file in files:
            if file.drop or file.add:
                try:
                    file.write(vault)
                except dailynote.Overtaken as exc:
                    failed.append(_in_earlier(file.path, settings, exc))
                    done[str(file.path)] = known.get(str(file.path), {"owned": []})
                    busy = True
                    continue
                except OSError as exc:
                    failed.append(_in_earlier(file.path, settings, exc))
                    done[str(file.path)] = begun[str(file.path)]
                    continue
                changes += [Change(account_id, file.path, r, False) for r in file.drop]
                changes += [Change(account_id, file.path, r, True) for r in file.add]
        stamp = None if failed else stamp
        if changes or cut_off or stamp or first_seen or busy:
            write_record(stamp, done, made_for if unread or failed else projects)
        if busy and overtaken < _OVERTAKEN_AT_MOST:
            more, problem = _in_line(vault, table, account_id, settings, lock_sha, host, found, was, overtaken + 1)
            return changes + more, problem
    errors = [*([unread] if unread else []), *failed]
    return changes, DenyRulesError("; ".join(map(str, errors))) if len(errors) > 1 else next(iter(errors), None)


def _in_earlier(path: Path, settings: Path | None, exc: DenyRulesError | OSError) -> DenyRulesError | OSError:
    """`exc`, met at `path`, which tells when that isn't the account's own
    `settings` now."""
    return exc if path == settings else DenyRulesError(f"in its earlier config folder, {exc}")


def _write_record(vault: Path, path: Path, record: dict) -> None:
    dailynote.write_atomic(vault, path, json.dumps(record, indent=2) + "\n", newline="\n")


def config_folder(table: AccessTable, account_id: str, host: str | None) -> Path | None:
    """The account's config folder when `host` has it. Raises DenyRulesError
    for one that can't be looked at: its account's rules can't be updated."""
    try:
        folder = access.account_config_dir(table, account_id, host)
        return folder if folder is not None and stat.S_ISDIR(folder.stat().st_mode) else None
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError, RuntimeError) as exc:
        raise DenyRulesError(f"can't read its config folder: {exc}") from exc


def regenerate(vault: Path, table: AccessTable, lock_sha: str, host: str | None, repos: Survey | None = None,
               was: AccessTable | None = None) -> Rewritten:
    """Bring every local non-personal config folder's deny rules in line with
    `table` (approved as `lock_sha`). One that doesn't exist on this host has
    none: bootstrap creates it. One that an account had before, by its record
    or by `was`, the table approved before, is kept in line as long as it
    exists, also when the account is gone from `table`: with no grant then. An
    account whose folder or files can't be read or written is skipped and
    named, so the others still get their rules. `repos` is the `survey` when
    the caller has it."""
    return _each_account(vault, table, lock_sha, host, repos, was)


def deny_ahead(vault: Path, table: AccessTable, host: str | None, repos: Survey | None,
               was: AccessTable | None = None) -> Rewritten:
    """What `table` denies and the lock doesn't yet, written by the approval
    that is about to write the lock and holds the vault's lock: so no account
    is open meanwhile on what was taken from it. Nothing is dropped, and what
    couldn't be written `regenerate` tries again: an approval that ends before
    that has to name it. Should the lock never come, the next hook takes these
    rules back."""
    return _each_account(vault, table, lock_sha(table), host, repos, was)


def named_on_stderr(done: Rewritten) -> list[Change]:
    for account_id, why in done.skipped.items():
        print(access.shown(f"erudition: deny rules for {account_id} not updated: {why}"), file=sys.stderr)
    return done.changes


def _each_account(vault: Path, table: AccessTable, lock_sha: str, host: str | None, repos: Survey | None,
                  was: AccessTable | None) -> Rewritten:
    done = Rewritten([], {})
    found: _Found | None = None
    for account_id in sorted({*table.accounts, *(was.accounts if was else ()), *_recorded(vault)} - {PERSONAL}):
        judged = table if account_id in table.accounts else replace(
            table, accounts={**table.accounts, account_id: access.AccountSpec(account_id)})
        try:
            folder = config_folder(judged, account_id, host)
            if folder or _earlier(judged, account_id, host, _read_json(record_path(vault, account_id)), was):
                found = found or _Found.on(host, vault, table, repos)
                changes, problem = _in_line(
                    vault, judged, account_id, folder / "settings.json" if folder else None, lock_sha, host, found, was)
                done.changes.extend(changes)
                if problem:
                    done.skipped[account_id] = str(problem)
        except (OSError, ValueError, RuntimeError) as exc:
            done.skipped[account_id] = str(exc)
    return done


def _recorded(vault: Path) -> list[str]:
    """The accounts that ever had their rules written on this machine."""
    with contextlib.suppress(OSError):
        names = [re.fullmatch(r"deny-([a-z0-9-]+)\.json", name) for name in os.listdir(vault / dailynote.WORKDIR)]
        return [match[1] for match in names if match]
    return []


def lock_sha(table: AccessTable) -> str:
    return hashlib.sha256(access.canonical(table)).hexdigest()


def follow_the_lock(vault: Path, table: AccessTable, host: str | None, repos: Survey | None = None,
                    was: AccessTable | None = None) -> tuple[Rewritten, AccessTable | None]:
    """`regenerate` for `table`, the approved one, and the table that is
    approved now. When another approval lands meanwhile, its rules may be
    overwritten here with older ones: they are written again, until the last
    approved table's stand. None when the lock can't be read: whether one
    landed isn't known then."""
    sha = lock_sha(table)
    changes, skipped = regenerate(vault, table, sha, host, repos, was)
    while (approved := approved_now(vault)) is not None and (newer := lock_sha(approved)) != sha:
        sha = newer
        more, skipped = regenerate(vault, approved, sha, host, None, table)
        changes += more
    return Rewritten(changes, skipped), approved


def refresh(vault: Path, host: str | None = None) -> list[Change]:
    """`regenerate` from the approved lock, as the hooks run it, with a line
    on stderr for each account it skips; nothing without a valid lock."""
    lock = access.load_lock(vault)
    if not isinstance(lock, AccessTable):
        return []
    return named_on_stderr(follow_the_lock(vault, lock, host or host_key())[0])
