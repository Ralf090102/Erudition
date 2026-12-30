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
    subjects = [c.subject for c in commits(repo, SINCE, ME)]
    assert sorted(subjects) == ["Mine on side", "Mine one", "Mine two"]


def test_since_is_honoured_and_dates_are_local(tmp_path):
    repo = make_repo(tmp_path / "Widget")
    commit(repo, "Old", when="2026-11-01T10:00:00+00:00")
    commit(repo, "New", when="2026-12-05T23:30:00+00:00")
    found = commits(repo, SINCE, ME)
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
    make_repo(root / "Empty")
    spec = AutomationSpec(
        enabled=True,
        projects={"Widget": "Widget App", "Plain": "Plain", "Missing": "Missing", "Notes": "Notes", "NoMail": "NoMail",
                  "Empty": "Empty"},
    )
    # `since` mid-day: the day is still counted whole.
    report = git_lines(root, spec, dt.datetime(2026, 12, 5, 9, 30, tzinfo=dt.timezone.utc), vault, today=dt.date(2026, 12, 6))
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
    (tmp_path / "vault").mkdir()
    root = tmp_path / "Code"
    widget = make_repo(root / "Widget")
    commit(widget, "Day one", when="2026-12-03T12:00:00+00:00")
    commit(widget, "Day two", when="2026-12-04T12:00:00+00:00")
    spec = AutomationSpec(enabled=True, projects={"Widget": "Widget"})
    drafts = git_lines(root, spec, SINCE, tmp_path / "vault", today=dt.date(2026, 12, 6)).drafts
    assert [(d.what, d.outcome) for d in drafts] == [("1 commit", "latest: Day one"), ("1 commit", "latest: Day two")]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("a [[b]] → c", "a [b] -> c"), ("fix ^id ref", "fix id ref"), ("x^2 stays", "x^2 stays"), ("two\nlines", "two lines")],
)
def test_neutralise(raw, expected):
    assert neutralise(raw) == expected


# --- v9/02: every local branch, counted once ------------------------------------------

import json  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402

from erudition import gitsource  # noqa: E402

TODAY = dt.date(2026, 12, 6)


def count(root, spec, vault, since=SINCE, today=TODAY):
    """One digest pass as `digest_git` makes it: drafts from git and the stored
    day files, then the day files written and pruned."""
    report = git_lines(root, spec, since, vault, today=today)
    gitsource.store_counted(vault, report.counted, today)
    return report


def lines(report):
    return [(d.date, d.what, d.outcome) for d in report.drafts]


@pytest.fixture
def widget(tmp_path):
    root = tmp_path / "Code"
    (tmp_path / "vault").mkdir()
    repo = make_repo(root / "Widget")
    commit(repo, "Base", when="2026-12-04T10:00:00+00:00")
    return root, repo, AutomationSpec(enabled=True, projects={"Widget": "Widget"}), tmp_path / "vault"


def test_commits_on_a_linked_worktrees_branch_count(tmp_path):
    """A T3 thread commits on its worktree's branch, which the main checkout never checks out."""
    repo = make_repo(tmp_path / "Widget")
    commit(repo, "On main")
    git(repo, "worktree", "add", "-q", "-b", "t3-thread", str(tmp_path / "t3-1234"))
    commit(tmp_path / "t3-1234", "In the worktree", when="2026-12-05T11:00:00+08:00")
    assert [c.subject for c in commits(repo, SINCE, ME)] == ["On main", "In the worktree"]


@pytest.mark.parametrize("name", ["HEAD", "head"])
def test_a_commit_on_a_detached_head_counts_with_a_file_named_head(tmp_path, name):
    repo = make_repo(tmp_path / "Widget")
    commit(repo, "On main", filename=name)
    git(repo, "checkout", "-q", "--detach")
    commit(repo, "Detached", when="2026-12-05T11:00:00+08:00")
    assert [c.subject for c in commits(repo, SINCE, ME)] == ["On main", "Detached"]


def test_a_commit_on_a_detached_linked_worktree_counts(tmp_path):
    repo = make_repo(tmp_path / "Widget")
    commit(repo, "On main")
    git(repo, "worktree", "add", "-q", "--detach", str(tmp_path / "t3-5678"))
    commit(tmp_path / "t3-5678", "Detached worktree", when="2026-12-05T11:00:00+08:00")
    assert [c.subject for c in commits(repo, SINCE, ME)] == ["On main", "Detached worktree"]


def test_a_deleted_branch_keeps_its_count_and_new_commits_still_add(widget, tmp_path):
    root, repo, spec, vault = widget
    tree = tmp_path / "t3-1"
    git(repo, "worktree", "add", "-q", "-b", "feature", str(tree))
    commit(tree, "Feature one", when="2026-12-05T10:00:00+00:00")
    commit(tree, "Feature two", when="2026-12-05T11:00:00+00:00")
    assert ("2026-12-05", "2 commits", "latest: Feature two") in lines(count(root, spec, vault))

    git(repo, "worktree", "remove", str(tree))
    git(repo, "branch", "-D", "feature")
    assert ("2026-12-05", "2 commits", "latest: Feature two") in lines(count(root, spec, vault))

    commit(repo, "Main after", when="2026-12-05T12:00:00+00:00")
    assert ("2026-12-05", "3 commits", "latest: Main after") in lines(count(root, spec, vault))


@pytest.mark.parametrize("since", [SINCE, dt.datetime(2026, 12, 6, tzinfo=dt.timezone.utc)])
def test_a_cherry_picked_copy_counts_on_its_first_day_only(widget, since):
    root, repo, spec, vault = widget
    git(repo, "checkout", "-q", "-b", "feature")
    picked = commit(repo, "Feature work", when="2026-12-05T11:00:00+00:00")
    git(repo, "checkout", "-q", "main")
    count(root, spec, vault)

    git(repo, "cherry-pick", picked, env={"GIT_COMMITTER_DATE": "2026-12-06T09:00:00+00:00"})
    git(repo, "branch", "-D", "feature")
    report = count(root, spec, vault, since=since)

    assert ("2026-12-06", "1 commit", "latest: Feature work") not in lines(report)
    assert [d for d in lines(report) if d[0] == "2026-12-06"] == []


def test_two_commits_in_the_same_second_with_the_same_subject_both_count(widget):
    root, repo, spec, vault = widget
    commit(repo, "Tweak", when="2026-12-05T10:00:00+00:00", filename="a.txt")
    commit(repo, "Tweak", when="2026-12-05T10:00:00+00:00", filename="b.txt")
    assert ("2026-12-05", "2 commits", "latest: Tweak") in lines(count(root, spec, vault))


def test_a_multi_line_body_is_one_commit(widget):
    root, repo, spec, vault = widget
    (repo / "x.txt").write_text("x", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Subject line", "-m", "* x\n* y\n\nmore",
        env={"GIT_AUTHOR_DATE": "2026-12-05T10:00:00+00:00", "GIT_COMMITTER_DATE": "2026-12-05T10:00:00+00:00"})
    assert lines(count(root, spec, vault))[-1] == ("2026-12-05", "1 commit", "latest: Subject line")


def _squash(repo, title, body, when="2026-12-05T15:00:00+00:00"):
    (repo / "squashed.txt").write_text(title, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", title, *(["-m", body] if body else []), env={
        "GIT_AUTHOR_EMAIL": ME, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when,
        "GIT_COMMITTER_NAME": "GitHub", "GIT_COMMITTER_EMAIL": "noreply@github.com",
    })


@pytest.mark.parametrize("counted_first", [True, False])
def test_a_github_squash_of_counted_work_adds_nothing(widget, counted_first):
    root, repo, spec, vault = widget
    git(repo, "checkout", "-q", "-b", "feature")
    commit(repo, "a", when="2026-12-05T10:00:00+00:00")
    commit(repo, "b", when="2026-12-05T11:00:00+00:00")
    git(repo, "checkout", "-q", "main")
    if counted_first:
        count(root, spec, vault)

    _squash(repo, "Feature x (#9)", "* a\n\n* b")
    assert ("2026-12-05", "2 commits", "latest: b") in lines(count(root, spec, vault))


def test_a_single_commit_squash_matches_on_its_title(widget):
    root, repo, spec, vault = widget
    git(repo, "checkout", "-q", "-b", "feature")
    commit(repo, "Fix the thing", when="2026-12-05T10:00:00+00:00")
    git(repo, "checkout", "-q", "main")
    count(root, spec, vault)

    _squash(repo, "Fix the thing (#10)", "")
    assert ("2026-12-05", "1 commit", "latest: Fix the thing") in lines(count(root, spec, vault))


def test_a_squash_of_a_pr_made_elsewhere_counts(widget):
    root, repo, spec, vault = widget
    _squash(repo, "Cloud work (#11)", "* made in the cloud")
    assert ("2026-12-05", "1 commit", "latest: Cloud work (#11)") in lines(count(root, spec, vault))


def test_two_folders_of_one_project_share_one_line(tmp_path):
    (tmp_path / "vault").mkdir()
    root = tmp_path / "Code"
    one, two = make_repo(root / "One"), make_repo(root / "Two")
    commit(one, "In one", when="2026-12-05T10:00:00+00:00")
    commit(two, "In two", when="2026-12-05T11:00:00+00:00")
    spec = AutomationSpec(enabled=True, projects={"One": "Widget", "Two": "Widget"})
    assert lines(count(root, spec, tmp_path / "vault")) == [("2026-12-05", "2 commits", "latest: In two")]


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell wrapper stands in for a failing git patch-id")
def test_a_failing_patch_id_skips_the_repo_and_keys_nothing(widget, tmp_path, monkeypatch):
    """The wrapper fakes only `git patch-id` failing; every other git call is the real git."""
    root, repo, spec, vault = widget
    real = subprocess.run(["sh", "-c", "command -v git"], capture_output=True, text=True).stdout.strip()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    wrapper = bin_dir / "git"
    wrapper.write_text(f'#!/bin/sh\n[ "$3" = "patch-id" ] && exit 1\nexec "{real}" "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")

    report = count(root, spec, vault)
    assert report.skipped == {"Widget": "patch-id failed"} and report.drafts == []
    assert not (vault / ".erudition" / "git-counted").exists()

    monkeypatch.undo()
    assert lines(count(root, spec, vault)) == [("2026-12-04", "1 commit", "latest: Base")]


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell wrapper stands in for a failing git log")
def test_a_failing_git_log_skips_the_repo_and_says_so(widget, tmp_path, monkeypatch):
    """The wrapper fakes only `git log` failing; every other git call is the real git."""
    root, repo, spec, vault = widget
    real = subprocess.run(["sh", "-c", "command -v git"], capture_output=True, text=True).stdout.strip()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    wrapper = bin_dir / "git"
    wrapper.write_text(f'#!/bin/sh\n[ "$3" = "log" ] && exit 1\nexec "{real}" "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")

    report = count(root, spec, vault)
    assert report.skipped == {"Widget": "git log failed"} and report.drafts == []


def test_old_day_files_are_pruned_and_the_window_stops_at_retention(widget):
    root, repo, spec, vault = widget
    folder = vault / ".erudition" / "git-counted"
    folder.mkdir(parents=True)
    (folder / "2026-10-01.json").write_text("{}", encoding="utf-8")
    (folder / "notes.json").write_text("{}", encoding="utf-8")  # not named for a day: neither read nor pruned
    commit(repo, "Too old", when="2026-10-15T10:00:00+00:00")

    report = count(root, spec, vault, since=dt.datetime(2026, 10, 7, tzinfo=dt.timezone.utc))

    assert not (folder / "2026-10-01.json").exists() and (folder / "notes.json").exists()
    assert [d for d in lines(report) if d[0] < "2026-10-22"] == []


def test_a_corrupt_day_file_is_read_as_empty(widget):
    root, repo, spec, vault = widget
    folder = vault / ".erudition" / "git-counted"
    folder.mkdir(parents=True)
    (folder / "2026-12-04.json").write_text("{not json", encoding="utf-8")
    assert lines(count(root, spec, vault)) == [("2026-12-04", "1 commit", "latest: Base")]
    assert json.loads((folder / "2026-12-04.json").read_text(encoding="utf-8"))["Widget"][0]["subject"] == "Base"
    # An entry with no commit time (written by hand, or before the field) sorts first.
    stored = json.loads((folder / "2026-12-04.json").read_text(encoding="utf-8"))
    stored["Widget"].append({"key": "hand", "subject": "No time"})
    (folder / "2026-12-04.json").write_text(json.dumps(stored), encoding="utf-8")
    assert lines(count(root, spec, vault)) == [("2026-12-04", "2 commits", "latest: Base")]


def test_a_rerun_with_nothing_new_writes_nothing(widget):
    """A regression check: it passes on the pre-v9 code too."""
    root, repo, spec, vault = widget
    count(root, spec, vault)
    path = vault / ".erudition" / "git-counted" / "2026-12-04.json"
    before = path.read_bytes(), path.stat().st_mtime_ns
    count(root, spec, vault)
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before


# --- v9 bug sweep (PR #86) ------------------------------------------------------------

def test_latest_names_the_newest_commit_whatever_the_folder_order(tmp_path):
    (tmp_path / "vault").mkdir()
    root = tmp_path / "Code"
    one, two = make_repo(root / "One"), make_repo(root / "Two")
    commit(one, "Later in one", when="2026-12-05T11:00:00+00:00")
    commit(two, "Earlier in two", when="2026-12-05T10:00:00+00:00")
    spec = AutomationSpec(enabled=True, projects={"One": "Widget", "Two": "Widget"})
    assert lines(count(root, spec, tmp_path / "vault")) == [("2026-12-05", "2 commits", "latest: Later in one")]


def test_a_cloud_squash_sharing_one_generic_subject_with_local_work_still_counts(widget):
    root, repo, spec, vault = widget
    commit(repo, "Address review comments", when="2026-12-05T09:00:00+00:00")
    count(root, spec, vault)

    _squash(repo, "Add export (#12)", "* Add export\n\n* Address review comments")
    assert ("2026-12-05", "2 commits", "latest: Add export (#12)") in lines(count(root, spec, vault))


def test_an_unborn_head_still_counts_the_other_branches(widget):
    root, repo, spec, vault = widget
    git(repo, "checkout", "-q", "-b", "feature")
    commit(repo, "On feature", when="2026-12-05T10:00:00+00:00")
    git(repo, "checkout", "-q", "--orphan", "docs")
    report = count(root, spec, vault)
    assert ("2026-12-05", "1 commit", "latest: On feature") in lines(report)
    assert report.skipped == {}
