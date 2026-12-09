"""Unit tests for erudition/hooks.py — the Claude Code hook payload builders
and CLI dispatcher.
"""

import json
import sys

from erudition import hooks


# ---------------------------------------------------------------------------
# session_start_payload
# ---------------------------------------------------------------------------


def test_session_start_payload_reads_configured_note(tmp_path):
    (tmp_path / "Memory").mkdir()
    (tmp_path / "Memory" / "CURRENT.md").write_text("Where we left off.\n", encoding="utf-8")

    payload = hooks.session_start_payload(tmp_path, "Memory/CURRENT.md")

    assert payload["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert payload["hookSpecificOutput"]["additionalContext"] == "Where we left off.\n"


def test_session_start_payload_missing_note_returns_empty(tmp_path):
    payload = hooks.session_start_payload(tmp_path, "Memory/CURRENT.md")
    assert payload == {}


# ---------------------------------------------------------------------------
# stop_payload
# ---------------------------------------------------------------------------


def test_stop_payload_calls_sync_memory():
    calls = []
    payload = hooks.stop_payload(lambda: calls.append(1) or (True, "Synced 1 file(s)."))
    assert calls == [1]
    assert payload == {}


def test_stop_payload_swallows_sync_memory_errors_but_reports_them(capsys):
    def _broken():
        raise RuntimeError("sync_memory blew up")

    payload = hooks.stop_payload(_broken)  # must not raise
    assert payload == {}
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "sync_memory blew up" in captured.err


def test_stop_payload_prints_a_warning_to_stderr_when_sync_reports_a_problem(capsys):
    payload = hooks.stop_payload(lambda: (False, "sync_memory is not configured."))

    assert payload == {}
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "sync_memory is not configured" in captured.err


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
    reload_server, capsys, tmp_path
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
    assert json.loads(captured.out) == {}
    assert "sync refused" in captured.err
    assert (local_mem / "keep.md").read_text(encoding="utf-8") == "still here"


def test_run_hook_cli_unknown_subcommand_returns_empty_payload(reload_server, capsys):
    reload_server()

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


def test_the_memory_mirror_refuses_a_v6_accounts_config_folder(tmp_path, monkeypatch):
    """After `access migrate` the manifest has no [scopes]: the work
    account's folder comes from [accounts] and the approved lock."""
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
    config = types.SimpleNamespace(vault_path=vault, manifest_path=None)
    refusal = hooks._mirror_refusal(config, home / ".claude-acme/.claude/projects/x/memory")
    assert refusal and "acme" in refusal
    assert hooks._mirror_refusal(config, home / ".claude/projects/x/memory") is None
