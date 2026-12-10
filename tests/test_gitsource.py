"""Tests for erudition/gitsource.py (v3 ticket 04), against real temp repos."""

from __future__ import annotations

import datetime as dt
import re
import subprocess

import pytest

from erudition.gitsource import commits, git_lines, rollup_id
from erudition.logline import neutralise
from erudition.manifest import AutomationSpec

ME = "me@example.com"


def git(repo, *args, env=None):
    import os

    full_env = {**os.environ, **(env or {})}
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=full_env)


def make_repo(path, email=ME):
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "Me")
    git(path, "config", "user.email", email)
    git(path, "config", "commit.gpgsign", "false")
    return path


def commit(repo, subject, email=ME, when="2026-12-05T10:00:00+08:00", filename=None):
    f = repo / (filename or (re.sub(r"\W+", "_", subject)[:40] + ".txt"))
    f.write_text(subject, encoding="utf-8")
    git(repo, "add", "-A")
    env = {
        "GIT_AUTHOR_EMAIL": email,
        "GIT_AUTHOR_NAME": "X",
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
    }
    git(repo, "commit", "-q", "-m", subject, env=env)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


SINCE = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)


def test_only_my_non_merge_commits(tmp_path):
    repo = make_repo(tmp_path / "Widget")
    commit(repo, "Mine one")
    commit(repo, "Someone else", email="other@example.com")
    git(repo, "checkout", "-q", "-b", "side")
    commit(repo, "Mine on side", when="2026-12-05T11:00:00+08:00")
    git(repo, "checkout", "-q", "main")
    commit(repo, "Mine two", when="2026-12-05T12:00:00+08:00")
    git(repo, "merge", "-q", "--no-ff", "side", "-m", "Merge side",
        env={"GIT_AUTHOR_EMAIL": ME, "GIT_COMMITTER_DATE": "2026-12-05T13:00:00+08:00", "GIT_AUTHOR_DATE": "2026-12-05T13:00:00+08:00"})
    subjects = [c.subject for c in commits(repo, SINCE)]
    assert sorted(subjects) == ["Mine on side", "Mine one", "Mine two"]


def test_since_is_honoured_and_dates_are_local(tmp_path):
    repo = make_repo(tmp_path / "Widget")
    commit(repo, "Old", when="2026-11-01T10:00:00+00:00")
    commit(repo, "New", when="2026-12-05T23:30:00+00:00")
    found = commits(repo, SINCE)
    assert [c.subject for c in found] == ["New"]
    expected = dt.datetime(2026, 12, 5, 23, 30, tzinfo=dt.timezone.utc).astimezone().date()
    assert found[0].date == expected


def test_git_lines_skips_what_it_must(tmp_path):
    root = tmp_path / "Code"
    widget = make_repo(root / "Widget")
    commit(widget, "First of the day", when="2026-12-05T09:00:00+00:00")
    commit(widget, "Add [[thing]] → done ^abc with " + "ghp_" + "Fake0Token" * 4, when="2026-12-05T10:00:00+00:00")
    make_repo(root / "Unlisted")
    commit(root / "Unlisted", "Hidden")
    (root / "Plain").mkdir()
    vault = make_repo(root / "Notes")
    commit(vault, "Vault commit")
    make_repo(root / "NoMail", email="")
    spec = AutomationSpec(
        enabled=True,
        projects={"Widget": "Widget App", "Plain": "Plain", "Missing": "Missing", "Notes": "Notes", "NoMail": "NoMail"},
    )
    # `since` mid-day: the day is still counted whole.
    report = git_lines(root, spec, dt.datetime(2026, 12, 5, 9, 30, tzinfo=dt.timezone.utc), vault)
    assert len(report.drafts) == 1
    d = report.drafts[0]
    day = dt.datetime(2026, 12, 5, 10, tzinfo=dt.timezone.utc).astimezone().date()
    assert d.project == "Widget App"
    assert d.source == "auto:git"
    assert d.what == "2 commits"
    assert d.id == f"git-{day:%Y%m%d}-widgetapp" and rollup_id(day, "Widget App") == d.id
    assert d.outcome.startswith("latest: Add [thing] -> done abc with [REDACTED:github-token]")
    assert "[[" not in d.line().split("]] ", 1)[1]
    assert d.line().endswith(f"(auto:git) ^{d.id}")
    assert report.skipped == {"Plain": "not a git repo", "Missing": "missing", "Notes": "vault", "NoMail": "no user.email"}


def test_one_line_per_day(tmp_path):
    root = tmp_path / "Code"
    widget = make_repo(root / "Widget")
    commit(widget, "Day one", when="2026-12-03T12:00:00+00:00")
    commit(widget, "Day two", when="2026-12-04T12:00:00+00:00")
    spec = AutomationSpec(enabled=True, projects={"Widget": "Widget"})
    drafts = git_lines(root, spec, SINCE, tmp_path / "vault").drafts
    assert [(d.what, d.outcome) for d in drafts] == [("1 commit", "latest: Day one"), ("1 commit", "latest: Day two")]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("a [[b]] → c", "a [b] -> c"), ("fix ^id ref", "fix id ref"), ("x^2 stays", "x^2 stays"), ("two\nlines", "two lines")],
)
def test_neutralise(raw, expected):
    assert neutralise(raw) == expected


def test_commits_on_a_linked_worktrees_branch_count(tmp_path):
    """A T3 thread commits on its worktree's branch, which the main checkout never checks out."""
    repo = make_repo(tmp_path / "Widget")
    commit(repo, "On main")
    git(repo, "worktree", "add", "-q", "-b", "t3-thread", str(tmp_path / "t3-1234"))
    commit(tmp_path / "t3-1234", "In the worktree", when="2026-12-05T11:00:00+08:00")
    assert [c.subject for c in commits(repo, SINCE)] == ["On main", "In the worktree"]


def test_a_rebased_or_cherry_picked_copy_counts_once(tmp_path):
    repo = make_repo(tmp_path / "Widget")
    commit(repo, "Base")
    git(repo, "checkout", "-q", "-b", "feature")
    picked = commit(repo, "Feature work", when="2026-12-05T11:00:00+08:00")
    git(repo, "checkout", "-q", "main")
    git(repo, "cherry-pick", picked, env={"GIT_COMMITTER_DATE": "2026-12-06T09:00:00+08:00"})
    found = commits(repo, SINCE)
    assert [c.subject for c in found] == ["Base", "Feature work"]
    assert found[1].sha != picked  # the newer copy, so the answer doesn't depend on the window's start


def test_a_commit_on_a_detached_head_counts(tmp_path):
    repo = make_repo(tmp_path / "Widget")
    commit(repo, "On main")
    git(repo, "checkout", "-q", "--detach")
    commit(repo, "Detached", when="2026-12-05T11:00:00+08:00")
    assert [c.subject for c in commits(repo, SINCE)] == ["On main", "Detached"]
