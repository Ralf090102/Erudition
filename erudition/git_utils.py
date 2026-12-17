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

import datetime
import os
import subprocess
import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


def run_git(repo: Path, *args: str, timeout: float = 10,
            env: Mapping[str, str] | None = None, input: str | None = None) -> subprocess.CompletedProcess:
    """`git -C <repo> <args>`, captured as text, with `env` in place of this
    process's environment when given and `input` on stdin. The one place
    Erudition runs git.
    Raises FileNotFoundError (no git), TimeoutExpired or OSError; the caller
    reads the return code."""
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",  # platform: git writes UTF-8; Windows' cp1252 default fails on emoji and non-ASCII paths
        errors="replace",
        timeout=timeout,
        env=dict(env) if env is not None else None,
        input=input,
    )


def git_output(repo: Path, *args: str, **options) -> str | None:
    """`run_git`'s stdout, or None when git fails, times out or can't run."""
    try:
        result = run_git(repo, *args, **options)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def knows_content(repo: Path, rel: str, file: Path) -> bool:
    """Whether `file` (anywhere on disk) holds what the repo once stored for
    the path `rel`: git has an object for its content, after the line-ending
    rules of `rel`. False without git or a repo."""
    blob = git_output(repo, "hash-object", f"--path={rel}", "--", str(file))
    return blob is not None and git_output(repo, "cat-file", "-e", blob.strip()) is not None


def committed_lines(repo: Path, rel: str) -> set[str]:
    """Every line any commit on HEAD's history added to or took from `rel`."""
    patch = git_output(repo, "log", "-p", "-m", "--no-color", "--no-ext-diff", "--unified=0", "--format=", "--", rel) or ""
    return {line[1:].rstrip("\r") for line in patch.split("\n") if line[:1] in ("+", "-")}


def _not_run(exc: Exception, timed_out: str) -> str:
    """Why a git command never gave a return code, for a `skipped:` warning."""
    if isinstance(exc, FileNotFoundError):
        return "git is not installed or not on PATH"
    return timed_out if isinstance(exc, subprocess.TimeoutExpired) else str(exc)


def commit_write(vault_path: Path, vault_relative_path: str, action: str) -> str | None:
    """Best-effort `git add` + `git commit` for a single written note.

    Returns None on success, or a short human-readable warning string on failure.
    Never raises — a broken git setup should never block a write from succeeding.
    """
    try:
        add = run_git(vault_path, "add", "--", vault_relative_path)
        if add.returncode != 0:
            return f"auto-commit skipped: git add failed ({add.stderr.strip() or 'unknown error'})"

        commit = run_git(vault_path, "commit", "-m", f"erudition: {action} {vault_relative_path}")
        if commit.returncode != 0:
            return f"auto-commit skipped: git commit failed ({_output(commit)})"
        return None
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"auto-commit skipped: {_not_run(exc, 'git command timed out (possible lock contention)')}"


_PULL_PUSH_TIMEOUT_SECONDS = 20


_LOCK_RETRY_SECONDS = 5.0
_LOCK_RETRY_DELAY_SECONDS = 0.2
# platform: git's messages when another git process holds the index or a ref.
_LOCK_HELD = ("index.lock", "cannot lock ref")


def _git_retrying_lock(vault_path: Path, *args: str):
    """Run a git command that takes the index or a ref lock, retrying for up
    to _LOCK_RETRY_SECONDS while another git process (obsidian-git commits
    every minute) holds `index.lock` or the branch's ref lock.
    """
    deadline = time.monotonic() + _LOCK_RETRY_SECONDS
    while True:
        result = run_git(vault_path, *args)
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


def is_git_repo(vault_path: Path) -> bool:
    return (git_output(vault_path, "rev-parse", "--is-inside-work-tree") or "").strip() == "true"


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
    ScanFailed when git can't be run or `git status` or a `git diff` fails."""
    from erudition.redact import scan

    def output_lines(*args: str) -> list[str]:
        result = run_git(vault_path, *args)
        if result.returncode != 0:
            raise ScanFailed(f"git {args[0]} failed: {_reason(result)}")
        return result.stdout.splitlines()

    problems = []
    try:
        entries = output_lines("status", "--porcelain", "-uall", "--no-renames")
        has_commit = run_git(vault_path, "rev-parse", "-q", "--verify", "HEAD").returncode == 0
        for entry in entries:
            code, rel = entry[:2], entry[3:].strip().strip('"')
            if interface.daily_date(rel) is None or "D" in code:
                continue
            if has_commit and code != "??":
                diff = output_lines("diff", "-U0", "HEAD", "--", rel)
                added = [l[1:] for l in diff if l.startswith("+") and not l.startswith("+++")]
            else:
                try:
                    added = (vault_path / rel).read_text(encoding="utf-8", errors="replace").splitlines()
                except OSError:
                    continue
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


_NOTHING_TO_COMMIT = ("nothing to commit", "nothing added to commit", "no changes added to commit")
_RACED_COMMIT = (*_NOTHING_TO_COMMIT, *_LOCK_HELD)


def commit_all(vault_path: Path) -> tuple[bool, str | None]:
    """Commit everything in the tree: (whether there was something to commit,
    a warning when that failed). Raises OSError or TimeoutExpired when git
    can't run. `sync_at_stop` says which failures are retried."""
    add = _git_retrying_lock(vault_path, "add", "-A")
    if add.returncode != 0:
        return False, f"⚠️ git add failed: {_reason(add)}"
    if _nothing_staged(vault_path):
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


def sync_at_stop(vault_path: Path) -> list[str]:
    """Commit everything the turn changed and push it. Returns warnings
    (for stderr); an empty list means done or nothing to do. Never raises.

    With nothing staged it still pushes when HEAD is ahead of its upstream:
    another git process (obsidian-git) committed the turn's changes, or an
    earlier push failed. A failed commit is retried only while it lost a race
    with another git process (that one committed the index, or still holds a
    lock); any other failure (a hook's rejection, signing, identity) would
    fail the same way again. A commit that answered "nothing to commit" on
    every attempt is no failure: the changes are in the other process's
    commits. Only stdout counts there: git prints that status on stdout,
    while hooks, locks and other errors go to stderr.
    """
    try:
        if conflicted := conflicted_files(vault_path):
            return [_markers_warning(conflicted)]

        committed, warning = commit_all(vault_path)
        if warning:
            return [warning]
        if not committed:
            ahead = run_git(vault_path, "rev-list", "--count", "@{u}..HEAD")
            if ahead.returncode != 0 or ahead.stdout.strip() in ("", "0"):
                return []

        push = run_git(vault_path, "push", "--quiet", timeout=_PULL_PUSH_TIMEOUT_SECONDS)
        if push.returncode != 0:
            return [f"⚠️ git push failed: {_reason(push)}"]
        return []
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"⚠️ git sync skipped: {_not_run(exc, 'a git command timed out')}"]


def sync_at_session_start(vault_path: Path) -> list[str]:
    """Bring the vault up to date before the session reads it. Returns the
    lines to show the agent; warnings start with ⚠️. Never raises.
    """
    try:
        if conflicted := conflicted_files(vault_path):
            return [_markers_warning(conflicted)]

        fetch = run_git(vault_path, "fetch", "--quiet")
        if fetch.returncode != 0:
            return [f"⚠️ git fetch failed: {_reason(fetch)}"]

        behind = run_git(vault_path, "rev-list", "--count", "HEAD..@{u}")
        count = int(behind.stdout.strip() or 0) if behind.returncode == 0 else 0
        if count == 0:
            return []

        pull = run_git(vault_path, "pull", "--no-rebase", "--quiet", timeout=_PULL_PUSH_TIMEOUT_SECONDS)
        if pull.returncode != 0:
            # platform: git pull fails without a merge in progress on auth, network or overwrite errors.
            merging = run_git(vault_path, "rev-parse", "-q", "--verify", "MERGE_HEAD")
            if merging.returncode == 0:
                run_git(vault_path, "merge", "--abort")
                return ["⚠️ Pull conflicted and was aborted; resolve by hand"]
            return [f"⚠️ git pull failed: {_reason(pull)}"]
        return [f"Pulled {count} commit{'s' if count != 1 else ''}"]
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"⚠️ git sync skipped: {_not_run(exc, 'a git command timed out')}"]


def has_upstream(vault_path: Path) -> bool:
    return git_output(vault_path, "rev-parse", "--verify", "-q", "@{upstream}") is not None


def fetch_upstream(vault_path: Path) -> str | None:
    """Fetch the branch's remote; a warning when that fails or takes too long."""
    try:
        fetch = run_git(vault_path, "fetch", "--quiet")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"⚠️ git fetch failed: {_not_run(exc, 'it timed out')}"
    return f"⚠️ git fetch failed: {_reason(fetch)}" if fetch.returncode != 0 else None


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
    aborted, the tree is as it was. `refused`: git didn't start (uncommitted
    changes in the way, a lock). `detail` says why for the last two."""

    outcome: Literal["current", "merged", "conflict", "refused"]
    detail: str = ""
    commits: int = 0


def merge_upstream(vault_path: Path) -> Merge:
    """Merge the upstream as last fetched, without the network. A merge that
    conflicts, or that git didn't finish in time, is aborted."""
    commits = commits_behind(vault_path)
    if commits == 0:
        return Merge("current")
    # platform: git, merge.autostash could leave conflict markers in the tree and still exit 0.
    merge = ("-c", "merge.autostash=false", "merge", "--ff", "--no-edit", "--quiet", "@{u}")
    try:
        result = _git_retrying_lock(vault_path, *merge)
        if result.returncode == 0:
            return Merge("merged", commits=commits)
        reason = _reason(result)
    except subprocess.TimeoutExpired:
        reason = "it timed out"
    if run_git(vault_path, "rev-parse", "-q", "--verify", "MERGE_HEAD").returncode != 0:
        return Merge("refused", f"⚠️ git merge failed: {reason}")
    unmerged = (git_output(vault_path, "diff", "--name-only", "--diff-filter=U", "-z") or "").split("\0")
    files = ", ".join(name for name in unmerged if name)
    what = f"The merge conflicted in {files}" if files else f"git merge failed ({reason})"
    abort = _git_retrying_lock(vault_path, "merge", "--abort")
    if abort.returncode != 0:
        return Merge("conflict", f"⚠️ {what} and could not be aborted: {_reason(abort)}")
    return Merge("conflict", f"⚠️ {what} and was aborted; resolve by hand")


def push_ahead(vault_path: Path) -> tuple[int, str | None]:
    """Push when HEAD is ahead of its upstream: (commits pushed, a warning when that failed)."""
    ahead = _count(vault_path, "@{u}..HEAD")
    if ahead == 0:
        return 0, None
    try:
        push = run_git(vault_path, "push", "--quiet", timeout=_PULL_PUSH_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 0, f"⚠️ git push failed: {_not_run(exc, 'it timed out')}"
    return (0, f"⚠️ git push failed: {_reason(push)}") if push.returncode != 0 else (ahead, None)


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
