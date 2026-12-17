"""One sync of the vault: commit, pull, push, one at a time per vault.

`sync` is what the page and the repo hooks (`erudition hook repo-stop`) call;
`pull` is the half a session in a repo starts with. The vault's own hooks keep
their git steps (git_utils.sync_at_stop, sync_at_session_start) and share the
lock, so no two of them ever touch the repo at once: one that ran `git add -A`
while another's merge had conflicted would commit the markers.

The order in `sync` is fixed. Notes written over MCP sit uncommitted, and git
refuses to merge over them, so the commit comes before the merge. What can't
be committed (an unsafe Daily line, access files nobody approved) holds the
commit and the push, never the pull.

Locks nest one way only: `lock`, then `logline.vault_lock` around the merge.
Nothing that holds the vault lock asks for this one.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import hashlib
import json
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from erudition import access, git_utils, logline
from erudition.config import EruditionConfig
from erudition.dailynote import WORKDIR, read_text, write_atomic
from erudition.interface import load_interface
from erudition.manifest import Manifest, load_manifest

State = Literal["synced", "failed", "conflict", "held", "off"]
BUSY = "another sync is running"
NO_UPSTREAM = "The vault's branch has no upstream"
_POLL_SECONDS = 0.05


@dataclass(frozen=True)
class SyncResult:
    """How a sync ended; unless it synced or is off, `lines[0]` says why.
    `lines` and `files` name notes, so they are for the personal account only;
    another account may learn `state`."""

    state: State
    lines: list[str]
    files: list[str]
    at: str
    version: str


@dataclass(frozen=True)
class _AccessChange:
    """Access files nobody has said to push, and the version to approve."""

    line: str
    files: list[str]
    version: str


class SyncBusy(TimeoutError):
    """Another process or thread is syncing this vault."""


@contextlib.contextmanager
def lock(vault: Path, wait: float) -> Iterator[None]:
    """Hold the vault's sync lock. Raises SyncBusy when it isn't free within
    `wait` seconds. `file_lock` waits for its own fixed time, so it is asked
    only once the lock looks free; losing that race can cost its wait too."""
    path = Path(vault) / WORKDIR / "sync.lock"
    deadline = time.monotonic() + wait
    with contextlib.ExitStack() as held:
        while True:
            while path.exists() and not logline._abandoned(path):
                if time.monotonic() >= deadline:
                    raise SyncBusy(BUSY)
                time.sleep(_POLL_SECONDS)
            try:
                held.enter_context(logline.file_lock(path))
                break
            except TimeoutError:
                if time.monotonic() >= deadline:
                    raise SyncBusy(BUSY) from None
        yield


def sync(config: EruditionConfig, *, push_access: str | None = None, wait: float = 30) -> SyncResult:
    """Commit what changed in the vault, merge what other machines pushed,
    push. Never raises. `push_access` is the `version` of a held result the
    user has seen: access files go out only while they are still that."""
    vault = config.vault_path
    try:
        manifest = load_manifest(vault, config.manifest_path)
        if not (manifest.git_sync_enabled and git_utils.is_git_repo(vault)):
            return _keep(vault, _result("off"))
        with lock(vault, wait):
            return _keep(vault, _sync(config, manifest, push_access))
    except SyncBusy:
        return _result("failed", [BUSY])
    except Exception as exc:  # noqa: BLE001
        return _keep(vault, _result("failed", [_failure(exc)]))


def pull(config: EruditionConfig, *, wait: float = 5) -> str | None:
    """Merge what other machines pushed, for a session that starts; commits
    nothing of its own and pushes nothing. Returns what the user should know.
    Never raises.

    None also when another sync is running (it pulls too) and when git refused
    to merge over uncommitted notes: the sync after the turn commits them
    first, then merges, and reports what still fails."""
    vault = config.vault_path
    try:
        manifest = load_manifest(vault, config.manifest_path)
        if not (manifest.git_sync_enabled and git_utils.is_git_repo(vault)):
            return None
        with lock(vault, wait):
            if marked := git_utils.conflicted_files(vault):
                return _markers(marked)
            if not git_utils.has_upstream(vault):
                return None
            if warning := git_utils.fetch_upstream(vault):
                return _plain(warning)
            merge = _merge(vault)
            return _plain(merge.detail) if merge.outcome == "conflict" else None
    except SyncBusy:
        return None
    except Exception as exc:  # noqa: BLE001
        return _failure(exc)


def last(vault: Path) -> SyncResult | None:
    """The result of the last `sync` of this vault on this machine; None when
    there is none or it can't be read."""
    try:
        data = json.loads(read_text(_result_path(vault)))
        result = SyncResult(**data)
    except (OSError, ValueError, TypeError):
        return None
    texts = (*result.lines, *result.files) if isinstance(result.lines, list) and isinstance(result.files, list) else (None,)
    if result.state not in get_args(State) or not all(isinstance(text, str) for text in (*texts, result.at, result.version)):
        return None
    return result


def nothing_to_send(vault: Path) -> bool:
    """Whether the tree is clean and no commit waits for its push; asks git
    only, never the network. A result that said otherwise is forgotten, so the
    same problem is news again when it comes back."""
    if git_utils.git_output(vault, "status", "--porcelain") != "":
        return False
    if (git_utils.git_output(vault, "rev-list", "--count", "@{u}..HEAD") or "").strip() != "0":
        return False
    previous = last(vault)
    if previous is not None and previous.state != "synced":
        with contextlib.suppress(OSError):
            _result_path(vault).unlink()
    return True


def _sync(config: EruditionConfig, manifest: Manifest, push_access: str | None) -> SyncResult:
    vault = config.vault_path
    if marked := git_utils.conflicted_files(vault):
        return _result("conflict", [_markers(marked)])
    if not git_utils.has_upstream(vault):
        return _result("failed", [NO_UPSTREAM])

    daily = _daily_hold(config, manifest)
    held = bool(daily) or _access_change(config, push_access, committed=False) is not None
    if not held:
        _, warning = git_utils.commit_all(vault)
        if warning:
            return _result("failed", [warning])

    problem = git_utils.fetch_upstream(vault)
    merge = git_utils.Merge("current") if problem else _merge(vault)
    if merge.outcome == "conflict":
        return _result("conflict", [merge.detail])
    problem = problem or (merge.detail if merge.outcome == "refused" else None)
    notes = ([problem] if problem else []) + ([f"Pulled {_commits(merge.commits)}"] if merge.commits else [])

    change = _access_change(config, push_access, committed=not held)
    if held or change:
        reasons = daily + ([change.line] if change else []) or ["The pull brought the pushed access files; sync again"]
        files, version = (change.files, change.version) if change else ([], "")
        return _result("held", ["; ".join(reasons), *notes], files, version)
    if problem:
        return _result("failed", notes)

    pushed, warning = git_utils.push_ahead(vault)
    if warning:
        return _result("failed", [warning, *notes])
    return _result("synced", notes + ([f"Pushed {_commits(pushed)}"] if pushed else []))


def _merge(vault: Path) -> git_utils.Merge:
    """Merge the fetched upstream while no note writer is between its read and
    its write: a note read before the merge and written after it would undo it."""
    if git_utils.commits_behind(vault) == 0:
        return git_utils.Merge("current")
    with logline.vault_lock(vault):
        return git_utils.merge_upstream(vault)


def _daily_hold(config: EruditionConfig, manifest: Manifest) -> list[str]:
    """The Daily lines that hold the commit; a scan that can't run holds it too."""
    try:
        return _daily_problems(config, manifest)
    except Exception as exc:  # noqa: BLE001
        return [f"The Daily scan could not run ({exc})"]


def _access_change(config: EruditionConfig, push_access: str | None, committed: bool) -> _AccessChange | None:
    """The access files that differ from the pushed ones, unless they are
    exactly the version the user said to push. After the commit (`committed`)
    they must also be the committed ones: a write between the check and
    `git add` would otherwise go out unseen. Git that can't tell holds, with
    no version to approve."""
    if _access_hold(config) is None:
        return None
    vault = config.vault_path
    files = [rel for rel in _access_files(config) if _differs(vault, rel)]
    if not files:
        return _AccessChange("git can't tell whether the access files are the pushed ones", [], "")
    version = _version(vault, files)
    if push_access == version and not (committed and _uncommitted(vault, files)):
        return None
    return _AccessChange(f"{', '.join(files)} changed and not pushed", files, version)


def _access_files(config: EruditionConfig) -> list[str]:
    """The manifest and the access lock, vault-relative; a manifest outside
    the vault is not the vault's to push."""
    vault = Path(config.vault_path)
    manifest = vault / config.manifest_path
    paths = [manifest] if access.inside(manifest, vault) else []
    return [path.relative_to(vault).as_posix() for path in paths] + [access.LOCK_PATH]


def _differs(vault: Path, rel: str) -> bool:
    ahead = git_utils.git_output(vault, "diff", "--name-only", "@{upstream}...HEAD", "--", rel)
    return ahead is None or bool(ahead.strip()) or _uncommitted(vault, [rel])


def _uncommitted(vault: Path, files: list[str]) -> bool:
    status = git_utils.git_output(vault, "status", "--porcelain", "--", *files)
    return status is None or bool(status.strip())


def _version(vault: Path, files: list[str]) -> str:
    """A digest of the files' names and bytes, a deleted one's absence included."""
    digest = hashlib.sha256()
    for rel in files:
        try:
            data = (vault / rel).read_bytes()
            digest.update(f"{rel}\0{len(data)}\0".encode() + data)
        except FileNotFoundError:
            digest.update(f"{rel}\0gone\0".encode())
    return digest.hexdigest()


def _daily_problems(config: EruditionConfig, manifest: Manifest) -> list[str]:
    """With the transcript digest on, the automated lines added to Daily
    notes that must not be committed. Raises when the scan can't run (the
    interface doesn't load, git fails): the caller then holds the commit."""
    if not manifest.automation.enabled:
        return []
    interface = load_interface(config.vault_path, manifest)
    if interface is None:
        return []
    return git_utils.unsafe_daily_lines(config.vault_path, interface, manifest.automation.deny_terms)


def _access_hold(config: EruditionConfig) -> str | None:
    """Why a non-personal Stop must not commit, as a SCOPE_STATUS key:
    "access" when the manifest or the access lock differs from what the
    personal account last pushed (uncommitted, or committed locally and not
    yet upstream) or git can't tell, "upstream" when the branch has none to
    compare with. The tree is then left for the personal account to review
    instead of pushing a forged access table. None when both files are the
    pushed ones. A manifest outside the vault is not the vault's to push."""
    paths = [access.LOCK_PATH]
    manifest = Path(config.vault_path) / config.manifest_path
    if access.inside(manifest, Path(config.vault_path)):
        paths.insert(0, str(manifest))
    try:
        result = git_utils.run_git(config.vault_path, "status", "--porcelain", "--", *paths)
        if result.returncode == 0 and not result.stdout.strip():
            if git_utils.run_git(config.vault_path, "rev-parse", "--verify", "-q", "@{upstream}").returncode != 0:
                return "upstream"
            result = git_utils.run_git(config.vault_path, "diff", "--name-only", "@{upstream}...HEAD", "--", *paths)
        if result.returncode != 0:
            raise RuntimeError(result.stderr)
    except Exception as exc:  # noqa: BLE001
        print(f"access file check failed: {exc}", file=sys.stderr)
        return "access"
    return "access" if result.stdout.strip() else None


def _result(state: State, lines: list[str] | None = None, files: list[str] | None = None, version: str = "") -> SyncResult:
    at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    return SyncResult(state, [_plain(line) for line in lines or []], files or [], at, version)


def _plain(warning: str) -> str:
    return warning.removeprefix("⚠️ ")


def _result_path(vault: Path) -> Path:
    return Path(vault) / WORKDIR / "sync.json"


def _keep(vault: Path, result: SyncResult) -> SyncResult:
    """Store `result` for `last`; one that can't be stored says so."""
    text = json.dumps(dataclasses.asdict(result), ensure_ascii=False, indent=2) + "\n"
    try:
        write_atomic(vault, _result_path(vault), text, newline="\n")
    except OSError as exc:
        return dataclasses.replace(result, lines=[*result.lines, f"The result could not be stored: {exc}"])
    return result


def _markers(files: list[str]) -> str:
    return f"Conflict markers in {', '.join(files)}"


def _commits(count: int) -> str:
    return f"{count} commit{'s' if count != 1 else ''}"


def _failure(exc: Exception) -> str:
    return git_utils._not_run(exc, "a git command timed out") or type(exc).__name__
