"""Doctor's `summarizer` check (v10 ticket 01): when `[automation]` is on and
the summarizer is `claude`, the installed CLI's `--help` must list every long
option the summarizer passes. A missing option the default passes fails;
any other only warns, because the CLI hides some real options from `--help`.

The fake `claude` prints a help text trimmed from the real Claude Code
2.1.339 `--help`, with its layout kept: entries at two spaces, `-x, --long`
and `--a, --b` alias entries, description lines at 40 spaces (one of which
starts with `--tools`, as real ones start with `--print`), and a description
wrapped at six spaces. A pass shows how
doctor reads that layout, not that a future CLI keeps it.
"""

from __future__ import annotations

import json
import sys
import textwrap

import pytest

from erudition import doctor
from test_bootstrap import setup  # noqa: F401  (a fixture healthy uses)
from test_doctor import FAKE_CLAUDE, _append_manifest, _doctor, _line, healthy  # noqa: F401  (healthy is a fixture)
from test_doctor_json import _bootstrap, _json, scoped  # noqa: F401  (scoped is a fixture)

HELP = """\
Usage: claude [options] [command] [prompt]

Claude Code - starts an interactive session by default, use -p/--print for
non-interactive output

Arguments:
  prompt                                Your prompt

Options:
  --allowedTools, --allowed-tools <tools...>
      Comma or space-separated list of tool names to allow (e.g. "Bash(git *)
      Edit")
  -h, --help                            Display help for command
  --model <model>                       Model for the current session. Use an
                                        alias for the latest model (e.g.
                                        'fable', 'opus', or 'sonnet') or a
                                        model's full name.
  -n, --name <name>                     Set a display name for this session
  --no-session-persistence              Don't save sessions to disk; they can't
                                        be resumed (only works with --print)
  -p, --print                           Print response and exit (useful for
                                        pipes).
  --restricted                          Restricted mode: removes the built-in
                                        tools that run commands or code (Bash,
                                        PowerShell and the other code-running
                                        tools) and WebFetch unless
                                        --tools names them
  --safe-mode                           Start with all customizations
                                        (CLAUDE.md, skills, installed plugins,
                                        hooks, MCP servers) disabled
  --tools <tools...>                    Built-in tools to make available: "" for
                                        none, "default" for the default set, or
                                        tool names (e.g. "Bash,Edit,Read")
  -v, --version                         Output the version number
"""

SAFE_MODE_ENTRY = """\
  --safe-mode                           Start with all customizations
                                        (CLAUDE.md, skills, installed plugins,
                                        hooks, MCP servers) disabled
"""

TOOLS_ENTRY = """\
  --tools <tools...>                    Built-in tools to make available: "" for
                                        none, "default" for the default set, or
                                        tool names (e.g. "Bash,Edit,Read")
"""

DEFAULT_LINE = "✅ summarizer: claude -p --model haiku --no-session-persistence --safe-mode --tools="

HELP_FAKE = textwrap.dedent(
    """
    import os, sys, time
    if sys.argv[1:] == ["--help"]:
        mode = os.environ.get("FAKE_HELP_MODE", "print")
        if mode == "sleep":
            time.sleep(10)
        if mode == "exit1":
            print("error: something broke", file=sys.stderr)
            sys.exit(1)
        if mode == "print":
            sys.stdout.write(open(os.environ["FAKE_HELP"], encoding="utf-8").read())
        sys.exit(0)
    """
)


@pytest.fixture
def world(healthy, tmp_path, monkeypatch):
    """The healthy machine with automation on (no `summarizer` key, so the
    default) and a `claude` that also answers `--help`."""
    bin_dir = healthy["tmp"] / "bin"
    (bin_dir / "fake_claude.py").write_text(HELP_FAKE + FAKE_CLAUDE, encoding="utf-8")
    help_file = tmp_path / "help.txt"
    help_file.write_text(HELP, encoding="utf-8")
    monkeypatch.setenv("FAKE_HELP", str(help_file))
    healthy["help"] = help_file
    _append_manifest(healthy, "\n[automation]\nenabled = true\n")
    return healthy


def _summarizer(world, text):
    """Set `[automation] summarizer` (a TOML basic string, which JSON's
    quoting matches for these values)."""
    _append_manifest(world, f"summarizer = {json.dumps(text)}\n")


def test_a_claude_that_lists_every_default_option_passes(world, capsys):
    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer") == DEFAULT_LINE
    assert code == 0


def test_the_summarizer_line_comes_right_after_commands(world, capsys):
    _, out = _doctor(world, capsys)

    lines = [line for line in out.splitlines() if not line.startswith("Vault: ")]
    assert lines[0].startswith("✅ commands:") and lines[1] == DEFAULT_LINE


def test_a_claude_without_safe_mode_fails_with_the_update_fix(world, capsys):
    world["help"].write_text(HELP.replace(SAFE_MODE_ENTRY, ""), encoding="utf-8")

    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer") == (
        "❌ summarizer: claude has no --safe-mode (every draft would fall back)"
        " → update Claude Code (claude update), or set [automation] summarizer without them"
    )
    assert code == 1


def test_an_option_named_only_inside_a_description_counts_as_missing(world, capsys):
    world["help"].write_text(HELP.replace(TOOLS_ENTRY, ""), encoding="utf-8")
    assert "\n" + " " * 40 + "--tools names them\n" in world["help"].read_text(encoding="utf-8")

    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer").startswith("❌ summarizer: claude has no --tools (")
    assert code == 1


def test_every_missing_default_option_is_named(world, capsys):
    world["help"].write_text(HELP.replace(SAFE_MODE_ENTRY, "").replace(TOOLS_ENTRY, ""), encoding="utf-8")

    _, out = _doctor(world, capsys)

    assert _line(out, "summarizer").startswith("❌ summarizer: claude has no --safe-mode, --tools (")


def test_an_alias_in_a_two_name_entry_is_found(world, capsys):
    _summarizer(world, "claude -p --model haiku --allowed-tools Read")

    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer") == "✅ summarizer: claude -p --model haiku --allowed-tools Read"
    assert code == 0


def test_another_option_missing_from_help_only_warns(world, capsys):
    _summarizer(world, "claude -p --model haiku --max-turns 1")

    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer") == (
        "⚠️ summarizer: claude --help doesn't list --max-turns"
        " (it may be hidden; a draft falls back if claude rejects it)"
    )
    assert code == 0


@pytest.mark.parametrize(
    ("mode", "reason"),
    [("exit1", "exited 1"), ("empty", "no Options: line"), ("sleep", "timed out")],
)
def test_an_unreadable_help_warns(world, capsys, monkeypatch, mode, reason):
    monkeypatch.setenv("FAKE_HELP_MODE", mode)
    if mode == "sleep":
        monkeypatch.setattr(doctor, "HELP_TIMEOUT_SECONDS", 1)

    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer") == f"⚠️ summarizer: couldn't read claude --help ({reason})"
    assert code == 0


def test_automation_off_records_no_summarizer_check(healthy, capsys):
    _, out = _doctor(healthy, capsys)

    assert "summarizer" not in out


def test_a_custom_summarizer_is_not_checked(world, capsys):
    _summarizer(world, "git --version")

    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer") == "✅ summarizer: custom command, not checked"
    assert code == 0


def test_a_summarizer_not_on_path_fails(world, capsys):
    _summarizer(world, "no-such-summarizer-xyz -p")

    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer") == (
        "❌ summarizer: no-such-summarizer-xyz not found → install Claude Code, or set [automation] summarizer"
    )
    assert code == 1


@pytest.mark.parametrize("text", ["", 'claude "-p'])
def test_an_empty_or_unparsable_summarizer_fails(world, capsys, text):
    _summarizer(world, text)

    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer") == (
        "❌ summarizer: can't parse [automation] summarizer → fix [automation] summarizer"
    )
    assert code == 1


def test_json_carries_the_summarizer_record(world, capsys):
    world["help"].write_text(HELP.replace(SAFE_MODE_ENTRY, ""), encoding="utf-8")

    code, doc, _ = _json(world, capsys)

    [record] = [r for r in doc["checks"] if r["id"] == "summarizer"]
    assert record == {
        "id": "summarizer",
        "status": "fail",
        "subject": None,
        "detail": "claude has no --safe-mode (every draft would fall back)",
        "fix": "update Claude Code (claude update), or set [automation] summarizer without them",
    }
    assert doc["failed"] is True and code == 1


def test_a_scope_run_records_no_summarizer_check(scoped, capsys):
    _bootstrap(scoped, capsys)
    _append_manifest(scoped, "\n[automation]\nenabled = true\n")

    _, doc, _ = _json(scoped, capsys, "--scope", "acme")

    assert doc["scope"] == "acme"
    assert "summarizer" not in [r["id"] for r in doc["checks"]]


@pytest.mark.skipif(sys.platform == "win32", reason="a file with no #! line fails to start only on POSIX")
def test_a_claude_that_cannot_start_warns_the_summarizer_and_fails_mcp(world, capsys):
    claude = world["tmp"] / "bin" / "claude"
    claude.write_text("not a program\n", encoding="utf-8")  # executable, but exec() refuses it

    code, out = _doctor(world, capsys)

    assert _line(out, "summarizer") == "⚠️ summarizer: couldn't read claude --help (failed to start: OSError)"
    assert _line(out, "mcp") == (f"❌ mcp: claude mcp get failed: [Errno 8] Exec format error: '{claude}'"
                                 " → run claude mcp get erudition by hand")
    assert code == 1
