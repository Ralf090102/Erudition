"""Where a sync pushes, in whose name it commits, and the language it reads git
in (the v15 review's second round), with real git as in test_syncing.py."""

from __future__ import annotations

import subprocess

import pytest

from test_git_sync import _push_change_from, _write, git, machines  # noqa: F401
from test_syncing import TEN, _head, _text, session, world  # noqa: F401

from erudition import syncing

# --- where a plain git push would send the branch ----------------------------


@pytest.mark.parametrize("branch, settings, pushed", [
    ("main", {}, True),
    ("main", {"push.default": "upstream"}, True),
    ("main", {"push.default": "current"}, True),
    ("main", {"push.default": "matching"}, True),
    ("main", {"push.default": "nothing"}, False),
    ("main", {"remote.pushDefault": "fork"}, False),
    ("main", {"remote.pushDefault": "fork", "push.default": "current"}, False),
    ("main", {"remote.origin.push": "refs/heads/main:refs/heads/other"}, False),
    ("main", {"remote.origin.push": "refs/heads/main:refs/heads/main"}, True),
    ("experiment", {}, False),
    ("experiment", {"push.default": "upstream"}, True),
    ("experiment", {"push.default": "current"}, False),
    ("experiment", {"push.default": "matching"}, False),
    ("experiment", {"push.default": "nothing"}, False),
])
def test_a_branch_goes_only_where_a_plain_git_push_would_send_it(world, tmp_path, branch, settings, pushed):  # noqa: F811
    a, remote, fork = world["a"], world["remote"], tmp_path / "fork.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(remote), str(fork)], check=True)
    git(a, "remote", "add", "fork", str(fork))
    if branch != "main":
        git(a, "checkout", "-q", "-b", branch, "--track", "origin/main")
    for name, value in settings.items():
        git(a, "config", name, value)
    _write(a, "Notes/draft.md", "x\n")
    before = git(remote, "for-each-ref").stdout, git(fork, "for-each-ref").stdout

    result = syncing.sync(world["A"])

    assert git(a, "status", "--porcelain").stdout == ""
    if pushed:
        assert (result.state, _head(remote, "main")) == ("synced", _head(a))
    else:
        assert result.state == "failed" and "Nothing was pushed" in result.lines[0] and branch in result.lines[0]
        assert (git(remote, "for-each-ref").stdout, git(fork, "for-each-ref").stdout) == before


def test_nothing_is_pushed_from_a_commit_that_is_on_no_branch(world):  # noqa: F811
    a, pushed = world["a"], _head(world["remote"], "main")
    git(a, "checkout", "-q", "--detach")
    _write(a, "Notes/draft.md", "x\n")

    result = syncing.sync(world["A"])

    assert (result.state, result.lines) == ("failed", [syncing.NO_UPSTREAM])
    assert _head(world["remote"], "main") == pushed and _text(a, "Notes/draft.md") == "x\n"


# --- whose name a commit carries ---------------------------------------------


def _identity(monkeypatch, name, **more):
    for role in ("AUTHOR", "COMMITTER"):
        for field, value in {"NAME": name, "EMAIL": f"{name.lower()}@example.com", **more}.items():
            monkeypatch.setenv(f"GIT_{role}_{field}", value)


def test_a_commit_made_from_a_git_hook_carries_the_vaults_own_name(world, monkeypatch):  # noqa: F811
    """`git commit --author` and a rebase hand their hooks the other person's name."""
    a = world["a"]
    _write(a, "Notes/mine.md", "x\n")
    with monkeypatch.context() as git_hook:
        _identity(git_hook, "Teammate", DATE="2001-01-01T00:00:00+0000")
        git_hook.setenv("GIT_INDEX_FILE", str(a.parent / "other" / "index"))
        assert syncing.sync(world["A"]).state == "synced"

    said = git(a, "log", "-1", "--format=%an %ae %cn %ce %as").stdout
    assert said.startswith("Test test@example.com Test test@example.com ") and "2001" not in said


def test_an_identity_set_in_the_environment_holds_outside_a_git_hook(world, monkeypatch):  # noqa: F811
    _identity(monkeypatch, "Runner")
    _write(world["a"], "Notes/mine.md", "x\n")

    assert syncing.sync(world["A"]).state == "synced"
    assert git(world["a"], "log", "-1", "--format=%an %cn").stdout == "Runner Runner\n"


# --- the language git speaks -------------------------------------------------


def test_a_start_over_uncommitted_notes_is_quiet_in_any_language(world, session, monkeypatch):  # noqa: F811
    """Can fail only where the installed git has its German texts."""
    for name, value in (("LC_ALL", "de_DE.UTF-8"), ("LANG", "de_DE.UTF-8"), ("LANGUAGE", "de")):
        monkeypatch.setenv(name, value)
    _push_change_from(world["b"], "Notes/shared.md", TEN.replace("line 1\n", "from b\n"))
    _write(world["a"], "Notes/shared.md", TEN.replace("line 9\n", "from a\n"))
    _write(world["a"], "Notes/caf\u00e9.md", "x\n")

    assert session("repo-start") == {}
    assert syncing.sync(world["A"]).state == "synced"
    names = subprocess.run(["git", "-C", str(world["remote"]), "ls-tree", "-r", "-z", "--name-only", "main"],
                           capture_output=True, check=True).stdout.decode("utf-8")
    assert "Notes/caf\u00e9.md" in names.split("\0")
