"""v4/10: Erudition as the user meets it, end to end, through the installed
`erudition` entry point as real subprocesses (marker `smoke`, excluded from
the default run; `pytest -m smoke`). Reused as the last ticket of every later
version.

1. The MCP server over stdio: the tool list, a write, a Log line, a search,
   a pending line seeded through `pending`'s own writer, listed and approved.
2. `erudition lint` passes the notes it wrote.
3. `erudition hook stop` commits and pushes to a bare remote.
4. `erudition doctor --vault` runs without a crash, and `--json` prints a
   valid schema-1 document whose `failed` matches the exit code.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from erudition import pending
from erudition.doctor import CHECK_IDS
from erudition.interface import load_interface
from erudition.logline import Draft
from erudition.manifest import load_manifest

pytestmark = pytest.mark.smoke

TOOLS = 15
TODAY = dt.date.today()
DAILY = f"Daily/{TODAY:%Y-%m}/{TODAY:%Y-%m-%d}.md"
RESOURCE = "03-Resources/Smoke/Quokka.md"
INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[locations]
"01-Projects/*/{folder}.md" = "project"
"03-Resources/**/*.md" = "resource"
"Daily/*/*.md" = "daily"

[types.project]
required = ["type"]

[types.resource]
required = ["type"]
sections = ["Summary", "Details", "Related"]

[types.daily]
required = ["type", "date"]

[log]
sources = ["manual", "auto:*"]
"""
MANIFEST = '[notes]\ninterface = "System/note-interface.toml"\n\n[git_sync]\nenabled = true\n'
TEMPLATE = "---\ntype: daily\ndate: {{date:YYYY-MM-DD}}\n---\n\n# {{date:YYYY-MM-DD}}\n\n## Log\n-\n"
NOTE = "---\ntype: resource\n---\n\n# Quokka\n\n## Summary\nThe smoke quokka.\n\n## Details\nNone.\n\n## Related\nNone.\n"


def _entry_point() -> str:
    """The `erudition` script installed beside this interpreter (the venv's)."""
    name = "erudition.exe" if os.name == "nt" else "erudition"
    for folder in (sysconfig.get_path("scripts"), str(Path(sys.executable).parent)):
        candidate = Path(folder) / name
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("erudition")
    if found is None:
        pytest.fail("no installed `erudition` entry point beside this Python or on PATH")
    return found


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True
    ).stdout


@pytest.fixture
def world(tmp_path):
    vault = tmp_path / "vault"
    for rel, text in {
        "System/machines.toml": MANIFEST,
        "System/note-interface.toml": INTERFACE,
        "Templates/Daily.md": TEMPLATE,
        "01-Projects/Alpha/Alpha.md": "---\ntype: project\n---\n",
        "Memory/MEMORY.md": "",
        ".gitignore": ".erudition/\n",
    }.items():
        path = vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True, timeout=30)
    subprocess.run(["git", "init", "-q", "-b", "main", str(vault)], check=True, timeout=30)
    for key, value in [("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")]:
        _git(vault, "config", key, value)
    _git(vault, "add", "-A")
    _git(vault, "commit", "-q", "-m", "seed")
    _git(vault, "remote", "add", "origin", str(remote))
    _git(vault, "push", "-q", "-u", "origin", "main")

    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ERUDITION_", "CLAUDE_"))}
    env.update(
        ERUDITION_VAULT_PATH=str(vault), CLAUDE_PROJECT_DIR=str(vault), HOME=str(home), USERPROFILE=str(home),
        PYTHONIOENCODING="utf-8",
    )
    return vault, remote, env


def _run(env: dict, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(
        [_entry_point(), *args], input=stdin, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=120,
    )


async def _mcp_session(vault: Path, env: dict) -> dict:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=_entry_point(), args=[], env=env)
    out: dict = {}
    async with stdio_client(params, errlog=sys.__stderr__) as (read, write), ClientSession(read, write) as session:
        await session.initialize()

        async def call(name: str, **arguments) -> str:
            result = await session.call_tool(name, arguments)
            return "\n".join(part.text for part in result.content if hasattr(part, "text"))

        out["tools"] = sorted(tool.name for tool in (await session.list_tools()).tools)
        out["write"] = await call("write_note", path=RESOURCE, content=NOTE)
        out["log"] = await call("append_log_line", project="Alpha", what="smoke-tested the server", date=TODAY.isoformat())
        out["search"] = await call("search_notes", query="quokka")

        interface = load_interface(vault, load_manifest(vault))
        seeded = pending.add_pending(vault, interface, Draft("Alpha", "a seeded draft", source="auto:smoke", id="smoke-1"))
        out["seeded"] = seeded.status
        out["pending"] = await call("list_pending")
        out["resolve"] = await call("resolve_pending", approve=["smoke-1"])
    return out


def test_the_installed_erudition_end_to_end(world):
    vault, remote, env = world

    mcp = asyncio.run(asyncio.wait_for(_mcp_session(vault, env), timeout=120))
    assert len(mcp["tools"]) == TOOLS, mcp["tools"]
    assert mcp["write"].startswith(f"Written: {RESOURCE}"), mcp["write"]
    assert mcp["log"].startswith(f"Logged to {DAILY}"), mcp["log"]
    assert RESOURCE in mcp["search"], mcp["search"]
    assert mcp["seeded"] == "written"
    assert "smoke-1" in mcp["pending"], mcp["pending"]
    assert mcp["resolve"].startswith("Approved 1: smoke-1"), mcp["resolve"]
    daily = (vault / DAILY).read_text(encoding="utf-8")
    log = daily.split("## Log\n", 1)[1]
    assert "smoke-tested the server" in log and "a seeded draft" in log and "Log (pending)" not in daily

    lint = _run(env, "lint", RESOURCE, DAILY, "--vault", str(vault))
    assert lint.returncode == 0, lint.stdout + lint.stderr

    stop = _run(env, "hook", "stop", stdin="{}")
    assert stop.returncode == 0, stop.stderr
    assert "failed" not in stop.stderr, stop.stderr
    assert _git(remote, "log", "-1", "--format=%s", "main").startswith("erudition: stop "), stop.stderr
    assert _git(vault, "status", "--porcelain") == ""

    doctor = _run(env, "doctor", "--vault", str(vault))
    assert "Traceback" not in doctor.stdout + doctor.stderr, doctor.stdout + doctor.stderr
    assert doctor.returncode in (0, 1), doctor.returncode

    result = _run(env, "doctor", "--json", "--vault", str(vault))
    assert "Traceback" not in result.stderr, result.stderr
    report = json.loads(result.stdout)
    assert list(report) == ["schema", "erudition", "generated_at", "host", "scope", "vault", "checks", "failed"]
    assert report["schema"] == 1 and isinstance(report["erudition"], str) and isinstance(report["host"], str)
    assert report["scope"] is None and report["vault"] == str(vault.absolute())
    assert isinstance(report["generated_at"], str) and report["generated_at"].endswith("Z")
    assert report["checks"], report
    for check in report["checks"]:
        assert list(check) == ["id", "status", "subject", "detail", "fix"], check
        assert check["id"] in CHECK_IDS and check["status"] in ("ok", "warn", "fail", "info"), check
        assert isinstance(check["detail"], str) and (check["subject"] is None or isinstance(check["subject"], str))
        assert (check["fix"] is not None) == (check["status"] == "fail"), check
        assert check["fix"] is None or isinstance(check["fix"], str), check
    assert report["failed"] is any(check["status"] == "fail" for check in report["checks"])
    assert result.returncode == (1 if report["failed"] else 0), result.returncode
