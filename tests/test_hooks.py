"""Unit tests for erudition/hooks.py — the Claude Code hook payload builders
and CLI dispatcher.
"""

import json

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
    payload = hooks.stop_payload(lambda: calls.append(1) or "Synced 1 file(s).")
    assert calls == [1]
    assert payload == {}


def test_stop_payload_swallows_sync_memory_errors():
    def _broken():
        raise RuntimeError("sync_memory blew up")

    payload = hooks.stop_payload(_broken)  # must not raise
    assert payload == {}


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


def test_run_hook_cli_stop_is_a_noop_when_sync_memory_unconfigured(reload_server, capsys):
    reload_server()  # no ERUDITION_LOCAL_MEMORY_DIR set

    exit_code = hooks.run_hook_cli(["hook", "stop"])

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out) == {}


def test_run_hook_cli_unknown_subcommand_returns_empty_payload(reload_server, capsys):
    reload_server()

    exit_code = hooks.run_hook_cli(["hook", "nonsense"])

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out) == {}
