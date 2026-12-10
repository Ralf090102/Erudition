"""Commits as Log lines: the digest's factual source.

For each allowlisted repo under projects_root, the commits this machine's git
user authored (the repo's own `user.email`) on any local branch, merges
skipped, become one line
per project per day: `- [[Project]] N commits → latest: <subject> (auto:git)
^git-<yyyymmdd>-<project>`. One line, not one per commit: a busy day has
dozens of commits, which would bury the session lines. The digest rewrites
the line in place as the day's count grows, and never lowers it: a deleted
branch takes its commits out of a recount. A repo that is missing, isn't a
repo, has no user.email, or is the vault itself gives nothing.
"""

from __future__ import annotations

import datetime as dt
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from erudition.git_utils import run_git
from erudition.logline import Draft, neutralise
from erudition.manifest import AutomationSpec
from erudition.redact import redact
from erudition.summarise import cut

_TIMEOUT = 10
_SEP = "\x1f"


@dataclass(frozen=True)
class Commit:
    """One commit; `date` is the local committer date."""

    sha: str
    date: dt.date
    subject: str


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return run_git(repo, *args, timeout=_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None


def user_email(repo: Path) -> str | None:
    result = _git(repo, "config", "user.email")
    if result is None or result.returncode != 0:
        return None
    return result.stdout.strip() or None


def commits(repo: Path, since: dt.datetime, until: dt.datetime | None = None, email: str | None = None) -> list[Commit]:
    """This user's non-merge commits on any local branch or HEAD of `repo`
    since `since`, oldest first, so work on a linked worktree's branch
    counts before it merges. Dated by committer date: the date `--since`
    filters on, so a rebase or amend today counts today instead of rewriting
    an old day's total with a partial count. A rebased or cherry-picked copy
    (same author date and subject) counts once, as its newest copy."""
    email = email or user_email(repo)
    if not email:
        return []
    args = ["log", "--branches", "HEAD", "--no-merges", f"--since={since.isoformat()}",
            f"--format=%H{_SEP}%ae{_SEP}%cI{_SEP}%aI{_SEP}%s"]
    if until:
        args.append(f"--until={until.isoformat()}")
    result = _git(repo, *args)
    if result is None or result.returncode != 0:
        return []
    out: list[Commit] = []
    seen: set[tuple[str, str]] = set()
    for line in result.stdout.splitlines():
        parts = line.split(_SEP)
        if len(parts) != 5 or parts[1].strip().lower() != email.lower() or (parts[3], parts[4]) in seen:
            continue
        try:
            when = dt.datetime.fromisoformat(parts[2]).astimezone()
        except ValueError:
            continue
        seen.add((parts[3], parts[4]))
        out.append(Commit(parts[0], when.date(), parts[4]))
    out.reverse()
    return out


def commit_count(line: str) -> int | None:
    """The N of an `auto:git` line (`- [[P]] N commits → …`), or None."""
    found = re.match(r"\s*- \[\[[^\]]*\]\] (\d+) commits?\b", line)
    return int(found.group(1)) if found else None


@dataclass
class GitReport:
    """The drafts, and the skipped repo folders with the reason for each."""

    drafts: list[Draft]
    skipped: dict[str, str]


def rollup_id(day: dt.date, project: str) -> str:
    """The stable id of a project's commit line for one day."""
    slug = re.sub(r"[^A-Za-z0-9]+", "", project).lower()[:24] or "repo"
    return f"git-{day:%Y%m%d}-{slug}"


def git_lines(
    projects_root: str | Path,
    spec: AutomationSpec,
    since: dt.datetime,
    vault_path: str | Path,
    deny_terms: Iterable[str] = (),
) -> GitReport:
    """One draft per allowlisted project per local day with commits since
    `since`: `N commits → latest: <subject>`. Each day is counted whole
    (from its local midnight), so a rerun rewrites the line with the full
    count instead of a partial one."""
    root = Path(projects_root)
    vault = Path(vault_path).resolve()
    drafts: list[Draft] = []
    skipped: dict[str, str] = {}
    local_since = since.astimezone()
    midnight = dt.datetime.combine(local_since.date(), dt.time.min, tzinfo=local_since.tzinfo)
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
        by_day: dict[dt.date, list[Commit]] = {}
        for commit in commits(repo, midnight, email=email):
            by_day.setdefault(commit.date, []).append(commit)
        for day in sorted(by_day):
            day_commits = by_day[day]
            latest = neutralise(redact(day_commits[-1].subject, deny_terms).text)
            n = len(day_commits)
            drafts.append(
                Draft(
                    project,
                    f"{n} commit{'s' if n != 1 else ''}",
                    cut(f"latest: {latest}", 100) if latest else "",
                    source="auto:git",
                    id=rollup_id(day, project),
                    date=day.isoformat(),
                )
            )
    return GitReport(drafts, skipped)
