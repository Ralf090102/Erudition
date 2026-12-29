"""One sync of the vault: commit, pull, push, one at a time per vault.

`sync` is what the page and the repo hooks (`erudition hook repo-stop`) call.
The vault's own hooks keep their git steps (git_utils.sync_at_stop,
sync_at_session_start), as does the program behind a start (`catchup`), and
share the lock, so no two of them ever touch the tree at once: one that ran
`git add -A` while another's merge had conflicted would commit the markers.
Only that program fetches without the lock, so what the upstream's name stands
for can change at any moment.

Whoever merges does it with `merge_fetched`: what a merge brought is written
down for the sessions that run (`arrivals`), and a change of access holds from
then on.

The order in `sync` is fixed. Notes written over MCP sit uncommitted, and git
refuses to merge over them, so the commit comes before the merge. What can't
be committed (an unsafe Daily line, access files nobody approved) holds the
commit and the push, never the pull. A merge, rebase, cherry-pick or revert
somebody has open in the vault stops everything: nothing is committed, merged
or aborted until they finish it. A merge of ours that was cut off half-way is
undone before anything is committed. What is pushed is the one commit that was
checked, whatever another program commits meanwhile.

Locks nest one way only: the one of the program behind a start, which nobody
else takes, then `lock`, then `logline.vault_lock` around the merge. Nothing
that holds the vault lock asks for the others.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import hashlib
import json
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from erudition import access, arrivals, git_utils, logline
from erudition.config import EruditionConfig
from erudition.dailynote import WORKDIR, json_to_change, read_json, read_text, write_atomic
from erudition.manifest import Manifest
from erudition.vault import Vault

State = Literal["synced", "failed", "conflict", "held", "off"]
BUSY = "another sync is running"
NO_UPSTREAM = "The vault's branch has no upstream"
SYNC_LOCK = "sync.lock"
_POLL_SECONDS = 0.05
_TURN_SECONDS = 0.2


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


def is_held(vault: Path, name: str = SYNC_LOCK) -> bool:
    path = Path(vault) / WORKDIR / name
    return path.exists() and not logline._abandoned(path)


def holder(vault: Path, name: str) -> Literal["nobody", "at work", "in doubt"]:
    """Whether the lock called `name` belongs to a program that runs. `in
    doubt`: it is there, but its holder ended or hasn't written its name in
    it, or it can't be read, so nobody can count on that program. A number
    that the system gave away again, or another machine's name, looks like a
    program at work until the lock is old."""
    path = Path(vault) / WORKDIR / name
    try:
        return "at work" if path.read_bytes() and not logline._abandoned(path) else "in doubt"
    except FileNotFoundError:
        return "nobody"
    except OSError:
        return "in doubt"


@contextlib.contextmanager
def lock(vault: Path, wait: float, name: str = SYNC_LOCK) -> Iterator[None]:
    """Hold the vault's sync lock, or the one called `name`. Raises SyncBusy
    when it isn't free within `wait` seconds. `file_lock` is asked only once
    the lock looks free, and long enough to take over one whose holder died."""
    path = Path(vault) / WORKDIR / name
    deadline = time.monotonic() + wait
    with contextlib.ExitStack() as held:
        while True:
            while is_held(vault, name):
                if time.monotonic() >= deadline:
                    raise SyncBusy(BUSY)
                time.sleep(_POLL_SECONDS)
            try:
                held.enter_context(logline.file_lock(path, max(deadline - time.monotonic(), _TURN_SECONDS)))
                break
            except TimeoutError:
                if time.monotonic() >= deadline:
                    raise SyncBusy(BUSY) from None
        yield


def sync(
    config: EruditionConfig, *, push_access: str | None = None, wait: float = 30, back_off: bool = False
) -> SyncResult:
    """Commit what changed in the vault, merge what other machines pushed,
    push. Never raises. `push_access` is the `version` of a held result the
    user has seen: access files go out only while they are still that.
    `back_off` is for a caller nobody asked: for HUNG_SECONDS after the
    remote hung it commits, and answers as that sync did without asking the
    remote again."""
    vault = config.vault_path
    try:
        manifest = Vault.of(config).manifest
        if not (manifest.git_sync_enabled and git_utils.is_top_folder(vault)):
            return _keep(vault, _result("off"))
        with lock(vault, wait):
            return _keep(vault, _sync(config, manifest, push_access, back_off))
    except SyncBusy:
        return _result("failed", [BUSY])
    except Exception as exc:  # noqa: BLE001
        return _keep(vault, _result("failed", [_failure(exc)]))


def last(vault: Path) -> SyncResult | None:
    """The result of the last `sync` of this vault on this machine; None when
    there is none or it can't be read."""
    try:
        data = json.loads(read_text(_result_path(vault)))
        result = SyncResult(**data)
    except (OSError, ValueError, TypeError, RecursionError):
        return None
    texts = (*result.lines, *result.files) if isinstance(result.lines, list) and isinstance(result.files, list) else (None,)
    if result.state not in get_args(State) or not all(isinstance(text, str) for text in (*texts, result.at, result.version)):
        return None
    return result


def nothing_to_send(vault: Path) -> bool:
    """Whether the tree is clean and no commit waits for its push; asks git
    only, never the network. A result that said otherwise is forgotten, so the
    same problem is news again when it comes back."""
    # platform: git, as a setting it yields to a submodule's own `ignore = all`, which the status flag overrides.
    if git_utils.git_output(vault, "-c", "diff.ignoreSubmodules=dirty", "status", "--porcelain") != "":
        return False
    if (git_utils.git_output(vault, "rev-list", "--count", "@{u}..HEAD") or "").strip() != "0":
        return False
    previous = last(vault)
    if previous is not None and previous.state != "synced":
        with contextlib.suppress(OSError):
            _result_path(vault).unlink()
    return True


HUNG_SECONDS = 300
_HUNG = {"fetch": git_utils.FETCH_HUNG, "push": git_utils.PUSH_HUNG}


def _hung_path(vault: Path) -> Path:
    return Path(vault) / WORKDIR / "sync-hung.json"


def _hung(stored: dict) -> dict[str, float]:
    """When each network step last hung on this machine, for those that did
    within HUNG_SECONDS. A time that can't be one, or lies ahead, is none.
    Compared without arithmetic on it: a huge whole number fits no float."""
    now = time.time()
    times = {step: at for step in _HUNG if isinstance(at := stored.get(step), (int, float)) and not isinstance(at, bool)}
    return {step: at for step, at in times.items() if now - HUNG_SECONDS < at <= now}


def _tell_hung(vault: Path, step: str, warning: str | None) -> None:
    """Keep whether `step` hung just now, for the syncs that back off. One at
    a time: a fetch that holds no lock may end while a push does."""
    path = _hung_path(vault)
    is_hung = warning == _HUNG[step]
    if not is_hung and step not in read_json(path):
        return
    with contextlib.suppress(OSError), logline.file_lock(path.with_suffix(".lock"), _TURN_SECONDS):
        others = {name: at for name, at in _hung(json_to_change(path)).items() if name != step}
        if kept := others | ({step: time.time()} if is_hung else {}):
            write_atomic(vault, path, json.dumps(kept) + "\n", newline="\n")
        else:
            path.unlink()


def fetch(vault: Path, back_off: Iterable[str] = ()) -> str | None:
    """Fetch, unless one of the steps in `back_off` hung lately: then its
    warning again. Nothing is kept of it where the vault was, if somebody
    moved it meanwhile."""
    lately = _hung(read_json(_hung_path(vault))) if back_off else {}
    for step in back_off:
        if step in lately:
            return _HUNG[step]
    warning = git_utils.fetch_upstream(vault)
    if not vault.is_dir():
        return warning
    _tell_hung(vault, "fetch", warning)
    if warning is None:
        arrivals.keep(vault, "fetch", None)
    return warning


def _sync(config: EruditionConfig, manifest: Manifest, push_access: str | None, back_off: bool) -> SyncResult:
    from erudition import hook_account

    vault = config.vault_path
    left = git_utils.undo_cut_off_merge(vault)
    if marked := git_utils.conflicted_files(vault):
        return _result("conflict", [_markers(marked)])
    if operation := git_utils.operation_in_progress(vault):
        return _result("conflict", [git_utils.unfinished(operation)])
    if not git_utils.has_upstream(vault):
        return _result("failed", [NO_UPSTREAM])

    daily = _daily_hold(config, manifest)
    held = bool(daily) or _access_change(config, push_access) is not None
    if not held:
        _, warning = git_utils.commit_all(vault)
        if warning:
            return _result("failed", [warning])

    problem = fetch(vault, _HUNG if back_off else ())
    merge = git_utils.Merge("current") if problem else merge_fetched(vault, follow_the_lock=hook_account.follow_the_lock_unseen)
    if merge.outcome in ("conflict", "unfinished"):
        return _result("conflict", [merge.detail])
    problem = problem or (merge.detail if merge.outcome == "refused" else None)
    notes = ([problem] if problem else []) + ([f"Pulled {_commits(merge.commits)}"] if merge.commits else []) + left

    tip = None if held else git_utils.tip(vault)
    change = _access_change(config, push_access, tip)
    if tip is None or change:
        reasons = daily + ([change.line] if change else []) or ["The pull brought the pushed access files; sync again"]
        files, version = (change.files, change.version) if change else ([], "")
        return _result("held", ["; ".join(reasons), *notes], files, version)
    if problem:
        return _result("failed", notes)

    pushed, warning = git_utils.push_ahead(vault, tip)
    _tell_hung(vault, "push", warning)
    if warning:
        return _result("failed", [warning, *notes])
    return _result("synced", notes + ([f"Pushed {_commits(pushed)}"] if pushed else []))


def merge_fetched(vault: Path, account: str | None = None, follow_the_lock: Callable[[Path], None] | None = None) -> git_utils.Merge:
    """Merge the fetched upstream while no note writer is between its read and
    its write: a note read before the merge and written after it would undo it.
    What came in is written down for the sessions that run, and the work
    accounts' deny rules follow the lock that may have come with it.

    The one way to merge, for whoever holds the sync lock: a start, the program
    behind it, a Stop and the page's Sync, run as `account` when it isn't the
    personal one. `follow_the_lock`: in place of the way that tells the
    session which rules changed."""
    from erudition import hook_account

    if git_utils.commits_behind(vault) == 0:
        arrivals.keep(vault, "merge", None)
        return git_utils.Merge("current")
    with logline.vault_lock(vault):
        merge = git_utils.merge_upstream(vault)
    if merge.outcome == "merged":
        try:
            arrivals.write_down(vault, merge.before, merge.taken, merge.commits)
        except (OSError, access.AccessRefused) as exc:
            hook_account.err(f"what the merge brought wasn't written down: {type(exc).__name__}")
        arrivals.keep(vault, "merge", None)
        if follow_the_lock:
            follow_the_lock(vault)
        else:
            hook_account.refresh_deny_rules(vault, account)
    return merge


def _daily_hold(config: EruditionConfig, manifest: Manifest) -> list[str]:
    """The Daily lines that hold the commit; a scan that can't run holds it too."""
    try:
        return _daily_problems(config, manifest)
    except Exception as exc:  # noqa: BLE001
        return [f"The Daily scan could not run ({exc})"]


def _access_change(
    config: EruditionConfig, push_access: str | None, tip: git_utils.Tip | None = None
) -> _AccessChange | None:
    """The access files that differ from the pushed ones, unless they are
    exactly the version the user said to push. After the commit they must
    also be the ones in the commit that is to be pushed (`tip`), not just
    the branch's latest: a write between the check and `git add`, or another
    program's commit, would otherwise go out unseen. Git that can't tell
    holds, with no version to approve."""
    if _access_hold(config, tip) is None:
        return None
    vault = config.vault_path
    files = [rel for rel in _access_files(config) if _differs(vault, rel, tip)]
    if not files:
        return _AccessChange("git can't tell whether the access files are the pushed ones", [], "")
    version = _version(vault, files)
    if push_access == version and (tip is None or not (_uncommitted(vault, files) or _unlike(vault, files, tip))):
        return None
    return _AccessChange(f"{', '.join(files)} changed and not pushed", files, version)


def _access_files(config: EruditionConfig) -> list[str]:
    """The manifest and the access lock, vault-relative; a manifest outside
    the vault is not the vault's to push."""
    vault = Path(config.vault_path)
    manifest = vault / config.manifest_path
    paths = [manifest] if access.inside(manifest, vault) else []
    return [path.relative_to(vault).as_posix() for path in paths] + [access.LOCK_PATH]


def _unpushed(tip: git_utils.Tip | None) -> str:
    """The commits whose changes are looked at: up to the one to be pushed,
    or to wherever the branch is now."""
    return f"{tip.upstream}...{tip.commit}" if tip else "@{upstream}...HEAD"


def _differs(vault: Path, rel: str, tip: git_utils.Tip | None) -> bool:
    ahead = git_utils.git_output(vault, "diff", "--name-only", _unpushed(tip), "--", rel)
    return ahead is None or bool(ahead.strip()) or _uncommitted(vault, [rel])


def _unlike(vault: Path, files: list[str], tip: git_utils.Tip) -> bool:
    """Whether any of `files` is not what the commit to be pushed holds."""
    changed = git_utils.git_output(vault, "diff", "--name-only", tip.commit, "--", *files)
    return changed is None or bool(changed.strip())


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
    interface = Vault.with_manifest(config.vault_path, manifest).interface
    if interface is None:
        return []
    return git_utils.unsafe_daily_lines(config.vault_path, interface, manifest.automation.deny_terms)


def _access_hold(config: EruditionConfig, tip: git_utils.Tip | None = None) -> str | None:
    """Why a non-personal Stop must not commit, as a SCOPE_STATUS key:
    "access" when the manifest or the access lock differs from what the
    personal account last pushed (uncommitted, or committed locally and not
    yet upstream) or git can't tell, "upstream" when the branch has none to
    compare with. The tree is then left for the personal account to review
    instead of pushing a forged access table. None when both files are the
    pushed ones: with no commit that waits for its push, the files in the tree
    say it all. With `tip`, what counts as committed is the commit about to
    be pushed. A manifest outside the vault is not the vault's to push."""
    paths = [access.LOCK_PATH]
    manifest = Path(config.vault_path) / config.manifest_path
    if access.inside(manifest, Path(config.vault_path)):
        paths.insert(0, str(manifest))
    try:
        result = git_utils.run_git(config.vault_path, "status", "--porcelain=v2", "--branch", "--", *paths)
        about, changed = _apart(result.stdout)
        if result.returncode == 0 and not changed:
            if not any(line.startswith("# branch.upstream ") for line in about):
                return "upstream"
            if tip is None and any(line.startswith("# branch.ab +0 ") for line in about):
                return None
            result = git_utils.run_git(config.vault_path, "diff", "--name-only", _unpushed(tip), "--", *paths)
            changed = result.stdout.splitlines()
            if result.returncode != 0 and not git_utils.has_upstream(config.vault_path):
                return "upstream"
        if result.returncode != 0:
            raise RuntimeError(result.stderr)
    except Exception as exc:  # noqa: BLE001
        print(f"access file check failed: {exc}", file=sys.stderr)
        return "access"
    return "access" if changed else None


def _apart(status: str) -> tuple[list[str], list[str]]:
    """What `git status --porcelain=v2 --branch` says of the branch, and of files."""
    lines = status.removesuffix("\n").split("\n") if status else []
    return [line for line in lines if line.startswith("# ")], [line for line in lines if not line.startswith("# ")]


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
