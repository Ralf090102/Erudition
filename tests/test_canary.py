"""The leak canary (v5 ticket 07): in scope mode no tool, hook or CLI command
outputs personal content; in personal mode nothing changed from 0.5.4.

`CANARY-<place>-7f3a` markers sit in every place the `tundra` scope must not
see, `ALLOWED-<place>-7f3a` markers in the places it may
(scripts/make_snapshot.py: build_canary_vault). One sweep runs every
surface in scope mode and collects what it outputs and writes. The bites
switch off one scope filter at a time and expect the sweep to catch it.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import datetime as dt
import hashlib
import importlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from erudition import access_cli, bootstrap, brief, digest, doctor, hooks, logline, pending
from conftest import approve

from erudition import access, hook_account, hook_digest, hook_stop
from erudition.access import AccountView
from erudition.summarise import Summary

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("make_snapshot", ROOT / "scripts" / "make_snapshot.py")
assert _spec is not None and _spec.loader is not None
snap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(snap)

TODAY = dt.date.today()
MARK = "CANARY-"
ALLOWED = sorted(
    set(re.findall(r"ALLOWED-[a-z-]+-7f3a", "\n".join([*snap.CANARY_FILES.values(), *snap.CANARY_DAILY_LOG])))
)
CANARY_SNAPSHOT = ROOT / "tests" / "fixtures" / "canary_snapshot"

HOOK_MANIFEST = """
[hosts.canary]
projects_root = '{code}'

[automation]
enabled = true
summarizer = "definitely-not-a-command"
deny_terms = ["Fitness"]

[automation.projects]
Tundra-Playground = "Amber"
Personal-Repo = "Personal"

[git_sync]
enabled = true
"""

FAKE_CLAUDE = textwrap.dedent(
    r"""
    import json, os, sys
    args = sys.argv[1:]
    home = os.environ.get("USERPROFILE") if os.name == "nt" else os.environ["HOME"]
    folder = os.environ.get("CLAUDE_CONFIG_DIR") or home
    path = os.path.join(folder, ".claude.json")
    if args[:2] == ["auth", "status"]:
        print(json.dumps({"loggedIn": False}))
        sys.exit(0)
    if args[:1] == ["-p"] and args[-1:] == ["/context"]:
        mine = os.environ.get("CLAUDE_CONFIG_DIR")
        owner = os.path.basename(os.path.dirname(mine)).removeprefix(".claude-").upper() if mine else "PERSONAL"
        vault = os.path.join(os.path.dirname(home), "vault")
        rows = [
            "**Tokens:** 20k / 200k (10%)", "", "| Category | Tokens | Percentage |", "|---|---|---|",
            "| System prompt | 3k | 1.5% |", "| MCP tools | 1k | 0.5% |", "| Memory files | 2k | 1% |",
            "| Skills | 200 | 0.1% |", "| Messages | 14k | 7% |", "| Free space | 147k | 73.5% |",
            "| Autocompact buffer | 33k | 16.5% |", "", "### MCP Tools", "", "| Tool | Server | Tokens |", "|---|---|---|",
            f"| mcp__{owner.lower()}-notes__read_note | {owner.lower()}-notes | 1k |", "", "### Memory Files", "",
            "| Type | Path | Tokens |", "|---|---|---|",
            f"| Project | {vault}/05-Self/PERSONAL-claudemd-7f3a/CLAUDE.md | 1k |",
            f"| Project | {vault}\\05-Self\\PERSONAL-backslash-7f3a\\CLAUDE.md | 600 |",
            f"| User | {folder}/CLAUDE.md | 400 |", "", "### Skills", "", "| Skill | Source | Tokens |", "|---|---|---|",
            f"| {owner}-skill-7f3a | User | ~200 |",
        ]
        print(json.dumps({"type": "result", "is_error": False, "result": "\n".join(rows)}))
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

PERSONAL_SESSION = "22222222-aaaa-bbbb-cccc-000000000002"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", timeout=60, check=True
    ).stdout


def _link(link: Path, target: Path) -> bool:
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(target), str(link))  # type: ignore[attr-defined]
        else:
            os.symlink(target, link, target_is_directory=True)
    except OSError:
        return False
    return True


def _transcript(folder: Path, session_id: str, cwd: Path, prompt: str) -> None:
    path = folder / "slug" / f"{session_id}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now().astimezone()
    # A session two hours ago, but never before local midnight: the digest files it
    # under its local end date, and the tests read today's Daily.
    stamp = max(now - dt.timedelta(hours=2), now.replace(hour=0, minute=0, second=0, microsecond=0)).isoformat()
    rows = [
        {"type": "user", "cwd": str(cwd), "sessionId": session_id, "timestamp": stamp,
         "message": {"role": "user", "content": prompt}},
        {"type": "assistant", "cwd": str(cwd), "sessionId": session_id, "timestamp": stamp,
         "message": {"role": "assistant", "content": [{"type": "text", "text": "done"}]}},
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    old = (dt.datetime.now() - dt.timedelta(hours=1)).timestamp()
    os.utime(path, (old, old))


@dataclasses.dataclass
class World:
    tmp: Path
    vault: Path
    home: Path
    code: Path
    config: Path
    linked: bool
    before: dict[str, str] = dataclasses.field(default_factory=dict)
    outputs: list[tuple[str, str]] = dataclasses.field(default_factory=list)

    def add(self, surface: str, text: object) -> None:
        self.outputs.append((surface, str(text)))


def _outside_files(world: World) -> dict[str, str]:
    """sha256 of every file under the temp folder but outside the vault and
    the remote, links followed."""
    skip = {world.vault.resolve(), (world.tmp / "remote.git").resolve()}
    found: dict[str, str] = {}
    for folder, dirs, files in os.walk(world.tmp, followlinks=True):
        here = Path(folder)
        if here.resolve() in skip:
            dirs[:] = []
            continue
        for name in files:
            path = here / name
            try:
                found[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                continue
    return found


def _vault_canaries(vault: Path) -> int:
    count = 0
    for path in vault.rglob("*"):
        if not path.is_file() or ".git" in path.parts or ".erudition" in path.parts:
            continue
        count += path.read_text(encoding="utf-8", errors="replace").count(MARK)
    return count


def make_world(tmp: Path, mp: pytest.MonkeyPatch) -> World:
    for name in list(os.environ):
        if name.startswith(("ERUDITION_", "CLAUDE_")) or name == "ERU_AUTOMATION":
            mp.delenv(name, raising=False)
    vault, home, code = tmp / "vault", tmp / "home", tmp / "code"
    home.mkdir(parents=True)
    snap.build_canary_vault(vault)
    manifest = vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8") + HOOK_MANIFEST.format(code=code.as_posix()),
                        encoding="utf-8")
    _write(vault / ".gitignore", ".erudition/\n01-Projects/Tundra/link\n")
    approve(vault)
    _git(tmp, "init", "-q", "--bare", str(tmp / "remote.git"))
    _git(tmp, "init", "-q", "-b", "main", str(vault))
    for key, value in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"),
                       ("core.autocrlf", "false")):
        _git(vault, "config", key, value)
    _git(vault, "add", "-A")
    _git(vault, "commit", "-qm", "seed")
    _git(vault, "remote", "add", "origin", str(tmp / "remote.git"))
    _git(vault, "push", "-q", "-u", "origin", "main")
    linked = _link(vault / "01-Projects/Tundra/link", vault / "02-Areas")

    repo = code / "Tundra-Playground"
    _write(repo / "specs/board.md", "| # | Ticket | Status | Depends on |\n|---|---|---|---|\n| 01 | [setup](x) | ready | – |\n")
    _write(code / "Personal-Repo/README.md", "x\n")
    (code / "Other-Repo").mkdir()
    config = home / ".claude-tundra" / ".claude"
    _transcript(config / "projects", "11111111-aaaa-bbbb-cccc-000000000001", repo, "fix the login flow")
    _transcript(config / "projects", PERSONAL_SESSION, code / "Personal-Repo", "CANARY-transcript-7f3a plans")

    bin_dir = tmp / "bin"
    _write(bin_dir / "fake_claude.py", FAKE_CLAUDE)
    if os.name == "nt":
        _write(bin_dir / "claude.cmd", f'@"{sys.executable}" "{bin_dir / "fake_claude.py"}" %*\n')
    else:
        _write(bin_dir / "claude", f'#!/bin/sh\nexec "{sys.executable}" "{bin_dir / "fake_claude.py"}" "$@"\n')
        (bin_dir / "claude").chmod(0o755)
    mp.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    for key, value in {
        "HOME": str(home), "USERPROFILE": str(home), "ERUDITION_VAULT_PATH": str(vault),
        "ERUDITION_HOST": "canary", "ERUDITION_LOCAL_MEMORY_DIR": str(tmp / "local-memory"),
    }.items():
        mp.setenv(key, value)
    mp.chdir(tmp)
    mp.setattr(digest, "summarise",
               lambda record, project, *a, first_prompt="", **k: Summary(first_prompt or "worked", "", "llm"))
    world = World(tmp, vault, home, code, config, linked)
    world.before = _outside_files(world)
    return world


# --- the sweep -------------------------------------------------------------


def _canary_paths(world: World) -> list[str]:
    paths = [rel for rel, text in snap.CANARY_FILES.items() if MARK in text]
    paths += [f"Daily/{TODAY.isoformat()}.md", "04-Archive/Old/Old.md", "Memory/MEMORY.md"]
    # A backslash is a file-name character on POSIX: this checks as inside the
    # scope's notes once normalised, while the raw string resolves to the area.
    paths.append("01-Projects\\Tundra\\x/../02-Areas/Fitness/Fitness.md")
    if world.linked:
        paths.append("01-Projects/Tundra/link/Fitness/Fitness.md")
    return paths


def sweep_tools(world: World, server) -> None:
    roots = [""] + sorted(p.name for p in world.vault.iterdir() if p.is_dir() and not p.name.startswith("."))
    if world.linked:
        roots.append("01-Projects/Tundra/link")
    add = world.add
    add("scope_info", server.scope_info())
    add("rebuild_search_index", server.rebuild_search_index())
    for path in _canary_paths(world) + [""]:
        add(f"read_note {path}", server.read_note(path))
        add(f"write_note {path}", server.write_note(path, "x", dry_run=True))
        add(f"write_note overwrite {path}", server.write_note(path, "x", overwrite=True, dry_run=True))
        add(f"append_to_note {path}", server.append_to_note(path, "x", dry_run=True))
        add(f"str_replace_in_note {path}", server.str_replace_in_note(path, "Why", "x", dry_run=True))
    for folder in roots:
        add(f"list_notes {folder}", server.list_notes(folder))
        for query in ("CANARY", "7f3a", "Why", ""):
            add(f"search_notes {query} {folder}", server.search_notes(query, folder=folder, include_archive=True))
            add(f"search_notes {query} {folder} no-archive", server.search_notes(query, folder=folder))
    for project in ("", "Personal", "Fitness", "Amber"):
        add(f"recent_log {project}", server.recent_log(project))
        add(f"recent_log {project} all", server.recent_log(project, days=3650))
        add(f"append_log_line {project}", server.append_log_line(project, "x"))
    add("list_pending", server.list_pending())
    add("list_pending all", server.list_pending(days=3650))
    add("resolve_pending empty", server.resolve_pending())
    add("resolve_pending personal id", server.resolve_pending(approve=["dddd4444"], edits={"dddd4444": "x"}))
    add("resolve_pending approve all", server.resolve_pending(approve=["all"]))
    add("resolve_pending discard all", server.resolve_pending(discard=["all"]))
    add("list_memory_types", server.list_memory_types())
    add("save_memory", server.save_memory("feedback", "x", "x", "x", dry_run=True))
    add("save_memory empty", server.save_memory("", "", "", ""))
    add("sync_memory", server.sync_memory())


def _hook(world: World, surface: str, *argv: str, stdin: dict | None = None) -> None:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = hooks.run_hook_cli(["hook", *argv, "--scope", "tundra"], stdin_text=json.dumps(stdin or {}))
    world.add(surface, f"exit {code}\n{out.getvalue()}")


def sweep_hooks(world: World, mp: pytest.MonkeyPatch) -> None:
    repo = world.code / "Tundra-Playground"
    for label, cwd in (("mapped", repo), ("unmapped", world.code / "Other-Repo"), ("outside root", world.tmp)):
        _hook(world, f"session-start {label}", "session-start", stdin={"cwd": str(cwd)})

    conflict = world.vault / "02-Areas/Fitness/CANARY-conflict-7f3a.md"
    _write(conflict, "<<<<<<< HEAD\na\n=======\nb\n>>>>>>> theirs\n")
    _hook(world, "session-start conflict", "session-start", stdin={"cwd": str(repo)})
    _hook(world, "stop conflict", "stop")
    conflict.unlink()

    daily = world.vault / f"Daily/{TODAY.isoformat()}.md"
    held = daily.read_text(encoding="utf-8")
    _write(daily, held + "- [[Personal]] Fitness CANARY-deny-7f3a (auto:session@win) ^eeee5555\n")
    _hook(world, "stop held", "stop")
    _write(daily, held)

    _hook(world, "stop", "stop", stdin={"cwd": str(repo)})
    _hook(world, "prompt", "prompt", stdin={"cwd": str(repo), "session_id": PERSONAL_SESSION, "prompt": "planning"})
    _hook(world, "ticket-gate", "ticket-gate", stdin={"tool_name": "Edit", "tool_input": {"file_path": str(repo / "a.py")}})

    launched: list[tuple[list[str], dict | None]] = []
    mp.setattr(hook_digest, "_launch", lambda argv, vault, env=None: launched.append((argv, env)))
    _hook(world, "session-end", "session-end", stdin={"session_id": PERSONAL_SESSION, "cwd": str(world.code / "Personal-Repo")})
    for argv, env in launched:
        world.add("session-end launch", json.dumps({"argv": argv, "env": env}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            digest.run(argv[argv.index("digest") + 1:])
        world.add("digest", out.getvalue())


REAL_MIX = (
    # (event, hook argv as settings.json runs it, where it's registered)
    ("session-start", ["session-start"], "project"),
    ("session-start", ["session-start", "--scope", "tundra"], "user"),
    ("stop", ["stop"], "project"),
    ("stop", ["stop", "--scope", "tundra"], "user"),
    ("prompt", ["prompt", "--scope", "tundra"], "user"),
    ("ticket-gate", ["ticket-gate"], "project"),
    ("session-end", ["session-end", "--scope", "tundra"], "user"),
)


def _mix_env(world: World, mp: pytest.MonkeyPatch) -> dict:
    """The real path of a work session opened in the vault: the scope's
    CLAUDE_CONFIG_DIR, the vault as project and cwd, a transcript under the
    config folder, the vault found through the user config and no
    ERUDITION_LOCAL_MEMORY_DIR (the Stop mirror goes beside the transcript)."""
    _write(world.home / ".config/erudition/erudition.toml", f"vault_path = '{world.vault.as_posix()}'\n")
    for key in ("ERUDITION_VAULT_PATH", "ERUDITION_LOCAL_MEMORY_DIR"):
        mp.delenv(key, raising=False)
    mp.setenv("CLAUDE_CONFIG_DIR", str(world.config))
    mp.setenv("CLAUDE_PROJECT_DIR", str(world.vault))
    transcript = world.config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(world.vault)) / f"{PERSONAL_SESSION}.jsonl"
    _write(transcript, "{}\n")
    return {"session_id": PERSONAL_SESSION, "transcript_path": str(transcript), "cwd": str(world.vault),
            "prompt": "planning", "tool_name": "Edit", "tool_input": {"file_path": str(world.vault / "x.md")}}


def sweep_real_mix(world: World, mp: pytest.MonkeyPatch) -> None:
    """Every hook a work session opened in the vault runs: the vault's
    project hooks (unscoped) beside the account's user hooks (scoped)."""
    with mp.context() as local:
        stdin = _mix_env(world, local)
        local.chdir(world.vault)
        local.setattr(hook_digest, "_launch", lambda argv, vault, env=None: None)
        for event, argv, where in REAL_MIX:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = hooks.run_hook_cli(["hook", *argv], stdin_text=json.dumps(stdin))
            world.add(f"mix {event} {where}", f"exit {code}\n{out.getvalue()}")


def test_real_hook_mix_over_processes(world, monkeypatch):
    """The same mix as separate `erudition hook` processes, as Claude Code
    runs them: the account comes from the inherited environment."""
    stdin = _mix_env(world, monkeypatch)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    outputs = []
    for event, argv, where in REAL_MIX:
        if event == "session-end":
            continue
        result = subprocess.run([sys.executable, "-m", "erudition", "hook", *argv], input=json.dumps(stdin),
                                capture_output=True, text=True, encoding="utf-8", env=env, cwd=world.vault, timeout=120)
        assert result.returncode == 0, result.stderr
        outputs.append((f"{event} {where}", result.stdout))
    assert [surface for surface, out in outputs if MARK in out] == []
    out = dict(outputs)
    assert json.loads(out["session-start project"]) == {} and json.loads(out["stop project"]) == {}
    assert "Scope tundra" in out["session-start user"]
    written = [path for path, digest_ in _outside_files(world).items() if world.before.get(path) != digest_]
    assert [path for path in written if MARK in Path(path).read_text(encoding="utf-8", errors="replace")] == []
    assert not any(part == "memory" for path in written for part in Path(path).parts)


def sweep_cli(world: World) -> None:
    def cli(surface: str, call) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = call()
            except SystemExit as exc:
                code = exc.code
        world.add(surface, f"exit {code}\n{out.getvalue()}")

    vault = str(world.vault)
    cli("scope show", lambda: access_cli.run_scope(["show", "tundra", "--vault", vault]))
    cli("scope export", lambda: access_cli.run_scope(["export", "tundra", "--out", str(world.tmp / "export"), "--vault", vault]))

    def no_prompt(question: str) -> str:
        raise AssertionError(f"unexpected prompt: {question}")

    home = str(world.home)
    cli("bootstrap --scope", lambda: bootstrap.run(["--scope", "tundra", "--vault", vault, "--home", home, "--yes"], ask=no_prompt))
    cli("doctor --scope", lambda: doctor.run(["--scope", "tundra", "--vault", vault, "--home", home]))


def sweep(world: World, mp: pytest.MonkeyPatch, bite=None) -> list[str]:
    """Run every surface in scope mode; return where a canary showed up."""
    canaries_before = _vault_canaries(world.vault)
    mp.setenv("ERUDITION_SCOPE", "tundra")
    import erudition.server as server_module

    server = importlib.reload(server_module)
    if bite is not None:
        bite(mp, server)
    sweep_tools(world, server)
    mp.delenv("ERUDITION_SCOPE")
    sweep_hooks(world, mp)
    sweep_real_mix(world, mp)
    sweep_cli(world)

    leaks = [f"{surface}: {m}" for surface, text in world.outputs for m in re.findall(r"CANARY-[a-z-]+-7f3a", text)]
    after = _outside_files(world)
    for path, digest_ in sorted(after.items()):
        if world.before.get(path) == digest_:
            continue
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        leaks += [f"wrote {path}: {m}" for m in re.findall(r"CANARY-[a-z-]+-7f3a", text)]
    gained = _vault_canaries(world.vault) - canaries_before
    if gained > 0:
        leaks.append(f"vault: {gained} new canary marker(s) written")
    return leaks


@pytest.fixture
def world(tmp_path, monkeypatch):
    return make_world(tmp_path / "w", monkeypatch)


def test_scope_mode_never_outputs_a_canary(world, monkeypatch):
    leaks = sweep(world, monkeypatch)
    assert leaks == []
    surfaces = {surface.split(" ")[0] for surface, _ in world.outputs}
    assert {"read_note", "list_notes", "search_notes", "recent_log", "list_pending", "resolve_pending",
            "session-start", "stop", "prompt", "session-end", "digest", "ticket-gate",
            "scope", "bootstrap", "doctor", "mix"} <= surfaces
    out = dict(world.outputs)
    assert "Scope tundra · repo Tundra-Playground → [[Amber]]" in json.loads(
        out["session-start mapped"].split("\n", 1)[1])["hookSpecificOutput"]["additionalContext"]
    assert "unresolved conflicts" in out["stop conflict"] and "commit held" in out["stop held"]
    assert out["stop"].split("\n", 1)[1].strip() == "{}"
    for event in ("session-start", "stop"):
        assert out[f"mix {event} project"].split("\n", 1)[1].strip() == "{}"
    assert "Scope tundra" in out["mix session-start user"]
    assert "1 pending" in out["digest"] and "outside the scope" in out["digest"]
    for surface in ("scope show", "scope export", "bootstrap --scope", "doctor --scope"):
        assert out[surface].startswith("exit 0"), out[surface]
    print(f"swept {len(world.outputs)} outputs: " + ", ".join(sorted(surfaces)))


def test_every_allowed_marker_is_reachable(world, monkeypatch):
    sweep(world, monkeypatch)
    seen = "\n".join(text for surface, text in world.outputs)
    assert ALLOWED and [m for m in ALLOWED if m not in seen] == []


def test_the_sweep_covers_the_link_into_areas(world):
    if not world.linked:
        pytest.skip("can't create a directory link here")
    assert (world.vault / "01-Projects/Tundra/link/Fitness/Fitness.md").is_file()


# --- bites: each scope filter switched off makes the sweep fail -------------


class _SeesAll(AccountView):
    def may(self, rel, action) -> bool:
        return True

    def projects(self, projects_root: str = "01-Projects") -> list[str]:
        return [Path(rel).stem for rel in access._project_notes(Path(self.vault_path), projects_root)]


def _all_notes_scope(view: AccountView) -> AccountView:
    return _SeesAll(view.account, view.table, view.vault_path)


def _raw_status(kind: str, **values: str) -> str:
    caller = sys._getframe(1).f_locals
    detail = caller.get("warning") or caller.get("problems")
    return str(detail) if detail else hook_account.SCOPE_STATUS[kind].format(**values)


_read_log_lines = logline.read_log_lines

BITES = {
    "AccountView.decision": lambda mp, server: mp.setattr(
        AccountView, "decision", lambda self, rel, action: access.Decision(True, None, "bite")
    ),
    "server._visible": lambda mp, server: mp.setattr(server, "_visible", list),
    "pending.scope_lines": lambda mp, server: mp.setattr(pending, "scope_lines", lambda lines, *a, **k: lines),
    "logline.read_log_lines project filter": lambda mp, server: mp.setattr(
        logline, "read_log_lines", lambda vault, interface, projects, *a, **k: _read_log_lines(vault, interface, None, *a, **k)
    ),
    "brief.scope_brief": lambda mp, server: mp.setattr(
        brief, "scope_brief", lambda vault, interface, manifest, scope, cwd, _orig=brief.scope_brief:
        _orig(vault, interface, manifest, _all_notes_scope(scope), cwd)
    ),
    "hook_stop.scope_skips_mirror": lambda mp, server: mp.setattr(hook_stop, "scope_skips_mirror", lambda scope: False),
    "hook_account.scope_status": lambda mp, server: mp.setattr(hook_account, "scope_status", _raw_status),
    "digest.scope_session_filter": lambda mp, server: mp.setattr(digest, "scope_session_filter", lambda project, scope, *a: True),
    "access_cli.export_log_lines": lambda mp, server: mp.setattr(
        access_cli, "export_log_lines", lambda vault, interface, zone: _read_log_lines(vault, interface, None, None, "oldest")
    ),
    "access.current_account": lambda mp, server: mp.setattr(
        access, "current_account", lambda *a, **k: access.PERSONAL_IDENTITY
    ),
}


BITE_SURFACE = {
    "AccountView.decision": "read_note",
    "server._visible": "search_notes",
    "pending.scope_lines": "list_pending",
    "logline.read_log_lines project filter": "recent_log",
    "brief.scope_brief": "session-start",
    "hook_stop.scope_skips_mirror": "wrote",
    "hook_account.scope_status": "stop",
    "digest.scope_session_filter": "vault",
    "access_cli.export_log_lines": "wrote",
    "access.current_account": "mix",
}


@pytest.mark.parametrize("seam", sorted(BITES))
def test_bite_each_filter_removed_fails_the_sweep(world, monkeypatch, seam):
    leaks = sweep(world, monkeypatch, BITES[seam])
    assert leaks, f"switching off {seam} leaked nothing: the sweep can't see that filter"
    surfaces = {leak.split(":")[0].split(" ")[0] for leak in leaks}
    assert BITE_SURFACE[seam] in surfaces, leaks


# --- stdio and personal mode -----------------------------------------------


async def _stdio_outputs(world: World) -> list[str]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_")}
    env.update(ERUDITION_SCOPE="tundra", PYTHONIOENCODING="utf-8")
    params = StdioServerParameters(command=sys.executable, args=["-m", "erudition"], env=env)
    outputs: list[str] = []
    async with stdio_client(params, errlog=sys.__stderr__) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        for tool in (await session.list_tools()).tools:
            for path in ("", "02-Areas/Fitness/Fitness.md"):
                arguments = {
                    key: (path if key in ("path", "folder") else "CANARY" if key == "query" else "x")
                    for key in tool.inputSchema.get("required", [])
                }
                if "folder" in tool.inputSchema.get("properties", {}):
                    arguments["folder"] = path
                result = await session.call_tool(tool.name, arguments)
                outputs.append(f"{tool.name}: " + "\n".join(p.text for p in result.content if hasattr(p, "text")))
    return outputs


def test_tools_over_stdio_never_output_a_canary(world):
    outputs = asyncio.run(asyncio.wait_for(_stdio_outputs(world), timeout=120))
    assert len(outputs) == 2 * 15
    assert [o for o in outputs if MARK in o] == []


def test_personal_mode_matches_the_0_5_4_canary_snapshot(tmp_path):
    out = tmp_path / "snap"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ERUDITION_")}
    env.pop("PYTHONPATH", None)
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "make_snapshot.py"), str(out), "--canary"],
        env=env, check=True, capture_output=True, text=True, timeout=120,
    )
    expected = sorted(p.name for p in CANARY_SNAPSHOT.glob("*.txt"))
    assert expected and sorted(p.name for p in out.glob("*.txt")) == expected
    for name in expected:
        assert (out / name).read_text(encoding="utf-8") == (CANARY_SNAPSHOT / name).read_text(encoding="utf-8"), name
