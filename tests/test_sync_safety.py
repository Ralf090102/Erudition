"""What a sync must never do to the vault or to another repo (the v15 review's
findings), with real git as in test_syncing.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time

import pytest

from test_git_sync import SYNC_ON, _commit_all, _configure, _push_change_from, _write, git, machines  # noqa: F401
from test_syncing import MANIFEST, TEN, _config, _head, _merging, _process, _text, session, world  # noqa: F401

from erudition import dailynote, git_utils, hook_account, hook_stop, hooks, logline, syncing
from erudition.vault import Vault

IN_PROGRESS = "is in progress in the vault; finish it there"
RESOLVED = TEN.replace("line 5", "resolved by hand")


def _said(answer: dict) -> str:
    return answer.get("systemMessage") or answer.get("hookSpecificOutput", {}).get("additionalContext", "")


def _vault_hook(world, monkeypatch, capsys, subcommand):  # noqa: F811
    """What the vault's own hook says in a session in vault `a`."""
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(world["a"]))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(world["a"]))
    capsys.readouterr()
    assert hooks.run_hook_cli(["hook", subcommand], stdin_text="{}") == 0
    return _said(json.loads(capsys.readouterr().out or "{}"))


# --- a merge the user is resolving -------------------------------------------


def _resolving(world, how):  # noqa: F811
    """Vault `a` in the user's own merge, worked on but not committed."""
    a, b = world["a"], world["b"]
    if how == "deleted there":
        (b / "Notes/shared.md").unlink()
        _commit_all(b, "from b")
        git(b, "push", "-q")
    else:
        _push_change_from(b, "Notes/shared.md", TEN.replace("line 5", "from b"))
    _write(a, "Notes/shared.md", TEN.replace("line 5", "from a"))
    _commit_all(a, "from a")
    git(a, "fetch", "-q")
    assert git(a, "merge", "origin/main", check=False).returncode == 1
    if how != "deleted there":
        _write(a, "Notes/shared.md", RESOLVED)
    if how == "staged":
        git(a, "add", "-A")
    _push_change_from(b, "Notes/later.md", "came after\n")
    return _text(a), _head(a), _head(world["remote"], "main")


def _untouched(world):  # noqa: F811
    assert _merging(world["a"])
    return _text(world["a"]), _head(world["a"]), _head(world["remote"], "main")


@pytest.mark.parametrize("how", ["unstaged", "staged", "deleted there"])
def test_no_sync_touches_a_merge_the_user_is_resolving(world, session, monkeypatch, capsys, how):  # noqa: F811
    before = _resolving(world, how)

    assert IN_PROGRESS in _said(session("repo-start"))
    assert _untouched(world) == before
    assert IN_PROGRESS in _said(session("repo-stop"))
    assert _untouched(world) == before
    result = syncing.sync(world["A"])
    assert (result.state, result.lines) == ("conflict", [f"A merge {IN_PROGRESS}"])
    assert _untouched(world) == before
    assert IN_PROGRESS in _vault_hook(world, monkeypatch, capsys, "session-start")
    assert _untouched(world) == before


def test_a_held_sync_leaves_the_users_merge_too(world):  # noqa: F811
    before = _resolving(world, "unstaged")
    _write(world["a"], MANIFEST, SYNC_ON + "# one\n")

    assert syncing.sync(world["A"]).state == "conflict"
    assert _untouched(world) == before


@pytest.mark.parametrize("how", ["unstaged", "deleted there"])
def test_the_vaults_stop_leaves_a_merge_with_unmerged_files(world, monkeypatch, capsys, how):  # noqa: F811
    before = _resolving(world, how)

    assert IN_PROGRESS in _vault_hook(world, monkeypatch, capsys, "stop")
    assert _untouched(world) == before


def test_the_vaults_stop_still_concludes_a_resolved_merge(world, monkeypatch, capsys):  # noqa: F811
    """Nothing unmerged and no markers: the Stop's commit finishes it, as it
    always has."""
    _resolving(world, "staged")

    _vault_hook(world, monkeypatch, capsys, "stop")

    assert not _merging(world["a"]) and _text(world["a"]) == RESOLVED
    assert len(git(world["a"], "log", "-1", "--format=%P").stdout.split()) == 2


def test_a_merge_another_program_starts_during_ours_is_left_alone(world, monkeypatch):  # noqa: F811
    """obsidian-git merges between our check and our merge: git then refuses
    ours, and the merge in the tree isn't ours to abort."""
    a = world["a"]
    _push_change_from(world["b"], "Notes/shared.md", TEN.replace("line 5", "from b"))
    _write(a, "Notes/shared.md", TEN.replace("line 5", "from a"))
    _commit_all(a, "from a")
    real = git_utils.run_git

    def racing(repo, *args, **more):
        if "merge" in args and "--abort" not in args and not _merging(a):
            git(a, "merge", "origin/main", check=False)
            _write(a, "Notes/shared.md", RESOLVED)
        return real(repo, *args, **more)

    monkeypatch.setattr(git_utils, "run_git", racing)
    result = syncing.sync(world["A"])

    assert result.state == "conflict" and IN_PROGRESS in result.lines[0]
    assert _merging(a) and _text(a) == RESOLVED


@pytest.mark.parametrize("operation", ["rebase", "cherry-pick", "revert"])
def test_a_rebase_cherry_pick_or_revert_is_left_alone(world, session, monkeypatch, capsys, operation):  # noqa: F811
    a = world["a"]
    _push_change_from(world["b"], "Notes/shared.md", TEN.replace("line 5", "from b"))
    _write(a, "Notes/shared.md", TEN.replace("line 5", "from a"))
    _commit_all(a, "from a")
    git(a, "fetch", "-q")
    if operation == "revert":
        _write(a, "Notes/shared.md", TEN.replace("line 5", "again"))
        _commit_all(a, "again")
    git(a, operation, "HEAD~1" if operation == "revert" else "origin/main", check=False)
    _write(a, "Notes/shared.md", RESOLVED)
    before = _head(a), git(a, "status", "--porcelain").stdout

    told = [_said(session("repo-start")), _said(session("repo-stop")), *syncing.sync(world["A"]).lines,
            *(_vault_hook(world, monkeypatch, capsys, hook) for hook in ("session-start", "stop"))]

    assert all(f"A {operation} {IN_PROGRESS}" in line for line in told), told
    assert (_head(a), git(a, "status", "--porcelain").stdout) == before and _text(a) == RESOLVED


def test_an_auto_commit_stays_out_of_the_users_merge(world):  # noqa: F811
    _resolving(world, "unstaged")
    before = git(world["a"], "status", "--porcelain").stdout

    warning = git_utils.commit_write(world["a"], "Notes/shared.md", "edit")

    assert warning and IN_PROGRESS in warning
    assert git(world["a"], "status", "--porcelain").stdout == before and _merging(world["a"])


# --- started from a git hook of another repo ---------------------------------


def test_a_session_started_by_a_code_repos_git_hook_syncs_the_vault(world, tmp_path, monkeypatch):  # noqa: F811
    """git gives its hooks GIT_DIR and more; they name the code repo."""
    a, code = world["a"], tmp_path / "code-repo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(code)], check=True)
    _configure(code)
    _write(code, "app.py", "x\n")
    _commit_all(code, "app")
    code_before = _head(code), git(code, "status", "--porcelain").stdout
    _push_change_from(world["b"], "Notes/theirs.md", "y\n")
    _write(a, "Notes/mine.md", "x\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(code))
    with monkeypatch.context() as git_hook:
        for name, value in (("GIT_DIR", code / ".git"), ("GIT_WORK_TREE", code),
                            ("GIT_INDEX_FILE", code / ".git/index"), ("GIT_PREFIX", "")):
            git_hook.setenv(name, str(value))
        child = _process("-m", "erudition", "hook", "repo-stop", vault=a, stdin=json.dumps({"cwd": str(code)}))
        out, err = child.communicate(timeout=120)

    assert (child.returncode, json.loads(out), err) == (0, {}, "")
    assert (_head(code), git(code, "status", "--porcelain").stdout) == code_before
    assert _head(a) == _head(world["remote"], "main") and _text(a, "Notes/theirs.md") == "y\n"


def test_git_names_no_repo_variable_that_run_git_lets_through():
    """Against the installed git's own list. GIT_CONFIG_COUNT only carries
    settings somebody set on purpose, so it stays."""
    named = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True)

    assert set(named.stdout.split()) - set(git_utils.REPO_VARIABLES) <= {"GIT_CONFIG_COUNT"}


# --- a merge that takes too long ---------------------------------------------


@pytest.mark.parametrize("diverged", [False, True])
def test_a_merge_past_its_limit_ends_without_breaking_the_next_sync(world, session, monkeypatch, diverged):  # noqa: F811
    """What comes in goes through a filter that takes 5 s a file."""
    a, b = world["a"], world["b"]
    _write(b, "Notes/slow.big", "y\n")
    _write(b, ".gitattributes", "*.big filter=slow\n")
    _commit_all(b, "big")
    git(b, "push", "-q")
    git(a, "config", "filter.slow.smudge", "sleep 5; cat")
    git(a, "config", "filter.slow.clean", "cat")
    if diverged:
        _write(a, "Notes/mine.md", "x\n")
        _commit_all(a, "mine")
    git(a, "fetch", "-q")

    with monkeypatch.context() as short:
        short.setattr(git_utils, "MERGE_TIMEOUT_SECONDS", 1.5)
        said = _said(session("repo-start"))

    lock = a / ".git" / "index.lock"
    assert "it timed out" in said
    if sys.platform != "win32":
        assert not lock.exists()
    assert not lock.exists() or "index.lock" in said
    lock.unlink(missing_ok=True)
    git(a, "config", "filter.slow.smudge", "cat")
    assert syncing.sync(world["A"]).state == "synced"
    assert _text(a, "Notes/slow.big") == "y\n" and _head(a) == _head(world["remote"], "main")


def test_a_start_reports_a_lock_that_stays_and_names_it(world, session, monkeypatch):  # noqa: F811
    monkeypatch.setattr(git_utils, "_LOCK_RETRY_SECONDS", 0.2)
    _push_change_from(world["b"], "Notes/theirs.md", "y\n")
    git(world["a"], "fetch", "-q")
    lock = world["a"] / ".git" / "index.lock"
    lock.write_text("", encoding="utf-8")

    assert "index.lock" in _said(session("repo-start"))
    assert lock.exists()


# --- what is pushed is what was checked --------------------------------------


def _commits_before_the_push(world, monkeypatch):  # noqa: F811
    """obsidian-git commits a changed access file right before git pushes."""
    real = git_utils.run_git

    def racing(repo, *args, **more):
        if args[0] == "push":
            _write(repo, MANIFEST, SYNC_ON + "# unseen\n")
            _commit_all(repo, "vault backup")
        return real(repo, *args, **more)

    monkeypatch.setattr(git_utils, "run_git", racing)
    _write(world["a"], "Notes/mine.md", "x\n")


def test_a_commit_made_after_the_last_check_is_not_pushed(world, monkeypatch):  # noqa: F811
    _commits_before_the_push(world, monkeypatch)

    assert syncing.sync(world["A"]).state == "synced"

    remote = world["remote"]
    assert git(remote, "show", f"main:{MANIFEST}").stdout == SYNC_ON
    assert git(remote, "show", "main:Notes/mine.md").stdout == "x\n"
    assert syncing.sync(world["A"]).state == "held"


def test_approved_access_files_go_out_only_as_the_checked_commit_holds_them(world, monkeypatch):  # noqa: F811
    """The commit to push is read, then another program commits the approved
    version back over a forged one: the tree looks approved, the commit isn't."""
    a = world["a"]
    _write(a, MANIFEST, SYNC_ON + "# seen\n")
    version = syncing.sync(world["A"]).version
    commit, tip = git_utils.commit_all, git_utils.tip

    def forged(vault):
        _write(vault, MANIFEST, SYNC_ON + "# forged\n")
        return commit(vault)

    def restored(vault):
        found = tip(vault)
        _write(vault, MANIFEST, SYNC_ON + "# seen\n")
        _commit_all(vault, "restored")
        return found

    monkeypatch.setattr(git_utils, "commit_all", forged)
    monkeypatch.setattr(git_utils, "tip", restored)

    assert syncing.sync(world["A"], push_access=version).state == "held"
    assert git(world["remote"], "show", f"main:{MANIFEST}").stdout == SYNC_ON


@pytest.mark.parametrize("when", ["before the add", "before the push"])
def test_an_accounts_stop_pushes_only_what_it_checked(world, monkeypatch, when):  # noqa: F811
    """The scoped Stop's git step, with the access file changed by another
    program at the worst moment."""
    if when == "before the push":
        _commits_before_the_push(world, monkeypatch)
    else:
        commit = git_utils.commit_all
        _write(world["a"], "Notes/mine.md", "x\n")

        def written_first(vault):
            _write(vault, MANIFEST, SYNC_ON + "# unseen\n")
            return commit(vault)

        monkeypatch.setattr(git_utils, "commit_all", written_first)
    hold: list[str] = []

    assert hook_stop._scope_commit_and_push("acme", world["A"], Vault.of(world["A"]).manifest, hold) == []

    assert git(world["remote"], "show", f"main:{MANIFEST}").stdout == SYNC_ON
    assert hold == ([] if when == "before the push" else [hook_account.scope_status("access")])


# --- the vault's own session start -------------------------------------------


def test_a_note_being_written_when_the_vaults_session_starts_keeps_both_changes(world):  # noqa: F811
    """The hook as a process of its own; the writer read before the pull."""
    b, note = world["b"], world["b"] / "Notes/shared.md"
    _push_change_from(world["a"], "Notes/shared.md", TEN.replace("line 1\n", "from a\n"))
    pushed = _head(world["remote"], "main")
    with logline.vault_lock(b):
        text, newline = dailynote.read(note)
        hook = _process("-m", "erudition", "hook", "session-start", vault=b, stdin=json.dumps({"cwd": str(b)}))
        deadline = time.monotonic() + 30
        while _head(b, "origin/main") != pushed and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(1)
        dailynote.write_atomic(b, note, text.replace("line 9\n", "from b\n"), newline)
    hook.communicate(timeout=120)
    assert syncing.sync(world["B"]).state == "synced"

    assert _text(b) == TEN.replace("line 1\n", "from a\n").replace("line 9\n", "from b\n")


def test_the_vaults_session_starts_when_a_writer_never_lets_go(world, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.3)
    _push_change_from(world["b"], "Notes/theirs.md", "y\n")
    git(world["a"], "fetch", "-q")
    entered, release = threading.Event(), threading.Event()

    def hold():
        with logline.vault_lock(world["a"]):
            entered.set()
            release.wait(60)

    holder = threading.Thread(target=hold)
    holder.start()
    entered.wait(5)
    try:
        said = _vault_hook(world, monkeypatch, capsys, "session-start")
    finally:
        release.set()
        holder.join()

    assert said.startswith("Checkpoint.\n") and said.count("⚠️ git sync skipped") == 1
    assert not (world["a"] / "Notes/theirs.md").exists()


# --- a remote that hangs -----------------------------------------------------


@pytest.fixture
def hanging(world, monkeypatch):  # noqa: F811
    """The network steps that ran, and the set of those that hang. Stands in
    for a remote that never answers: git's own time limit is what is raised."""
    real, ran, hung = git_utils.run_git, [], {"fetch"}

    def run(repo, *args, **more):
        if args[0] in ("fetch", "push"):
            ran.append(args[0])
            if args[0] in hung:
                raise subprocess.TimeoutExpired("git", 10)
        return real(repo, *args, **more)

    monkeypatch.setattr(git_utils, "run_git", run)
    return ran, hung


def test_a_remote_that_hangs_is_asked_once_in_five_minutes(world, session, hanging, monkeypatch):  # noqa: F811
    """By those that make somebody wait: the program behind a start asks each time."""
    ran, hung = hanging
    _write(world["a"], "Notes/mine.md", "x\n")
    assert "it timed out" in _said(session("repo-stop"))
    assert session("repo-stop") == {}
    assert ran == ["fetch"]

    assert session("repo-start") == {}
    assert ran == ["fetch", "fetch"]
    assert "it timed out" in _said(session("repo-start"))

    ran.clear()
    assert syncing.sync(world["A"]).state == "failed"
    assert session("repo-stop") == {}
    assert ran == ["fetch"]

    hung.clear()
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 301)
    assert session("repo-stop") == {}
    assert ran[1:] == ["fetch", "push"] and _head(world["a"]) == _head(world["remote"], "main")


def test_a_sync_that_gets_through_ends_the_wait(world, session, hanging):  # noqa: F811
    ran, hung = hanging
    session("repo-start")
    hung.clear()
    assert syncing.sync(world["A"]).state == "synced"
    ran.clear()

    assert session("repo-start") == {}
    assert ran == ["fetch"]


def test_a_push_that_hangs_waits_too(world, session, hanging):  # noqa: F811
    ran, hung = hanging
    hung.clear()
    hung.add("push")
    _write(world["a"], "Notes/mine.md", "x\n")
    assert "git push failed: it timed out" in _said(session("repo-stop"))

    assert session("repo-stop") == {}
    assert ran == ["fetch", "push"]


@pytest.mark.parametrize("stored", [b"{half", b"[]", b'{"fetch": "soon"}', b'{"fetch": 1e999}', b'{"fetch": true}',
                                    b'{"fetch": 99999999999}', b'{"fetch": NaN}', b"\xff\xfe", b'{"fetch": [1]}',
                                    b'{"fetch": 1' + b"0" * 400 + b"}", b'{"fetch": -1' + b"0" * 400 + b"}",
                                    b'{"fetch": 1' + b"0" * 5000 + b"}"], ids=lambda stored: f"{stored[:14]!r}-{len(stored)}")
def test_a_broken_note_of_a_hang_is_ignored(world, session, stored):  # noqa: F811
    path = world["a"] / ".erudition" / "sync-hung.json"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(stored)
    _push_change_from(world["b"], "Notes/theirs.md", "y\n")

    assert session("repo-start") == {}
    assert _text(world["a"], "Notes/theirs.md") == "y\n"


# --- submodules, and a vault inside another repo -----------------------------


@pytest.mark.parametrize("ignore", [None, "all"])
def test_a_submodule_the_vault_cant_commit_is_nothing_to_send(world, ignore):  # noqa: F811
    a, lib = world["a"], world["a"].parent / "lib"
    subprocess.run(["git", "init", "-q", "-b", "main", str(lib)], check=True)
    _configure(lib)
    _write(lib, "f.txt", "1\n")
    _commit_all(lib, "lib")
    git(a, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(lib), "lib")
    _commit_all(a, "submodule")
    git(a, "push", "-q")
    _configure(a / "lib")
    _write(a, "lib/f.txt", "2\n")
    if ignore:
        git(a, "config", "submodule.lib.ignore", ignore)
        _commit_all(a / "lib", "in the submodule")

    assert syncing.nothing_to_send(a)
    if not ignore:
        _commit_all(a / "lib", "in the submodule")
        assert not syncing.nothing_to_send(a)


def test_a_vault_inside_a_code_repo_is_never_synced(world, session, monkeypatch):  # noqa: F811
    a = world["a"]
    inner = a / "docs" / "my-vault"
    _write(inner, MANIFEST, SYNC_ON)
    _commit_all(a, "a vault in the repo")
    git(a, "push", "-q")
    git(world["b"], "pull", "-q")
    _push_change_from(world["b"], "Notes/theirs.md", "y\n")
    _write(a, "src/half_written.py", "x\n")
    _write(inner, "Notes/mine.md", "x\n")
    config = _config(inner, monkeypatch)
    before = _head(a), _head(world["remote"], "main"), git(a, "status", "--porcelain").stdout

    assert session("repo-start") == session("repo-stop") == {}
    assert syncing.sync(config).state == "off"
    assert (_head(a), _head(world["remote"], "main"), git(a, "status", "--porcelain").stdout) == before


@pytest.mark.skipif(sys.platform == "win32", reason="making a symlink needs a right there")
def test_a_vault_reached_through_a_link_is_synced(world, tmp_path, monkeypatch):  # noqa: F811
    link = tmp_path / "link"
    link.symlink_to(world["a"], target_is_directory=True)
    _write(world["a"], "Notes/mine.md", "x\n")

    assert syncing.sync(_config(link, monkeypatch)).state == "synced"
    assert _head(world["a"]) == _head(world["remote"], "main")
    assert os.path.islink(link)
