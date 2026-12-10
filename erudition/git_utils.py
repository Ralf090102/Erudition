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
import subprocess
import time
from collections.abc import Mapping
from pathlib import Path

_GIT_TIMEOUT_SECONDS = 10


def run_git(repo: Path, *args: str, timeout: float = _GIT_TIMEOUT_SECONDS,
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


def commit_write(vault_path: Path, vault_relative_path: str, action: str) -> str | None:
    """Best-effort `git add` + `git commit` for a single written note.

    Returns None on success, or a short human-readable warning string on failure.
    Never raises — a broken git setup should never block a write from succeeding.
    """
    message = f"erudition: {action} {vault_relative_path}"
    try:
        add = run_git(vault_path, "add", "--", vault_relative_path)
        if add.returncode != 0:
            return f"auto-commit skipped: git add failed ({add.stderr.strip() or 'unknown error'})"

        commit = run_git(vault_path, "commit", "-m", message)
        if commit.returncode != 0:
            stderr = commit.stderr.strip() or commit.stdout.strip() or "unknown error"
            return f"auto-commit skipped: git commit failed ({stderr})"
        return None
    except FileNotFoundError:
        return "auto-commit skipped: git is not installed or not on PATH"
    except subprocess.TimeoutExpired:
        return "auto-commit skipped: git command timed out (possible lock contention)"
    except OSError as exc:
        return f"auto-commit skipped: {exc}"



_FETCH_TIMEOUT_SECONDS = 10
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
    result = run_git(vault_path, *args)
    while result.returncode != 0 and any(m in result.stderr for m in _LOCK_HELD):
        if time.monotonic() > deadline:
            break
        time.sleep(_LOCK_RETRY_DELAY_SECONDS)
        result = run_git(vault_path, *args)
    return result


def _reason(result) -> str:
    """git's first output line: the `fatal:`/`error:` line, before its hints."""
    return (result.stderr.strip() or result.stdout.strip() or "unknown error").splitlines()[0]


def conflicted_files(vault_path: Path) -> list[str]:
    """Files holding merge-conflict markers: tracked ones plus new, not
    ignored ones (Stop's `add -A` would commit those too). Only the
    `<<<<<<< ` and `>>>>>>> ` lines count: a bare `=======` line is also a
    Markdown heading underline, so matching it would flag ordinary notes.
    Installed Obsidian plugins are skipped: nobody hand-merges a bundle, and
    obsidian-git's own `main.js` ships example markers in a help string.
    """
    result = run_git(
        vault_path, "grep", "--untracked", "-l", "-E", "-e", "^<<<<<<< ", "-e", "^>>>>>>> ",
        "--", ".", ":(exclude).obsidian/plugins/",
    )
    return result.stdout.splitlines() if result.returncode == 0 else []


def is_git_repo(vault_path: Path) -> bool:
    try:
        result = run_git(vault_path, "rev-parse", "--is-inside-work-tree")
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == "true"


def _markers_warning(files: list[str]) -> str:
    return f"⚠️ Conflict markers in {', '.join(files)}: git sync skipped"


def unsafe_daily_lines(vault_path: Path, interface, deny_terms=()) -> list[str]:
    """Automated Log lines (`(auto:...)`) added to Daily notes since the last
    commit that trip a redaction rule: one "<file>: line(s) match <rules>"
    per file, never the matched text. Hand-written lines are left alone."""
    from erudition.redact import scan

    status = run_git(vault_path, "status", "--porcelain", "-uall", "--no-renames")
    if status.returncode != 0:
        return []
    problems = []
    for entry in status.stdout.splitlines():
        if len(entry) < 4:
            continue
        code, rel = entry[:2], entry[3:].strip().strip('"')
        if interface.daily_date(rel) is None or "D" in code:
            continue
        if code == "??":
            try:
                added = (vault_path / rel).read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
        else:
            diff = run_git(vault_path, "diff", "-U0", "HEAD", "--", rel)
            added = [l[1:] for l in diff.stdout.splitlines() if l.startswith("+") and not l.startswith("+++")]
        rules: list[str] = []
        for line in added:
            if "(auto:" not in line:
                continue
            for rule in scan(line, deny_terms):
                if rule not in rules:
                    rules.append(rule)
        if rules:
            problems.append(f"{rel}: line(s) match {', '.join(rules)}")
    return problems


# platform: obsidian-git can commit what Stop staged, then stage more, between Stop's commit attempts.
_COMMIT_ATTEMPTS = 3


def _nothing_staged(vault_path: Path) -> bool:
    """Whether the index matches HEAD. After a failed commit, it means another
    git process (obsidian-git) committed the staged changes first: done."""
    return run_git(vault_path, "diff", "--cached", "--quiet").returncode == 0


_NOTHING_TO_COMMIT = ("nothing to commit", "nothing added to commit", "no changes added to commit")
_RACED_COMMIT = (*_NOTHING_TO_COMMIT, *_LOCK_HELD)


def _another_git_got_in_first(commit) -> bool:
    """Whether a failed commit lost a race with another git process (it
    committed the index, or still holds a lock), so a retry can succeed.
    Any other failure (a hook's rejection, signing, identity) would fail
    the same way again."""
    output = commit.stdout + commit.stderr
    return any(marker in output for marker in _RACED_COMMIT)


def _lost_to_another_commit(commit) -> bool:
    """Whether a commit that failed on every attempt kept answering "nothing
    to commit": another git process committed the changes each time, so they
    are in its commits and Stop has no failure to report. Only stdout counts:
    git prints that status there, while hooks, locks and other errors go to
    stderr."""
    return any(marker in commit.stdout for marker in _NOTHING_TO_COMMIT)


def _ahead_of_upstream(vault_path: Path) -> bool:
    """Whether HEAD has commits its upstream lacks: another git process
    (obsidian-git) committed the turn's changes, or an earlier push failed.
    False without an upstream."""
    ahead = run_git(vault_path, "rev-list", "--count", "@{u}..HEAD")
    return ahead.returncode == 0 and ahead.stdout.strip() not in ("", "0")


def sync_at_stop(vault_path: Path, now: datetime.datetime | None = None) -> list[str]:
    """Commit everything the turn changed and push it. Returns warnings
    (for stderr); an empty list means done or nothing to do. Never raises.
    """
    try:
        conflicted = conflicted_files(vault_path)
        if conflicted:
            return [_markers_warning(conflicted)]

        add = _git_retrying_lock(vault_path, "add", "-A")
        if add.returncode != 0:
            return [f"⚠️ git add failed: {_reason(add)}"]
        if _nothing_staged(vault_path):
            if not _ahead_of_upstream(vault_path):
                return []
        else:
            stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
            for _ in range(_COMMIT_ATTEMPTS):
                commit = _git_retrying_lock(vault_path, "commit", "--quiet", "-m", f"erudition: stop {stamp}")
                if commit.returncode == 0 or _nothing_staged(vault_path):
                    break
                if not _another_git_got_in_first(commit):
                    return [f"⚠️ git commit failed: {_reason(commit)}"]
            else:
                if not _lost_to_another_commit(commit):
                    return [f"⚠️ git commit failed: {_reason(commit)}"]

        push = run_git(vault_path, "push", "--quiet", timeout=_PULL_PUSH_TIMEOUT_SECONDS)
        if push.returncode != 0:
            return [f"⚠️ git push failed: {_reason(push)}"]
        return []
    except FileNotFoundError:
        return ["⚠️ git sync skipped: git is not installed or not on PATH"]
    except subprocess.TimeoutExpired:
        return ["⚠️ git sync skipped: a git command timed out"]
    except OSError as exc:
        return [f"⚠️ git sync skipped: {exc}"]


def sync_at_session_start(vault_path: Path) -> list[str]:
    """Bring the vault up to date before the session reads it. Returns the
    lines to show the agent; warnings start with ⚠️. Never raises.
    """
    try:
        conflicted = conflicted_files(vault_path)
        if conflicted:
            return [_markers_warning(conflicted)]

        fetch = run_git(vault_path, "fetch", "--quiet", timeout=_FETCH_TIMEOUT_SECONDS)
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
    except FileNotFoundError:
        return ["⚠️ git sync skipped: git is not installed or not on PATH"]
    except subprocess.TimeoutExpired:
        return ["⚠️ git sync skipped: a git command timed out"]
    except OSError as exc:
        return [f"⚠️ git sync skipped: {exc}"]


def hot_spots(repo: Path, days: int = 30, limit: int = 5) -> list[tuple[str, int]] | None:
    """The files changed in the most commits over the last `days`, most first:
    (repo-relative path, commit count). Files under `specs/` and files git
    no longer tracks (deleted, or untracked since) are left out. None when git is missing or fails."""
    try:
        result = run_git(repo, "log", f"--since={days}.days", "--name-only", "--format=", "--no-renames")
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    counts: dict[str, int] = {}
    for line in result.stdout.splitlines():
        path = line.strip()
        if path and not path.startswith("specs/"):
            counts[path] = counts.get(path, 0) + 1
    try:
        tracked = run_git(repo, "ls-files", "-z")
    except (OSError, subprocess.SubprocessError):
        return None
    if tracked.returncode != 0:
        return None
    in_tree = set(tracked.stdout.split("\0"))
    present = [(p, n) for p, n in counts.items() if p in in_tree]
    present.sort(key=lambda item: (-item[1], item[0]))
    return present[:limit]
