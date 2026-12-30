"""The README's "Access" section, run (v6 ticket 08; v5 ticket 08 for
"Scopes"): its manifest block loads and matches what `erudition scope add`
writes, and every `$ ` command in its console blocks runs in a temp vault,
in order, with the output it shows."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path

import pytest

pytestmark = pytest.mark.texts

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
    start = text.index("\n## Access\n")
    return text[start:text.index("\n## ", start + 1)]


def _subsections() -> dict[str, str]:
    """The section's `###` subsections by title; the text before the first
    one is keyed "", so a console block there is run too."""
    parts = re.split(r"\n### (.+)\n", _section())
    return {"": parts[0], **{title: body for title, body in zip(parts[1::2], parts[2::2], strict=True)}}


def _blocks(lang: str, text: str | None = None) -> list[str]:
    return re.findall(rf"```{lang}\n(.*?)```", _section() if text is None else text, flags=re.DOTALL)


def _console_steps() -> list[tuple[str, list[str]]]:
    """(command, the output lines shown after it) for every `$ ` line."""
    steps: list[tuple[str, list[str]]] = []
    for body in _subsections().values():
        for block in _blocks("console", body):
            for line in block.splitlines():
                if line.startswith("$ "):
                    steps.append((line[2:], []))
                elif line.strip():
                    steps[-1][1].append(line)
    return steps


def test_the_section_has_its_examples():
    assert len(_blocks("toml")) == 1
    assert [command for command, _ in _console_steps()] == [
        "erudition scope add Acme",
        "erudition access approve --yes",
        "erudition bootstrap --scope acme",
        "erudition access show acme",
        "erudition doctor --scope acme",
        "erudition zone add shared/garden --notes 01-Projects/Garden --repos Garden",
        "erudition zone grant acme shared/garden read,write,log --yes",
        "erudition access approve --yes",
        "erudition access export professional/acme ~/acme-export",
        "erudition access purge acme",
        "erudition access purge acme --apply --yes",
    ]


INTERFACE = (
    '[folders]\nprojects = "01-Projects"\ndaily = "Daily/{yyyy}-{mm}-{dd}.md"\n'
    'daily_template = "Templates/Daily.md"\n'
)


def _world(tmp_path: Path, manifest: str, files: dict[str, str]) -> tuple[Path, Path, dict[str, str]]:
    vault, code = tmp_path / "my-vault", tmp_path / "Code"
    base = {
        "System/machines.toml": manifest.replace("{code}", code.as_posix()),
        "System/note-interface.toml": INTERFACE,
        "Templates/Daily.md": "---\ntype: daily\n---\n\n## Log\n",
        "Templates/Project.md": "---\ntype: project\nstatus: building\n---\n\n# {{title}}\n",
        "Memory/writing.md": "Write plainly.\n",
        **files,
    }
    for rel, text in base.items():
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text(text, encoding="utf-8")
    garden = code / "Garden"
    garden.mkdir(parents=True)
    (garden / "README.md").write_text("# Garden\n\nA planting planner.\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(garden), "init", "-q"], check=True, capture_output=True, timeout=60)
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


FRESH = """\
[notes]
interface = "System/note-interface.toml"

[bootstrap]
skills_dir = "System/Claude/skills"

[hosts.my-laptop]
projects_root = '{code}'
"""

def _run(vault: Path, home: Path, env: dict[str, str], steps: list[tuple[str, list[str]]]) -> None:
    for command, shown in steps:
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
            readme = tomllib.loads(_blocks("toml")[0])
            for key in ("config_dir", "grants"):
                assert written["accounts"]["acme"][key] == readme["accounts"]["acme"][key]
            assert written["zones"]["professional/acme"]["notes"] == readme["zones"]["professional/acme"]["notes"]


def test_every_access_command_runs_as_shown(tmp_path):
    vault, home, env = _world(tmp_path, FRESH, {
        "System/Claude/skills/tdd/SKILL.md": "tdd\n",
        "01-Projects/Garden/Garden.md": "---\ntype: project\n---\n\n# Garden\n\nA planting planner.\n",
    })
    _run(vault, home, env, _console_steps())
    assert (home / ".claude-acme/.claude/settings.json").is_file()
    assert (home / "acme-export/README.md").is_file()
    assert "shared/garden" in (vault / "System/access.lock").read_text(encoding="utf-8")


def test_the_manifest_example_loads(tmp_path):
    from erudition.manifest import load_manifest

    vault, _, _ = _world(tmp_path, '[notes]\ninterface = "System/note-interface.toml"\n\n' + _blocks("toml")[0], {})
    table = load_manifest(vault).access
    assert table.accounts["acme"].allows("professional/acme", "write")
    assert not table.accounts["acme"].allows("shared/reference", "write")
    assert table.accounts["acme"].deny == ("01-Projects/Acme/Contracts",)


def _declared_inputs() -> str:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    start = text.index("\n### Declared inputs\n")
    return text[start:text.index("\n### `erudition lint`\n", start)]


def test_the_declared_inputs_example_says_what_is_shown(tmp_path):
    """The block, pasted into a project's note, has no lint finding, and a
    session in its repo is told the lines shown below it."""
    [block] = _blocks("markdown", _declared_inputs())
    at_start, at_prompt = _blocks("text", _declared_inputs())
    vault, _, env = _world(tmp_path, FRESH, {
        "01-Projects/my-app/my-app.md": f"---\ntype: project\nstatus: building\nrepo: my-app\n---\n\n# my-app\n\n{block}",
        "01-Projects/my-app/my-app-Gotchas.md": "# Traps\n",
    })
    repo = tmp_path / "Code" / "my-app"
    repo.mkdir()

    def erudition(*args: str, **given: str) -> str:
        return subprocess.run([sys.executable, "-m", "erudition", *args], cwd=repo, env=env, capture_output=True, text=True,
                              encoding="utf-8", timeout=120, input=json.dumps({"session_id": "s1", "cwd": str(repo), **given})).stdout

    assert "L16" in erudition("lint", "--vault", str(vault)), "a repo without the files"
    for rel in ("specs/board.md", "specs/v9/plan.md", "specs/v20/plan.md"):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text("# It\n", encoding="utf-8")
    (repo / "README.md").write_text("# my-app\n\n## Releasing\n\nMerge.\n", encoding="utf-8")
    assert "L16" not in erudition("lint", "--vault", str(vault))
    assert at_start.strip() in json.loads(erudition("hook", "repo-start", source="startup"))["hookSpecificOutput"]["additionalContext"]
    told = json.loads(erudition("hook", "prompt", prompt="Let's start planning the next version"))
    assert told["hookSpecificOutput"]["additionalContext"] == at_prompt.strip()
