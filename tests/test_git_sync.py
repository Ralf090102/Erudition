"""Git sync in the session hooks (ticket v1/03), against throwaway repos: a
bare "remote" and two clones standing in for two machines.
"""

import datetime as dt
import json
import subprocess
import threading

import pytest

from conftest import approve
from erudition import hooks, logline, pending
from erudition.dailynote import section
from erudition.interface import load_interface
from erudition.manifest import Manifest, host_key

_ENV_VARS = (
    "ERUDITION_VAULT_PATH",
    "ERUDITION_CONFIG",
    "ERUDITION_LOCAL_MEMORY_DIR",
    "ERUDITION_SESSION_START_NOTE",
    "ERUDITION_MEMORY_FOLDER",
    "ERUDITION_HOST",
)

SYNC_ON = "[git_sync]\nenabled = true\n"


def git(repo, *args, check=True):
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=check
    )


def _configure(repo):
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "commit.gpgsign", "false")
    git(repo, "config", "core.autocrlf", "false")


def _commit_all(repo, message):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


def _write(repo, rel, text):
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def machines(tmp_path, monkeypatch):
    """(a, b, remote): two clones of one vault. CLAUDE_PROJECT_DIR is `a`."""
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))

    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True)
    _configure(seed)
    _write(seed, "Memory/CURRENT.md", "Checkpoint.\n")
    _write(seed, "System/machines.toml", SYNC_ON)
    _write(seed, ".gitattributes", "Daily/** merge=union\n")
    _commit_all(seed, "seed")
    git(seed, "remote", "add", "origin", str(remote))
    git(seed, "push", "-q", "-u", "origin", "main")

    clones = []
    for name in ("a", "b"):
        clone = tmp_path / name
        subprocess.run(["git", "clone", "-q", str(remote), str(clone)], check=True)
        _configure(clone)
        clones.append(clone)
    a, b = clones
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(a))
    return a, b, remote


def _run(capsys, subcommand, stdin=""):
    exit_code = hooks.run_hook_cli(["hook", subcommand], stdin_text=stdin)
    captured = capsys.readouterr()
    return exit_code, json.loads(captured.out), captured.err


def _context(payload):
    return payload["hookSpecificOutput"]["additionalContext"]


def _push_change_from(b, rel, text, message="from b"):
    _write(b, rel, text)
    _commit_all(b, message)
    git(b, "push", "-q")


def test_session_start_pulls_when_behind(machines, capsys):
    a, b, _ = machines
    _push_change_from(b, "Notes/new.md", "made on b\n")

    exit_code, payload, _ = _run(capsys, "session-start")

    assert exit_code == 0
    assert (a / "Notes" / "new.md").read_text(encoding="utf-8") == "made on b\n"
    assert "Pulled 1 commit" in _context(payload)


def test_a_session_start_goes_by_the_manifest_its_own_pull_brought(machines, capsys):
    _, b, _ = machines
    _write(b, "System/note-interface.toml", '[render]\ncurrent = "Memory/CURRENT.md"\n')
    _push_change_from(b, "System/machines.toml", SYNC_ON + '[notes]\ninterface = "System/note-interface.toml"\n')

    _, payload, _ = _run(capsys, "session-start")

    assert _context(payload).startswith("# Current (rendered ")


def test_the_digest_at_a_session_start_goes_by_the_pulled_manifest(machines, capsys, monkeypatch):
    a, b, _ = machines
    started = []
    monkeypatch.setattr("erudition.launch.launch_detached", lambda argv, *_, **__: started.append(argv))
    _write(b, "System/note-interface.toml", '[render]\ncurrent = "Memory/CURRENT.md"\n')
    _push_change_from(b, "System/machines.toml",
                      SYNC_ON + '[notes]\ninterface = "System/note-interface.toml"\n\n[automation]\nenabled = true\n')

    _run(capsys, "session-start")

    assert [argv[-1] for argv in started] == ["--backfill"]


ACCOUNT = """
[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{ zone = "professional/acme", allow = ["read"] }]

[zones."professional/acme"]
notes = ["Acme"]
"""


@pytest.mark.parametrize("fetched_before", [False, True])
@pytest.mark.parametrize("pinned_in", ["manifest", "file"])
@pytest.mark.parametrize("scope", [(), ("--scope", "acme")], ids=["personal", "account"])
def test_the_pin_and_the_host_are_judged_after_the_starts_own_merge(
    machines, capsys, monkeypatch, behind_the_start, scope, pinned_in, fetched_before
):
    """So what was fetched before counts at once, and what comes in behind the
    start at the session after it."""
    a, b, _ = machines
    _write(a, "System/machines.toml", SYNC_ON + ACCOUNT)
    approve(a)
    _commit_all(a, "an account")
    git(a, "push", "-q")
    git(b, "pull", "-q")
    floor = 'erudition_version = "9.9.9"\n' if pinned_in == "manifest" else ""
    if pinned_in == "file":
        _write(b, "System/pins.toml", '[erudition]\nversion = "9.9.9"\n')
    _push_change_from(b, "System/machines.toml", floor + SYNC_ON + ACCOUNT + "\n[hosts.other-box]\n")
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(a))
    if scope:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(a.parent / "home/.claude-acme"))
    if fetched_before:
        git(a, "fetch", "-q")

    said = []
    for _ in range(2):
        assert hooks.run_hook_cli(["hook", "session-start", *scope], stdin_text="{}") == 0
        said.append(_context(json.loads(capsys.readouterr().out)).lower())
        behind_the_start.play()

    assert ["9.9.9" in text for text in said] == [fetched_before, True], said
    assert [f"host {host_key()}" in text for text in said] == [fetched_before, True], said


@pytest.mark.parametrize("fetched_before", [False, True])
def test_an_accounts_brief_goes_by_the_manifest_after_the_starts_own_merge(machines, capsys, monkeypatch, behind_the_start, fetched_before):
    """What comes in brings the vault's first note interface, and with it the
    Log the brief quotes: from the next session on when it came behind this one."""
    a, b, _ = machines
    today = dt.date.today()
    shared = SYNC_ON + ACCOUNT.replace('"Acme"', '"01-Projects/Acme"').replace('"read"', '"read", "log"')
    _write(a, "System/machines.toml", shared)
    _write(a, "01-Projects/Acme/Acme.md", "---\ntype: project\n---\n")
    approve(a)
    _commit_all(a, "an account")
    git(a, "push", "-q")
    git(b, "pull", "-q")
    _write(b, "System/note-interface.toml", '[folders]\ndaily = "Daily/{yyyy}-{mm}-{dd}.md"\n')
    _write(b, f"Daily/{today}.md", "## Log\n- [[Acme]] Opened the shop (manual)\n")
    _push_change_from(b, "System/machines.toml", shared + '\n[notes]\ninterface = "System/note-interface.toml"\n')
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(a))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(a.parent / "home/.claude-acme"))
    if fetched_before:
        git(a, "fetch", "-q")

    said = []
    for _ in range(2):
        assert hooks.run_hook_cli(["hook", "session-start", "--scope", "acme"], stdin_text="{}") == 0
        said.append(_context(json.loads(capsys.readouterr().out)))
        behind_the_start.play()

    assert ["Opened the shop" in text for text in said] == [fetched_before, True], said


def test_nothing_happens_when_sync_is_off(machines, capsys):
    a, b, _ = machines
    _write(a, "System/machines.toml", "[git_sync]\nenabled = false\n")
    _push_change_from(b, "Notes/new.md", "made on b\n")

    _, payload, _ = _run(capsys, "session-start")

    assert not (a / "Notes" / "new.md").exists()
    assert _context(payload) == "Checkpoint.\n"


def test_up_to_date_vault_adds_no_lines(machines, capsys):
    _, payload, _ = _run(capsys, "session-start")

    assert _context(payload) == "Checkpoint.\n"


def test_conflicting_pull_is_aborted_and_reported(machines, capsys):
    a, b, _ = machines
    _push_change_from(b, "Notes/shared.md", "b's version\n")
    _write(a, "Notes/shared.md", "a's version\n")
    _commit_all(a, "from a")

    _, payload, _ = _run(capsys, "session-start")

    assert "Pull conflicted and was aborted" in _context(payload)
    assert git(a, "status", "--porcelain").stdout == ""
    assert (a / "Notes" / "shared.md").read_text(encoding="utf-8") == "a's version\n"


def test_daily_notes_union_merge_keeps_both_machines_lines(machines, capsys):
    a, b, _ = machines
    _write(a, "Daily/2026-12-04.md", "## Log\n")
    _commit_all(a, "daily")
    git(a, "push", "-q")
    git(b, "pull", "-q")
    _write(b, "Daily/2026-12-04.md", "## Log\n- from b\n")
    _commit_all(b, "b log")
    git(b, "push", "-q")
    _write(a, "Daily/2026-12-04.md", "## Log\n- from a\n")
    _commit_all(a, "a log")

    _, payload, _ = _run(capsys, "session-start")

    merged = (a / "Daily" / "2026-12-04.md").read_text(encoding="utf-8")
    assert "- from a" in merged and "- from b" in merged
    assert "Pulled" in _context(payload)


INTERFACE = '[folders]\ndaily = "Daily/{yyyy}-{mm}-{dd}.md"\n\n[log]\nsources = ["manual", "auto:session@*"]\n'
DAY, DAILY = dt.date(2026, 12, 4), "Daily/2026-12-04.md"
DRAFT = "- [[Alpha]] {0} (auto:session@win) ^{0}"
LINE = "- [[Alpha]] {} (manual)"


def _both_have(a, b, text):
    _write(a, "System/note-interface.toml", INTERFACE)
    _write(a, DAILY, text)
    _commit_all(a, "the day")
    git(a, "push", "-q")
    git(b, "pull", "-q")
    return load_interface(a, Manifest(notes_interface="System/note-interface.toml"))


def _logs(vault, interface, what):
    assert logline.append_log_line(vault, interface, "Alpha", what, date=DAY.isoformat()).status == "written"


def _merged_at(a, b, capsys):
    _commit_all(b, "b's day")
    git(b, "push", "-q")
    _commit_all(a, "a's day")
    _, payload, _ = _run(capsys, "session-start")
    assert "Pulled" in _context(payload)


def _lines_under(vault, heading):
    lines = (vault / DAILY).read_text(encoding="utf-8").split("\n")
    start, end = section(lines, heading)
    return [line for line in lines[start + 1:end] if line.strip()]


@pytest.mark.parametrize("tail", ["", "\n## Notes\nhi\n"])
@pytest.mark.parametrize("a_discards", [True, False])
def test_discarded_drafts_stay_gone_when_the_other_machine_logged_a_line(machines, capsys, a_discards, tail):
    """Both lines are in the Log, whichever machine merges (2026-12-31: the
    drafts came back and the lines stood among them)."""
    a, b, _ = machines
    waiting = [DRAFT.format(id) for id in ("d1", "d2", "d3")]
    interface = _both_have(a, b, "\n".join(["## Log", LINE.format("early"), "", "## Log (pending)", *waiting, tail]))
    one, other = (a, b) if a_discards else (b, a)

    assert pending.resolve_pending(one, interface, discard=["all"], today=DAY).discarded == ["d1", "d2", "d3"]
    _logs(one, interface, "one")
    _logs(other, interface, "other")
    _merged_at(a, b, capsys)

    assert sorted(_lines_under(a, "Log")) == [LINE.format(what) for what in ("early", "one", "other")]
    assert _lines_under(a, "Log (pending)") == []


@pytest.mark.parametrize("a_approves", [True, False])
@pytest.mark.parametrize("edited", [[], ["d1", "d2"]])
def test_approved_drafts_are_in_the_log_when_the_other_machine_logged_a_line(machines, capsys, a_approves, edited):
    """One draft as it is, or several with other words. Several as they are
    come back as drafts (specs/backlog.md)."""
    a, b, _ = machines
    ids = edited or ["d1"]
    interface = _both_have(a, b, "\n".join(["## Log", LINE.format("early"), "", "## Log (pending)", *map(DRAFT.format, ids), ""]))
    one, other = (a, b) if a_approves else (b, a)

    assert pending.resolve_pending(one, interface, approve=ids, edits={id: f"new {id}" for id in edited}, today=DAY).approved == ids
    _logs(other, interface, "other")
    _merged_at(a, b, capsys)

    approved = [DRAFT.format(id).replace("]] ", "]] new ") if edited else DRAFT.format(id) for id in ids]
    assert sorted(_lines_under(a, "Log")) == sorted([LINE.format("early"), LINE.format("other"), *approved])
    assert _lines_under(a, "Log (pending)") == []


@pytest.mark.parametrize("a_drafts", [True, False])
def test_a_line_that_was_logged_beside_the_days_first_draft_is_in_the_log_after_the_next_write(machines, capsys, a_drafts):
    a, b, _ = machines
    interface = _both_have(a, b, "## Log\n" + LINE.format("early") + "\n")
    drafts, logs = (a, b) if a_drafts else (b, a)

    pending.add_pending(drafts, interface, logline.Draft("Alpha", "d1", "", "auto:session@win", "d1", DAY.isoformat()))
    _logs(logs, interface, "beside it")
    _merged_at(a, b, capsys)
    _logs(a, interface, "next")

    assert _lines_under(a, "Log") == [LINE.format(what) for what in ("early", "beside it", "next")]
    assert _lines_under(a, "Log (pending)") == [DRAFT.format("d1")]


CONFLICTED = "<<<<<<< HEAD\nmine\n=======\ntheirs\n>>>>>>> other\n"


def test_conflict_markers_skip_the_pull(machines, capsys):
    a, b, _ = machines
    _write(a, "Notes/broken.md", CONFLICTED)
    _commit_all(a, "left a conflict in")
    _push_change_from(b, "Notes/new.md", "made on b\n")

    _, payload, _ = _run(capsys, "session-start")

    assert not (a / "Notes" / "new.md").exists()
    assert "Conflict markers in Notes/broken.md: git sync skipped" in _context(payload)


def _log(repo, ref="HEAD"):
    return git(repo, "log", "--format=%s", ref).stdout.splitlines()


def test_stop_commits_and_pushes_the_turns_changes(machines, capsys):
    a, _, remote = machines
    _write(a, "Daily/2026-12-04.md", "- did a thing\n")

    exit_code, payload, err = _run(capsys, "stop")

    assert (exit_code, payload) == (0, {})
    subject = _log(remote, "main")[0]
    assert subject.startswith("erudition: stop ")
    assert git(a, "status", "--porcelain").stdout == ""


def test_stop_without_changes_makes_no_commit(machines, capsys):
    a, _, _ = machines
    before = _log(a)

    _run(capsys, "stop")

    assert _log(a) == before


def test_stop_skips_when_conflict_markers_exist(machines, capsys):
    a, _, _ = machines
    _write(a, "Notes/broken.md", CONFLICTED)
    before = _log(a)

    exit_code, payload, err = _run(capsys, "stop")

    assert exit_code == 0 and "Conflict markers in Notes/broken.md: git sync skipped" in payload["systemMessage"]
    assert _log(a) == before
    assert "Conflict markers in Notes/broken.md: git sync skipped" in err


def test_markers_inside_obsidian_plugin_bundles_are_ignored(machines, capsys):
    """obsidian-git's own bundle ships example markers in a help string;
    installed plugins are never hand-merged, so they don't block sync."""
    a, _, remote = machines
    _write(a, ".obsidian/plugins/obsidian-git/main.js", "x=`\n" + CONFLICTED + "`;\n")
    _commit_all(a, "install a plugin")
    _write(a, "Notes/mine.md", "made on a\n")

    exit_code, _, err = _run(capsys, "stop")

    assert exit_code == 0
    assert "Conflict markers" not in err
    assert _log(remote, "main")[0].startswith("erudition: stop ")


def test_stop_merges_and_pushes_when_the_remote_is_ahead(machines, capsys):
    a, b, remote = machines
    _push_change_from(b, "Notes/new.md", "made on b\n")
    _write(a, "Notes/mine.md", "made on a\n")

    assert _run(capsys, "stop") == (0, {}, "")

    assert (a / "Notes/new.md").read_text(encoding="utf-8") == "made on b\n"
    assert git(a, "rev-parse", "HEAD").stdout == git(remote, "rev-parse", "main").stdout


def test_stop_commits_but_warns_when_the_push_is_rejected(machines, capsys):
    a, _, _ = machines
    git(a, "config", "remote.origin.receivepack", "false")
    _write(a, "Notes/mine.md", "made on a\n")

    exit_code, payload, err = _run(capsys, "stop")

    assert exit_code == 0 and "git push failed" in payload["systemMessage"]
    assert _log(a)[0].startswith("erudition: stop ")
    assert "git push failed" in err


def test_stop_retries_past_a_briefly_held_index_lock(machines, capsys):
    a, _, remote = machines
    _write(a, "Notes/mine.md", "made on a\n")
    lock = a / ".git" / "index.lock"
    lock.write_text("", encoding="utf-8")  # another git process (e.g. obsidian-git)
    timer = threading.Timer(0.8, lock.unlink)
    timer.start()
    try:
        exit_code, _, err = _run(capsys, "stop")
    finally:
        timer.join()

    assert exit_code == 0
    assert _log(remote, "main")[0].startswith("erudition: stop "), err


def test_stop_warns_when_the_index_lock_never_clears(machines, capsys):
    a, _, _ = machines
    _write(a, "Notes/mine.md", "made on a\n")
    (a / ".git" / "index.lock").write_text("", encoding="utf-8")

    exit_code, payload, err = _run(capsys, "stop")

    assert exit_code == 0 and "index.lock" in payload["systemMessage"]
    assert "index.lock" in err


def test_stop_pushes_commits_another_git_process_made_with_nothing_left_to_stage(machines, capsys):
    """obsidian-git (or a Stop whose push failed offline) committed the
    turn's changes without pushing them; Stop finds a clean tree and still
    pushes."""
    a, _, remote = machines
    _write(a, "Daily/2026-12-04.md", "- committed by obsidian-git\n")
    _commit_all(a, "vault backup")

    exit_code, payload, err = _run(capsys, "stop")

    assert (exit_code, payload, err) == (0, {}, "")
    assert git(a, "rev-parse", "HEAD").stdout == git(remote, "rev-parse", "main").stdout


def test_stop_with_a_clean_tree_and_no_upstream_stays_quiet(machines, capsys):
    a, _, _ = machines
    git(a, "remote", "remove", "origin")

    exit_code, payload, err = _run(capsys, "stop")

    assert (exit_code, payload, err) == (0, {}, "")


def test_stop_commits_and_warns_without_a_remote(machines, capsys):
    a, _, _ = machines
    git(a, "remote", "remove", "origin")
    _write(a, "Notes/mine.md", "made on a\n")

    exit_code, payload, err = _run(capsys, "stop")

    assert exit_code == 0 and "git push failed" in payload["systemMessage"]
    assert _log(a)[0].startswith("erudition: stop ")
    assert "git push failed" in err


def test_a_vault_that_is_not_a_git_repo_is_left_alone(tmp_path, monkeypatch, capsys):
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    vault = tmp_path / "plain-vault"
    _write(vault, "Memory/CURRENT.md", "Checkpoint.\n")
    _write(vault, "System/machines.toml", SYNC_ON)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))

    _, payload, _ = _run(capsys, "session-start")
    _, _, err = _run(capsys, "stop")

    assert _context(payload) == "Checkpoint.\n"
    assert "git" not in err


def test_failed_fetch_warns_and_the_session_still_starts(machines, capsys):
    a, _, _ = machines
    git(a, "remote", "set-url", "origin", str(a.parent / "gone.git"))

    exit_code, payload, _ = _run(capsys, "session-start")

    assert exit_code == 0
    assert _context(payload).startswith("Checkpoint.\n")
    assert "git fetch failed" in _context(payload)


def test_the_real_command_can_print_a_warning_to_a_pipe(machines):
    """Hooks run with piped stderr in the platform's default encoding
    (cp1252 on Windows); the ⚠️ warning must come through, not crash.
    """
    import os
    import sys

    a, _, _ = machines
    _write(a, "Notes/broken.md", CONFLICTED)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}

    result = subprocess.run(
        [sys.executable, "-m", "erudition", "hook", "stop"],
        input="{}", capture_output=True, text=True, encoding="utf-8", env=env,
    )

    assert result.returncode == 0
    assert "⚠️ Conflict markers in Notes/broken.md" in result.stderr


def test_stop_counts_changes_another_git_process_committed_first(machines, capsys, monkeypatch):
    """obsidian-git commits what Stop just staged, between Stop's staged-check
    and its own commit: the changes are committed, so Stop says nothing."""
    from erudition import git_utils

    a, _, remote = machines
    _write(a, "Notes/mine.md", "made on a\n")
    real = git_utils.run_git

    def racing(repo, *args, **kwargs):
        if args[:1] == ("commit",):
            git(a, "commit", "-q", "-m", "obsidian-git")
        return real(repo, *args, **kwargs)

    monkeypatch.setattr(git_utils, "run_git", racing)
    exit_code, _, err = _run(capsys, "stop")

    assert exit_code == 0
    assert "failed" not in err, err
    assert _log(remote, "main")[0] == "obsidian-git"


def test_stop_retries_past_a_briefly_held_ref_lock(machines, capsys):
    a, _, remote = machines
    _write(a, "Notes/mine.md", "made on a\n")
    lock = a / ".git" / "refs" / "heads" / "main.lock"
    lock.write_text("", encoding="utf-8")  # another git process updating main
    timer = threading.Timer(0.8, lock.unlink)
    timer.start()
    try:
        exit_code, _, err = _run(capsys, "stop")
    finally:
        timer.join()

    assert exit_code == 0
    assert "failed" not in err, err
    assert _log(remote, "main")[0].startswith("erudition: stop ")


def test_stop_does_not_rerun_a_commit_a_hook_rejected(machines, capsys):
    """Only a commit another git process got in ahead of is retried; a
    pre-commit hook's rejection is reported after one run."""
    a, _, _ = machines
    hook = a / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho run >> .git/hook-runs\necho 'rejected by hook' >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    _write(a, "Notes/mine.md", "made on a\n")

    exit_code, payload, err = _run(capsys, "stop")

    assert exit_code == 0 and "git commit failed: rejected by hook" in payload["systemMessage"]
    assert "git commit failed: rejected by hook" in err
    assert (a / ".git" / "hook-runs").read_text(encoding="utf-8").count("run") == 1


def test_session_start_counts_the_commits_it_pulled(machines, capsys):
    a, b, _ = machines
    _push_change_from(b, "Notes/one.md", "1\n", "one")
    _push_change_from(b, "Notes/two.md", "2\n", "two")

    _, payload, _ = _run(capsys, "session-start")

    assert "Pulled 2 commits" in _context(payload)


def test_a_pull_that_fails_without_starting_a_merge_is_reported(machines, capsys):
    """An untracked file the pull would overwrite stops git before any merge."""
    a, b, _ = machines
    _push_change_from(b, "Notes/new.md", "made on b\n")
    _write(a, "Notes/new.md", "untracked on a\n")

    _, payload, _ = _run(capsys, "session-start")

    assert _context(payload) == ("Checkpoint.\n\n⚠️ git pull failed: error: The following untracked working tree "
                                 "files would be overwritten by merge:\n")
    assert (a / "Notes" / "new.md").read_text(encoding="utf-8") == "untracked on a\n"
