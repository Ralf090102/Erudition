"""The test environment keeps git's background maintenance off (v7 ticket 03):
a detached `git maintenance` writing into `.git/objects` races the removal of
a throwaway repo."""

from __future__ import annotations

import os
import subprocess

from conftest import with_git_background_off


def _git(repo, *args, env=None):
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True, env=env
    ).stdout.strip()


def _repo(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def test_a_subprocess_git_reads_background_maintenance_off(tmp_path):
    repo = _repo(tmp_path)
    assert _git(repo, "config", "--get", "maintenance.auto") == "false"
    assert _git(repo, "config", "--get", "gc.auto") == "0"


def test_an_existing_git_config_count_is_appended_to(tmp_path):
    repo = _repo(tmp_path)
    env = {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "user.name",
        "GIT_CONFIG_VALUE_0": "Someone",
    }
    merged = {**os.environ, **with_git_background_off(env)}
    assert merged["GIT_CONFIG_COUNT"] == "3"
    assert _git(repo, "config", "--get", "user.name", env=merged) == "Someone"
    assert _git(repo, "config", "--get", "gc.auto", env=merged) == "0"
    assert _git(repo, "config", "--get", "maintenance.auto", env=merged) == "false"


RACED_STATUS = (
    "On branch main\nYour branch is ahead of 'origin/main' by 1 commit.\n\n"
    "Changes not staged for commit:\n\tmodified:   note.md\n\n"
    'no changes added to commit (use "git add" and/or "git commit -a")\n'
)


def _vault_with_remote(tmp_path):
    remote = tmp_path / "remote.git"
    vault = tmp_path / "vault"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(vault)], check=True)
    for key, value in [("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")]:
        _git(vault, "config", key, value)
    (vault / "note.md").write_text("one\n", encoding="utf-8")
    _git(vault, "add", "-A")
    _git(vault, "commit", "-q", "-m", "seed")
    _git(vault, "remote", "add", "origin", str(remote))
    _git(vault, "push", "-q", "-u", "origin", "main")
    (vault / "note.md").write_text("two\n", encoding="utf-8")
    return vault


def test_stop_does_not_warn_when_another_git_keeps_committing_first(tmp_path, monkeypatch):
    """obsidian-git commits Stop's staged changes and stages the next ones
    between each of Stop's commit attempts: every attempt answers "no changes
    added to commit" and the index is never clean. The changes are in
    commits that git process made, so Stop has nothing to report."""
    from erudition import git_utils

    vault = _vault_with_remote(tmp_path)
    real = git_utils.run_git

    def raced(repo, *args, **kwargs):
        if args[:1] == ("commit",):
            return subprocess.CompletedProcess(args, 1, RACED_STATUS, "")
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, "", "")
        return real(repo, *args, **kwargs)

    monkeypatch.setattr(git_utils, "run_git", raced)
    assert git_utils.sync_at_stop(vault) == []


def test_stop_still_warns_when_the_commit_lock_stays_held(tmp_path, monkeypatch):
    from erudition import git_utils

    vault = _vault_with_remote(tmp_path)
    real = git_utils.run_git
    held = "fatal: Unable to create '.git/index.lock': File exists.\n"

    def locked(repo, *args, **kwargs):
        if args[:1] == ("commit",):
            return subprocess.CompletedProcess(args, 128, "", held)
        if args[:3] == ("diff", "--cached", "--quiet"):
            return subprocess.CompletedProcess(args, 1, "", "")
        return real(repo, *args, **kwargs)

    monkeypatch.setattr(git_utils, "run_git", locked)
    monkeypatch.setattr(git_utils, "_LOCK_RETRY_SECONDS", 0)
    assert git_utils.sync_at_stop(vault) == [f"⚠️ git commit failed: {held.strip()}"]
