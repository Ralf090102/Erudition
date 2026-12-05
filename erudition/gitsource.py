"""Commits as Log lines: the digest's factual source.

For each allowlisted repo under projects_root, the commits this machine's git
user authored (the repo's own `user.email`), merges skipped, become
`- [[Project]] <subject> (auto:git) ^<sha12>` drafts. `append_log_line`'s `^id`
dedup makes reruns and two machines safe. A repo that is missing, isn't a
repo, has no user.email, or is the vault itself gives nothing.
"""

from __future__ import annotations

import datetime as dt
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from erudition.logline import Draft, neutralise
from erudition.manifest import AutomationSpec
from erudition.redact import redact

_TIMEOUT = 10
_SEP = "\x1f"


@dataclass(frozen=True)
class Commit:
    sha: str
    date: dt.date  # local
    subject: str


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def user_email(repo: Path) -> str | None:
    result = _git(repo, "config", "user.email")
    if result is None or result.returncode != 0:
        return None
    return result.stdout.strip() or None


def commits(repo: Path, since: dt.datetime, until: dt.datetime | None = None, email: str | None = None) -> list[Commit]:
    """This user's non-merge commits in `repo` since `since`, oldest first."""
    email = email or user_email(repo)
    if not email:
        return []
    args = ["log", "--no-merges", f"--since={since.isoformat()}", f"--format=%H{_SEP}%ae{_SEP}%aI{_SEP}%s"]
    if until:
        args.append(f"--until={until.isoformat()}")
    result = _git(repo, *args)
    if result is None or result.returncode != 0:
        return []
    out = []
    for line in result.stdout.splitlines():
        parts = line.split(_SEP)
        if len(parts) != 4 or parts[1].strip().lower() != email.lower():
            continue
        try:
            when = dt.datetime.fromisoformat(parts[2]).astimezone()
        except ValueError:
            continue
        out.append(Commit(parts[0], when.date(), parts[3]))
    out.reverse()
    return out


@dataclass
class GitReport:
    drafts: list[Draft]
    skipped: dict[str, str]  # folder -> reason


def git_lines(
    projects_root: str | Path,
    spec: AutomationSpec,
    since: dt.datetime,
    vault_path: str | Path,
    deny_terms: Iterable[str] = (),
) -> GitReport:
    root = Path(projects_root)
    vault = Path(vault_path).resolve()
    drafts: list[Draft] = []
    skipped: dict[str, str] = {}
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
        for commit in commits(repo, since, email=email):
            subject = neutralise(redact(commit.subject, deny_terms).text)
            if not subject:
                continue
            drafts.append(
                Draft(project, subject, source="auto:git", id=commit.sha[:12], date=commit.date.isoformat())
            )
    return GitReport(drafts, skipped)
