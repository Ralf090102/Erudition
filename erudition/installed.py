"""Render `Installed.md`: what this machine has installed for Claude Code.

Written at SessionStart to the interface's `render.installed` path:

    # Installed (rendered 2026-12-05 09:14, host)

    ## Skills        each folder in ~/.claude/skills: vault, public or broken
    ## MCP servers   user scope, from ~/.claude.json: command + args only
    ## Plugins       from ~/.claude/plugins/installed_plugins.json
    ## Hooks         from ~/.claude/settings.json and the vault's own
    ## CLIs          each [checks.commands] entry: its `--version` first line

It only reads. A source that is missing or unreadable renders "none found".
MCP `env` and `headers` are never read into the output: they hold secrets.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from erudition.bootstrap import _is_link
from erudition.interface import Interface
from erudition.manifest import Manifest

VERSION_TIMEOUT = 2.0
_NONE = "_none found_"
_DESCRIPTION_MAX = 120


def render_installed(
    vault: Path, manifest: Manifest, now: dt.datetime, host: str, home: Path | None = None
) -> str:
    home = Path(home) if home is not None else Path.home()
    vault = Path(vault)
    parts = [
        f"# Installed (rendered {now:%Y-%m-%d %H:%M}, {host})",
        _section("Skills", ["Skill", "Source", "Description"], _skills(home, vault)),
        _section("MCP servers", ["Server", "Command"], _mcp_servers(home)),
        _section("Plugins", ["Plugin", "Version", "Scope"], _plugins(home)),
        _section("Hooks", ["Event", "Matcher", "Command", "From"], _hooks(home, vault)),
        _section("CLIs", ["Command", "Version"], _clis(manifest)),
    ]
    return "\n\n".join(parts) + "\n"


def write_installed(vault: Path, interface: Interface, manifest: Manifest, host: str, home: Path | None = None) -> Path:
    from erudition.render import _write

    text = render_installed(vault, manifest, dt.datetime.now(), host, home)
    target = Path(vault) / interface.render.installed
    _write(target, text)
    return target


def _section(title: str, header: list[str], rows: list[list[str]] | None) -> str:
    if not rows:
        return f"## {title}\n\n{_NONE}"
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return f"## {title}\n\n" + "\n".join(lines)


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip() or "–"


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


# --- skills -----------------------------------------------------------------------


def _skills(home: Path, vault: Path) -> list[list[str]]:
    root = home / ".claude" / "skills"
    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []
    vault_real = os.path.normcase(os.path.realpath(vault))
    rows = []
    for entry in entries:
        if entry.name.startswith("."):
            continue
        if _is_link(entry) and not entry.exists():
            rows.append([entry.name, "broken", f"links to {os.path.realpath(entry)}, which is missing"])
            continue
        if not entry.is_dir():
            continue
        real = os.path.normcase(os.path.realpath(entry))
        source = "vault" if real == vault_real or real.startswith(vault_real + os.sep) else "public"
        rows.append([entry.name, source, _description(entry / "SKILL.md")])
    return rows


def _description(skill_md: Path) -> str:
    """The `description:` of a SKILL.md's frontmatter, folded to one line,
    including YAML `>`/`|` block scalars."""
    try:
        lines = skill_md.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    if not lines or lines[0].strip() != "---":
        return ""
    for i in range(1, len(lines)):
        line = lines[i]
        if line.strip() in ("---", "..."):
            return ""
        if not line.startswith("description:"):
            continue
        value = line.partition(":")[2].strip()
        if value in ("", ">", ">-", "|", "|-", ">+", "|+"):
            block = []
            for nxt in lines[i + 1 :]:
                if nxt.strip() in ("---", "...") or (nxt and nxt[0] not in " \t"):
                    break
                block.append(nxt.strip())
            value = " ".join(b for b in block if b)
        elif len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        return value if len(value) <= _DESCRIPTION_MAX else value[: _DESCRIPTION_MAX - 1].rstrip() + "…"
    return ""


# --- MCP servers ------------------------------------------------------------------


def _mcp_servers(home: Path) -> list[list[str]]:
    data = _read_json(home / ".claude.json")
    servers = data.get("mcpServers") if data else None
    if not isinstance(servers, dict):
        return []
    rows = []
    for name in sorted(servers, key=str.lower):
        spec = servers[name]
        if not isinstance(spec, dict):
            continue
        # Only these keys are read: env and headers hold secrets.
        if spec.get("command"):
            args: list = spec["args"] if isinstance(spec.get("args"), list) else []
            command = " ".join(str(part) for part in [spec["command"], *args])
        elif spec.get("url"):
            command = f"{spec.get('type', 'http')} {_strip_query(str(spec['url']))}"
        else:
            command = ""
        rows.append([name, f"`{command}`" if command else ""])
    return rows


def _strip_query(url: str) -> str:
    """A URL without its query, fragment or userinfo, where tokens hide."""
    try:
        parts = urlsplit(url)
        netloc = parts.netloc.rpartition("@")[2]
        return urlunsplit((parts.scheme, netloc, parts.path, "", ""))
    except ValueError:
        return ""


# --- plugins ----------------------------------------------------------------------


def _plugins(home: Path) -> list[list[str]]:
    data = _read_json(home / ".claude" / "plugins" / "installed_plugins.json")
    plugins = data.get("plugins") if data else None
    if not isinstance(plugins, dict):
        return []
    rows = []
    for name in sorted(plugins, key=str.lower):
        installs = plugins[name]
        installs = installs if isinstance(installs, list) else [installs]
        for install in installs:
            install = install if isinstance(install, dict) else {}
            rows.append([name, str(install.get("version", "")), str(install.get("scope", ""))])
    return rows


# --- hooks ------------------------------------------------------------------------


def _hooks(home: Path, vault: Path) -> list[list[str]]:
    rows = []
    for path, label in ((home / ".claude" / "settings.json", "user"), (vault / ".claude" / "settings.json", "vault")):
        data = _read_json(path)
        events = data.get("hooks") if data else None
        if not isinstance(events, dict):
            continue
        for event, groups in events.items():
            for group in groups if isinstance(groups, list) else []:
                if not isinstance(group, dict):
                    continue
                for hook in group.get("hooks") or []:
                    if isinstance(hook, dict):
                        what = hook.get("command") or hook.get("url") or hook.get("prompt") or hook.get("type", "")
                        rows.append([event, str(group.get("matcher", "")), f"`{what}`", label])
    return rows


# --- CLIs -------------------------------------------------------------------------


def _clis(manifest: Manifest) -> list[list[str]]:
    commands = list(manifest.check_commands)
    if not commands:
        return []
    with ThreadPoolExecutor(max_workers=len(commands)) as pool:
        versions = list(pool.map(cli_version, commands))
    return [[cmd, version] for cmd, version in zip(commands, versions, strict=True)]


def cli_version(command: str, timeout: float = VERSION_TIMEOUT) -> str:
    """`<command> --version`'s first line, "missing", or "timed out".

    Output goes to a temp file, not a pipe: on Windows a `.cmd` shim's
    grandchild keeps a pipe open after the shim is killed, and reading it
    would hang past the timeout.
    """
    path = shutil.which(command)
    if path is None:
        return "missing"
    with tempfile.TemporaryFile() as out:
        try:
            proc = subprocess.Popen(
                [path, "--version"], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            return f"failed ({exc})"
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
            return "timed out"
        out.seek(0)
        text = out.read().decode("utf-8", errors="replace")
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return first or f"exit {proc.returncode}, no output"
