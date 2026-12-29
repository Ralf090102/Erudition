"""One sync function and the repo hooks (ticket v15/02), with real git: a bare
remote in a temp folder stands in for GitHub, two clones for two machines."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from conftest import approve
from test_git_sync import CONFLICTED, SYNC_ON, _commit_all, _log, _push_change_from, _write, git, machines  # noqa: F401

from erudition import bootstrap, catchup, dailynote, git_utils, hook_account, hook_repo, hooks, logline, syncing
from erudition.config import load_config

MANIFEST = "System/machines.toml"
TEN = "".join(f"line {n}\n" for n in range(1, 11))


def _config(vault, monkeypatch):
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    return load_config(in_cwd=False)


@pytest.fixture
def world(machines, monkeypatch):  # noqa: F811
    """(a, b, remote) and a config for each clone; no session, no account."""
    for name in ("CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE", "ERU_AUTOMATION"):
        monkeypatch.delenv(name, raising=False)
    a, b, remote = machines
    _push_change_from(a, "Notes/shared.md", TEN, "ten lines")
    git(b, "pull", "-q")
    return {"a": a, "b": b, "remote": remote, "A": _config(a, monkeypatch), "B": _config(b, monkeypatch)}


def _head(repo, ref="HEAD"):
    return git(repo, "rev-parse", ref).stdout.strip()


def _text(repo, rel="Notes/shared.md"):
    return (repo / rel).read_text(encoding="utf-8")


def _merging(repo):
    return git(repo, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode == 0


# --- sync --------------------------------------------------------------------


def test_one_machines_note_reaches_the_other(world):
    _write(world["a"], "Notes/new.md", "made on a\n")

    first = syncing.sync(world["A"])
    second = syncing.sync(world["B"])

    assert (first.state, first.lines) == ("synced", ["Pushed 1 commit"])
    assert (second.state, second.lines) == ("synced", ["Pulled 1 commit"])
    assert _text(world["b"], "Notes/new.md") == "made on a\n"
    assert syncing.last(world["a"]) == first and syncing.last(world["b"]) == second
    assert git(world["a"], "ls-files", ".erudition").stdout == ""


def test_an_uncommitted_edit_and_a_pushed_one_both_stay(world):
    _push_change_from(world["a"], "Notes/shared.md", TEN.replace("line 1\n", "from a\n"))
    _write(world["b"], "Notes/shared.md", TEN.replace("line 9\n", "from b\n"))

    result = syncing.sync(world["B"])

    assert result.state == "synced"
    assert _text(world["b"]) == TEN.replace("line 1\n", "from a\n").replace("line 9\n", "from b\n")
    assert _head(world["b"]) == _head(world["remote"], "main")


def test_a_conflict_is_undone_and_nothing_is_pushed(world):
    _push_change_from(world["a"], "Notes/shared.md", TEN.replace("line 5", "from a"))
    mine = TEN.replace("line 5", "from b")
    _write(world["b"], "Notes/shared.md", mine)
    pushed = _head(world["remote"], "main")

    result = syncing.sync(world["B"])

    assert result.state == "conflict" and "Notes/shared.md" in result.lines[0]
    assert _text(world["b"]) == mine and not _merging(world["b"])
    assert _log(world["b"])[0].startswith("erudition: stop ")
    assert _head(world["remote"], "main") == pushed


def test_files_with_conflict_markers_stop_the_sync(world):
    _write(world["a"], "Notes/broken.md", CONFLICTED)
    before = _head(world["a"])

    result = syncing.sync(world["A"])

    assert (result.state, result.lines) == ("conflict", ["Conflict markers in Notes/broken.md"])
    assert _head(world["a"]) == before


def test_changed_access_files_are_held_until_that_version_is_approved(world):
    a, b = world["a"], world["b"]
    _push_change_from(b, "Notes/new.md", "made on b\n")
    _write(a, MANIFEST, SYNC_ON + "# one\n")
    _write(a, "Notes/mine.md", "waits too\n")

    held = syncing.sync(world["A"])

    assert (held.state, held.files) == ("held", [MANIFEST]) and held.version and MANIFEST in held.lines[0]
    assert _text(a, "Notes/new.md") == "made on b\n"
    assert _head(a) == _head(world["remote"], "main") == _head(b)

    _write(a, MANIFEST, SYNC_ON + "# two\n")
    again = syncing.sync(world["A"], push_access=held.version)
    assert again.state == "held" and again.version != held.version
    assert _head(a) == _head(b)

    assert syncing.sync(world["A"], push_access=again.version).state == "synced"
    assert git(world["remote"], "show", f"main:{MANIFEST}").stdout == SYNC_ON + "# two\n"
    assert syncing.sync(world["A"]).state == "synced"


def test_a_changed_pin_is_synced_and_a_changed_floor_is_held(world):
    """The pin is an ordinary file of the vault; the floor stands in the manifest."""
    a, pin = world["a"], "System/pins.toml"
    _write(a, pin, '[erudition]\nversion = "99.0.0"\n')
    assert syncing.sync(world["A"]).state == "synced"
    assert git(world["remote"], "show", f"main:{pin}").stdout == '[erudition]\nversion = "99.0.0"\n'

    _write(a, MANIFEST, 'erudition_version = "99.0.0"\n' + SYNC_ON)
    held = syncing.sync(world["A"])
    assert (held.state, held.files) == ("held", [MANIFEST])


def test_an_access_change_already_committed_here_is_held_too(world):
    _write(world["a"], MANIFEST, SYNC_ON + "# one\n")
    _commit_all(world["a"], "committed by another tool")
    pushed = _head(world["remote"], "main")

    held = syncing.sync(world["A"])

    assert (held.state, held.files) == ("held", [MANIFEST])
    assert _head(world["remote"], "main") == pushed
    assert syncing.sync(world["A"], push_access=held.version).state == "synced"


@pytest.mark.parametrize("approved", [True, False])
def test_an_access_file_written_after_the_check_is_not_pushed(world, monkeypatch, approved):
    """The write lands between the check and `git add`, which takes it along."""
    if approved:
        _write(world["a"], MANIFEST, SYNC_ON + "# seen\n")
        version = syncing.sync(world["A"]).version
    else:
        _write(world["a"], "Notes/mine.md", "x\n")
        version = None
    pushed = _head(world["remote"], "main")
    commit = git_utils.commit_all

    def written_first(vault):
        _write(vault, MANIFEST, SYNC_ON + "# unseen\n")
        return commit(vault)

    monkeypatch.setattr(git_utils, "commit_all", written_first)
    result = syncing.sync(world["A"], push_access=version)

    assert (result.state, result.files) == ("held", [MANIFEST]) and result.version != version
    assert _head(world["remote"], "main") == pushed


def test_a_held_sync_stays_held_when_git_refuses_the_merge_or_the_fetch_fails(world):
    _push_change_from(world["b"], MANIFEST, SYNC_ON + "# from b\n")
    _write(world["a"], MANIFEST, SYNC_ON + "# from a\n")

    refused = syncing.sync(world["A"])
    assert refused.state == "held" and "git merge failed" in refused.lines[1]
    assert _text(world["a"], MANIFEST) == SYNC_ON + "# from a\n"

    git(world["a"], "remote", "set-url", "origin", str(world["a"].parent / "gone.git"))
    offline = syncing.sync(world["A"])
    assert offline.state == "held" and "git fetch failed" in offline.lines[1]
    assert offline.lines[0] == refused.lines[0]


DIGEST_ON = SYNC_ON + '\n[notes]\ninterface = "System/note-interface.toml"\n\n[automation]\nenabled = true\n'
UNSAFE = "- [[Mine]] wrote to someone@example.com (auto:session@box) ^abcd1234\n"


def test_an_unsafe_daily_line_or_a_failed_scan_holds_with_nothing_to_approve(world):
    a = world["a"]
    _write(a, "System/note-interface.toml", '[folders]\ndaily = "Daily/{yyyy}-{mm}-{dd}.md"\n')
    _write(a, MANIFEST, DIGEST_ON)
    _commit_all(a, "digest on")
    git(a, "push", "-q")
    before = _head(a)
    _write(a, "Daily/2026-12-04.md", "## Log\n" + UNSAFE)

    unsafe = syncing.sync(world["A"], push_access="")
    assert (unsafe.state, unsafe.files, unsafe.version) == ("held", [], "")
    assert "Daily/2026-12-04.md" in unsafe.lines[0] and "someone@" not in unsafe.lines[0]

    _write(a, "System/note-interface.toml", "not toml [")
    broken = syncing.sync(world["A"])
    assert broken.state == "held" and "scan could not run" in broken.lines[0]
    assert _head(a) == before


def test_a_remote_that_is_gone_fails_and_the_next_run_pushes(world):
    a, url = world["a"], str(world["remote"])
    _write(a, "Notes/mine.md", "made offline\n")
    git(a, "remote", "set-url", "origin", url + ".gone")

    offline = syncing.sync(world["A"])
    assert offline.state == "failed" and offline.lines[0].startswith("git fetch failed: ")
    assert git(a, "status", "--porcelain").stdout == ""

    git(a, "remote", "set-url", "origin", url)
    assert syncing.sync(world["A"]).state == "synced"
    assert _head(world["remote"], "main") == _head(a)


def test_a_branch_without_an_upstream_fails_whatever_is_approved(world):
    git(world["a"], "branch", "--unset-upstream")
    _write(world["a"], MANIFEST, SYNC_ON + "# one\n")

    for approval in (None, "x"):
        result = syncing.sync(world["A"], push_access=approval)
        assert (result.state, result.lines) == ("failed", ["The vault's branch has no upstream"])


def test_off_without_git_sync_or_without_a_repo(world, tmp_path, monkeypatch):
    _write(world["a"], MANIFEST, "[git_sync]\nenabled = false\n")
    assert syncing.sync(world["A"]).state == "off"

    plain = tmp_path / "plain" / "my-vault"
    _write(plain, MANIFEST, SYNC_ON)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(plain.parent))
    assert syncing.sync(_config(plain, monkeypatch)).state == "off"


def test_a_broken_manifest_fails_without_raising(world):
    _write(world["a"], MANIFEST, "not toml [")

    assert syncing.sync(world["A"]).state == "failed"


@pytest.mark.parametrize("stored", [None, "{half", "[]", '{"state": "synced"}',
                                    '{"state": "odd", "lines": [], "files": [], "at": "", "version": ""}',
                                    '{"state": "held", "lines": 3, "files": [], "at": "", "version": ""}'])
def test_last_is_none_without_a_readable_result(tmp_path, stored):
    if stored is not None:
        _write(tmp_path, ".erudition/sync.json", stored)

    assert syncing.last(tmp_path) is None


# --- one at a time -----------------------------------------------------------


SYNC_SCRIPT = """
import sys, time
from erudition import syncing
from erudition.config import load_config
config = load_config(in_cwd=False)
print(syncing.sync(config).state)
"""


def _process(*argv, vault, stdin=""):
    env = {**os.environ, "ERUDITION_VAULT_PATH": str(vault)}
    child = subprocess.Popen([sys.executable, *argv], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    child.stdin.write(stdin)
    child.stdin.close()
    child.stdin = None
    return child


def test_two_processes_syncing_at_once_both_end_synced(world):
    a = world["a"]
    _write(a, "Notes/mine.md", "x\n")
    _push_change_from(world["b"], "Notes/theirs.md", "y\n")

    children = [_process("-c", SYNC_SCRIPT, vault=a) for _ in range(2)]
    ends = [child.communicate(timeout=120) for child in children]

    assert [out.strip() for out, _ in ends] == ["synced", "synced"], ends
    assert _head(a) == _head(world["remote"], "main")
    assert sum(subject.startswith("erudition: stop ") for subject in _log(a)) == 1
    assert not (a / ".git" / "index.lock").exists() and not (a / ".erudition" / "sync.lock").exists()


def test_a_second_caller_gives_up_after_its_wait_and_keeps_the_last_result(world):
    done = syncing.sync(world["A"])
    with syncing.lock(world["a"], 1):
        box = []
        started = time.monotonic()
        other = threading.Thread(target=lambda: box.append(syncing.sync(world["A"], wait=0.3)))
        other.start()
        other.join(timeout=30)
        took = time.monotonic() - started

    assert (box[0].state, box[0].lines) == ("failed", ["another sync is running"])
    assert 0.3 <= took < 5
    assert syncing.last(world["a"]) == done


def test_a_lock_whose_holder_died_is_taken_over(world):
    child = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True, text=True, check=True)
    _write(world["a"], ".erudition/sync.lock", f"{child.stdout.strip()} {logline.machine_name()}")

    assert syncing.sync(world["A"], wait=1).state == "synced"


RACE_ROUNDS = int(os.environ.get("ERUDITION_RACE_ROUNDS", "5"))


def test_a_vault_stop_and_a_sync_never_commit_a_marker(world):
    """A Stop in the vault against syncs whose merge conflicts. 30 rounds for
    a thorough run (ERUDITION_RACE_ROUNDS=30), about a minute."""
    a, b = world["a"], world["b"]
    start = _head(a)
    for number in range(RACE_ROUNDS):
        _push_change_from(b, "Notes/shared.md", TEN.replace("line 5", f"b {number}"), f"b {number}")
        _write(a, "Notes/shared.md", TEN.replace("line 5", f"a {number}"))
        stop = _process("-m", "erudition", "hook", "stop", vault=a, stdin=json.dumps({"cwd": str(a)}))
        results = []
        while stop.poll() is None:
            results.append(syncing.sync(world["A"]).state)
        stop.communicate(timeout=60)
        results.append(syncing.sync(world["A"]).state)

        assert set(results) == {"conflict"}, results
        assert not _merging(a) and _text(a) == TEN.replace("line 5", f"a {number}")
        git(a, "fetch", "-q")
        git(a, "reset", "-q", "--hard", "origin/main")
    found = git(a, "log", "--all", "--reflog", "-G", "^<<<<<<< ", "--format=%H", f"^{start}").stdout
    assert found == ""


def test_a_stop_caught_between_its_marker_check_and_its_add_commits_no_marker(world, monkeypatch, capsys):
    """The interleaving the race above only meets by luck: the vault's Stop
    has looked for markers, then a merge conflicts, then Stop adds. Without
    the shared lock Stop commits the markers."""
    a = world["a"]
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(a))
    _push_change_from(world["b"], "Notes/shared.md", TEN.replace("line 5", "from b"))
    _write(a, "Notes/shared.md", TEN.replace("line 5", "from a"))
    real, main = git_utils.run_git, threading.current_thread()
    stop_adds, conflicted, stop_pushes = threading.Event(), threading.Event(), threading.Event()

    def staged(repo, *args, **more):
        if threading.current_thread() is not main:
            if args[0] == "add":
                stop_adds.set()
                conflicted.wait(3)
            elif args[0] == "push":
                stop_pushes.set()
        elif args == ("merge", "--abort"):
            conflicted.set()
            stop_pushes.wait(3)
        return real(repo, *args, **more)

    monkeypatch.setattr(git_utils, "run_git", staged)
    stop = threading.Thread(target=hooks.run_hook_cli, args=(["hook", "stop"], "{}"))
    stop.start()
    assert stop_adds.wait(30)
    assert syncing.sync(world["A"]).state == "conflict"
    stop.join(timeout=60)

    assert git(a, "log", "-G", "^<<<<<<< ", "--format=%H").stdout == ""
    assert _text(a) == TEN.replace("line 5", "from a")


def test_a_note_written_during_the_merge_keeps_both_changes(world, monkeypatch):
    """The writer reads while the merge holds the vault lock: it must wait."""
    b = world["b"]
    _push_change_from(world["a"], "Notes/shared.md", TEN.replace("line 1\n", "from a\n"))
    merge, reading = git_utils.merge_upstream, threading.Event()

    def writer():
        reading.set()
        with logline.vault_lock(b):
            text, newline = dailynote.read(b / "Notes/shared.md")
            time.sleep(0.2)
            dailynote.write_atomic(b, b / "Notes/shared.md", text.replace("line 9\n", "from b\n"), newline)

    thread = threading.Thread(target=writer)

    def slow_merge(vault):
        thread.start()
        reading.wait(5)
        time.sleep(0.3)
        return merge(vault)

    monkeypatch.setattr(git_utils, "merge_upstream", slow_merge)
    assert syncing.sync(world["B"]).state == "synced"
    thread.join(timeout=30)

    assert _text(b) == TEN.replace("line 1\n", "from a\n").replace("line 9\n", "from b\n")


@pytest.mark.parametrize("subcommand", ["stop", "session-start"])
def test_the_vaults_own_hooks_wait_for_a_running_sync(world, monkeypatch, capsys, behind_the_start, subcommand):
    """A start only for a moment, and without a line: what it leaves is merged behind it."""
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(world["a"]))
    monkeypatch.setattr(hook_account, "SYNC_WAIT_SECONDS", 0.2)
    monkeypatch.setattr(catchup, "START_WAIT_SECONDS", 0.2)
    _write(world["a"], "Notes/mine.md", "x\n")
    _push_change_from(world["b"], "Notes/theirs.md", "y\n")
    before = _head(world["a"])
    entered, release = threading.Event(), threading.Event()

    def hold():
        with syncing.lock(world["a"], 1):
            entered.set()
            release.wait(30)

    holder = threading.Thread(target=hold)
    holder.start()
    entered.wait(5)
    try:
        assert hooks.run_hook_cli(["hook", subcommand], stdin_text="{}") == 0
    finally:
        release.set()
        holder.join()

    assert ("git sync skipped: another sync is running" in capsys.readouterr().out) == (subcommand == "stop")
    assert _head(world["a"]) == before
    assert behind_the_start.play() == (subcommand == "session-start")
    assert (_head(world["a"]) == _head(world["b"])) == (subcommand == "session-start")


# --- repo hooks --------------------------------------------------------------


@pytest.fixture
def session(world, tmp_path, monkeypatch, capsys, behind_the_start):
    """`run(hook, cwd)`: the hook as Claude Code runs it in a code repo, on
    clone `a`, which only the user-level config file names; returns what it
    printed, once the program that a start leaves behind it is done too."""
    repo = tmp_path / "code" / "some-repo"
    _write(repo, "erudition.toml", f"vault_path = '{tmp_path / 'not-this-one'}'\n")
    _write(Path.home(), ".config/erudition/erudition.toml", f"vault_path = '{world['a']}'\n")
    monkeypatch.delenv("ERUDITION_VAULT_PATH")

    def run(subcommand, cwd=repo, *extra):
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(cwd))
        monkeypatch.chdir(cwd)
        assert hooks.run_hook_cli(["hook", subcommand, *extra], stdin_text=json.dumps({"cwd": str(cwd)})) == 0
        behind_the_start.play()
        return json.loads(capsys.readouterr().out or "{}")

    return run


def test_a_session_in_a_repo_pulls_at_its_start_and_pushes_after_a_turn(world, session):
    _push_change_from(world["b"], "Notes/theirs.md", "y\n")
    assert session("repo-start") == {}
    assert _text(world["a"], "Notes/theirs.md") == "y\n"

    _write(world["a"], "Notes/mine.md", "x\n")
    assert session("repo-stop") == {}
    assert _head(world["a"]) == _head(world["remote"], "main")
    assert "Notes/mine.md" in git(world["remote"], "ls-tree", "-r", "--name-only", "main").stdout


def test_repo_start_commits_and_pushes_nothing(world, session):
    _write(world["a"], "Notes/mine.md", "x\n")
    _commit_all(world["a"], "waiting")
    _write(world["a"], "Notes/other.md", "x\n")
    before = _head(world["remote"], "main"), _head(world["a"])

    assert session("repo-start") == {}

    assert (_head(world["remote"], "main"), _head(world["a"])) == before


ACCESS = """
[access]
schema = 2

[zones."professional/acme"]
notes = ["01-Projects/Acme"]

[accounts.acme]
config_dir = '{config}'
grants = [{{ zone = "professional/acme", allow = ["read", "write", "log"] }}]
"""


@pytest.mark.parametrize("who", ["in the vault", "below the vault", "account", "scope flag", "foreign", "automation"])
def test_the_repo_hooks_leave_everyone_else_alone(world, session, tmp_path, monkeypatch, who):
    a, b = world["a"], world["b"]
    (a / "01-Projects" / "Acme").mkdir(parents=True)
    work = tmp_path / "claude-acme"
    _write(a, MANIFEST, SYNC_ON + ACCESS.format(config=work.as_posix()))
    approve(a)
    _commit_all(a, "access")
    git(a, "push", "-q")
    git(b, "pull", "-q")
    _push_change_from(b, "Notes/theirs.md", "y\n")
    _write(a, "Notes/mine.md", "x\n")
    before = _head(world["remote"], "main"), _head(a), git(a, "rev-parse", "origin/main").stdout
    where, extra = [], []
    if who in ("in the vault", "below the vault"):
        where = [a if who == "in the vault" else a / "01-Projects"]
    elif who == "account":
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(work))
    elif who == "scope flag":
        where, extra = [tmp_path], ["--scope", "acme"]
    elif who == "foreign":
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-stranger"))
    else:
        monkeypatch.setenv("ERU_AUTOMATION", "1")

    assert session("repo-start", *where, *extra) == {}
    assert session("repo-stop", *where, *extra) == {}

    assert (_head(world["remote"], "main"), _head(a), git(a, "rev-parse", "origin/main").stdout) == before


def test_a_held_state_is_said_once_and_again_when_it_comes_back(world, session):
    a = world["a"]
    _write(a, MANIFEST, SYNC_ON + "# one\n")

    said = session("repo-stop")
    assert list(said) == ["systemMessage"] and MANIFEST in said["systemMessage"]
    assert "\n" not in said["systemMessage"] and said["systemMessage"].startswith("⚠️ ")
    assert session("repo-stop") == {}

    _commit_all(a, "reviewed")
    git(a, "push", "-q")
    assert session("repo-stop") == {}
    _write(a, MANIFEST, SYNC_ON + "# two\n")
    assert session("repo-stop") == said


def test_a_failure_is_said_at_the_start_and_once_after_a_turn(world, session):
    git(world["a"], "remote", "set-url", "origin", str(world["remote"]) + ".gone")
    assert session("repo-start") == {}, "it doesn't wait for the remote's answer"
    context = session("repo-start")["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("⚠️ The vault's last fetch failed, and it is being tried again: ") and context.count("\n") == 1

    _write(world["a"], "Notes/mine.md", "x\n")
    assert "git fetch failed" in session("repo-stop")["systemMessage"]
    assert session("repo-stop") == {}


def test_a_conflict_at_the_start_is_said_and_undone(world, session):
    _push_change_from(world["b"], "Notes/shared.md", TEN.replace("line 5", "from b"))
    _write(world["a"], "Notes/shared.md", TEN.replace("line 5", "from a"))
    assert session("repo-start") == {}

    _commit_all(world["a"], "mine")
    assert "conflicted in Notes/shared.md" in session("repo-start")["hookSpecificOutput"]["additionalContext"]
    assert not _merging(world["a"])


def test_a_running_sync_is_no_news(world, session, monkeypatch):
    monkeypatch.setattr(hook_repo, "REPO_SYNC_WAIT_SECONDS", 0.2)
    _write(world["a"], "Notes/mine.md", "x\n")
    entered, release = threading.Event(), threading.Event()

    def hold():
        with syncing.lock(world["a"], 1):
            entered.set()
            release.wait(30)

    holder = threading.Thread(target=hold)
    holder.start()
    entered.wait(5)
    try:
        assert session("repo-start") == session("repo-stop") == {}
    finally:
        release.set()
        holder.join()


def test_a_turn_with_nothing_to_send_never_asks_the_network(world, session, monkeypatch):
    """It asks git twice, and waits for nothing beside git's own answers."""
    real, ran, in_git = git_utils.run_git, [], []

    def git(repo, *args, **more):
        ran.append(args)
        asked = time.monotonic()
        try:
            return real(repo, *args, **more)
        finally:
            in_git.append(time.monotonic() - asked)

    monkeypatch.setattr(git_utils, "run_git", git)
    started = time.monotonic()
    assert session("repo-stop") == {}
    took = time.monotonic() - started - sum(in_git)

    assert len(ran) == 2 and not {"fetch", "push", "pull"} & {word for args in ran for word in args}
    assert took < 1


@pytest.mark.parametrize("merges", ["cleanly", "with a conflict"])
def test_the_hook_timeouts_hold_every_git_limit_of_a_run(world, session, monkeypatch, behind_the_start, merges):
    """Adds up what each git call of a long run may take: its limit, the time
    to end it in, and the wait for another tool's lock. Not in the sum: a
    commit tried again, the Daily scan's one diff per changed note, and the
    program behind a start, for which no hook waits."""
    monkeypatch.setattr(behind_the_start, "play", lambda: 0)
    real, limits = git_utils.run_git, []

    def counted(repo, *args, timeout=10, grace=0, **more):
        limits.append(timeout + (grace + git_utils._LOCK_RETRY_SECONDS if grace else 0))
        return real(repo, *args, timeout=timeout, grace=grace, **more)

    monkeypatch.setattr(git_utils, "run_git", counted)
    waits = hook_repo.REPO_SYNC_WAIT_SECONDS + 2 * logline._LOCK_TIMEOUT_SECONDS
    for (_, command, timeout), change in zip(bootstrap.REPO_HOOKS[:2], ("start", "stop"), strict=True):
        note = f"Notes/{change}.md"
        _push_change_from(world["b"], note, "from b\n")
        if merges == "with a conflict":
            _write(world["a"], note, "from a\n")
            if change == "start":
                _commit_all(world["a"], "from a")
        elif change == "stop":
            _write(world["a"], "Notes/mine.md", "x\n")
        if change == "start":
            git(world["a"], "fetch", "-q")
        limits.clear()
        session(command.rsplit(" ", 1)[-1])
        assert _text(world["a"], note) == ("from b\n" if merges == "cleanly" else "from a\n")
        assert sum(limits) + waits < timeout * 0.8, (command, sum(limits) + waits, limits)
        if merges == "with a conflict" and change == "start":
            git(world["a"], "merge", "-q", "-X", "ours", "origin/main")


def test_the_real_command_syncs_from_a_repo(world, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _write(world["a"], "Notes/mine.md", "x\n")
    child = _process("-m", "erudition", "hook", "repo-stop", vault=world["a"], stdin=json.dumps({"cwd": str(repo)}))

    out, err = child.communicate(timeout=60)

    assert (child.returncode, json.loads(out), err) == (0, {}, "")
    assert _head(world["a"]) == _head(world["remote"], "main")


def test_a_worktree_of_the_vault_is_another_repo(world, session, tmp_path):
    """As for the digest: only a folder inside the vault is the vault."""
    tree = tmp_path / "tree"
    git(world["a"], "worktree", "add", "-q", "-b", "side", str(tree))
    _write(world["a"], "Notes/mine.md", "x\n")

    assert session("repo-stop", tree) == {}
    assert _head(world["a"]) == _head(world["remote"], "main")
    os.chdir(tmp_path)
    shutil.rmtree(tree)
    assert Path(world["a"]).is_dir()
