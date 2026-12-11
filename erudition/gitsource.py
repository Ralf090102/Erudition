"""Commits as Log lines: the digest's factual source.

For each allowlisted repo under projects_root, the commits this machine's git
user authored (the repo's own `user.email`), merges skipped, become one line
per project per day: `- [[Project]] N commits → latest: <subject> (auto:git)
^git-<yyyymmdd>-<project>`. One line, not one per commit: a busy day has
dozens of commits, which would bury the session lines. The digest rewrites
the line in place as the day's count grows. A repo that is missing, isn't a
repo, has no user.email, or is the vault itself gives nothing.

Commits are read from every local branch, `HEAD` and each linked worktree's
`HEAD`, so work on a T3 worktree's branch shows before it merges. Each commit
counted is kept in `.erudition/git-counted/<day>.json` under a key that
survives a rebase or cherry-pick (author date, subject, patch-id), so a
copy never counts twice and deleting a merged branch never lowers a count.
A GitHub squash merge of work already counted is recognised by its subjects
and skipped.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from erudition import dailynote
from erudition.git_utils import run_git
from erudition.logline import Draft, neutralise
from erudition.manifest import AutomationSpec
from erudition.redact import redact
from erudition.summarise import cut

_PATCH_ID_TIMEOUT = 60
_SEP = "\x1f"
_REC = "\x1e"
RETENTION_DAYS = 45

Counted = dict[str, dict[str, list[dict[str, str]]]]


class GitFailed(Exception):
    """A git command failed or timed out: the repo is skipped for this run,
    with the message as the reason."""


@dataclass(frozen=True)
class Commit:
    """One commit; `date` is the local committer date. `key` survives a
    rebase or cherry-pick. `squash` holds the subjects a GitHub squash merge
    stands for (its title without ` (#N)` and its `* ` lines), else None."""

    sha: str
    date: dt.date
    subject: str
    key: str
    committed: str
    squash: tuple[str, ...] | None


def _git(repo: Path, *args: str, timeout: float = 10, input: str | None = None) -> str | None:
    """The command's output, or None when it failed, timed out or couldn't run."""
    try:
        result = run_git(repo, *args, timeout=timeout, input=input)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def user_email(repo: Path) -> str | None:
    return (_git(repo, "config", "user.email") or "").strip() or None


def _worktree_heads(repo: Path) -> list[str]:
    listed = _git(repo, "worktree", "list", "--porcelain") or ""
    heads = [line.split(" ", 1)[1].strip() for line in listed.splitlines() if line.startswith("HEAD ")]
    return [sha for sha in heads if sha.strip("0")]


def _patch_ids(repo: Path, shas: list[str]) -> dict[str, str]:
    """Patch-ids of exactly `shas` (this user's commits), so other authors'
    diffs never reach the timeout."""
    log = _git(repo, "log", "--no-walk=unsorted", "--stdin", "--format=commit %H", "-p", "--no-color",
               "--no-ext-diff", "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/",
               timeout=_PATCH_ID_TIMEOUT, input="\n".join(shas) + "\n")
    ids = None if log is None else _git(repo, "patch-id", "--stable", timeout=_PATCH_ID_TIMEOUT, input=log)
    if ids is None:
        raise GitFailed("patch-id failed")
    return {parts[1]: parts[0] for parts in map(str.split, ids.splitlines()) if len(parts) == 2}


def _squash_subjects(committer: str, subject: str, body: str) -> tuple[str, ...] | None:
    m = re.match(r"^(?P<title>.*) \(#\d+\)$", subject)
    if committer.strip().lower() != "noreply@github.com" or not m:
        return None
    bullets = [line[2:].rstrip() for line in body.splitlines() if line.startswith("* ")]
    return (m.group("title"), *bullets)


def commits(repo: Path, since: dt.datetime, email: str | None = None) -> list[Commit]:
    """This user's non-merge commits in `repo` since `since` on every local
    branch, `HEAD` and each linked worktree's `HEAD`, oldest first, dated by
    committer date: the date `--since` filters on. Raises GitFailed when
    the log can't be read or the keys can't be computed."""
    email = email or user_email(repo)
    if not email:
        return []
    head = ["HEAD"] if _git(repo, "rev-parse", "--verify", "-q", "HEAD") is not None else []
    fmt = _REC + _SEP.join(["%H", "%ae", "%ce", "%aI", "%cI", "%s", "%b"])
    log = _git(repo, "log", "--no-merges", f"--since={since.isoformat()}", f"--format={fmt}", "--branches", *head,
               *_worktree_heads(repo), "--")
    if log is None:
        raise GitFailed("git log failed")
    rows = [parts for parts in (record.split(_SEP) for record in log.split(_REC))
            if len(parts) == 7 and parts[1].strip().lower() == email.lower()]
    if not rows:
        return []
    patch_ids = _patch_ids(repo, [row[0] for row in rows])
    out = [
        Commit(sha, dt.datetime.fromisoformat(committed).astimezone().date(), subject,
               _SEP.join([authored, subject, patch_ids.get(sha) or f"sha:{sha}"]), committed,
               _squash_subjects(committer, subject, body))
        for sha, _, committer, authored, committed, subject, body in rows
    ]
    out.sort(key=lambda c: (dt.datetime.fromisoformat(c.committed), c.sha))
    return out


@dataclass
class GitReport:
    """The drafts, the skipped repo folders with the reason for each, and the
    counted commits by day and project (stored by `store_counted`)."""

    drafts: list[Draft]
    skipped: dict[str, str]
    counted: Counted


def rollup_id(day: dt.date, project: str) -> str:
    """The stable id of a project's commit line for one day."""
    slug = re.sub(r"[^A-Za-z0-9]+", "", project).lower()[:24] or "repo"
    return f"git-{day:%Y%m%d}-{slug}"


def counted_dir(vault: Path) -> Path:
    return Path(vault) / ".erudition" / "git-counted"


def _read_day(path: Path) -> dict[str, list[dict[str, str]]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        str(project): [e for e in entries if isinstance(e, dict) and isinstance(e.get("key"), str)]
        for project, entries in data.items() if isinstance(entries, list)
    }


def _day_files(vault: Path) -> list[tuple[dt.date, Path]]:
    """Every day file named for a date, oldest first."""
    found = []
    for path in sorted(counted_dir(vault).glob("*.json")):
        try:
            found.append((dt.date.fromisoformat(path.stem), path))
        except ValueError:
            continue
    return found


def load_counted(vault: Path, today: dt.date) -> Counted:
    """Every retained day file, by ISO day."""
    oldest = today - dt.timedelta(days=RETENTION_DAYS)
    return {path.stem: _read_day(path) for day, path in _day_files(vault) if day >= oldest}


def store_counted(vault: Path, counted: Counted, today: dt.date) -> None:
    """Write each day whose file differs from `counted`, atomically, then
    delete day files older than retention."""
    for day, projects in sorted(counted.items()):
        path = counted_dir(vault) / f"{day}.json"
        if any(projects.values()) and _read_day(path) != projects:
            text = json.dumps(projects, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
            dailynote.write_atomic(vault, path, text)
    oldest = today - dt.timedelta(days=RETENTION_DAYS)
    for date, path in _day_files(vault):
        if date < oldest:
            path.unlink(missing_ok=True)


def _squash_of_counted(squash: tuple[str, ...], subjects: set[str]) -> bool:
    """A squash stands for counted work when every `* ` line is a counted
    subject, or, with no `* ` lines, its title is: one shared generic
    subject ("Fix tests") doesn't hide a PR made elsewhere."""
    title, *bullets = squash
    return all(b in subjects for b in bullets) if bullets else title in subjects


def _committed(entry: dict[str, str]) -> dt.datetime:
    try:
        return dt.datetime.fromisoformat(entry.get("committed", "")).astimezone(dt.timezone.utc)
    except ValueError:
        return dt.datetime.min.replace(tzinfo=dt.timezone.utc)


def git_lines(
    projects_root: str | Path,
    spec: AutomationSpec,
    since: dt.datetime,
    vault_path: str | Path,
    deny_terms: Iterable[str] = (),
    *,
    today: dt.date,
) -> GitReport:
    """One draft per allowlisted project per local day in the window that
    has counted commits: `N commits → latest: <subject>`. The window starts
    at local midnight of `since`, or of retention's first day if later. The
    day files are read, not written: the returned `counted` is what
    `store_counted` writes after the drafts land."""
    root = Path(projects_root)
    vault = Path(vault_path).resolve()
    skipped: dict[str, str] = {}
    local_since = since.astimezone()
    start_day = max(local_since.date(), today - dt.timedelta(days=RETENTION_DAYS))
    start = dt.datetime.combine(start_day, dt.time.min, tzinfo=local_since.tzinfo)
    counted = load_counted(vault, today)
    keys = {e["key"] for days in counted.values() for entries in days.values() for e in entries}
    for folder, project in spec.projects.items():
        repo = root / folder
        if not repo.is_dir():
            skipped[folder] = "missing"
            continue
        if repo.resolve() == vault:
            skipped[folder] = "vault"
            continue
        if not (repo / ".git").exists():
            skipped[folder] = "not a git repo"
            continue
        email = user_email(repo)
        if not email:
            skipped[folder] = "no user.email"
            continue
        try:
            found = commits(repo, start, email=email)
        except GitFailed as exc:
            skipped[folder] = str(exc)
            continue
        subjects = {e["subject"] for days in counted.values() for e in days.get(project, [])}
        for c in found:
            if c.key in keys:
                continue
            if c.squash is not None and _squash_of_counted(c.squash, subjects):
                continue
            keys.add(c.key)
            subjects.add(c.subject)
            counted.setdefault(c.date.isoformat(), {}).setdefault(project, []).append(
                {"key": c.key, "subject": c.subject, "committed": c.committed})
    for projects in counted.values():
        for entries in projects.values():
            entries.sort(key=_committed)
    drafts: list[Draft] = []
    for project in dict.fromkeys(spec.projects.values()):
        for day in sorted(counted):
            entries = counted[day].get(project, [])
            if not entries or day < start_day.isoformat():
                continue
            latest = neutralise(redact(entries[-1]["subject"], deny_terms).text)
            n = len(entries)
            drafts.append(Draft(
                project,
                f"{n} commit{'s' if n != 1 else ''}",
                cut(f"latest: {latest}", 100) if latest else "",
                source="auto:git",
                id=rollup_id(dt.date.fromisoformat(day), project),
                date=day,
            ))
    return GitReport(drafts, skipped, counted)
