"""The test environment keeps git's background maintenance off (v7 ticket 03):
a detached `git maintenance` writing into `.git/objects` races the removal of
a throwaway repo."""

from __future__ import annotations

import datetime as dt
import gc
import os
import subprocess
import sys
import threading

import pytest

import ui_world
from conftest import far_from_midnight, with_git_background_off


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


def test_a_command_is_judged_without_pythons_look_for_unused_objects():
    """The guard counts its process's time, and after thousands of tests one
    look takes longer than a judgement may."""
    from erudition import guard, hook_guard

    seen: list[bool] = []
    with guard.judging() as answers:
        assert hook_guard._in_time(lambda: seen.append(gc.isenabled()) or (guard.ALLOW, ""), answers) == (guard.ALLOW, "")
    assert seen == [False] and gc.isenabled()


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


def _remote_head(vault):
    return _git(vault, "ls-remote", "origin", "refs/heads/main").split()[0]


def test_stop_commits_what_another_git_had_staged(tmp_path):
    """The turn's own `git add` finds nothing left to add."""
    from erudition import git_utils

    vault = _vault_with_remote(tmp_path)
    _git(vault, "add", "-A")
    assert git_utils.sync_at_stop(vault) == []
    assert _git(vault, "show", "HEAD:note.md") == "two" and _remote_head(vault) == _git(vault, "rev-parse", "HEAD")


def test_stop_makes_no_commit_of_a_change_that_was_staged_and_taken_back(tmp_path):
    """The turn's own `git add` changes the index, and it is as the last commit then: nobody is told of a commit that failed."""
    from erudition import git_utils

    vault = _vault_with_remote(tmp_path)
    before = _git(vault, "rev-parse", "HEAD")
    _git(vault, "add", "-A")
    (vault / "note.md").write_text("one\n", encoding="utf-8")
    assert git_utils.sync_at_stop(vault) == []
    assert _git(vault, "rev-parse", "HEAD") == before == _remote_head(vault) and _git(vault, "status", "--porcelain") == ""


def test_stop_pushes_what_another_real_git_committed_on_every_attempt(tmp_path, monkeypatch):
    """Real git on both sides: before each of Stop's commits, a second git
    process commits the index; after it, that process stages the next edit.
    Every attempt fails with git's own "nothing to commit" output on stdout
    and the index is never clean. Stop reports nothing and still pushes the
    other process's commits."""
    from erudition import git_utils

    vault = _vault_with_remote(tmp_path)
    real = git_utils.run_git
    edits = iter(range(3, 100))
    failed = []

    def other_git_wins(repo, *args, **kwargs):
        if args[:1] != ("commit",):
            return real(repo, *args, **kwargs)
        real(repo, "commit", "--quiet", "-m", "vault backup")
        ours = real(repo, *args, **kwargs)
        failed.append(ours)
        (vault / "note.md").write_text(f"{next(edits)}\n", encoding="utf-8")
        real(repo, "add", "-A")
        return ours

    monkeypatch.setattr(git_utils, "run_git", other_git_wins)
    assert git_utils.sync_at_stop(vault) == []
    assert len(failed) == git_utils._COMMIT_ATTEMPTS
    assert all(c.returncode != 0 and "nothing" in c.stdout for c in failed)
    assert _remote_head(vault) == _git(vault, "rev-parse", "HEAD")


def test_stop_commits_after_another_git_committed_while_its_own_looked(tmp_path, monkeypatch):
    """Another git commits what Stop staged, and once more just as Stop's own,
    which found nothing to commit, writes that down: its answer then has none of
    its sentences for that. That moment can't be met at will, so git 2.56.1's
    answer stands here as it was recorded on 2026-12-28, from a clean filter that
    played the other. By then the other has staged the next edit."""
    from erudition import git_utils

    vault, real, ours = _vault_with_remote(tmp_path), git_utils.run_git, []
    recorded = ('On branch main\nChanges to be committed:\n  (use "git restore --staged <file>..." to unstage)\n\tmodified:   note.md\n\n'
                'Changes not staged for commit:\n  (use "git add <file>..." to update what will be committed)\n'
                '  (use "git restore <file>..." to discard changes in working directory)\n\tmodified:   other.md\n\n')

    def beside_another(repo, *args, **kwargs):
        if args[:1] != ("commit",) or ours:
            return real(repo, *args, **kwargs)
        real(repo, "commit", "--quiet", "-m", "vault backup")
        (vault / "note.md").write_text("next\n", encoding="utf-8", newline="\n")
        real(repo, "add", "-A")
        ours.append(args)
        return subprocess.CompletedProcess(args, 1, recorded, "")

    monkeypatch.setattr(git_utils, "run_git", beside_another)
    assert git_utils.sync_at_stop(vault) == [] and len(ours) == 1
    assert _git(vault, "show", "HEAD:note.md") == "next" and _remote_head(vault) == _git(vault, "rev-parse", "HEAD")


@pytest.mark.parametrize("times", [1, 100])
def test_stop_commits_though_another_git_emptied_the_file_with_its_message(tmp_path, times):
    """Every git in a repo writes its message to the one `COMMIT_EDITMSG` and
    reads it again, so one that begins meanwhile empties another's. The hook
    stands in for it, once or at each attempt."""
    from erudition import git_utils

    vault = _vault_with_remote(tmp_path)
    hook, before = vault / ".git/hooks/commit-msg", _remote_head(vault)
    hook.write_text(f'#!/bin/sh\necho x >> .git/begun\n[ $(wc -l < .git/begun) -gt {times} ] || : > "$1"\n', encoding="utf-8", newline="\n")
    hook.chmod(0o755)

    said = git_utils.sync_at_stop(vault)
    begun = (vault / ".git/begun").read_text(encoding="utf-8").count("x")
    if times == 1:
        assert said == [] and begun == 2
        assert _git(vault, "log", "-1", "--format=%s").startswith("erudition: stop ")
        assert _remote_head(vault) == _git(vault, "rev-parse", "HEAD") != before
    else:
        assert said == ["⚠️ git commit failed: Aborting commit due to empty commit message."]
        assert begun == git_utils._COMMIT_ATTEMPTS and _remote_head(vault) == before


def test_stop_warns_when_a_pre_commit_hook_rejects_with_race_words_on_stderr(tmp_path):
    """A hook's rejection is a real failure even when its message happens to
    say "nothing to commit": git prints its own race output on stdout, so
    only stdout is read for it. Nothing is pushed."""
    from erudition import git_utils

    vault = _vault_with_remote(tmp_path)
    hook = vault / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'nothing to commit: secrets found' >&2\nexit 1\n", encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    before = _remote_head(vault)

    assert git_utils.sync_at_stop(vault) == ["⚠️ git commit failed: nothing to commit: secrets found"]
    assert _remote_head(vault) == before


@pytest.mark.parametrize(("at", "zone", "hour"), [("00:00:00", "UTC0", 0), ("19:59:59", "UTC0", 19), ("20:00:00", "EST-08", 4), ("23:59:59", "EST-08", 7)])
def test_a_run_begins_four_hours_before_midnight_or_more(at, zone, hour):
    now = dt.datetime.fromisoformat(f"2026-12-26T{at}+00:00")
    assert far_from_midnight(now.timestamp()) == zone
    assert (now + dt.timedelta(hours=8 if zone != "UTC0" else 0)).hour == hour


def test_the_run_and_what_it_starts_are_in_one_zone(tmp_path):
    repo = _repo(tmp_path)
    _git(repo, "-c", "user.name=A", "-c", "user.email=a@example.com", "commit", "-q", "--allow-empty", "-m", "x")
    here = dt.datetime.now().astimezone()
    by_git = dt.datetime.fromisoformat(_git(repo, "log", "-1", "--format=%cI"))
    by_python = dt.datetime.fromisoformat(subprocess.run(
        [sys.executable, "-c", "import datetime as d; print(d.datetime.now().astimezone().isoformat())"], capture_output=True, text=True, check=True).stdout.strip())
    assert here.utcoffset() == by_git.utcoffset() == by_python.utcoffset() == {"UTC0": dt.timedelta(0), "EST-08": dt.timedelta(hours=8)}[os.environ["TZ"]]


def test_the_stand_in_for_tailscale_waits_until_its_file_is_free(tmp_path):
    """Windows opens no file in the moment in which another process puts a new
    one in its place. A file without rights plays that moment elsewhere."""
    host = ui_world.Tailscale(tmp_path, "my-laptop")

    def taken_for_a_moment() -> None:
        host.path.chmod(0)
        threading.Timer(0.3, host.path.chmod, (0o600,)).start()

    taken_for_a_moment()
    assert host.is_now["backend"] == "Running"
    taken_for_a_moment()
    assert subprocess.run([*host.command, "serve", "--bg", "--https=443", "http://127.0.0.1:1"], capture_output=True, timeout=30).returncode == 0
    assert list(host.entries) == [f"my-laptop.{ui_world.TAILNET}:443"]
