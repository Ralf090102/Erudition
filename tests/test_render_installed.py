"""Tests for erudition/installed.py: Installed.md."""

import datetime as dt
import json
import os
import shutil
import sys
import time

import pytest

from erudition import hooks, installed
from erudition.bootstrap import _make_link
from erudition.installed import cli_version, render_installed
from erudition.manifest import load_manifest

NOW = dt.datetime(2026, 12, 5, 9, 14)
SECRET = "sk-very-secret-value"


def _write(root, rel, body):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
    return path


def _skill(folder, description_block):
    _write(folder, "SKILL.md", f"---\nname: {folder.name}\n{description_block}\n---\n\nbody\n")


@pytest.fixture
def env(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    home = tmp_path / "home"
    _write(vault, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')
    _write(vault, "System/note-interface.toml", "")
    home.mkdir()
    monkeypatch.setenv("ERUDITION_HOST", "box")
    return vault, home


def _render(vault, home):
    return render_installed(vault, load_manifest(vault), NOW, "box", home)


def _section(text, title):
    body = text.split(f"## {title}\n\n", 1)[1]
    return body.split("\n\n## ", 1)[0]


# --- full fixture -------------------------------------------------------------------


def test_every_section_from_a_fixture_home(env):
    vault, home = env
    _skill(home / ".claude/skills/public-one", 'description: "Does a thing | well"')
    _write(home, ".claude.json", {"mcpServers": {"notes": {"type": "stdio", "command": "uvx", "args": ["notes-mcp", "--vault", "x"]}, "junk": "x"}})
    _write(home, ".claude/plugins/installed_plugins.json", {
        "version": 2,
        "plugins": {"lsp@market": [{"scope": "user", "version": "1.0.0", "installPath": "p"}],
                    "old@market": {"scope": "user", "version": "0.9"}, "odd@market": ["x"]},
    })
    _write(home, ".claude/settings.json", {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "guard"}]}]}})
    _write(vault, ".claude/settings.json", {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "start"}]}]}})

    text = _render(vault, home)

    assert text.startswith("# Installed (rendered 2026-12-05 09:14, box)\n")
    assert "| public-one | public | Does a thing \\| well |" in _section(text, "Skills")
    assert "| notes | `uvx notes-mcp --vault x` |" in _section(text, "MCP servers")
    assert "junk" not in _section(text, "MCP servers")
    assert "| lsp@market | 1.0.0 | user |" in _section(text, "Plugins")
    assert "| old@market | 0.9 | user |" in _section(text, "Plugins")
    assert "| odd@market | – | – |" in _section(text, "Plugins")
    hooks_section = _section(text, "Hooks")
    assert "| PreToolUse | Bash | `guard` | user |" in hooks_section
    assert "| SessionStart | – | `start` | vault |" in hooks_section
    assert _section(text, "CLIs").strip() == "_none found_"


def test_block_scalar_and_long_descriptions(env):
    vault, home = env
    _skill(home / ".claude/skills/folded", "description: >-\n  First line\n  second line\nlicense: x")
    _skill(home / ".claude/skills/long", "description: " + "word " * 60)
    _write(home, ".claude/skills/nofm/SKILL.md", "# No frontmatter\ndescription: in body\n")
    _write(home, ".claude/skills/late/SKILL.md", "---\nname: late\n---\ndescription: after\n")
    _write(home, ".claude/skills/open/SKILL.md", "---\nname: open\n")
    (home / ".claude/skills/bare").mkdir()
    text = _section(_render(vault, home), "Skills")
    assert "| folded | public | First line second line |" in text
    assert "| nofm | public | – |" in text and "| late | public | – |" in text
    assert "| open | public | – |" in text and "| bare | public | – |" in text
    (long_row,) = [line for line in text.splitlines() if line.startswith("| long |")]
    assert long_row.endswith("… |") and len(long_row) < 160


# --- secrets ------------------------------------------------------------------------


def test_mcp_env_and_headers_never_appear(env):
    vault, home = env
    _write(home, ".claude.json", {"mcpServers": {
        "local": {"type": "stdio", "command": "srv", "args": [], "env": {"API_KEY": SECRET}},
        "remote": {"type": "http", "url": f"https://user:{SECRET}@mcp.example.com/v1?token={SECRET}#{SECRET}",
                   "headers": {"Authorization": f"Bearer {SECRET}"}},
        "bad-url": {"type": "http", "url": f"https://[{SECRET}/v1?token={SECRET}"},
        "bare": {"type": "stdio"},
    }})
    text = _render(vault, home)
    assert SECRET not in text
    section = _section(text, "MCP servers")
    assert "| local | `srv` |" in section
    assert "| remote | `http https://mcp.example.com/v1` |" in section
    assert "| bad-url | `http ` |" in section and "| bare | – |" in section


# --- missing / corrupt sources ------------------------------------------------------


def test_empty_home_says_none_found_everywhere(env):
    vault, home = env
    text = _render(vault, home)
    for title in ("Skills", "MCP servers", "Plugins", "Hooks", "CLIs"):
        assert _section(text, title).strip() == "_none found_", title


def test_corrupt_json_says_none_found(env):
    vault, home = env
    _write(home, ".claude.json", "{not json")
    _write(home, ".claude/plugins/installed_plugins.json", "[1, 2]")
    _write(home, ".claude/settings.json", {"hooks": "nonsense"})
    _write(vault, ".claude/settings.json", {"hooks": {"Stop": ["bad", {"hooks": ["bad"]}]}})
    text = _render(vault, home)
    for title in ("MCP servers", "Plugins", "Hooks"):
        assert _section(text, title).strip() == "_none found_", title


# --- skill sources ------------------------------------------------------------------


def test_vault_public_and_broken_skills(env, tmp_path):
    vault, home = env
    skills = home / ".claude/skills"
    _skill(vault / "System/skills/mine", "description: Vault skill")
    _skill(skills / "theirs", "description: Public skill")
    gone = tmp_path / "gone"
    _skill(gone, "description: x")
    skills.mkdir(parents=True, exist_ok=True)
    _make_link(skills / "mine", vault / "System/skills/mine")
    _make_link(skills / "dangling", gone)
    shutil.rmtree(gone)
    _skill(skills / ".hidden", "description: Hidden")
    _write(skills, "notes.txt", "not a skill")

    section = _section(_render(vault, home), "Skills")

    assert "| mine | vault | Vault skill |" in section
    assert "| theirs | public | Public skill |" in section
    (broken,) = [line for line in section.splitlines() if line.startswith("| dangling |")]
    assert "| broken |" in broken and "missing" in broken
    assert ".hidden" not in section and "notes.txt" not in section


# --- CLIs ---------------------------------------------------------------------------


def _fake_cli(bin_dir, name, python_code):
    bin_dir.mkdir(exist_ok=True)
    if os.name == "nt":
        path = bin_dir / f"{name}.cmd"
        path.write_text(f'@"{sys.executable}" -c "{python_code}"\r\n', encoding="utf-8")
    else:
        path = bin_dir / name
        path.write_text(f"#!/bin/sh\nexec '{sys.executable}' -c \"{python_code}\"\n", encoding="utf-8")
        path.chmod(0o755)
    return path


def test_cli_versions(env, tmp_path, monkeypatch):
    vault, home = env
    bin_dir = tmp_path / "bin"
    _fake_cli(bin_dir, "goodcli", "print(); print('goodcli 1.2.3'); print('more')")
    bad = bin_dir / ("badcli.exe" if os.name == "nt" else "badcli")
    bad.write_bytes(b"not a program\n")
    bad.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    _write(vault, "System/machines.toml",
           '[notes]\ninterface = "System/note-interface.toml"\n\n'
           '[checks.commands]\ngoodcli = "x"\nnosuchcli-zz = "y"\nbadcli = "z"\n')
    section = _section(_render(vault, home), "CLIs")
    assert "| goodcli | goodcli 1.2.3 |" in section
    assert "| nosuchcli-zz | missing |" in section
    assert "| badcli | failed (" in section


def test_a_hanging_version_is_cut_at_the_timeout(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    pid_file = tmp_path / "pid"
    _fake_cli(bin_dir, "hangcli", f"import os, time; open(r'{pid_file}', 'w').write(str(os.getpid())); time.sleep(30)")
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    start = time.perf_counter()
    assert cli_version("hangcli") == "timed out"
    assert time.perf_counter() - start < installed.VERSION_TIMEOUT + 2
    if os.name != "nt":  # a Windows .cmd shim's python grandchild outlives the shim's kill
        with pytest.raises(ProcessLookupError):
            os.kill(int(pid_file.read_text()), 0)


# --- SessionStart -------------------------------------------------------------------


@pytest.fixture
def hook_env(env, tmp_path, monkeypatch):
    vault, home = env
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERUDITION_LOCAL_MEMORY_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    _skill(home / ".claude/skills/public-one", "description: Hi")
    return vault


def _hook(capsys, name):
    assert hooks.run_hook_cli(["hook", name], stdin_text="") == 0
    captured = capsys.readouterr()
    return json.loads(captured.out), captured.err


def test_session_start_writes_installed(hook_env, capsys):
    _hook(capsys, "session-start")
    text = (hook_env / "System/Installed.md").read_text(encoding="utf-8")
    assert text.startswith("# Installed (rendered ") and "| public-one | public | Hi |" in text


def test_stop_does_not_render_installed(hook_env, capsys, monkeypatch):
    monkeypatch.setattr(installed, "write_installed", lambda *a, **k: pytest.fail("rendered at Stop"))
    _hook(capsys, "stop")


def test_session_start_installed_failure_warns(hook_env, capsys, monkeypatch):
    monkeypatch.setattr(installed, "render_installed", lambda *a, **k: 1 / 0)
    payload, _ = _hook(capsys, "session-start")
    context = payload["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("# Current (rendered ")
    assert "⚠️ System/Installed.md render failed (division by zero)." in context
