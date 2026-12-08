"""The README's "Scopes" section, run (v5 ticket 08): its manifest block is
what `erudition scope add` writes, and every `$ ` command in its console
blocks runs in a temp vault, in order, with the output it shows."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

FAKE_CLAUDE = textwrap.dedent(
    """
    import json, os, sys
    args = sys.argv[1:]
    home = os.environ.get("USERPROFILE") if os.name == "nt" else os.environ["HOME"]
    folder = os.environ.get("CLAUDE_CONFIG_DIR") or home
    path = os.path.join(folder, ".claude.json")
    if args[:2] == ["auth", "status"]:
        print(json.dumps({"loggedIn": False}))
        sys.exit(0)
    data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    servers = data.setdefault("mcpServers", {})
    if args[:4] == ["mcp", "add", "-s", "user"]:
        name, rest, env = args[4], args[5:], {}
        while rest[0] == "-e":
            key, _, value = rest[1].partition("=")
            env[key] = value
            rest = rest[2:]
        servers[name] = {"type": "stdio", "command": rest[1], "args": rest[2:], "env": env}
    elif args[:4] == ["mcp", "remove", "-s", "user"]:
        servers.pop(args[4], None)
    os.makedirs(folder, exist_ok=True)
    json.dump(data, open(path, "w", encoding="utf-8"))
    """
)


def _section() -> str:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    start = text.index("\n## Scopes\n")
    return text[start:text.index("\n## ", start + 1)]


def _blocks(lang: str) -> list[str]:
    return re.findall(rf"```{lang}\n(.*?)```", _section(), flags=re.DOTALL)


def _console_steps() -> list[tuple[str, list[str]]]:
    """(command, the output lines shown after it) for every `$ ` line."""
    steps: list[tuple[str, list[str]]] = []
    for block in _blocks("console"):
        for line in block.splitlines():
            if line.startswith("$ "):
                steps.append((line[2:], []))
            elif line.strip():
                steps[-1][1].append(line)
    return steps


def test_the_section_has_its_examples():
    assert len(_blocks("toml")) == 1
    commands = [command for command, _ in _console_steps()]
    assert commands == [
        "erudition scope add Acme",
        "erudition bootstrap --scope acme",
        "erudition scope show acme",
        "erudition doctor --scope acme",
        "erudition scope export acme --out ~/acme-export",
    ]


@pytest.fixture
def vault(tmp_path, monkeypatch):
    manifest = _blocks("toml")[0]
    defaults = manifest[: manifest.index("[scopes.acme]")]
    vault = tmp_path / "my-vault"
    files = {
        "System/machines.toml": (
            '[notes]\ninterface = "System/note-interface.toml"\n\n'
            '[bootstrap]\nskills_dir = "System/Claude/skills"\n\n' + defaults
        ),
        "System/note-interface.toml": (
            '[folders]\nprojects = "01-Projects"\ndaily = "Daily/{yyyy}-{mm}-{dd}.md"\n'
            'daily_template = "Templates/Daily.md"\n'
        ),
        "System/Claude/CLAUDE.scope.md": "# Work for {Scope}\n{notes}\n",
        "System/Claude/skills/tdd/SKILL.md": "tdd\n",
        "System/Claude/skills/ticket/SKILL.md": "ticket\n",
        "Templates/Daily.md": "---\ntype: daily\n---\n\n## Log\n",
        "Templates/Project.md": "---\ntype: project\nstatus: building\n---\n\n# {{title}}\n",
        "Memory/writing.md": "Write plainly.\n",
    }
    for rel, text in files.items():
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text(text, encoding="utf-8")
    home, bin_dir = tmp_path / "home", tmp_path / "bin"
    bin_dir.mkdir()
    user_config = home / ".config" / "erudition" / "erudition.toml"
    user_config.parent.mkdir(parents=True)
    user_config.write_text(f"vault_path = '{vault.as_posix()}'\n", encoding="utf-8")
    (bin_dir / "fake_claude.py").write_text(FAKE_CLAUDE, encoding="utf-8")
    if os.name == "nt":
        (bin_dir / "claude.cmd").write_text(f'@"{sys.executable}" "{bin_dir / "fake_claude.py"}" %*\n', encoding="utf-8")
    else:
        (bin_dir / "claude").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{bin_dir / "fake_claude.py"}" "$@"\n')
        (bin_dir / "claude").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ERUDITION_", "CLAUDE_"))}
    env.update(HOME=str(home), USERPROFILE=str(home), PYTHONIOENCODING="utf-8", ERUDITION_HOST="my-laptop",
               PATH=str(bin_dir) + os.pathsep + os.environ["PATH"])
    return vault, home, env


@pytest.mark.xfail(strict=True, reason="v6/05 makes `scope` an alias of `access`; v6/08 rewrites this README section")
def test_every_scopes_command_runs_as_shown(vault):
    vault, home, env = vault
    for command, shown in _console_steps():
        args = [str(home) + a[1:] if a.startswith("~/") else a for a in command.split()[1:]]
        result = subprocess.run(
            [sys.executable, "-m", "erudition", *args], cwd=vault, env=env, input="",
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        assert result.returncode == 0, f"{command}\n{result.stdout}\n{result.stderr}"
        for line in shown:
            assert line in result.stdout.splitlines(), f"{command}: {line!r} not in\n{result.stdout}"
        if command == "erudition scope add Acme":
            written = tomllib.loads((vault / "System/machines.toml").read_text(encoding="utf-8"))
            assert written["scopes"]["acme"] == tomllib.loads(_blocks("toml")[0])["scopes"]["acme"]
    assert (home / ".claude-acme/.claude/CLAUDE.md").read_text(encoding="utf-8").startswith("# Work for Acme")
    assert (home / "acme-export/README.md").is_file()
