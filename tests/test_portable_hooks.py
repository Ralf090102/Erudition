"""End-to-end tests for `erudition hook session-start|stop` as Claude Code runs
them: no env block, the vault taken from $CLAUDE_PROJECT_DIR, hook JSON on stdin.
"""

import json
import os
import subprocess
import sys
from pathlib import PurePosixPath, PureWindowsPath

import pytest

from erudition import hooks
from erudition.memory_sync import claude_project_slug
from test_doctor import went_back_to

_ENV_VARS = (
    "ERUDITION_VAULT_PATH",
    "ERUDITION_CONFIG",
    "ERUDITION_AUTO_COMMIT",
    "ERUDITION_MEMORY_FOLDER",
    "ERUDITION_LOCAL_MEMORY_DIR",
    "ERUDITION_SESSION_START_NOTE",
    "ERUDITION_HOST",
    "CLAUDE_PROJECT_DIR",
)


@pytest.fixture
def vault(tmp_path, monkeypatch):
    """A vault opened as a Claude Code project: only CLAUDE_PROJECT_DIR is set,
    home is a throwaway folder, and cwd is outside the vault.
    """
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    (vault / "Memory").mkdir()
    (vault / "Memory" / "CURRENT.md").write_text("Checkpoint.\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    return vault


def _run(capsys, subcommand, stdin=""):
    exit_code = hooks.run_hook_cli(["hook", subcommand], stdin_text=stdin)
    captured = capsys.readouterr()
    return exit_code, json.loads(captured.out), captured.err


def _context(payload):
    return payload["hookSpecificOutput"]["additionalContext"]


def test_session_start_reads_the_vault_from_the_project_dir(vault, capsys):
    exit_code, payload, _ = _run(capsys, "session-start")

    assert exit_code == 0
    assert _context(payload) == "Checkpoint.\n"


def _write_manifest(vault, body):
    (vault / "System").mkdir(exist_ok=True)
    (vault / "System" / "machines.toml").write_text(body, encoding="utf-8")


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_session_start_warns_when_the_installed_version_is_below_the_pin(
    vault, capsys, monkeypatch, platform
):
    monkeypatch.setattr("erudition.__version__", "0.2.0")
    monkeypatch.setattr("sys.platform", platform)
    _write_manifest(vault, 'erudition_version = "0.3.0"\n')

    _, payload, _ = _run(capsys, "session-start")

    assert _context(payload).startswith("Checkpoint.\n")
    assert (
        "Erudition 0.2.0 is installed but this vault pins 0.3.0: "
        "run erudition upgrade\n"
    ) in _context(payload) + "\n"


@pytest.mark.parametrize(("pin", "said"), [
    ("0.23.0", "↷ Erudition 0.23.0 is held back on this machine; 0.22.0 is in use"),
    ("0.23.1", "⚠️ Erudition 0.23.1 is ready and 0.22.0 is installed: click Install on Erudition's page, or run erudition upgrade."),
])
def test_session_start_doesnt_ask_for_a_version_that_was_gone_back_from(vault, tmp_path, capsys, monkeypatch, pin, said):
    went_back_to(tmp_path, "0.22.0", "0.23.0", monkeypatch)
    _write_manifest(vault, f'erudition_version = "{pin}"\n')

    _, payload, _ = _run(capsys, "session-start")

    assert _context(payload).splitlines() == ["Checkpoint.", "", said]


@pytest.mark.parametrize("installed", ["0.3.0", "0.4.0"])
def test_session_start_says_nothing_of_a_version_at_or_above_the_pin(vault, capsys, monkeypatch, installed):
    monkeypatch.setattr("erudition.__version__", installed)
    _write_manifest(vault, 'erudition_version = "0.3.0"\n')

    _, payload, _ = _run(capsys, "session-start")

    assert _context(payload) == "Checkpoint.\n"


def test_session_start_warns_about_a_host_the_manifest_does_not_know(vault, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "Stranger")
    _write_manifest(vault, "[hosts.workpc]\nprojects_root = '/code'\n")

    _, payload, _ = _run(capsys, "session-start")

    assert (
        "Host stranger is not in System/machines.toml: run erudition bootstrap"
        in _context(payload)
    )


def test_session_start_is_quiet_for_a_known_host(vault, capsys, monkeypatch):
    from erudition import doctor

    monkeypatch.setenv("ERUDITION_HOST", "WorkPC")
    _write_manifest(vault, "[hosts.workpc]\nprojects_root = '/code'\n")
    report = doctor.Report(vault, False, echo=False)
    report.ok("vault", "fine")
    doctor.write_cache(vault, "personal", doctor.document(report, None, vault))

    _, payload, _ = _run(capsys, "session-start")

    assert _context(payload) == "Checkpoint.\n"


def test_session_start_points_at_doctor_when_a_known_host_has_no_result(vault, capsys, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "WorkPC")
    _write_manifest(vault, "[hosts.workpc]\nprojects_root = '/code'\n")

    _, payload, _ = _run(capsys, "session-start")

    assert _context(payload) == "Checkpoint.\n\ndoctor: no result on this host yet → run erudition doctor\n"


def _stop_input(transcript_path):
    return json.dumps({"session_id": "s1", "transcript_path": str(transcript_path)})


def test_stop_mirrors_memory_next_to_the_transcript(vault, capsys, tmp_path):
    project_folder = tmp_path / "home" / ".claude" / "projects" / "some-project"
    project_folder.mkdir(parents=True)

    exit_code, payload, _ = _run(capsys, "stop", _stop_input(project_folder / "s1.jsonl"))

    assert (exit_code, payload) == (0, {})
    mirrored = project_folder / "memory" / "CURRENT.md"
    assert mirrored.read_text(encoding="utf-8") == "Checkpoint.\n"


def test_configured_local_memory_dir_beats_the_transcript(vault, capsys, tmp_path, monkeypatch):
    configured = tmp_path / "configured-mem"
    monkeypatch.setenv("ERUDITION_LOCAL_MEMORY_DIR", str(configured))
    project_folder = tmp_path / "transcripts"
    project_folder.mkdir()

    _run(capsys, "stop", _stop_input(project_folder / "s1.jsonl"))

    assert (configured / "CURRENT.md").exists()
    assert not (project_folder / "memory").exists()


def test_without_a_transcript_stop_uses_the_project_slug_folder(vault, capsys, tmp_path):
    _run(capsys, "stop", "")

    slug_folder = tmp_path / "home" / ".claude" / "projects" / claude_project_slug(vault)
    assert (slug_folder / "memory" / "CURRENT.md").read_text(encoding="utf-8") == "Checkpoint.\n"


def test_claude_project_slug_matches_claude_codes_folder_names():
    assert claude_project_slug(PureWindowsPath(r"D:\GitHub\Eru")) == "D--GitHub-Eru"
    assert claude_project_slug(PurePosixPath("/Users/me/my_vault")) == "-Users-me-my-vault"


@pytest.mark.parametrize("garbage", ["not json", "[1, 2]", '{"transcript_path": 42}'])
def test_stop_survives_garbage_stdin(vault, capsys, garbage):
    exit_code, payload, _ = _run(capsys, "stop", garbage)

    assert exit_code == 0
    if "42" in garbage:
        assert payload["systemMessage"].startswith("memory sync failed: ")
    else:
        assert payload == {}


def test_stop_fails_open_on_a_bad_vault(vault, capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / "no-such-vault"))

    exit_code, payload, err = _run(capsys, "stop", "")

    assert exit_code == 0
    assert payload["systemMessage"].startswith("erudition hook stop failed: ")
    assert payload["systemMessage"] in err.splitlines()


def test_session_start_warns_instead_of_failing_on_a_broken_manifest(vault, capsys):
    _write_manifest(vault, "erudition_version = \n")

    exit_code, payload, _ = _run(capsys, "session-start")

    assert exit_code == 0
    assert _context(payload).startswith("Checkpoint.\n")
    assert "machines.toml" in _context(payload)
    assert "\n⚠️ digest skipped: " in _context(payload)


def test_the_erudition_command_runs_hooks_without_any_erudition_env(vault, tmp_path):
    """Through a real process, as Claude Code runs it: importing the MCP
    server (which resolves config at import time) must not happen first.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith("ERUDITION_")}
    env["CLAUDE_PROJECT_DIR"] = str(vault)
    result = subprocess.run(
        [sys.executable, "-m", "erudition", "hook", "session-start"],
        input="",
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path / "elsewhere",
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert _context(json.loads(result.stdout)) == "Checkpoint.\n"


def test_session_start_says_nothing_without_a_pin(vault, capsys):
    _write_manifest(vault, "[git_sync]\nenabled = false\n")

    _, payload, _ = _run(capsys, "session-start")

    assert _context(payload) == "Checkpoint.\n"
