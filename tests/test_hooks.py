"""Unit tests for erudition/hooks.py — the Claude Code hook payload builders
and CLI dispatcher.
"""

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from erudition import hook_digest, hook_start, hook_stop, hooks


# ---------------------------------------------------------------------------
# session_start_payload
# ---------------------------------------------------------------------------


def test_session_start_payload_reads_configured_note(tmp_path):
    (tmp_path / "Memory").mkdir()
    (tmp_path / "Memory" / "CURRENT.md").write_text("Where we left off.\n", encoding="utf-8")

    payload = hook_start.session_start_payload(tmp_path, "Memory/CURRENT.md")

    assert payload["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert payload["hookSpecificOutput"]["additionalContext"] == "Where we left off.\n"
    (tmp_path / "Memory" / "CURRENT.md").write_text("Where we left off.", encoding="utf-8")
    payload = hook_start.session_start_payload(tmp_path, "Memory/CURRENT.md", ["status line"])
    assert payload["hookSpecificOutput"]["additionalContext"] == "Where we left off.\n\nstatus line\n"


def test_session_start_payload_missing_note_returns_empty(tmp_path):
    payload = hook_start.session_start_payload(tmp_path, "Memory/CURRENT.md")
    assert payload == {}


# ---------------------------------------------------------------------------
# stop_payload
# ---------------------------------------------------------------------------


def _stop_with_sync(reload_server, monkeypatch, capsys, sync_memory_fn):
    """A personal Stop whose memory sync is `sync_memory_fn` (the seam `stop_payload` took as an argument)."""
    reload_server()
    monkeypatch.setattr(hook_stop, "_sync_vault_memory", lambda config, transcript_path: sync_memory_fn())
    assert hooks.run_hook_cli(["hook", "stop"], stdin_text="") == 0
    captured = capsys.readouterr()
    return json.loads(captured.out), captured.err


def test_stop_payload_calls_sync_memory(reload_server, monkeypatch, capsys):
    calls = []
    payload, _ = _stop_with_sync(reload_server, monkeypatch, capsys, lambda: calls.append(1) or (True, "Synced 1 file(s)."))
    assert calls == [1]
    assert payload == {}


def test_stop_payload_swallows_sync_memory_errors_but_reports_them(reload_server, monkeypatch, capsys):
    def _broken():
        raise RuntimeError("sync_memory blew up")

    payload, err = _stop_with_sync(reload_server, monkeypatch, capsys, _broken)  # must not raise
    assert payload == {"systemMessage": "memory sync failed: sync_memory blew up"}
    assert "memory sync failed: sync_memory blew up" in err.splitlines()


def test_stop_payload_prints_a_warning_to_stderr_when_sync_reports_a_problem(reload_server, monkeypatch, capsys):
    payload, err = _stop_with_sync(reload_server, monkeypatch, capsys, lambda: (False, "sync_memory is not configured."))

    assert payload == {"systemMessage": "sync_memory is not configured."}
    assert "sync_memory is not configured." in err.splitlines()


# ---------------------------------------------------------------------------
# run_hook_cli
# ---------------------------------------------------------------------------


def test_run_hook_cli_session_start_prints_context(reload_server, vault_path, capsys):
    (vault_path / "Memory").mkdir()
    (vault_path / "Memory" / "CURRENT.md").write_text("Checkpoint.\n", encoding="utf-8")
    reload_server()

    exit_code = hooks.run_hook_cli(["hook", "session-start"])

    assert exit_code == 0
    output = json.loads(capsys.readouterr().out)
    assert output["hookSpecificOutput"]["additionalContext"] == "Checkpoint.\n"


def test_run_hook_cli_stop_refuses_when_the_vault_has_no_memory_folder(
    reload_server, vault_path, capsys, tmp_path
):
    # v1 (ticket 02) replaced "not configured" with a destination fallback, so
    # the remaining Stop failure worth surfacing is a missing source folder.
    local_mem = tmp_path / "local-mem"
    local_mem.mkdir()
    (local_mem / "keep.md").write_text("still here", encoding="utf-8")
    reload_server(ERUDITION_LOCAL_MEMORY_DIR=str(local_mem))

    exit_code = hooks.run_hook_cli(["hook", "stop"], stdin_text="")

    captured = capsys.readouterr()
    assert exit_code == 0
    assert json.loads(captured.out) == {"systemMessage": f"sync refused: {vault_path / 'Memory'} missing"}
    assert "sync refused" in captured.err
    assert (local_mem / "keep.md").read_text(encoding="utf-8") == "still here"


def test_run_hook_cli_unknown_subcommand_returns_empty_payload(reload_server, capsys, monkeypatch):
    reload_server()

    class Terminal:
        """A hook run by hand from a terminal: reading it would wait for typing."""

        def isatty(self):
            return True

        def read(self):
            raise AssertionError("read a terminal")

    monkeypatch.setattr(sys, "stdin", Terminal())

    exit_code = hooks.run_hook_cli(["hook", "nonsense"])

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out) == {}


def test_run_hook_cli_survives_a_broken_vault_config(monkeypatch, tmp_path, capsys):
    # erudition.server resolves its config at import time and raises
    # SystemExit if that fails — a plain `from erudition import server`
    # would just return whatever's already cached from an earlier test,
    # since `from package import submodule` is satisfied by a cached
    # attribute on the already-imported `erudition` package object without
    # re-importing, even after evicting sys.modules["erudition.server"]
    # alone. Both the sys.modules entry and the package attribute have to be
    # cleared to force load_config() to actually re-run against this broken
    # config.
    import erudition

    for name in (
        "ERUDITION_VAULT_PATH",
        "ERUDITION_CONFIG",
        "ERUDITION_AUTO_COMMIT",
        "ERUDITION_MEMORY_FOLDER",
        "ERUDITION_LOCAL_MEMORY_DIR",
        "ERUDITION_SESSION_START_NOTE",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(tmp_path / "does-not-exist"))
    monkeypatch.delitem(sys.modules, "erudition.server", raising=False)
    monkeypatch.delattr(erudition, "server", raising=False)

    exit_code = hooks.run_hook_cli(["hook", "session-start"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert json.loads(captured.out) == {}
    assert "failed" in captured.err
    # No cleanup needed: every other test imports erudition.server via the
    # reload_server/server fixtures, which set a valid ERUDITION_VAULT_PATH
    # and (re)import it fresh regardless of whether it's already cached.


def test_the_memory_mirror_refuses_a_v6_accounts_config_folder(tmp_path, monkeypatch, capsys):
    """The work account's folder comes from [accounts] and the approved lock,
    the lock alone when the manifest doesn't parse."""
    import types

    from erudition.access import write_lock
    from erudition.manifest import load_manifest

    home, vault = tmp_path / "home", tmp_path / "vault"
    (vault / "System").mkdir(parents=True)
    (vault / "System/machines.toml").write_text(
        '[access]\nschema = 2\n\n[accounts.acme]\nconfig_dir = "~/.claude-acme/.claude"\n'
        'grants = [{ zone = "professional/acme", allow = ["read"] }]\n\n'
        '[zones."professional/acme"]\nnotes = ["01-Projects/Acme"]\n', encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    write_lock(vault, load_manifest(vault).access)
    config = types.SimpleNamespace(vault_path=vault, manifest_path="System/machines.toml")
    refusal = hook_stop._mirror_refusal(config, home / ".claude-acme/.claude/projects/x/memory")
    assert refusal and "acme" in refusal
    assert hook_stop._mirror_refusal(config, home / ".claude/projects/x/memory") is None
    (vault / "System/machines.toml").write_text("[access\n", encoding="utf-8")
    refusal = hook_stop._mirror_refusal(config, home / ".claude-acme/.claude/projects/x/memory")
    assert refusal and "account acme" in refusal
    assert capsys.readouterr().err.startswith("scope config folders unknown: ")


# ---------------------------------------------------------------------------
# v11/03 fallback fixes 5 and 9
# ---------------------------------------------------------------------------


def test_session_start_payload_reports_a_note_it_cannot_read(tmp_path):
    """Fix 9: a note that exists and can't be read (here: a folder) is named; the other lines still go out."""
    note = tmp_path / "Memory" / "CURRENT.md"
    note.mkdir(parents=True)

    payload = hook_start.session_start_payload(tmp_path, "Memory/CURRENT.md", ["status line"])

    context = payload["hookSpecificOutput"]["additionalContext"]
    assert context.startswith(f"\nstatus line\n⚠️ {note}: ")
    alone = hook_start.session_start_payload(tmp_path, "Memory/CURRENT.md")["hookSpecificOutput"]["additionalContext"]
    assert alone.startswith(f"\n⚠️ {note}: ")


def test_session_start_payload_under_a_file_is_a_missing_note(tmp_path):
    (tmp_path / "Memory").write_text("a file where the folder should be", encoding="utf-8")

    assert hook_start.session_start_payload(tmp_path, "Memory/CURRENT.md") == {}


def test_the_memory_mirror_is_refused_when_no_account_folder_can_be_read(tmp_path, monkeypatch):
    """Fix 5: a manifest that doesn't parse and no approved lock leave no folder list to judge by."""
    import types

    home, vault = tmp_path / "home", tmp_path / "vault"
    (vault / "System").mkdir(parents=True)
    (vault / "System/machines.toml").write_text("[access\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    config = types.SimpleNamespace(vault_path=vault, manifest_path="System/machines.toml")

    refusal = hook_stop._mirror_refusal(config, home / ".claude/projects/x/memory")

    assert refusal is not None
    assert refusal.startswith("sync refused: can't tell which Claude config folders belong to other accounts (")
    assert "machines.toml" in refusal


def test_the_memory_mirror_check_does_not_swallow_an_unexpected_error(tmp_path, monkeypatch):
    """Fix 5: only a manifest error is the manifest's; anything else reaches the Stop's own failure line."""
    import types

    import pytest

    def boom(*args, **kwargs):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr("erudition.vault.load_manifest", boom)
    config = types.SimpleNamespace(vault_path=tmp_path, manifest_path="System/machines.toml")

    with pytest.raises(RuntimeError, match="disk on fire"):
        hook_stop._mirror_refusal(config, tmp_path / "memory")


def _hook_of_a_windows_pipe(tmp_path, hook, hook_input):
    """`erudition hook <hook>` as Windows starts it before Python 3.15: what
    comes through a pipe is taken for cp1252 unless the program says else."""
    env = {**os.environ, "HOME": str(tmp_path), "USERPROFILE": str(tmp_path), "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    return subprocess.run([sys.executable, "-m", "erudition", "hook", hook], capture_output=True, cwd=tmp_path, env=env,
                          input=json.dumps(hook_input, ensure_ascii=False).encode("utf-8"), timeout=120)


def test_a_command_with_a_curly_quote_is_judged_whatever_the_pipes_encoding(tmp_path):
    """The last byte of ” in UTF-8 has no letter in cp1252, so the whole input was unreadable and the command ran."""
    refused = ["git", "push", "--force"]
    result = _hook_of_a_windows_pipe(tmp_path, "git-guard", {
        "tool_name": "Bash", "tool_input": {"command": f"echo “é” && {' '.join(refused)}"}, "cwd": str(tmp_path)})

    assert result.returncode == 2
    assert "echo “é” &&" in result.stderr.decode("utf-8")


INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:session@*", "auto:git"]
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def vault(tmp_path):
    write(tmp_path / "System/note-interface.toml", INTERFACE)
    write(tmp_path / "Templates/Daily.md", "---\ntype: daily\n---\n\n## Log\n-\n\n## Notes\n")
    return tmp_path


def test_session_start_keeps_context_with_a_broken_daily(vault, monkeypatch, capsys):
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERU_AUTOMATION"):
        monkeypatch.delenv(name, raising=False)
    write(vault / "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n[automation]\nenabled = true\n')
    write(vault / "Memory/threads.md", "- a thread\n")
    today = dt.date.today()
    rel = f"Daily/{today:%Y-%m}/{today:%Y-%m-%d}.md"
    (vault / rel).parent.mkdir(parents=True, exist_ok=True)
    (vault / rel).write_bytes(b"## Log (pending)\n- caf\xe9\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, v: None)
    hooks.run_hook_cli(["hook", "session-start"], stdin_text="")
    payload = json.loads(capsys.readouterr().out)
    context = payload["hookSpecificOutput"]["additionalContext"]
    assert f"⚠️ {rel}" in context


@pytest.mark.parametrize("sub", ["session-start", "stop", "session-end"])
def test_session_hooks_do_nothing_in_automation(monkeypatch, capsys, sub):
    monkeypatch.setenv("ERU_AUTOMATION", "1")
    monkeypatch.setattr("erudition.config.load_config", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("config loaded")))
    assert hooks.run_hook_cli(["hook", sub], stdin_text="{}") == 0
    out = capsys.readouterr()
    assert json.loads(out.out) == {} and out.err == ""


def test_guards_stay_on_in_automation(monkeypatch, capsys):
    monkeypatch.setenv("ERU_AUTOMATION", "1")
    stdin = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push --force"}})
    assert hooks.run_hook_cli(["hook", "git-guard"], stdin_text=stdin) == 2
