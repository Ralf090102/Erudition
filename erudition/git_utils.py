"""Best-effort git durability for Erudition writes.

When a vault opts into `auto_commit`, every write is followed by a small,
distinctly-tagged commit — never a blocking or transactional one. A failed
commit (git not installed, vault isn't a repo, index-lock contention with
another auto-committer such as obsidian-git) must never fail or roll back
the write itself; it's surfaced as a warning string appended to the tool's
return value instead. See WHY.md's "Write safety: durability, not locking"
section for the full reasoning.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import re
import subprocess
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from erudition import programs


# platform: git gives its hooks GIT_DIR and the rest of `git rev-parse --local-env-vars`; they beat `-C`.
# platform: GIT_CONFIG_COUNT, also on that list, is never set by git itself and names no repo, so it stays.
REPO_VARIABLES = (
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_OBJECT_DIRECTORY", "GIT_DIR",
    "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE", "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS",
    "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_COMMON_DIR",
)
# platform: `git commit --author`, an amend and a rebase hand their hooks the identity of the commit at hand.
_IDENTITY_VARIABLES = tuple(f"GIT_{role}_{field}" for role in ("AUTHOR", "COMMITTER") for field in ("NAME", "EMAIL", "DATE"))


def _environment(given: Mapping[str, str] | None) -> dict[str, str]:
    """What git runs with: no variable that names another repo, English
    messages in the caller's character set, and, when this process was
    started by a git hook, not the name on that hook's commit. An identity in
    an environment passed on purpose (`given`) stays."""
    source = os.environ if given is None else given
    names = {name.upper() for name in source}
    in_a_hook = given is None and not names.isdisjoint(("GIT_DIR", "GIT_INDEX_FILE"))
    dropped = {*REPO_VARIABLES, *(_IDENTITY_VARIABLES if in_a_hook else ()), "LC_ALL", "LANGUAGE", "LC_MESSAGES"}
    clean = {name: value for name, value in source.items() if name.upper() not in dropped}
    if everything := source.get("LC_ALL"):
        # platform: LC_ALL beats LC_MESSAGES; a filter or hook that git starts still needs its character set.
        clean["LC_CTYPE"] = everything
    return {**clean, "LC_MESSAGES": "C"}


def run_git(repo: Path, *args: str, timeout: float = 10, env: Mapping[str, str] | None = None,
            input: str | None = None, grace: float = 0, encoding: str = "utf-8",
            run: Callable[..., subprocess.CompletedProcess] | None = None) -> subprocess.CompletedProcess:
    """`git -C <repo> <args>`, captured as text, with `env` in place of this
    process's environment when given and `input` on stdin, which is empty
    without it: what waits on this process's own is for the MCP server. The
    one place Erudition runs git. Always `repo`'s git: the variables that
    name another repo (REPO_VARIABLES) are dropped, also from `env`. git's
    messages are in English whatever the user's language, since callers read
    them.
    With `grace`, a git past its `timeout` is first asked to end, with that
    many seconds to remove its lock files, and only then killed. Without it,
    `run` starts git and waits for it, in place of `subprocess.run`.
    Raises FileNotFoundError (no git), TimeoutExpired or OSError; the caller
    reads the return code."""
    clean = _environment(env)
    git = programs.require("git", clean.get("PATH"))
    if grace:
        from erudition import summarise

        return summarise.run([git, "-C", str(repo), *args], input or "", timeout, None, clean, grace)
    return (run or subprocess.run)(
        [git, "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding=encoding,  # platform: git writes UTF-8; Windows' cp1252 default fails on emoji and non-ASCII paths
        errors="replace",
        timeout=timeout,
        env=clean,
        input=input or "",
        close_fds=programs.closes_files(),
    )


def git_output(repo: Path, *args: str, **options) -> str | None:
    """`run_git`'s stdout, or None when git fails, times out or can't run."""
    try:
        result = run_git(repo, *args, **options)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def knows_content(repo: Path, rel: str, file: Path) -> bool:
    """Whether `file` (anywhere on disk) holds what a commit on HEAD's
    history stored at the path `rel`, after the line-ending rules of `rel`.
    The same bytes stored under another path don't count. False without git
    or a repo."""
    blob = git_output(repo, "hash-object", f"--path={rel}", "--", str(file))
    raw = git_output(repo, "log", "-m", "--raw", "--no-abbrev", "--no-renames", "--format=", "--", rel)
    if blob is None or raw is None:
        return False
    stored = {field for line in raw.splitlines() if line.startswith(":") for field in line.split()[2:4]}
    return blob.strip() in stored


def committed_lines(repo: Path, rel: str) -> set[str]:
    """Every line any commit on HEAD's history added to or took from `rel`."""
    patch = git_output(repo, "log", "-p", "-m", "--no-color", "--no-ext-diff", "--unified=0", "--format=", "--", rel) or ""
    return {line[1:].rstrip("\r") for line in patch.split("\n") if line[:1] in ("+", "-")}


def _not_run(exc: Exception, timed_out: str) -> str:
    """Why a git command never gave a return code, for a `skipped:` warning."""
    if isinstance(exc, FileNotFoundError):
        return "git is not installed or not on PATH"
    return timed_out if isinstance(exc, subprocess.TimeoutExpired) else str(exc)


# platform: the files git keeps in its folder while an operation is open; a rebase also has CHERRY_PICK_HEAD.
_OPERATIONS = (
    ("rebase-merge", "rebase"), ("rebase-apply", "rebase"), ("MERGE_HEAD", "merge"),
    ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"), ("sequencer", "cherry-pick"),
)


def operation_in_progress(vault_path: Path, folder: Path | None = None) -> str | None:
    """The merge, rebase, cherry-pick or revert somebody has begun in the
    vault and not finished. None also when it is no git repo. `folder`: the
    vault's `git_folder`, for whoever has asked for it."""
    folder = folder or _git_folder(vault_path)
    if folder is None:
        return None
    return next((operation for name, operation in _OPERATIONS if (folder / name).exists()), None)


def unfinished(operation: str) -> str:
    return f"⚠️ A {operation} is in progress in the vault; finish it there"


def _unmerged(vault_path: Path) -> list[str]:
    """The files of a merge that nobody has marked resolved yet."""
    listed = run_git(vault_path, "diff", "--name-only", "--diff-filter=U", "-z")
    if listed.returncode != 0:
        raise OSError(f"git diff failed: {_reason(listed)}")
    return [name for name in listed.stdout.split("\0") if name]


def commit_write(vault_path: Path, vault_relative_path: str, action: str, *, quoting: bool = True) -> str | None:
    """Best-effort `git add` + `git commit` for a single written note, and for
    nothing that is staged beside it.

    Returns None on success, or a short human-readable warning string on failure.
    Never raises — a broken git setup should never block a write from succeeding.

    `quoting`: the warning holds git's own words. Those name other notes of
    the vault, so whoever may not see all of it is told without them.
    """

    def skipped(what: str, said: str) -> str:
        return f"auto-commit skipped: {what} ({said})" if quoting else f"auto-commit skipped: {what}"

    note = _as_the_disk_has_it(vault_path, Path(vault_relative_path).as_posix())
    # platform: where the disk takes `notes/a.md` for `Notes/a.md` (macOS, Windows), git's index still tells them apart.
    fold = ",icase" if (vault_path / _in_the_other_case(note)).exists() else ""
    try:
        if operation := operation_in_progress(vault_path):
            return f"auto-commit skipped: {unfinished(operation).removeprefix('⚠️ ')}"
        add = run_git(vault_path, "add", "--", f":(literal){note}", grace=_GRACE_SECONDS)
        if add.returncode != 0:
            return skipped("git add failed", add.stderr.strip() or "unknown error")

        commit = run_git(vault_path, "commit", "-m", f"erudition: {action} {vault_relative_path}",
                         "--", f":(literal{fold}){note}", grace=_GRACE_SECONDS)
        if commit.returncode != 0:
            return skipped("git commit failed", _output(commit))
        return None
    except (OSError, subprocess.TimeoutExpired) as exc:
        if quoting or isinstance(exc, FileNotFoundError | subprocess.TimeoutExpired):
            return f"auto-commit skipped: {_not_run(exc, 'git command timed out (possible lock contention)')}"
        return "auto-commit skipped: git could not run"


def _as_the_disk_has_it(vault_path: Path, note: str) -> str:
    """`note` with each part in the letter case of the folder or file it
    leads to; a part that nothing there is called by stays as it is."""
    found = list[str]()
    for part in note.split("/"):
        try:
            names = os.listdir(vault_path.joinpath(*found))
        except OSError:
            names = []
        same = [] if part in names else [name for name in names if _letters(name) == _letters(part)]
        found.append(same[0] if same and unicodedata.normalize("NFC", same[0]) != unicodedata.normalize("NFC", part) else part)
    return "/".join(found)


def _in_the_other_case(note: str) -> str:
    """`ß` stays: its capital is `SS`, which Windows takes for another name."""
    return "".join(letter if len(letter.swapcase()) > 1 else letter.swapcase() for letter in note)


def _letters(name: str) -> str:
    return unicodedata.normalize("NFC", name).lower()


_PUSH_TIMEOUT_SECONDS = 20
_FETCH_TIMEOUT_SECONDS = 10
MERGE_TIMEOUT_SECONDS = 60.0
_GRACE_SECONDS = 5.0

_LOCK_RETRY_SECONDS = 5.0
_LOCK_RETRY_DELAY_SECONDS = 0.2
# platform: git's messages when another git process holds the index or a ref.
_LOCK_HELD = ("index.lock", "cannot lock ref")


def _git_retrying_lock(vault_path: Path, *args: str, timeout: float = 10, input: str | None = None):
    """Run a git command that takes the index or a ref lock, retrying for up
    to _LOCK_RETRY_SECONDS while another git process (obsidian-git commits
    every minute) holds `index.lock` or the branch's ref lock. One past its
    `timeout` is asked to end before it is killed: a killed git leaves its
    lock behind, and every later sync then fails.
    """
    deadline = time.monotonic() + _LOCK_RETRY_SECONDS
    while True:
        result = run_git(vault_path, *args, timeout=timeout, grace=_GRACE_SECONDS, input=input)
        if result.returncode == 0 or time.monotonic() > deadline or not any(m in result.stderr for m in _LOCK_HELD):
            return result
        time.sleep(_LOCK_RETRY_DELAY_SECONDS)


def _output(result) -> str:
    return result.stderr.strip() or result.stdout.strip() or "unknown error"


def _reason(result) -> str:
    """git's first output line: the `fatal:`/`error:` line, before its hints."""
    return _output(result).splitlines()[0]


def conflicted_files(vault_path: Path) -> list[str]:
    """Files holding merge-conflict markers: tracked ones plus new, not
    ignored ones (Stop's `add -A` would commit those too). Only the
    `<<<<<<< ` and `>>>>>>> ` lines count: a bare `=======` line is also a
    Markdown heading underline, so matching it would flag ordinary notes.
    Installed Obsidian plugins are skipped: nobody hand-merges a bundle, and
    obsidian-git's own `main.js` ships example markers in a help string.
    Raises OSError when the search itself fails.
    """
    result = run_git(
        vault_path, "grep", "--untracked", "-l", "-E", "-e", "^<<<<<<< ", "-e", "^>>>>>>> ",
        "--", ".", ":(exclude).obsidian/plugins/",
    )
    # platform: git grep exits 1 when nothing matches, higher when it could not search, negative when killed.
    if result.returncode not in (0, 1):
        raise OSError(f"git grep failed: {_reason(result)}")
    return result.stdout.splitlines()


def git_folder(vault_path: Path) -> Path | None:
    """The `.git` of the repo whose work tree the vault lies in; None when it
    lies in none, and when git can't be asked."""
    try:
        return _git_folder(vault_path)
    except (OSError, subprocess.SubprocessError):
        return None


def _git_folder(vault_path: Path) -> Path | None:
    found = run_git(vault_path, "rev-parse", "--is-inside-work-tree", "--absolute-git-dir")
    is_inside, _, folder = found.stdout.partition("\n")
    return Path(folder.rstrip("\r\n")) if found.returncode == 0 and is_inside.strip() == "true" else None


def is_git_repo(vault_path: Path) -> bool:
    return git_folder(vault_path) is not None


def is_top_folder(vault_path: Path) -> bool:
    """Whether the vault is the whole of a git repo's work tree. A vault that
    is a folder of a code repo isn't its own to commit: `git add -A` and a
    push take the rest of that repo along."""
    # platform: git prints the folder's place under the top, so links, case and Windows short names need no compare.
    return (git_output(vault_path, "rev-parse", "--is-inside-work-tree", "--show-prefix") or "").split() == ["true"]


def _markers_warning(files: list[str]) -> str:
    return f"⚠️ Conflict markers in {', '.join(files)}: git sync skipped"


class ScanFailed(RuntimeError):
    """The scan for unsafe Daily lines could not run: nothing says the
    Dailies are safe to commit."""


def unsafe_daily_lines(vault_path: Path, interface, deny_terms=()) -> list[str]:
    """Automated Log lines (`(auto:...)`) added to Daily notes since the last
    commit that trip a redaction rule: one "<file>: line(s) match <rules>"
    per file, never the matched text. Hand-written lines are left alone.
    In a repo with no commit yet every line of a Daily is new. Raises
    ScanFailed when git can't be run, `git status` or a `git diff` fails, or a
    new Daily can't be read."""
    from erudition import dailynote
    from erudition.redact import scan

    def output_lines(*args: str) -> list[str]:
        result = run_git(vault_path, *args)
        if result.returncode != 0:
            raise ScanFailed(f"git {args[0]} failed: {_reason(result)}")
        return result.stdout.splitlines()

    problems = []
    try:
        entries = output_lines("status", "--porcelain", "-uall", "--no-renames")
        has_commit: bool | None = None
        for entry in entries:
            code, rel = entry[:2], entry[3:].strip().strip('"')
            if interface.daily_date(rel) is None or "D" in code:
                continue
            if has_commit is None and code != "??":
                has_commit = run_git(vault_path, "rev-parse", "-q", "--verify", "HEAD").returncode == 0
            if has_commit and code != "??":
                diff = output_lines("diff", "-U0", "HEAD", "--", rel)
                added = [l[1:] for l in diff if l.startswith("+") and not l.startswith("+++")]
            else:
                try:
                    added = dailynote.bytes_in(vault_path / rel).decode("utf-8", errors="replace").splitlines()
                except FileNotFoundError:
                    continue
                except OSError as exc:
                    raise ScanFailed(f"{rel} can't be read ({exc.__class__.__name__})") from exc
            rules = dict.fromkeys(rule for line in added if "(auto:" in line for rule in scan(line, deny_terms))
            if rules:
                problems.append(f"{rel}: line(s) match {', '.join(rules)}")
    except (OSError, subprocess.SubprocessError) as exc:
        raise ScanFailed(f"git did not run: {exc}") from exc
    return problems


# platform: obsidian-git can commit what Stop staged, then stage more, between Stop's commit attempts.
_COMMIT_ATTEMPTS = 3


def _nothing_staged(vault_path: Path) -> bool:
    """Whether the index matches HEAD. After a failed commit, it means another
    git process (obsidian-git) committed the staged changes first: done."""
    return run_git(vault_path, "diff", "--cached", "--quiet").returncode == 0


# platform: git's words on stdout once it found nothing to commit; the last when another git commits while it writes them.
_NOTHING_TO_COMMIT = ("nothing to commit", "nothing added to commit", "no changes added to commit", "Changes to be committed")
# platform: every git in a repo writes its message to one file and reads it again; another that begins meanwhile empties it.
_MESSAGE_LOST = "empty commit message"
_RACED_COMMIT = (*_NOTHING_TO_COMMIT, *_LOCK_HELD, _MESSAGE_LOST)


def commit_all(vault_path: Path) -> tuple[bool, str | None]:
    """Commit everything in the tree: (whether there was something to commit,
    a warning when that failed). Raises OSError or TimeoutExpired when git
    can't run. `sync_at_stop` says which failures are retried. Whether
    anything is staged is asked only when `git add` names no file: what it
    names is something to commit, or was staged and taken back, which the
    commit finds out."""
    add = _git_retrying_lock(vault_path, "add", "-A", "--verbose")
    if add.returncode != 0:
        return False, f"⚠️ git add failed: {_reason(add)}"
    if not add.stdout.strip() and _nothing_staged(vault_path):
        return False, None
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for _ in range(_COMMIT_ATTEMPTS):
        commit = _git_retrying_lock(vault_path, "commit", "--quiet", "-m", f"erudition: stop {stamp}")
        if commit.returncode == 0 or _nothing_staged(vault_path):
            return True, None
        if not any(marker in commit.stdout + commit.stderr for marker in _RACED_COMMIT):
            return True, f"⚠️ git commit failed: {_reason(commit)}"
    if any(marker in commit.stdout for marker in _NOTHING_TO_COMMIT):
        return True, None
    return True, f"⚠️ git commit failed: {_reason(commit)}"


def sync_at_stop(vault_path: Path, may_push: Callable[[Tip], bool] | None = None, account: str | None = None, folder: Path | None = None) -> list[str]:
    """Commit everything the turn changed and push it. Returns warnings
    (for stderr); an empty list means done or nothing to do. Never raises.
    With `may_push`, only the commit it was asked about is pushed, and only
    when it says so.

    When the remote is ahead, what it has is fetched and merged, and the
    merged commit is pushed, with `may_push` asked about that one. Only what
    fails then is told. The caller holds the sync lock, and runs as `account`
    when it isn't the personal one.

    Somebody's merge in the tree is concluded by the commit once nothing in
    it is unmerged and no file holds markers; before that, and in a rebase,
    cherry-pick or revert, nothing is touched.

    With nothing staged it still pushes when HEAD is ahead of its upstream:
    another git process (obsidian-git) committed the turn's changes, or an
    earlier push failed. A failed commit is retried only while it lost a race
    with another git process (that one committed the index, still holds a
    lock, or emptied the file with the message); any other failure (a hook's
    rejection, signing, identity) would fail the same way again. A commit that answered "nothing to commit" on
    every attempt is no failure: the changes are in the other process's
    commits. Only stdout counts there: git prints that status on stdout,
    while hooks, locks and other errors go to stderr.

    A merge that was cut off half-way is undone first; while it can't be,
    nothing is committed. `folder`: the vault's `git_folder`, for whoever has
    asked for it.
    """
    try:
        return undo_cut_off_merge(vault_path) + _commit_and_push(vault_path, may_push, account, folder)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"⚠️ git sync skipped: {_not_run(exc, 'a git command timed out')}"]


def _commit_and_push(vault_path: Path, may_push: Callable[[Tip], bool] | None, account: str | None, folder: Path | None) -> list[str]:
    if conflicted := conflicted_files(vault_path):
        return [_markers_warning(conflicted)]
    operation = operation_in_progress(vault_path, folder)
    if operation and (operation != "merge" or _unmerged(vault_path)):
        return [unfinished(operation)]

    committed, warning = commit_all(vault_path)
    if warning:
        return [warning]
    if not committed:
        ahead = run_git(vault_path, "rev-list", "--count", "@{u}..HEAD")
        if ahead.returncode != 0 or ahead.stdout.strip() in ("", "0"):
            return []

    from erudition import syncing

    pushed = _push(vault_path, may_push)
    if pushed.is_behind:
        if warning := syncing.fetch(vault_path):
            return [warning]
        merge = merge_unless_open(vault_path, account)
        if merge.detail:
            return [] if merge.uncommitted else [merge.detail]
        pushed = _push(vault_path, may_push)
    return [pushed.warning] if pushed.warning else []


# platform: git's words when the remote's branch has commits that the pushed one lacks, or moves at this moment.
_REMOTE_AHEAD = ("(fetch first)", "(non-fast-forward)", "cannot lock ref")


@dataclass(frozen=True)
class _Pushed:
    commits: int = 0
    warning: str | None = None
    is_behind: bool = False


def _outcome(push: subprocess.CompletedProcess, commits: int = 0) -> _Pushed:
    if push.returncode == 0:
        return _Pushed(commits)
    return _Pushed(0, f"⚠️ git push failed: {_reason(push)}", any(words in push.stderr for words in _REMOTE_AHEAD))


def _push(vault_path: Path, may_push: Callable[[Tip], bool] | None) -> _Pushed:
    """A plain `git push`, or, with `may_push`, of the one commit it allows."""
    if may_push is None:
        return _outcome(_with_the_remote(vault_path, "push", "--quiet", timeout=_PUSH_TIMEOUT_SECONDS))
    checked = tip(vault_path)
    return _push_checked(vault_path, checked) if may_push(checked) else _Pushed()


def sync_at_session_start(vault_path: Path, account: str | None = None) -> list[str]:
    """Bring the vault up to date before the session reads it. Returns the
    lines to show the agent; warnings start with ⚠️. Never raises.

    The merge, and only the merge, holds the vault's writer lock: a note
    read before it and written after it would undo what came in. A writer
    that doesn't let go in time costs the pull, with one line, never the
    session. A merge that was cut off half-way is undone first.

    For a session that has to wait for the network (`hook_start`); the others
    get what was fetched before, and the rest from `catchup`.
    """
    try:
        return undo_cut_off_merge(vault_path) + _fetch_and_merge(vault_path, account)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"⚠️ git sync skipped: {_not_run(exc, 'a git command timed out')}"]


def _fetch_and_merge(vault_path: Path, account: str | None) -> list[str]:
    if in_the_way := _open_conflict(vault_path):
        return [in_the_way]
    if warning := fetch_upstream(vault_path):
        return [warning]
    return merge_unless_open(vault_path, account).lines


def _open_conflict(vault_path: Path) -> str | None:
    if conflicted := conflicted_files(vault_path):
        return _markers_warning(conflicted)
    operation = operation_in_progress(vault_path)
    return unfinished(operation) if operation else None


def merge_unless_open(vault_path: Path, account: str | None = None) -> Merge:
    """Merge what was fetched, unless a conflict or an operation is open in
    the tree. The caller holds the sync lock and has called
    `undo_cut_off_merge`."""
    from erudition import syncing

    if in_the_way := _open_conflict(vault_path):
        return Merge("unfinished", in_the_way)
    try:
        return syncing.merge_fetched(vault_path, account)
    except OSError:
        if has_upstream(vault_path):
            raise
        return Merge("current")


def has_upstream(vault_path: Path) -> bool:
    return git_output(vault_path, "rev-parse", "--verify", "-q", "@{upstream}") is not None


FETCH_HUNG = "⚠️ git fetch failed: it timed out"
PUSH_HUNG = "⚠️ git push failed: it timed out"


_FETCH_TRIES = 4
# platform: git's words when a push or another fetch moved the reference between its own look at it and the change.
_MOVED = ("but expected", "reference already exists")


def _with_the_remote(vault_path: Path, *args: str, timeout: float) -> subprocess.CompletedProcess:
    """`run_git` for a git that starts others to reach the remote. Past its
    time all of them are ended: one that lives on holds the pipes, and
    Windows waits for those as long as that one likes."""
    return run_git(vault_path, *args, timeout=timeout, grace=_GRACE_SECONDS)


def fetch_upstream(vault_path: Path) -> str | None:
    """Fetch the branch's remote; a warning when that fails, FETCH_HUNG when
    it takes too long. git gives up when another one moves the same reference
    at this moment, so it is asked again. Who moved it had asked the remote
    too: the second time what it left there is good enough. A lock that a
    killed git left stays in the way, and is a failure."""
    moved = 0
    for tries_left in reversed(range(_FETCH_TRIES)):
        try:
            fetch = _with_the_remote(vault_path, "fetch", "--quiet", timeout=_FETCH_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            return FETCH_HUNG
        except OSError as exc:
            return f"⚠️ git fetch failed: {_not_run(exc, '')}"
        moved += any(words in fetch.stderr for words in _MOVED)
        if fetch.returncode == 0 or moved == 2:
            return None
        if "cannot lock ref" not in fetch.stderr or not tries_left:
            break
        time.sleep(_LOCK_RETRY_DELAY_SECONDS)
    return f"⚠️ git fetch failed: {_reason(fetch)}"


def _count(vault_path: Path, commits: str) -> int:
    counted = run_git(vault_path, "rev-list", "--count", commits)
    if counted.returncode != 0:
        raise OSError(f"git rev-list failed: {_reason(counted)}")
    return int(counted.stdout.strip())


def commits_behind(vault_path: Path) -> int:
    """How many fetched commits HEAD lacks. Raises OSError when git can't tell."""
    return _count(vault_path, "HEAD..@{u}")


@dataclass(frozen=True)
class Merge:
    """`current`: nothing to merge. `merged`: `commits` came in. `conflict`:
    aborted, the tree is as it was. `refused`: git didn't start or didn't
    finish (a lock, the time limit, or, with `uncommitted`, changes in the
    way). `unfinished`: a merge is open in the tree, somebody else's or this
    one, which git couldn't abort. `detail` says why for the last three.
    `before` and `taken`: the branch's commit and the upstream's that were
    merged, whatever the names stand for by now."""

    outcome: Literal["current", "merged", "conflict", "refused", "unfinished"]
    detail: str = ""
    commits: int = 0
    uncommitted: bool = False
    before: str = ""
    taken: str = ""

    @property
    def lines(self) -> list[str]:
        """What a session that starts is told of it."""
        if self.outcome == "merged":
            return [f"Pulled {self.commits} commit{'s' if self.commits != 1 else ''}"]
        return [self.detail] if self.detail else []


def _ends(vault_path: Path) -> tuple[str, str, str]:
    """The branch's commit, the upstream's, and the upstream's short name, at
    one moment: a fetch, which waits for no lock of ours, may move the
    upstream at any other."""
    both = run_git(vault_path, "rev-parse", "HEAD", "@{u}", "--abbrev-ref", "@{u}")
    if both.returncode != 0:
        raise OSError(f"git rev-parse failed: {_reason(both)}")
    head, upstream, name = both.stdout.split()
    return head, upstream, name


def merge_upstream(vault_path: Path) -> Merge:
    """Merge the upstream as last fetched, without the network. A merge that
    conflicts, or that git didn't finish in time, is aborted; one this call
    didn't start is left as it is. The caller has called
    `undo_cut_off_merge`, and holds the vault's writer lock."""
    head, upstream, name = _ends(vault_path)
    commits = _count(vault_path, f"{head}..{upstream}")
    if commits == 0:
        return Merge("current")
    if operation := operation_in_progress(vault_path):
        return Merge("unfinished", unfinished(operation))
    _write_down_merge(vault_path, head, upstream)
    merged = Merge("merged", commits=commits, before=head, taken=upstream)
    # platform: git, merge.autostash could leave conflict markers in the tree and still exit 0.
    merge = ("-c", "merge.autostash=false", "merge", "--ff", "--no-edit", "--quiet", "-m", f"Merge remote-tracking branch '{name}'", upstream)
    result = None
    try:
        result = _git_retrying_lock(vault_path, *merge, timeout=MERGE_TIMEOUT_SECONDS)
        if result.returncode == 0:
            _forget_merge(vault_path)
            return merged
        reason = _reason(result)
    except subprocess.TimeoutExpired:
        reason = "it timed out" + _left_lock(vault_path)
    operation = operation_in_progress(vault_path)
    if operation is None:
        # platform: git's words when uncommitted or untracked files are in a merge's way.
        in_the_way = result is not None and "would be overwritten by merge" in result.stderr
        if in_the_way or (result is not None and "index.lock" in result.stderr):
            _forget_merge(vault_path)
        elif _is_ancestor(vault_path, upstream, "HEAD"):
            # platform: git moves HEAD last; ended after that, in its post-merge hook or summary, it has merged.
            _forget_merge(vault_path)
            return merged
        else:
            reason += _undone(vault_path)
        return Merge("refused", f"⚠️ git merge failed: {reason}", uncommitted=in_the_way)
    _forget_merge(vault_path)
    unmerged = _unmerged(vault_path)
    # platform: git exits 1 on a conflict of its own, and 128 without merging when another merge is open.
    others = result is not None and result.returncode == 128 and (unmerged or "MERGE_HEAD" in result.stderr)
    if operation != "merge" or others:
        return Merge("unfinished", unfinished(operation))
    files = ", ".join(unmerged)
    what = f"The merge conflicted in {files}" if files else f"git merge failed ({reason})"
    try:
        abort = _git_retrying_lock(vault_path, "merge", "--abort")
        kept = _reason(abort) if abort.returncode != 0 else None
    except subprocess.TimeoutExpired:
        kept = "it timed out" + _left_lock(vault_path)
    if kept:
        return Merge("unfinished", f"⚠️ {what} and could not be aborted: {kept}")
    return Merge("conflict", f"⚠️ {what} and was aborted; resolve by hand")


def cut_off_path(vault_path: Path) -> Path:
    """Where a merge is written down while it runs. Still there later, it
    tells that git, or this process, was ended before the merge was done."""
    return Path(vault_path) / ".erudition" / "merge-running.json"


def _forget_merge(vault_path: Path) -> None:
    with contextlib.suppress(OSError):
        cut_off_path(vault_path).unlink(missing_ok=True)


_OBJECT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def _write_down_merge(vault_path: Path, head: str, upstream: str) -> None:
    """Keep the commits about to be merged and the tree the merge will check
    out. Raises OSError, so that no merge runs that couldn't be undone."""
    from erudition import dailynote

    result = upstream
    # platform: git before 2.38 has no --write-tree; a later one exits 1 on a conflict and still names the tree.
    with contextlib.suppress(subprocess.TimeoutExpired):
        made = run_git(vault_path, "merge-tree", "--write-tree", head, upstream).stdout.split("\n")[0]
        result = made if _OBJECT_ID.fullmatch(made) else upstream
    text = json.dumps({"head": head, "upstream": upstream, "result": result}) + "\n"
    dailynote.write_atomic(vault_path, cut_off_path(vault_path), text, newline="\n")


def _is_ancestor(vault_path: Path, older: str, newer: str) -> bool | None:
    """None when the repo doesn't have them both."""
    asked = run_git(vault_path, "merge-base", "--is-ancestor", older, newer)
    return asked.returncode == 0 if asked.returncode in (0, 1) else None


def _undone(vault_path: Path) -> str:
    """What to add about a merge that failed after it may have begun."""
    try:
        return "".join(f"; {line.removeprefix('⚠️ ')}" for line in undo_cut_off_merge(vault_path))
    except OSError as exc:
        return f"; {exc}"


_CUT_OFF = "a merge was cut off half-way and nothing is committed until it can be undone"


def undo_cut_off_merge(vault_path: Path) -> list[str]:
    """Undo what a merge of ours left in the work tree when it was ended
    half-way: notes missing, cut off or already replaced, in no commit and
    with no merge open. To be called before anything is committed or merged.
    Returns a warning that names the files left alone because they may hold
    what somebody typed. Raises OSError while it can't be done; nothing may
    be committed then."""
    from erudition import dailynote, logline

    if not cut_off_path(vault_path).exists():
        return []
    try:
        noted = dailynote.json_to_change(cut_off_path(vault_path))
    except dailynote.Held as exc:
        raise OSError(f"{_CUT_OFF}: {exc.strerror}") from exc
    ids = [str(noted.get(name)) for name in ("head", "upstream", "result")]
    head, upstream, result = ids
    left: list[str] = []
    if all(map(_OBJECT_ID.fullmatch, ids)) and _is_ancestor(vault_path, upstream, "HEAD") is False \
            and _is_ancestor(vault_path, head, "HEAD"):
        if operation_in_progress(vault_path):
            return []
        try:
            with logline.vault_lock(vault_path):
                left = _restore_half_merged(vault_path, head, result)
        except (OSError, subprocess.SubprocessError) as exc:
            why = _not_run(exc, "git timed out" + _left_lock(vault_path))
            raise OSError(f"{_CUT_OFF}: {why}") from exc
    _forget_merge(vault_path)
    return [f"⚠️ A merge was cut off; {', '.join(left)} may hold what somebody typed and stays as it is"] if left else []


def _restore_half_merged(vault_path: Path, head: str, result: str) -> list[str]:
    """Put back the files of commit `head` that differ in the tree `result`,
    and take away those only `result` has. A file is replaced only while it
    is what a checkout of `result` leaves: missing, complete, or its first
    part. Returns the others. git writes only files that are missing, so one
    saved meanwhile stays too."""
    top = Path(_ran(vault_path, "rev-parse", "--show-toplevel").rstrip("\r\n"))
    paths = _names(top, head, result)
    stamps = {rel: _stamp(top / rel) for rel in paths}
    unlike_result, unlike_head = _unlike(top, result, paths), _unlike(top, head, paths)
    left = []
    for rel in sorted(unlike_head | _names(top, "--diff-filter=A", head, result)):
        file = top / rel
        if not os.path.lexists(file):
            continue
        ours = _in_its_folder(top, rel) and (rel not in unlike_result or _is_first_part(top, rel, (result, head)))
        if ours and _stamp(file) == stamps[rel]:
            file.unlink()
        else:
            left.append(rel)
    missing = [rel for rel in sorted(unlike_head) if not os.path.lexists(top / rel)]
    if missing:
        written = run_git(top, "checkout-index", "-q", "-z", "--stdin", input="\0".join(missing) + "\0",
                          timeout=MERGE_TIMEOUT_SECONDS, grace=_GRACE_SECONDS)
        if written.returncode != 0:
            raise OSError(f"git could not put every note back: {_reason(written)}")
    return left


def _ran(repo: Path, *args: str, input: str | None = None) -> str:
    """stdout of a git that may take the index lock; OSError when it fails."""
    result = _git_retrying_lock(repo, *args, input=input)
    if result.returncode != 0:
        raise OSError(f"git {' '.join(args[:2])} failed: {_reason(result)}")
    return result.stdout


def _names(top: Path, *what: str) -> set[str]:
    listed = _ran(top, "diff", "--name-only", "-z", "--no-renames", "--no-ext-diff", "--ignore-submodules", *what)
    return set(listed.split("\0")) - {""}


def _unlike(top: Path, tree: str, paths: set[str]) -> set[str]:
    """Those of `paths` in `tree` whose file isn't what git would check out
    for it; the index holds them as `tree` has them afterwards."""
    if not paths:
        return set()
    _ran(top, "--literal-pathspecs", "reset", "-q", "--pathspec-from-file=-", "--pathspec-file-nul", tree,
         input="\0".join(sorted(paths)) + "\0")
    return _names(top) & paths


def _stamp(file: Path) -> tuple[int, int] | None:
    try:
        found = os.lstat(file)
    except OSError:
        return None
    return found.st_mtime_ns, found.st_size


def _in_its_folder(top: Path, rel: str) -> bool:
    """Whether `rel` is a plain file that no link leads to."""
    file = top / rel
    folder = os.path.join(os.path.realpath(top), *rel.split("/")[:-1])
    same = os.path.normcase(os.path.realpath(file.parent)) == os.path.normcase(os.path.normpath(folder))
    return same and file.is_file() and not file.is_symlink()


def _is_first_part(top: Path, rel: str, trees: tuple[str, ...]) -> bool:
    """Whether the file holds the beginning of what one of `trees` has for
    it, whatever the line ends."""
    # platform: latin-1 maps every byte to one character, so files that aren't text compare byte by byte too.
    written = (top / rel).read_text(encoding="latin-1")
    for tree in trees:
        stored = run_git(top, "cat-file", "blob", f"{tree}:{rel}", encoding="latin-1")
        if stored.returncode == 0 and stored.stdout.startswith(written):
            return True
    return False


def _left_lock(vault_path: Path) -> str:
    """What to add about an ended git when its index lock is still there.
    It is never deleted here: another git may have taken it since."""
    where = git_output(vault_path, "rev-parse", "--git-path", "index.lock")
    lock = Path(vault_path) / where.strip() if where else None
    return f"; {lock} is still there, delete it once no git runs in the vault" if lock and lock.exists() else ""


@dataclass(frozen=True)
class Tip:
    """The checked-out `branch` at one moment: its `commit`, its `upstream` as
    last fetched, where that lives (`ref` on `remote`), and the one a plain
    `git push` would send it to, as fetched too; empty when to none.
    `track`: how far it is from the upstream, in git's words ("ahead 1,
    behind 2"), "gone" when the upstream was never fetched or is deleted."""

    branch: str
    commit: str
    upstream: str
    remote: str
    ref: str
    push: str
    track: str

    @property
    def ahead(self) -> int:
        found = re.search(r"ahead (\d+)", self.track)
        return int(found[1]) if found else 0


def tip(vault_path: Path) -> Tip:
    """Read in one git call, so the parts belong together whatever another
    program commits or checks out meanwhile. Raises OSError without one."""
    fields = ("HEAD", "refname:short", "objectname", "upstream", "upstream:remotename", "upstream:remoteref", "push", "upstream:track,nobracket")
    listed = run_git(vault_path, "for-each-ref", "--format=" + "%00".join(f"%({field})" for field in fields), "refs/heads")
    if listed.returncode != 0:
        raise OSError(f"git for-each-ref failed: {_reason(listed)}")
    for line in listed.stdout.splitlines():
        current, *parts = line.split("\0")
        if current == "*" and len(parts) == 7 and all(parts[:5]):
            return Tip(*parts)
    raise OSError("git can't tell which commit to push, or where")


def push_ahead(vault_path: Path, checked: Tip) -> tuple[int, str | None]:
    """Push `checked.commit`, and nothing committed since, when it is ahead
    of its upstream: (commits pushed, a warning when that failed, PUSH_HUNG
    when it took too long). Only where a plain `git push` would send the
    branch: a side branch that follows `main` isn't published as `main`."""
    pushed = _push_checked(vault_path, checked)
    return pushed.commits, pushed.warning


def _push_checked(vault_path: Path, checked: Tip) -> _Pushed:
    if checked.track == "gone":
        raise OSError(f"git has no {checked.upstream}")
    if checked.ahead == 0:
        return _Pushed()
    if checked.push != checked.upstream:
        follows, goes = (name.removeprefix("refs/remotes/") for name in (checked.upstream, checked.push))
        where = f"to {goes}" if goes else "nowhere"
        return _Pushed(0, f"⚠️ Nothing was pushed: the vault's branch {checked.branch} follows {follows}, "
                          f"but a plain git push would send it {where}")
    try:
        push = _with_the_remote(vault_path, "push", "--quiet", checked.remote, f"{checked.commit}:{checked.ref}",
                                timeout=_PUSH_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return _Pushed(0, PUSH_HUNG)
    except OSError as exc:
        return _Pushed(0, f"⚠️ git push failed: {_not_run(exc, '')}")
    return _outcome(push, checked.ahead)


def hot_spots(repo: Path) -> list[tuple[str, int]] | None:
    """The five files changed in the most commits over the last 30 days, most first:
    (repo-relative path, commit count). Files under `specs/` and files git
    no longer tracks (deleted, or untracked since) are left out. None when git is missing or fails."""
    log = git_output(repo, "log", "--since=30.days", "--name-only", "--format=", "--no-renames")
    tracked = None if log is None else git_output(repo, "ls-files", "-z")
    if log is None or tracked is None:
        return None
    in_tree = set(tracked.split("\0")) - {""}
    paths = (line.strip() for line in log.splitlines())
    counts = Counter(path for path in paths if path in in_tree and not path.startswith("specs/"))
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]


def linked_worktree(path: str | Path) -> tuple[Path, Path] | None:
    """(worktree root, main checkout) when the absolute `path` is inside a
    linked worktree of a repo that has a main checkout; None for a relative
    path, a main checkout, a submodule, a worktree of a bare repo, a path
    outside git, or a `.git` file that can't be read.

    A linked worktree (`git worktree add`, T3 Code's `~/.t3/worktrees/...`, a
    repo's own `.worktrees/`) is the same repo as its main checkout, but its
    folder can live anywhere and be named anything. Everything that maps a path
    to a repo by its folder under `projects_root` asks `in_projects_root` first, so
    a session in a worktree gets the project, zone and access of its main
    checkout. Git's own files are read instead of running git, because the
    ticket gate asks on every edit.
    """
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
        if spelling in moved.parents:
            return root / moved.relative_to(spelling), worktree
    return Path(path), None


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
