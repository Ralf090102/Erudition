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
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


# platform: git gives its hooks GIT_DIR and the rest of `git rev-parse --local-env-vars`; they beat `-C`.
# platform: GIT_CONFIG_COUNT, also on that list, is never set by git itself and names no repo, so it stays.
REPO_VARIABLES = (
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_OBJECT_DIRECTORY", "GIT_DIR",
    "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE", "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS",
    "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_COMMON_DIR",
)


def run_git(repo: Path, *args: str, timeout: float = 10, env: Mapping[str, str] | None = None,
            input: str | None = None, grace: float = 0) -> subprocess.CompletedProcess:
    """`git -C <repo> <args>`, captured as text, with `env` in place of this
    process's environment when given and `input` on stdin. The one place
    Erudition runs git. Always `repo`'s git: the variables that name another
    repo (REPO_VARIABLES) are dropped, also from `env`.
    With `grace`, a git past its `timeout` is first asked to end, with that
    many seconds to remove its lock files, and only then killed.
    Raises FileNotFoundError (no git), TimeoutExpired or OSError; the caller
    reads the return code."""
    given = os.environ if env is None else env
    clean = {name: value for name, value in given.items() if name.upper() not in REPO_VARIABLES}
    if grace:
        from erudition import summarise

        return summarise.run(["git", "-C", str(repo), *args], input or "", timeout, None, clean, grace)
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",  # platform: git writes UTF-8; Windows' cp1252 default fails on emoji and non-ASCII paths
        errors="replace",
        timeout=timeout,
        env=clean,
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


# platform: the files git keeps in its folder while an operation is open; a rebase also has CHERRY_PICK_HEAD.
_OPERATIONS = (
    ("rebase-merge", "rebase"), ("rebase-apply", "rebase"), ("MERGE_HEAD", "merge"),
    ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"), ("sequencer", "cherry-pick"),
)


def operation_in_progress(vault_path: Path) -> str | None:
    """The merge, rebase, cherry-pick or revert somebody has begun in the
    vault and not finished. None also when it is no git repo."""
    found = run_git(vault_path, "rev-parse", "--absolute-git-dir")
    if found.returncode != 0:
        return None
    folder = Path(found.stdout.rstrip("\r\n"))
    return next((operation for name, operation in _OPERATIONS if (folder / name).exists()), None)


def unfinished(operation: str) -> str:
    return f"⚠️ A {operation} is in progress in the vault; finish it there"


def _unmerged(vault_path: Path) -> list[str]:
    """The files of a merge that nobody has marked resolved yet."""
    listed = run_git(vault_path, "diff", "--name-only", "--diff-filter=U", "-z")
    if listed.returncode != 0:
        raise OSError(f"git diff failed: {_reason(listed)}")
    return [name for name in listed.stdout.split("\0") if name]


def commit_write(vault_path: Path, vault_relative_path: str, action: str) -> str | None:
    """Best-effort `git add` + `git commit` for a single written note.

    Returns None on success, or a short human-readable warning string on failure.
    Never raises — a broken git setup should never block a write from succeeding.
    """
    try:
        if operation := operation_in_progress(vault_path):
            return f"auto-commit skipped: {unfinished(operation).removeprefix('⚠️ ')}"
        add = run_git(vault_path, "add", "--", vault_relative_path, grace=_GRACE_SECONDS)
        if add.returncode != 0:
            return f"auto-commit skipped: git add failed ({add.stderr.strip() or 'unknown error'})"

        commit = run_git(vault_path, "commit", "-m", f"erudition: {action} {vault_relative_path}", grace=_GRACE_SECONDS)
        if commit.returncode != 0:
            return f"auto-commit skipped: git commit failed ({_output(commit)})"
        return None
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"auto-commit skipped: {_not_run(exc, 'git command timed out (possible lock contention)')}"


_PUSH_TIMEOUT_SECONDS = 20
MERGE_TIMEOUT_SECONDS = 60.0
_GRACE_SECONDS = 5.0

_LOCK_RETRY_SECONDS = 5.0
_LOCK_RETRY_DELAY_SECONDS = 0.2
# platform: git's messages when another git process holds the index or a ref.
_LOCK_HELD = ("index.lock", "cannot lock ref")


def _git_retrying_lock(vault_path: Path, *args: str, timeout: float = 10):
    """Run a git command that takes the index or a ref lock, retrying for up
    to _LOCK_RETRY_SECONDS while another git process (obsidian-git commits
    every minute) holds `index.lock` or the branch's ref lock. One past its
    `timeout` is asked to end before it is killed: a killed git leaves its
    lock behind, and every later sync then fails.
    """
    deadline = time.monotonic() + _LOCK_RETRY_SECONDS
    while True:
        result = run_git(vault_path, *args, timeout=timeout, grace=_GRACE_SECONDS)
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


def sync_at_stop(vault_path: Path, may_push: Callable[[Tip], bool] | None = None) -> list[str]:
    """Commit everything the turn changed and push it. Returns warnings
    (for stderr); an empty list means done or nothing to do. Never raises.
    With `may_push`, only the commit it was asked about is pushed, and only
    when it says so.

    Somebody's merge in the tree is concluded by the commit once nothing in
    it is unmerged and no file holds markers; before that, and in a rebase,
    cherry-pick or revert, nothing is touched.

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
        operation = operation_in_progress(vault_path)
        if operation and (operation != "merge" or _unmerged(vault_path)):
            return [unfinished(operation)]

        committed, warning = commit_all(vault_path)
        if warning:
            return [warning]
        if not committed:
            ahead = run_git(vault_path, "rev-list", "--count", "@{u}..HEAD")
            if ahead.returncode != 0 or ahead.stdout.strip() in ("", "0"):
                return []

        if may_push is not None:
            checked = tip(vault_path)
            _, warning = push_ahead(vault_path, checked) if may_push(checked) else (0, None)
            return [warning] if warning else []
        push = run_git(vault_path, "push", "--quiet", timeout=_PUSH_TIMEOUT_SECONDS)
        if push.returncode != 0:
            return [f"⚠️ git push failed: {_reason(push)}"]
        return []
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"⚠️ git sync skipped: {_not_run(exc, 'a git command timed out')}"]


def sync_at_session_start(vault_path: Path) -> list[str]:
    """Bring the vault up to date before the session reads it. Returns the
    lines to show the agent; warnings start with ⚠️. Never raises.

    The merge, and only the merge, holds the vault's writer lock: a note
    read before it and written after it would undo what came in. A writer
    that doesn't let go in time costs the pull, with one line, never the
    session.
    """
    from erudition.logline import vault_lock

    try:
        if conflicted := conflicted_files(vault_path):
            return [_markers_warning(conflicted)]
        if operation := operation_in_progress(vault_path):
            return [unfinished(operation)]

        fetch = run_git(vault_path, "fetch", "--quiet")
        if fetch.returncode != 0:
            return [f"⚠️ git fetch failed: {_reason(fetch)}"]

        behind = run_git(vault_path, "rev-list", "--count", "HEAD..@{u}")
        count = int(behind.stdout.strip() or 0) if behind.returncode == 0 else 0
        if count == 0:
            return []

        with vault_lock(vault_path):
            merge = merge_upstream(vault_path)
        if merge.outcome == "conflict":
            return ["⚠️ Pull conflicted and was aborted; resolve by hand"]
        if merge.outcome in ("refused", "unfinished"):
            return [merge.detail.replace("git merge failed", "git pull failed", 1)]
        return [f"Pulled {merge.commits} commit{'s' if merge.commits != 1 else ''}"] if merge.commits else []
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"⚠️ git sync skipped: {_not_run(exc, 'a git command timed out')}"]


def has_upstream(vault_path: Path) -> bool:
    return git_output(vault_path, "rev-parse", "--verify", "-q", "@{upstream}") is not None


FETCH_HUNG = "⚠️ git fetch failed: it timed out"
PUSH_HUNG = "⚠️ git push failed: it timed out"


def fetch_upstream(vault_path: Path) -> str | None:
    """Fetch the branch's remote; a warning when that fails, FETCH_HUNG when
    it takes too long."""
    try:
        fetch = run_git(vault_path, "fetch", "--quiet")
    except subprocess.TimeoutExpired:
        return FETCH_HUNG
    except OSError as exc:
        return f"⚠️ git fetch failed: {_not_run(exc, '')}"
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
    aborted, the tree is as it was. `refused`: git didn't start or didn't
    finish (a lock, the time limit, or, with `uncommitted`, changes in the
    way). `unfinished`: a merge is open in the tree, somebody else's or this
    one, which git couldn't abort. `detail` says why for the last three."""

    outcome: Literal["current", "merged", "conflict", "refused", "unfinished"]
    detail: str = ""
    commits: int = 0
    uncommitted: bool = False


def merge_upstream(vault_path: Path) -> Merge:
    """Merge the upstream as last fetched, without the network. A merge that
    conflicts, or that git didn't finish in time, is aborted; one this call
    didn't start is left as it is."""
    commits = commits_behind(vault_path)
    if commits == 0:
        return Merge("current")
    if operation := operation_in_progress(vault_path):
        return Merge("unfinished", unfinished(operation))
    # platform: git, merge.autostash could leave conflict markers in the tree and still exit 0.
    merge = ("-c", "merge.autostash=false", "merge", "--ff", "--no-edit", "--quiet", "@{u}")
    result = None
    try:
        result = _git_retrying_lock(vault_path, *merge, timeout=MERGE_TIMEOUT_SECONDS)
        if result.returncode == 0:
            return Merge("merged", commits=commits)
        reason = _reason(result)
    except subprocess.TimeoutExpired:
        reason = "it timed out" + _left_lock(vault_path)
    operation = operation_in_progress(vault_path)
    if operation is None:
        # platform: git's words when uncommitted or untracked files are in a merge's way.
        in_the_way = result is not None and "would be overwritten by merge" in result.stderr
        return Merge("refused", f"⚠️ git merge failed: {reason}", uncommitted=in_the_way)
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


def _left_lock(vault_path: Path) -> str:
    """What to add about an ended git when its index lock is still there.
    It is never deleted here: another git may have taken it since."""
    where = git_output(vault_path, "rev-parse", "--git-path", "index.lock")
    lock = Path(vault_path) / where.strip() if where else None
    return f"; {lock} is still there, delete it once no git runs in the vault" if lock and lock.exists() else ""


@dataclass(frozen=True)
class Tip:
    """The checked-out branch at one moment: its `commit`, its `upstream` as
    last fetched, and where that lives (`ref` on `remote`)."""

    commit: str
    upstream: str
    remote: str
    ref: str


def tip(vault_path: Path) -> Tip:
    """Read in one git call, so the parts belong together whatever another
    program commits or checks out meanwhile. Raises OSError without one."""
    fields = ("HEAD", "objectname", "upstream", "upstream:remotename", "upstream:remoteref")
    listed = run_git(vault_path, "for-each-ref", "--format=" + "%00".join(f"%({field})" for field in fields), "refs/heads")
    if listed.returncode != 0:
        raise OSError(f"git for-each-ref failed: {_reason(listed)}")
    for line in listed.stdout.splitlines():
        current, *parts = line.split("\0")
        if current == "*" and len(parts) == 4 and all(parts):
            return Tip(*parts)
    raise OSError("git can't tell which commit to push, or where")


def push_ahead(vault_path: Path, checked: Tip) -> tuple[int, str | None]:
    """Push `checked.commit`, and nothing committed since, when it is ahead
    of its upstream: (commits pushed, a warning when that failed, PUSH_HUNG
    when it took too long)."""
    ahead = _count(vault_path, f"{checked.upstream}..{checked.commit}")
    if ahead == 0:
        return 0, None
    try:
        push = run_git(vault_path, "push", "--quiet", checked.remote, f"{checked.commit}:{checked.ref}",
                       timeout=_PUSH_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return 0, PUSH_HUNG
    except OSError as exc:
        return 0, f"⚠️ git push failed: {_not_run(exc, '')}"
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
