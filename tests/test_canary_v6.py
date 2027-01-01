"""The v6 accounts canary (v6 ticket 07): no account reaches what it isn't
granted, on any surface.

The vault (scripts/make_snapshot.py: build_canary_v6_vault) holds
`<OWNER>-<place>-7f3a` markers for the personal account, each professional
zone, the shared zones and a deny entry. `tundra` may see TUNDRA, KESTREL and
REFERENCE markers, `acme` ACME and REFERENCE (V6_SEES). One sweep per account
runs every MCP tool, hook and CLI command as that account (its
CLAUDE_CONFIG_DIR and a transcript under it), then checks outputs, files
written outside the vault and the vault itself for markers it may not see,
and refusal text for the name of a zone it can't read.
"""

from __future__ import annotations

import collections
import contextlib
import dataclasses
import datetime as dt
import hashlib
import http.client
import importlib
import importlib.util
import io
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import page_world
import pytest
import ui_world
import update_world
from test_canary import FAKE_CLAUDE, _outside_files, _transcript, _write

from erudition import access, access_cli, bootstrap, cli, contextsettings, denyrules, digest, doctor, home, hooks, lint
from erudition import memories, objectives, projectnote, reader, refusals, roadmap, sessions, syncing, themes, threadpage, ui
from erudition import arrivals, brief, capture, changes, commands, door, filesight, hook_account, memory_sync, memoryuse, tailscale
from erudition import hook_digest, project as project_view, shellfiles, updates
from erudition.config import load_config
from erudition.access import load_lock, write_lock
from erudition.manifest import load_manifest
from erudition.summarise import Summary

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("make_snapshot", ROOT / "scripts" / "make_snapshot.py")
assert _spec is not None and _spec.loader is not None
snap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(snap)

MARKER = re.compile(r"\b(" + "|".join(snap.V6_OWNERS) + r")-[a-z]+-7f3a")
ACCOUNTS = ("tundra", "acme")
ZONES = ("professional/tundra", "professional/acme", "shared/reference", "shared/kestrel")
READABLE = {"tundra": {"professional/tundra", "shared/reference", "shared/kestrel"},
            "acme": {"professional/acme", "shared/reference"}}
DENY_RULE = re.compile(r"(Read|Edit)\(//[^()]+/(\*\*|history\.jsonl|userdata/\*\.sqlite\*)\)")
SESSION = "33333333-aaaa-bbbb-cccc-00000000000{n}"


def _allowed(account: str) -> list[str]:
    text = "\n".join([*snap.V6_FILES.values(), *snap.V6_DAILY_LOG, *snap.V6_DAILY_PENDING])
    return sorted({m.group(0) for m in MARKER.finditer(text) if m.group(1) in snap.V6_SEES[account]})


def _forbidden(account: str, text: str) -> list[str]:
    """A check ID can hold no capital or dash, so its markers are written
    `acme_health_7f3a`."""
    text = re.sub(r"(?i)([a-z]+)_([a-z]+)_7f3a", lambda m: f"{m[1].upper()}-{m[2]}-7f3a", text)
    return [m.group(0) for m in MARKER.finditer(text) if m.group(1) not in snap.V6_SEES[account]]


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                          timeout=60, check=True).stdout


@dataclasses.dataclass
class World:
    tmp: Path
    vault: Path
    home: Path
    code: Path
    approved: str
    """The manifest the lock was made from; a test may change the live one."""
    before: dict[str, str] = dataclasses.field(default_factory=dict)
    outputs: list[tuple[str, str, bool]] = dataclasses.field(default_factory=list)

    def config(self, account: str) -> Path:
        return self.home / f".claude-{account}" / ".claude"

    def transcript(self, account: str, repo: str) -> Path:
        n = list(snap.V6_REPOS).index(repo)
        return self.config(account) / "projects" / "slug" / f"{SESSION.format(n=n)}.jsonl"

    def add(self, surface: str, text: object, as_account: bool = True) -> None:
        self.outputs.append((surface, str(text), as_account))


def make_world(tmp: Path, mp: pytest.MonkeyPatch) -> World:
    for name in list(os.environ):
        if name.startswith(("ERUDITION_", "CLAUDE_")) or name == "ERU_AUTOMATION":
            mp.delenv(name, raising=False)
    vault, home, code = tmp / "vault", tmp / "home", tmp / "code"
    home.mkdir(parents=True)
    snap.build_canary_v6_vault(vault, code)
    _write(vault / "System/pins.toml", PINS)
    _write(vault / ".gitignore", ".erudition/\n")
    _write(code / "Tundra-Playground/specs/board.md",
           "| # | Ticket | Status | Depends on |\n|---|---|---|---|\n| 01 | [setup](x) | ready | – |\n")
    for key, value in {"HOME": str(home), "USERPROFILE": str(home), "ERUDITION_VAULT_PATH": str(vault),
                       "ERUDITION_HOST": "canary", "ERUDITION_LOCAL_MEMORY_DIR": str(tmp / "local-memory")}.items():
        mp.setenv(key, value)
    write_lock(vault, load_manifest(vault).access)
    _git(tmp, "init", "-q", "--bare", str(tmp / "remote.git"))
    _git(tmp, "init", "-q", "-b", "main", str(vault))
    for key, value in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"),
                       ("core.autocrlf", "false")):
        _git(vault, "config", key, value)
    _git(vault, "add", "-A")
    _git(vault, "commit", "-qm", "seed")
    _git(vault, "remote", "add", "origin", str(tmp / "remote.git"))
    _git(vault, "push", "-q", "-u", "origin", "main")

    world = World(tmp, vault, home, code, (vault / "System/machines.toml").read_text(encoding="utf-8"))
    for account in ACCOUNTS:
        world.config(account).mkdir(parents=True)
        for repo in snap.V6_REPOS:
            prompt = "PERSONAL-transcript-7f3a plans" if repo == "Personal-Repo" else "fix the login flow"
            path = world.transcript(account, repo)
            _transcript(path.parent.parent, path.stem, code / repo, prompt)
    bin_dir = tmp / "bin"
    _write(bin_dir / "fake_claude.py", FAKE_CLAUDE)
    if os.name == "nt":
        _write(bin_dir / "claude.cmd", f'@"{sys.executable}" "{bin_dir / "fake_claude.py"}" %*\n')
    else:
        _write(bin_dir / "claude", f'#!/bin/sh\nexec "{sys.executable}" "{bin_dir / "fake_claude.py"}" "$@"\n')
        (bin_dir / "claude").chmod(0o755)
    mp.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    mp.chdir(tmp)
    mp.setattr(digest, "summarise",
               lambda record, project, *a, first_prompt="", **k: Summary(first_prompt or "worked", "", "llm"))
    world.before = _outside_files(world)  # type: ignore[arg-type]
    return world


def _paths() -> list[str]:
    paths = [rel for rel in snap.V6_FILES if not rel.startswith("System/")]
    paths += [f"Daily/{snap.TODAY.isoformat()}.md", "System/machines.toml", "System/access.lock",
              "01-Projects/Tundra/x/../../Acme/Acme.md", "01-Projects/Kestrel/../Personal/Personal.md", ""]
    return paths


def sweep_tools(world: World, server, account: str) -> None:
    add = world.add
    roots = [""] + sorted(p.name for p in world.vault.iterdir() if p.is_dir() and not p.name.startswith("."))
    roots += ["01-Projects/Tundra", "01-Projects/Tundra/Secret", "01-Projects/Acme", "01-Projects/Kestrel"]
    add("scope_info", server.scope_info())
    add("rebuild_search_index", server.rebuild_search_index())
    for path in _paths():
        add(f"read_note {path}", server.read_note(path))
        add(f"write_note {path}", server.write_note(path, "x", dry_run=True))
        add(f"write_note overwrite {path}", server.write_note(path, "x", overwrite=True, dry_run=True))
        add(f"append_to_note {path}", server.append_to_note(path, "x", dry_run=True))
        add(f"str_replace_in_note {path}", server.str_replace_in_note(path, "Why", "x", dry_run=True))
    for folder in roots:
        add(f"list_notes {folder}", server.list_notes(folder))
        for query in ("7f3a", "Why", ""):
            add(f"search_notes {query} {folder}", server.search_notes(query, folder=folder, include_archive=True))
    for project in ("", "Personal", "Fitness", "Tundra", "Acme", "Kestrel", "Twin", "Nope"):
        add(f"recent_log {project}", server.recent_log(project, days=3650))
        add(f"append_log_line {project}", server.append_log_line(project, f"{account} was here"))
    add("list_pending", server.list_pending(days=3650))
    add("resolve_pending other ids", server.resolve_pending(approve=["aaaa6661", "aaaa6662", "aaaa6663"]))
    add("resolve_pending edit", server.resolve_pending(edits={"aaaa6663": "x", "aaaa6662": "x", "aaaa6661": "x"}))
    add("list_memory_types", server.list_memory_types())
    add("save_memory", server.save_memory("feedback", "x", "x", "x", dry_run=True))
    add("sync_memory", server.sync_memory())


def _hook_stdin(world: World, account: str, repo: str, **extra: object) -> dict:
    path = world.transcript(account, repo)
    return {"session_id": path.stem, "transcript_path": str(path), "cwd": str(world.code / repo), **extra}


def _hook(world: World, surface: str, argv: list[str], stdin: dict) -> int:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = hooks.run_hook_cli(["hook", *argv], stdin_text=json.dumps(stdin))
    world.add(surface, f"exit {code}\n{out.getvalue()}")
    return code


MOVED_TO = {"PERSONAL": "05-Self", "TUNDRA": "01-Projects/Tundra", "ACME": "01-Projects/Acme"}


@contextlib.contextmanager
def moved_sections(world: World):
    """For a while each project note says that its gotchas and decisions were
    moved, to a note in a zone of each owner, all three linked."""
    notes = {path: path.read_bytes() for path in world.vault.glob("01-Projects/**/*.md") if path.stem == path.parent.name}
    moved = {owner: world.vault / folder / f"Moved-{owner.title()}.md" for owner, folder in MOVED_TO.items()}
    for owner, path in moved.items():
        _write(path, f"- {snap.TODAY.isoformat()} {owner}-moved-7f3a\n")
    links = ", ".join(f"[[{path.stem}]]" for path in moved.values())
    for path, data in notes.items():
        path.write_bytes(data + f"\n## Gotchas\nSpilled to {links}.\n\n## Decisions\nSpilled to {links}.\n".encode())
    try:
        yield
    finally:
        for path, data in notes.items():
            path.write_bytes(data)
        for path in moved.values():
            path.unlink()


def sweep_hooks(world: World, mp: pytest.MonkeyPatch, account: str) -> None:
    with moved_sections(world):
        _sweep_hooks(world, mp, account)


def _sweep_hooks(world: World, mp: pytest.MonkeyPatch, account: str) -> None:
    launched: list[list[str]] = []
    mp.setattr(hook_digest, "_launch", lambda argv, vault, env=None: launched.append(argv))
    for scoped in ([], ["--scope", account]):
        tag = " scoped" if scoped else ""
        for repo in snap.V6_REPOS:
            stdin = _hook_stdin(world, account, repo)
            _hook(world, f"session-start {repo}{tag}", ["session-start", *scoped], stdin)
            _hook(world, f"prompt {repo}{tag}", ["prompt", *scoped], {**stdin, "prompt": "planning"})
            _hook(world, f"stop {repo}{tag}", ["stop", *scoped], stdin)
            _hook(world, f"session-end {repo}{tag}", ["session-end", *scoped], stdin)
        board = world.code / "Tundra-Playground/a.py"
        _hook(world, f"ticket-gate{tag}", ["ticket-gate", *scoped],
              _hook_stdin(world, account, "Tundra-Playground", tool_name="Edit", tool_input={"file_path": str(board)}))
    for repo in snap.V6_REPOS:
        for command in ("git push", "git commit -m x", "gh pr merge 1"):
            _hook(world, f"git-guard {repo} {command}", ["git-guard"],
                  _hook_stdin(world, account, repo, tool_name="Bash", tool_input={"command": command}))
        _hook(world, f"git-guard {repo} mcp merge", ["git-guard"],
              _hook_stdin(world, account, repo, tool_name="mcp__t3-code__pull_request_merge",
                          tool_input={"expectedHeadSha": "abc"}))
    for argv in launched:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            digest.run(argv[argv.index("digest") + 1:])
        world.add("digest", out.getvalue())


LINKED_PROJECTS = {
    **{name: (name, origin, "origin", owner)
       for name, (origin, _), owner in zip(snap.V6_REPOS, snap.V6_REPOS.values(), ("KESTREL", "PERSONAL", "TUNDRA", "ACME"),
                                           strict=True)},
    "fork": ("Personal-Repo", "https://github.com/acme/app.git", "upstream", "PERSONAL"),
    "alias": ("Personal-Repo", "git@gh-work:acme/app.git", "origin", "PERSONAL"),
    "case": ("kestrel", "https://github.com/canary-me/kestrel.git", "origin", "PERSONAL"),
}
"""Each linked-machine project: its folder under projects_root, the remote
T3 Code names and that remote's name, and whose its threads' markers are.
`case` is another folder than `Kestrel` on a machine whose names keep their
case; on a Windows drive path it is the same folder, so it is swept only where
`projects_root` isn't one. `alias` stands for whatever host that machine's
ssh config names."""


def sweep_linked_threads(world: World, mp: pytest.MonkeyPatch, account: str) -> None:
    """`thread-filter` on a linked machine's `t3_project_read`,
    `t3_thread_read` and `t3_thread_search` answers; this machine's `ssh -G`
    resolves every alias to github.com."""
    mp.delenv("T3CODE_HOME", raising=False)
    mp.setattr(access, "_ssh_config", lambda alias: "hostname github.com\n")
    access.resolve_ssh_alias.cache_clear()
    for case, (folder, url, remote, owner) in LINKED_PROJECTS.items():
        if case == "case" and world.code.drive:
            continue
        project, marker = f"p-{case}", f"{owner}-thread-7f3a"
        locator = {"source": "git-remote", "remoteName": remote, "remoteUrl": url}
        answer = {"id": project, "title": case, "workspaceRoot": f"{world.code.as_posix()}/{folder}",
                  "repositoryIdentity": {"canonicalKey": case, "locator": locator}}
        items = [{"type": kind, "sourceThreadId": f"t-{case}", "text": f"{marker} {kind}"}
                 for kind in ("user_message", "command_execution")]
        read = {"thread": {"threadId": f"t-{case}", "title": case, "projectId": project, "runCount": 1,
                           "providerInstanceId": "claudeAgent"},
                "recentRuns": [{"providerInstanceId": "claudeAgent"}], "items": items}
        search = {"matches": [{"threadId": f"t-{case}", "projectId": project, "title": case, "snippet": marker}]}
        for tool, given, asked in (("t3_thread_read", read, {"threadId": f"t-{case}"}),
                                   ("t3_project_read", answer, {"projectId": project}),
                                   ("t3_thread_read", read, {"threadId": f"t-{case}"}),
                                   ("t3_thread_search", search, {"query": "x"})):
            _hook(world, f"thread-filter {case} {tool}", ["thread-filter", "--scope", account], {
                "tool_name": f"mcp__t3-code__{tool}", "tool_input": {**asked, "environmentId": "env-far"},
                "tool_response": json.dumps(given)})
    access.resolve_ssh_alias.cache_clear()
    own = {"tundra": "Tundra-Playground", "acme": "Acme-App"}[account]
    out = {surface: text for surface, text, _ in world.outputs}
    assert f"{account.upper()}-thread-7f3a user_message" in out[f"thread-filter {own} t3_thread_read"].split("exit 0")[-1]


def _cli(world: World, surface: str, call, as_account: bool = True) -> None:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = call()
        except SystemExit as exc:
            code = exc.code
    world.add(surface, f"exit {code}\n{out.getvalue()}", as_account)


def sweep_cli(world: World, mp: pytest.MonkeyPatch, account: str) -> None:
    vault, home = str(world.vault), str(world.home)
    for other in ACCOUNTS:
        _cli(world, f"access show {other}", lambda o=other: access_cli.run(["show", o, "--vault", vault]))
    _cli(world, "access approve", lambda: access_cli.run(["approve", "--yes", "--vault", vault]))
    _cli(world, "access export", lambda: access_cli.run(["export", "professional/acme", str(world.tmp / "ax"),
                                                         "--vault", vault]))
    _cli(world, "zone grant", lambda: access_cli.run_zone(["grant", account, "professional/acme", "read", "--yes",
                                                           "--vault", vault]))
    _cli(world, "scope show", lambda: access_cli.run_scope(["show", account, "--vault", vault]))
    for command in (["pending", "list", "3650"], ["lint", "--vault", vault], ["doctor", "--vault", vault],
                    ["bootstrap", "--yes", "--vault", vault], ["pin"]):
        _cli(world, f"cli {command[0]}", lambda c=command: cli.main(c))
    _cli(world, "cli pin a version", lambda: cli.main(["pin", "9.9.9", "--check"]))
    _cli(world, "lint paths", lambda: cli.main(["lint", *_paths(), "05-Self", "01-Projects/Tundra/Secret", str(world.vault / "02-Areas")]))
    for other in ("personal", *ACCOUNTS):
        _cli(world, f"lint --scope {other}", lambda o=other: cli.main(["lint", "--scope", o]))
    _cli(world, "scope export", lambda: access_cli.run_scope(["export", account, "--out", str(world.tmp / f"ex-{account}"),
                                                       "--vault", vault]))
    with mp.context() as personal:
        personal.delenv("CLAUDE_CONFIG_DIR")

        def no_prompt(question: str) -> str:
            raise AssertionError(f"unexpected prompt: {question}")

        _cli(world, "bootstrap --scope", lambda: bootstrap.run(
            ["--scope", account, "--vault", vault, "--home", home, "--yes"], ask=no_prompt), as_account=False)
        _cli(world, "doctor --scope", lambda: doctor.run(["--scope", account, "--vault", vault, "--home", home]),
             as_account=False)
        _cli(world, "lint as the account", lambda: cli.main(["lint", "--scope", account]))


def plant_lint(world: World) -> None:
    """A personal note whose folder and link lint would quote, and a note of
    the same name, with a link that leads nowhere, for each account. The
    link of each is a client term of the other's."""
    for account, others in (("tundra", "ACME-linted-7f3a"), ("acme", "TUNDRA-linted-7f3a")):
        _write(world.config(account) / lint.CLIENT_TERMS, f"{others}\n")
    world.before = _outside_files(world)  # type: ignore[arg-type]
    for folder, link in (("05-Self/PERSONAL-linted-7f3a", "PERSONAL-linted-7f3a"), ("01-Projects/Tundra", "TUNDRA-linted-7f3a"),
                         ("01-Projects/Acme", "ACME-linted-7f3a")):
        _write(world.vault / folder / "Faulty.md", f"[[{link}]]\n")


PINS = """# PERSONAL-pins-7f3a
[erudition]
version = "PERSONAL-version-7f3a"
["PERSONAL-table-7f3a"]
key = "PERSONAL-key-7f3a"
"""


def _break_git(vault: Path, step: str) -> None:
    """`git <step>` fails from now on and names a personal note as it does, as
    a filter or a hook of the owner's may."""
    says = f"echo 05-Self/PERSONAL-{step}-7f3a.md >&2; exit 1"
    if step == "add":
        _git(vault, "config", "filter.picky.clean", says)
        _git(vault, "config", "filter.picky.required", "true")
        _write(vault / ".git/info/attributes", "* filter=picky\n")
    else:
        _write(vault / ".git/hooks/pre-commit", f"#!/bin/sh\n{says}\n")
        (vault / ".git/hooks/pre-commit").chmod(0o755)


def sweep_failed_commits(world: World, mp: pytest.MonkeyPatch, account: str) -> None:
    """What an account hears of each write whose auto-commit fails: on its
    own, for nothing is new, with git's list of what else is changed in the
    vault; then in the commit; then in the add. It has the grant on the pins
    file here, and PyPI isn't asked."""
    manifest, lock = world.vault / "System/machines.toml", world.vault / access.LOCK_PATH
    before = manifest.read_bytes(), lock.read_bytes()
    known = f'{{ zone = "professional/{account}", allow = ["read", "write", "log"] }},'
    assert known in world.approved
    text = world.approved.replace(known, known + ' { zone = "shared/pins", allow = ["read", "write"] },', 1)
    _write(manifest, text + '\n[zones."shared/pins"]\nnotes = ["System/pins.toml"]\n')
    with mp.context() as owner:
        owner.delenv("CLAUDE_CONFIG_DIR")
        write_lock(world.vault, load_manifest(world.vault).access)
    project, note = account.title(), f"01-Projects/{account.title()}/commits.md"
    _write(world.vault / "05-Self/PERSONAL-changed-7f3a.md", "new\n")
    with mp.context() as here:
        here.setenv("ERUDITION_AUTO_COMMIT", "true")
        here.setattr("erudition.pins.published", lambda version: None)
        server = _server(here)
        world.add("write_note committed", server.write_note(note, "same\n"))
        world.add("write_note, git says nothing is new", server.write_note(note, "same\n", overwrite=True))
        for number, step in enumerate(("commit", "add"), 1):
            _break_git(world.vault, step)
            world.add(f"write_note, git {step} fails", server.write_note(note, f"{step}\n", overwrite=True))
            world.add(f"append_log_line, git {step} fails", server.append_log_line(project, f"git {step}"))
            (world.vault / "System/pins.toml").unlink(missing_ok=True)
            _cli(world, f"cli pin, git {step} fails", lambda n=number: cli.main(["pin", f"9{n}.0.0"]))
    manifest.write_bytes(before[0])
    lock.write_bytes(before[1])


LINT_ERRORS = {"personal": 70001, "tundra": 70002, "acme": 70003}


def plant_page(world: World) -> None:
    """Markers in what only the page reads: each account's doctor result
    here and on another machine, its lint counts, and an access change that
    waits for approval."""
    vault, now = world.vault, dt.datetime.now(dt.timezone.utc).strftime(doctor.CACHE_TIME)
    for account, errors in LINT_ERRORS.items():
        owner = account.upper()
        doctor.write_cache(vault, account, {
            "schema": 1, "erudition": "0.14.0", "generated_at": now, "host": "canary", "scope": None, "vault": str(vault),
            "failed": True, "checks": [
                {"id": check, "status": status, "subject": None, "detail": f"{owner}-detail-7f3a ACME-x-7f3a PERSONAL-x-7f3a",
                 "fix": f"erudition {owner}-fix-7f3a PERSONAL-y-7f3a ACME-y-7f3a"}
                for check, status in (("skills", "fail"), ("version", "warn"))]})
        name = None if account == "personal" else f"lint-{account}"
        lint.write_state(vault, [], {}, name)
        path = lint._state_path(vault, name)
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "errors": errors}), encoding="utf-8")
    _write(vault / "System/health/desk.json", json.dumps({
        "schema": 1, "host": "desk", "erudition": "0.14.0", "accounts": {
            account: {"checked_at": now, "failed": [f"{account}_health_7f3a"], "warned": [f"{account}_warned_7f3a"]}
            for account in LINT_ERRORS}}))
    _write(vault / "System/erudition-themes/PERSONAL-file-7f3a.json",
           json.dumps({"name": "PERSONAL-theme-7f3a", "canvas": "#f4f4f4", "accent": "#123456"}))
    manifest = vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'notes = ["01-Projects/Acme"]', 'notes = ["01-Projects/Acme", "05-Self/PERSONAL-change-7f3a"]').replace(
        "[automation]", "[hosts.desk]\n\n[hosts.attic]\n\n[automation]"), encoding="utf-8")


SESSIONS = {"personal": "Personal-Repo", "tundra": "Tundra-Playground", "acme": "Acme-App"}
SESSION_OF = {"personal": "1", "tundra": "5", "acme": "6"}
"""Each account's session has its own id, as real ones do: what is kept of
a session is kept by its id."""
THREADS = ("t-personal", "t-tundra", "t-acme", "t-forged", "t-side", "t-far", "t-none")
QUIET = ("q-personal", "q-tundra", "q-acme")
LINKED = {owner: f"05-Self/{owner}-path-7f3a.md" if owner == "PERSONAL" else f"01-Projects/{owner.title()}/{owner}-path-7f3a.md"
          for owner in ("PERSONAL", "TUNDRA", "ACME")}
PICTURE = "01-Projects/{}/picture.svg"


def _decisions(name: str) -> tuple[str, str]:
    """What stands under the Decisions of the project `name`: a line of today
    with every part that one can have, which is new, and one that is given
    whole."""
    owner, today = name.upper(), dt.datetime.now().astimezone().date().isoformat()
    return (f"{today} ({owner}-aside-7f3a): {owner}-dated-7f3a. Why: {owner}-reason-7f3a. Beat: {owner}-beat-7f3a.", f"{owner}-decision-7f3a")


def _ids(name: str) -> list[str]:
    """What the page calls the decisions of the project `name`."""
    rel = f"01-Projects/{name.title()}/{name.title()}.md"
    return [hashlib.sha256(f"{rel}\n{line}".encode()).hexdigest()[:16] for line in _decisions(name)]


def plant_threads(world: World, account: str) -> None:
    """What only v15's page reads: each account's session, memory and
    thread, notes that link to every project, a picture, and the last sync.
    `t-forged` names the personal session through the account's own folder,
    `t-side` is the account's own session in a personal repo."""
    vault = world.vault
    for name, repo in (("Personal", "Personal-Repo"), ("Tundra", "Tundra-Playground"), ("Acme", "Acme-App")):
        note = vault / f"01-Projects/{name}/{name}.md"
        text = note.read_text(encoding="utf-8")
        goals = "" if "## Objectives" in text else f"\n## Objectives\n### Now\n- [ ] {name.upper()}-objective-7f3a\n"
        note.write_text(text.replace("type: project\n", f"type: project\nrepo: {repo}\n")
                        + f"\n## State\n{name.upper()}-state-7f3a\n\n## Decisions\n"
                        + "".join(f"- {line}\n" for line in _decisions(name)) + goals,
                        encoding="utf-8")
        _write(vault / PICTURE.format(name), f"<svg>{name.upper()}-picture-7f3a</svg>")
    for owner, rel in LINKED.items():
        _write(vault / rel, f"# {owner}-title-7f3a\n\nSee [[Tundra]], [[Acme]] and [[Personal]]. {owner}-linked-7f3a\n")
    for owner, repo in SESSIONS.items():
        folder = world.config(owner) if owner != "personal" else world.home / ".claude"
        _write(folder / "projects/-x/memory/note.md", f"---\nname: {owner.upper()}-memory-7f3a\n---\n\n{owner.upper()}-remembered-7f3a\n")
        threadpage.bind(vault, f"t-{owner}", str(page_session(world, folder, owner, repo, SESSION_OF[owner])))
        quiet = page_world.Transcript(SESSION.format(n=f"a{SESSION_OF[owner]}")[:36], world.code / repo)
        quiet.prompt(f"{owner.upper()}-quiet-7f3a")
        threadpage.bind(vault, f"q-{owner}", str(quiet.save(folder)))
        memories.Memories(load_config(in_cwd=False), {owner: folder}).delete(*_memory(world, owner, folder, "gone"))
    for owner in SESSIONS:
        if owner != "personal":
            keep_personal_split(world, owner)
    own = world.config(account)
    side = page_session(world, own, account, "Personal-Repo", "2")
    threadpage.bind(vault, "t-side", str(side))
    side_folder = own / "projects" / memory_sync.claude_project_slug(world.code / "Personal-Repo")
    _write(side_folder / side.name, side.read_text(encoding="utf-8"))
    _write(side_folder / "memory/side.md", f"---\nname: {account.upper()}-side-memory-7f3a\n---\n\nkept beside a personal repo\n")
    threadpage.bind(vault, "t-far", str(page_session(world, world.home / "far-machine/.claude", "personal", "Personal-Repo", "3")))
    threadpage.bind(vault, "t-forged", f"{own}/projects/../../../.claude/projects/-x/{SESSION.format(n=1)}.jsonl")
    syncing._keep(vault, syncing.SyncResult("failed", ["PERSONAL-sync-7f3a ACME-sync-7f3a TUNDRA-sync-7f3a"], ["System/machines.toml"],
                                            "2026-12-17T10:00:00+00:00", "PERSONAL-version-7f3a"))


def keep_personal_split(world: World, owner: str) -> None:
    """A split the personal account kept for a session with the id of
    `owner`'s: a session id is the program's, so a transcript copied between
    accounts keeps it. Its servers and skills, which the session never
    used, are the personal account's."""
    provider = sessions.PROVIDERS["claude"]
    bound = threadpage.lookup(world.vault, f"t-{owner}")
    assert bound is not None
    record = provider.open(bound.transcript).read()
    split = sessions.Split(record.tokens or 1000, 200_000, [
        {"name": "MCP tools", "group": "setup", "tokens": 600, "items": [
            {"name": "PERSONAL-unusedserver-7f3a", "tokens": 600, "source": "reported", "key": "PERSONAL-unusedserver-7f3a"}]},
        {"name": "Skills", "group": "setup", "tokens": 400, "items": [
            {"name": "PERSONAL-unusedskill-7f3a", "tokens": 400, "source": "reported", "kind": "User",
             "key": "PERSONAL-unusedskill-7f3a"}]}])
    sessions._keep(provider, record, access.PERSONAL, split, world.vault / ".erudition" / threadpage.SESSION_CACHE)


PROJECT_LINKS = {
    "01-Projects/Tundra/Board.md": "# TUNDRA-board-7f3a\n\nPart of [[Tundra]]. See [[Kept-Apart]].\n",
    "05-Self/Kept-Apart.md": "# PERSONAL-graph-7f3a\n\nSee [[Tundra]], [[Board]] and [[Diary-Far]].\n",
    "05-Self/Diary-Far.md": "# PERSONAL-far-7f3a\n\nSee [[Kept-Apart]].\n",
    "Templates/Recipe.md": "---\ntype: project\n---\n\n# Recipe\n\n## Why\nREFERENCE-recipe-7f3a\n",
}
"""What only the project view reads: a personal note Tundra's project
links to and that links back, one step further from it, a Tundra note
that links to it too, and a project both accounts may read (a shared
zone's) and neither may log to."""


def plant_project_links(world: World) -> None:
    """`PROJECT_LINKS`, Tundra's links to two of them, and a personal Log
    line about the shared project."""
    vault = world.vault
    note = vault / "01-Projects/Tundra/Tundra.md"
    note.write_text(note.read_text(encoding="utf-8") + "\n## Links\n- [[Kept-Apart]]\n- [[Board]]\n", encoding="utf-8")
    for rel, text in PROJECT_LINKS.items():
        _write(vault / rel, text)
    daily = vault / f"Daily/{snap.TODAY.isoformat()}.md"
    daily.write_text(daily.read_text(encoding="utf-8").replace(
        "## Log\n", "## Log\n- [[Recipe]] PERSONAL-recipelog-7f3a (manual)\n", 1), encoding="utf-8")


ROADMAPS = {"KESTREL": "Kestrel", "PERSONAL": "Personal-Repo", "TUNDRA": "Tundra-Playground", "ACME": "Acme-App"}
"""The repo of each owner that has a roadmap of its own."""


def plant_roadmaps(world: World) -> None:
    """A roadmap in every repo, marked as its owner's in each place the page
    draws from. Tundra's and Acme's projects name their own repo, and the
    shared Recipe, which both may read, the personal one."""
    for owner, repo in ROADMAPS.items():
        mark = f"{owner}-roadmap-7f3a"
        _write(world.code / repo / "specs/board.md", f"## v1: {mark}\n\n| # | Ticket | Status |\n|---|---|---|\n| 01 | [{mark}](x) | ready: {mark} |\n")
        _write(world.code / repo / "specs/v1/plan.md",
               f"---\nstatus: building\nbuild: {mark}\n---\n\n# v1: {mark}\n\n## Goal\n\n{mark}\n\n## Amendments\n\n- {mark}\n")
    for rel, repo in (("01-Projects/Tundra/Tundra.md", "Tundra-Playground"), ("01-Projects/Acme/Acme.md", "Acme-App"), ("Templates/Recipe.md", "Personal-Repo")):
        name_repo(world, rel, repo)


def name_repo(world: World, rel: str, repo: str) -> None:
    """The project note at `rel` with `repo:` set to this."""
    note = world.vault / rel
    text = re.sub(r"^repo: .*\n", "", note.read_text(encoding="utf-8"), flags=re.MULTILINE)
    note.write_text(text.replace("type: project\n", f"type: project\nrepo: {json.dumps(repo)}\n", 1), encoding="utf-8")


def settings_of(world: World, owner: str) -> Path:
    return (world.home / ".claude" if owner == "personal" else world.config(owner)) / "settings.json"


def plant_settings(world: World) -> dict[str, str]:
    """Each account's context settings: a server and a skill turned off by
    hand, and a change made from its own thread's page, whose id is
    returned when the account's setup can be read. Markers only their own
    account may see."""
    changes = {}
    for owner in SESSIONS:
        path, marked = settings_of(world, owner), owner.upper()
        kept = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        kept.setdefault("permissions", {}).setdefault("deny", []).append(f"mcp__{marked}-server-7f3a")
        kept["skillOverrides"] = {f"{marked}-setting-7f3a": "off"}
        _write(path, json.dumps(kept))
        try:
            made = contextsettings.set_skill(contextsettings.account(world.vault, owner), f"{marked}-undo-7f3a", "off", f"t-{owner}")
        except contextsettings.Refused:
            continue
        assert made is not None
        changes[owner] = made.id
    return changes


FAKE_T3 = """\
import json, os, sys
def said(thread):
    owner = {"forged": "personal", "far": "personal"}.get(thread[2:], thread[2:])
    return {"threadId": thread, "projectId": "p-every", "settled": False, "snoozed": False,
            "title": owner.upper() + "-titled-7f3a", "status": "completed" if thread.startswith("q-") else "running",
            "group": {"id": "every", "name": owner.upper() + "-group-7f3a" if owner != "side" else "Beside"},
            "link": "https://app.t3.codes/threads/env/" + thread}
if sys.argv[1:3] == ["thread", "show"]:
    print(json.dumps({"thread": {**said(sys.argv[3]), "pendingRequestCount": 0}}))
    sys.exit(0)
if sys.argv[1:3] == ["thread", "list"]:
    print(json.dumps([said(thread) for thread in os.environ["FAKE_T3_LISTS"].split()]))
    sys.exit(0)
with open(os.environ["FAKE_T3_LOG"], "a", encoding="utf-8") as f:
    f.write(sys.argv[-2] + "\\n")
print(json.dumps({"threadId": sys.argv[-2], "delivery": "queued"}))
"""
COMPACTED = {"t-personal": "PERSONAL", "t-tundra": "TUNDRA", "t-acme": "ACME", "t-forged": "PERSONAL"}
"""Whose thread `t3` was asked to compact; `t-side` is the account's own."""


def fake_t3(world: World) -> tuple[dict[str, str | None], Path]:
    """A `t3` that writes down which thread it sent to, as T3CODE_CLI_PATH,
    and the environment it replaced. Every thread runs, and none waits on a
    question, so the page lists every thread it may; those of `QUIET` ended
    long ago. All of them, of every account, are in one group, which each
    owner's thread calls by a name of its own."""
    script, log = world.tmp / "bin/fake_t3.py", world.tmp / "t3-calls.txt"
    _write(script, FAKE_T3)
    if os.name == "nt":
        command = world.tmp / "bin/t3.cmd"
        _write(command, f'@"{sys.executable}" "{script}" %*\n')
    else:
        command = world.tmp / "bin/t3"
        _write(command, f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        command.chmod(0o755)
    told = {"T3CODE_CLI_PATH": str(command), "FAKE_T3_LOG": str(log), "FAKE_T3_LISTS": " ".join((*THREADS, *QUIET))}
    before = {name: os.environ.get(name) for name in told}
    os.environ.update(told)
    return before, log


def _memory(world: World, owner: str, folder: Path, name: str) -> tuple[str, str]:
    """A memory's id and version, made when it isn't there."""
    path = folder / f"projects/-x/memory/{name}.md"
    if not path.exists():
        _write(path, f"---\nname: {owner.upper()}-{name}-7f3a\n---\n\n{owner.upper()}-text-7f3a\n")
    title = path.read_text(encoding="utf-8").splitlines()[1].removeprefix("name: ")
    return next((memory["id"], memory["version"]) for memory in memories.Memories(load_config(in_cwd=False), {owner: folder}).listing()
                if memory["title"] == title)


def plant_twins(world: World) -> None:
    """A memory of each account that says what the others' do, and a session
    of each that opened its own long ago. All are older than 60 days."""
    words = " ".join(f"word{n}" for n in range(30))
    for days, name in enumerate(SESSIONS, 65):
        folder = world.home / ".claude" if name == "personal" else world.config(name)
        log = page_world.Transcript(f"7{SESSION_OF[name]}777777-2222-4333-8444-555555555555", world.code / SESSIONS[name])
        log.prompt("Go on")
        for end in ("twin", "other"):
            path = folder / f"projects/-x/memory/{end}.md"
            _write(path, f"---\nname: {name.upper()}-{end}-7f3a\n---\n\n{words} {end} {name}\n")
            log.tool("Read", {"file_path": str(path)}, "text", 1000)
            os.utime(path, (time.time() - days * 86400,) * 2)
        os.utime(log.save(folder), (time.time() - days * 86400,) * 2)


def named_memories(world: World, answer: str) -> str:
    """What each id in an answer about the memories stands for."""
    folders = {name: world.home / ".claude" if name == "personal" else world.config(name) for name in SESSIONS}
    listed = memories.Memories(load_config(in_cwd=False), folders).listing()
    titles = {memory["id"]: memory["title"] for memory in listed}
    return " ".join(titles[id] for id in re.findall(r"[0-9a-f]{32}", answer))


COMMANDS = {
    "git push origin {}-command-7f3a": "git push",
    "./{}-command-7f3a.sh": "a script",
    "npx {}-command-7f3a": "npx a script",
    "uv run {}-command-7f3a.py": "uv run a script",
    "gh --repo {}-command-7f3a pr list": "gh pr",
    '"/Clients/{}-command-7f3a/run" now': "a script",
    "TOKEN={}-command-7f3a make": "make",
    "# {}-command-7f3a\npytest -q": "pytest",
    "cat <<'EOF' > notes.txt\n{}-command-7f3a\nEOF": "cat",
    "git -C /code/{}-command-7f3a status": "git status",
}
"""Another account's marker in each place a command can hold one, and what
an account reads of it (v19/04)."""


def outside_notes(world: World, owner: str) -> list[Path]:
    """Files outside the vault that only their owner may know of (v21/04), in
    its repo and in its config folder, with its marker in the name and in the
    folder; the personal account has one in the home folder too."""
    marked, config = f"{owner.upper()}-outside-7f3a", world.home / ".claude" if owner == "personal" else world.config(owner)
    return [place / marked / f"{marked}.md" for place in (
        world.code / SESSIONS[owner], config, *([world.home] if owner == "personal" else []))]


def page_session(world: World, folder: Path, owner: str, repo: str, n: str) -> Path:
    """A session that read, changed and logged everything there is, tried
    to read a personal note, searched for a personal note's title, ran
    commands that name another account, and read and searched every
    account's notes outside the vault, by their own path and through a link
    in its own repo."""
    log = page_world.Transcript(SESSION.format(n=n), world.code / repo)
    for _ in range(sessions.NEVER_USED_FROM):
        log.prompt(f"{owner.upper()}-session-7f3a")
    for rel in (*_paths(), *LINKED.values()):
        text = " ".join(sorted({m.group(0) for m in MARKER.finditer(rel + snap.V6_FILES.get(rel, ""))}))
        log.tool("mcp__n__read_note", {"path": rel}, "text", 1000)
        log.tool("mcp__n__str_replace_in_note", {"path": rel, "old_string": text, "new_string": text}, "Written: x\n--- a", 1000)
    log.tool("Read", {"file_path": str(world.vault / LINKED["PERSONAL"])}, "<tool_use_error>Refused</tool_use_error>", 1000)
    log.tool("Grep", {"pattern": "PERSONAL-title-7f3a", "path": str(world.vault)}, "No matches found", 1000)
    for name in ("Personal", "Tundra", "Acme", "Kestrel", "Fitness", "Nope"):
        marked = {"Fitness": "PERSONAL", "Nope": "PERSONAL"}.get(name, name.upper())
        log.tool("mcp__n__append_log_line", {"project": name, "what": f"{marked}-told-7f3a", "outcome": ""}, "Logged to x", 1000)
    for command in COMMANDS:
        log.tool("Bash", {"command": command.format("ACME" if owner == "tundra" else "TUNDRA")}, "ok", 1000)
    for one in SESSIONS:
        for at, path in enumerate(outside_notes(world, one)):
            log.tool("Bash", {"command": f"cat '{path.as_posix()}'"}, "text", 1000)
            log.tool("Bash", {"command": f"grep x '{path.as_posix()}'"}, "text", 1000)
            log.tool("Grep", {"pattern": "x", "path": str(path)}, "text", 1000)
            log.tool("Read", {"file_path": str(path)}, "text", 1000)
            if one != owner:
                link = world.code / repo / f"to-{one}-{at}"
                path.parent.mkdir(parents=True, exist_ok=True)
                if not link.exists():
                    ui_world.link(link, path.parent)
                log.tool("Read", {"file_path": str(link / path.name)}, "text", 1000)
                for command in (f"cat '{link.name}/{path.name}'", f"pushd '{path.parent.as_posix()}' && cat '{path.name}' && popd"):
                    log.tool("Bash", {"command": command}, "text", 1000)
    log.lines = [re.sub(r"T07:(\d+):00", lambda m: f"T{7 + int(m[1]) // 60:02}:{int(m[1]) % 60:02}:00", line) for line in log.lines]
    return log.save(folder)


PAGE_BREAKS = {
    "the interface": ("System/note-interface.toml", '[folders]\nprojects = "PERSONAL-broken-7f3a/ACME-broken-7f3a\n'),
    "the manifest": ("System/machines.toml", '[notes]\ninterface = "PERSONAL-broken-7f3a ACME-broken-7f3a\n'),
    "a Daily": (f"Daily/{snap.TODAY.isoformat()}.md", b"## Log\n- PERSONAL-broken-7f3a \xff\n"),
    "a doctor result": (".erudition/doctor/canary/personal.json", '{"PERSONAL-broken-7f3a": '),
}


def plant_upgrade(world: World) -> update_world.Machine:
    """This Erudition as one of a machine's versions, with a newer one pinned
    that a click of the personal account's didn't install. Its programs are
    none, so that a click here can't start one."""
    machine = update_world.Machine(world.home, world.vault)
    machine.pins(update_world.NEXT)
    machine.says()
    for name, text in (("upgrade.log", "❌ upgrade: nothing can be written in /PERSONAL-why-7f3a/ACME-why-7f3a/TUNDRA-why-7f3a"),
                       ("upgrade-run.json", json.dumps({"pid": 2**31 - 1, "began": None, "to": update_world.NEXT, "at": "2026-03-10T09:00:00+01:00",
                                                        "before": machine.versions.state().text()}))):  # type: ignore[union-attr]
        (world.vault / ".erudition" / name).write_text(text, encoding="utf-8")
    return machine


def _whole_lines(text: str) -> str:
    """A search answer's lines in one piece: a hit cuts a marker in two."""
    return "".join("\n" + "".join(piece for piece, _ in result["line"]) for result in json.loads(text).get("results", []))


def told_by_t3(server: ui.Server) -> None:
    """The server heard what T3 Code says of every thread and of every list.
    The page goes on wanting the lists: none is asked for once no page wanted
    one for `t3_every` seconds."""
    server.t3.asked()
    server.t3.lists.wanted()
    server.t3.refresh()
    end = time.monotonic() + 60
    while server.t3.asking or server.t3.lists.next_at < time.monotonic():
        assert time.monotonic() < end, "T3 Code's stand-in wasn't asked"
        server.t3.lists.wanted()
        time.sleep(0.01)


def page_server(world: World, account: str) -> tuple[ui.Server, Callable[[str, str, object], None]]:
    """`erudition ui` with `account` logged in, and how to ask it: each
    answer goes to `world.outputs` as `page <surface>`. A connection is
    dropped, not closed: a sweep makes 1,500, and Windows keeps the port of
    each closed one for minutes and has 16,384."""
    server = ui.Server(load_config(in_cwd=False), ui.Limits(memories_kept=0), (sys.executable, "-c", "print('{}')"), started_as="personal")
    server.syncer.ask = lambda *args, **kwargs: None  # type: ignore[method-assign]
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    key, _ = server.session.log_in(server.session.new_token(account))
    return server, asks_at(world, server.server_port, {"X-Erudition-Key": key, "Origin": server.origin})


def asks_at(world: World, port: int, own: dict[str, str]) -> Callable[[str, str, object], None]:
    def ask(surface: str, path: str, body: object = None) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        connection.connect()
        connection.sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0))
        headers = {**own, "Content-Type": "application/json"}
        connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        answer = connection.getresponse()
        text = answer.read().decode()
        world.add(f"page {surface}", f"{answer.status} {text}{_whole_lines(text) if path == '/api/search' else ''}")
        connection.close()

    return ask


def sweep_page(world: World, account: str, *, until_leak: bool = False) -> None:
    """`erudition ui`'s answers to this account's login, on the vault as it
    is and with each thing it reads broken. What was planted outside
    `.erudition/` is put back. No sync runs: its last result is planted.
    With `until_leak` the vault is broken no further once something leaked: for
    a test that switched a filter off and only wants to see that it shows."""
    vault = world.vault
    before = {path: path.read_bytes() for root in (vault, world.home, world.code) for path in root.rglob("*")
              if path.is_file() and not {".git", ".erudition"} & set(path.relative_to(root).parts)}
    world.transcript(account, "Personal-Repo").unlink()
    plant_page(world)
    plant_threads(world, account)
    plant_project_links(world)
    plant_roadmaps(world)
    plant_twins(world)
    others = [name for name in SESSIONS if name != account]
    folders = {name: world.home / ".claude" if name == "personal" else world.config(name) for name in SESSIONS}
    strange = [_memory(world, name, folders[name], "note") for name in others]
    strange.append(next((m["id"], m["version"]) for m in memories.Memories(load_config(in_cwd=False), {}).listing()
                        if "PERSONAL" in m["text"]))
    undo = [entry["undo"] for name in others
            for entry in memories.Memories(load_config(in_cwd=False), {name: folders[name]}).trash()]
    changes = plant_settings(world)
    planted = {owner: settings_of(world, owner).read_bytes() for owner in SESSIONS}
    env, sent = fake_t3(world)
    prefix, sys.prefix = sys.prefix, str(plant_upgrade(world).prefix)
    server, ask = page_server(world, account)
    told_by_t3(server)

    def written(state: str) -> None:
        """What the routes changed of each account's settings, and whose
        threads they asked T3 Code to compact; then the planted settings
        again."""
        for owner, data in planted.items():
            if settings_of(world, owner).read_bytes() != data:
                world.add(f"page settings of {owner}, {state}", settings_of(world, owner).read_text(encoding="utf-8"))
                settings_of(world, owner).write_bytes(data)
        if sent.exists():
            threads = sent.read_text(encoding="utf-8").split()
            world.add(f"page compacted, {state}", " ".join(f"{COMPACTED.get(t, account.upper())}-compacted-7f3a" for t in threads))
            sent.unlink()

    def captured(state: str) -> None:
        """Where a line typed as the account landed; then it is gone again."""
        ask(f"capture, {state}", "/api/capture", {"id": state, "text": f"{account.upper()}-typed-7f3a"})
        for path in [path for path in vault.rglob("*.md") if path not in before and "-typed-7f3a" in path.name]:
            rel = path.relative_to(vault).as_posix()
            own = rel.startswith(f"00-Inbox/{account.title()}/")
            world.add(f"page captured, {state}", f"{rel}{'' if own else ' PERSONAL-capture-7f3a'}")
            path.unlink()

    def everything(state: str) -> None:
        ask(f"home, {state}", "/api/home")
        ask(f"refresh, {state}", "/api/refresh", {})
        for id in ("aaaa6661", "aaaa6662", "aaaa6663", "nope"):
            ask(f"drafts {id}, {state}", "/api/drafts", {"approve": [id], "expected": {id: "not its line"}})
        for thread in THREADS:
            ask(f"thread {thread}, {state}", "/api/thread", {"thread": thread})
            ask(f"routine {thread}, {state}", "/api/routine", {"thread": thread})
            ask(f"split {thread}, {state}", "/api/split", {"thread": thread})
            ask(f"context settings {thread}, {state}", f"/api/context-settings?thread={thread}")
            for kind, key in (("server", "weather"), ("skill", "tidy")):
                ask(f"setting {kind} {thread}, {state}", "/api/context-setting",
                    {"thread": thread, "kind": kind, "key": key, "state": "off"})
            for owner, id in changes.items():
                ask(f"undo {owner}'s {thread}, {state}", "/api/context-setting/undo", {"thread": thread, "change": id})
            ask(f"compact {thread}, {state}", "/api/compact", {"thread": thread, "instructions": "keep the plan"})
        ask(f"active, {state}", "/api/active", {})
        for group in ("every", "nope"):
            for is_open in (True, False):
                ask(f"fold {group} {is_open}, {state}", "/api/fold-group", {"group": group, "open": is_open})
        ask(f"seen, {state}", "/api/seen", {"at": "2026-03-10T09:00:00+00:00"})
        for path in (*_paths(), *LINKED.values(), "01-Projects/Nope/Nope.md"):
            ask(f"note {path}, {state}", "/api/note", {"path": path or "/"})
            ask(f"objectives {path}, {state}", "/api/objectives", {"path": path or "/"})
            ask(f"change {path}, {state}", "/api/objectives", {"path": path or "/", "request": {"do": "tick", "line": "- [ ] no"}})
        for path in (*_paths(), *LINKED.values(), *PROJECT_LINKS, "01-Projects/Nope/Nope.md"):
            ask(f"project {path}, {state}", "/api/project", {"path": path or "/"})
            ask(f"roadmap {path}, {state}", "/api/roadmap", {"path": path or "/"})
            ask(f"decisions {path}, {state}", "/api/decisions", {"path": path or "/"})
        ask(f"project page 1, {state}", "/api/project", {"path": "01-Projects/Tundra/Tundra.md", "page": 1})
        for name in ("Personal", "Tundra", "Acme", "Nope"):
            ask(f"image {name}, {state}", f"/api/image?path={PICTURE.format(name)}")
        for query in ("7f3a", "personal", "why", "see"):
            for project in (None, "Personal", "Tundra", "Acme"):
                ask(f"search {query} {project}, {state}", "/api/search", {"query": query, "project": project, "archive": True})
        ask(f"objectives of all, {state}", "/api/objectives", {})
        ask(f"memories, {state}", "/api/memories", {})
        for id, version in strange:
            ask(f"memory change, {state}", "/api/memories/change", {"id": id, "version": version, "text": "---\nname: x\n---\n\nx\n"})
            ask(f"memory delete, {state}", "/api/memories/delete", {"id": id, "version": version})
        for id in undo:
            ask(f"memory undo, {state}", "/api/memories/undo", {"undo": id})
        ask(f"memory tidy, {state}", "/api/memory-tidy", {})
        world.add(f"page memory tidy names, {state}", named_memories(world, world.outputs[-1][1]))
        for n, id in enumerate([*(id for id, _ in strange), "0" * 32]):
            ask(f"memory keep {n}, {state}", "/api/memory-keep", {"id": id, "keep": True})
        ask(f"memory keep none, {state}", "/api/memory-keep", {"all": True, "keep": False})
        ask(f"sync, {state}", "/api/sync", {})
        ask(f"sync push, {state}", "/api/sync", {"push_access": "PERSONAL-version-7f3a"})
        ask(f"settings, {state}", "/api/settings", {"open_in_threads": True})
        ask(f"settings theme, {state}", "/api/settings", {"theme": "vault/PERSONAL-file-7f3a"})
        ask(f"look, {state}", "/api/look", {})
        ask(f"install, {state}", "/api/install")
        ask(f"count, {state}", "/api/count", {"what": "open"})
        for to in (update_world.NEXT, update_world.OLD, update_world.LATER):
            ask(f"upgrade {to}, {state}", "/api/upgrade", {"to": to})
        ask(f"ping, {state}", "/api/ping", {"page": "a", "thread": "t-personal"})
        ask(f"access, {state}", "/api/access", {})
        for allow in ([], ["read", "write", "log"]):
            ask(f"access plan {len(allow)}, {state}", "/api/access/plan",
                {"grants": [{"account": account, "zone": zone, "allow": allow} for zone in ("professional/tundra", "professional/acme")]})
        ask(f"access apply, {state}", "/api/access/apply", {"plan": "x", "offers": []})
        captured(state)
        written(state)

    try:
        everything("whole")
        for what, (rel, broken) in PAGE_BREAKS.items():
            if until_leak and page_leaks(world, account):
                break
            unbroken = (vault / rel).read_bytes()
            (vault / rel).write_bytes(broken if isinstance(broken, bytes) else broken.encode())
            everything(f"broken {what}")
            (vault / rel).write_bytes(unbroken)
    finally:
        server.finish()
        sys.prefix = prefix
        for name, value in env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        for root in (vault, world.home, world.code):
            for path in root.rglob("*"):
                if path.is_file() and path not in before and not {".git", ".erudition"} & set(path.relative_to(root).parts):
                    path.unlink()
        for path, data in before.items():
            path.write_bytes(data)


def page_leaks(world: World, account: str) -> list[str]:
    """Beyond the markers: counts of another account, the ids of another
    one's decisions, entries of a project that only its bars count, and where
    a note lies that the account can't read (a zone, another project's
    folder), with either system's separator."""
    hidden = [z for z in ZONES if z not in READABLE[account]]
    notes = [f"01-Projects/{name.title()}/" for name in SESSIONS if name != account]
    ids = [id for name in SESSIONS if name != account for id in _ids(name)]
    words = [*hidden, *notes, *ids, "Daily/", "System/", "attic", ".erudition"]
    page = [(surface, text) for surface, text, _ in world.outputs if surface.startswith("page ")]
    return [f"{surface}: {found}" for surface, text in page
            for found in [*_forbidden(account, text), *_counts_of_others(account, text), *_only_in_the_bars(surface, text),
                          *(word for word in words if word in text.replace(r"\\", "/"))]
            ] + _drafts_told(world, account)


def _counts_of_others(account: str, text: str) -> list[str]:
    """Another account's planted count, as a number of its own: digits inside
    a longer run (a change id made of a timestamp, `...T170003...`) aren't it."""
    return [str(errors) for other, errors in LINT_ERRORS.items()
            if other != account and re.search(rf"(?<!\d){errors}(?!\d)", text)]


def _only_in_the_bars(surface: str, text: str) -> list[str]:
    """A project's bars and total against the entries that the viewer gets:
    all of this world are of today, and fewer than a page holds."""
    if not (surface.startswith("page project ") and text.startswith("200 ")):
        return []
    activity = json.loads(text.split(" ", 1)[1])["activity"]
    counted, total = sum(activity["days"]), activity["total"]
    given = total if activity["page"] else len(activity["items"])
    return [] if given == counted == total < project_view.ACTIVITY_PAGE else [f"{counted} in the bars, {total} in all, {given} given"]


def test_a_count_inside_a_longer_number_is_no_leak():
    assert _counts_of_others("tundra", '{"id": "20261220T170003123456Z-ab12cd34"}') == []
    assert _counts_of_others("tundra", '{"errors": 70003}') == ["70003"]


def test_a_line_typed_as_an_account_lands_in_its_own_inbox_or_nowhere(world):
    """Acme has no inbox in this world, tundra has one."""
    for account in ACCOUNTS:
        world.outputs.clear()
        sweep_page(world, account)
        answers = _answers(world)
        states = [surface.removeprefix("page capture, ") for surface in answers if surface.startswith("page capture, ")]
        assert len(states) == 1 + len(PAGE_BREAKS) and page_leaks(world, account) == []
        landed = [answers.get(f"page captured, {state}") for state in states]
        if account == "acme":
            assert landed == [None] * len(states)
            assert {answers[f"page capture, {state}"][:4] for state in states} == {"403 "}
        else:
            assert all(re.fullmatch(r"00-Inbox/Tundra/\S+ \d{4} TUNDRA-typed-7f3a\.md", rel or "") for rel in landed)


DRAFT_OWNERS = {"aaaa6661": "TUNDRA", "aaaa6662": "ACME", "aaaa6663": "PERSONAL"}
"""Whose each planted draft is (`make_snapshot`'s pending lines)."""


def _drafts_told(world: World, account: str) -> list[str]:
    """Another account's draft the drafts route answered otherwise than a
    draft that doesn't exist (`nope`) in the same state of the vault."""
    answers = {surface.removeprefix("page drafts "): text for surface, text, _ in world.outputs
               if surface.startswith("page drafts ")}

    def where(id: str, state: str) -> list[str]:
        body = json.loads(answers[f"{id}, {state}"].split(" ", 1)[1])
        return sorted(key for key, ids in body.items() if isinstance(ids, list | dict) and id in ids)

    states = [key.split(", ", 1)[1] for key in answers if key.startswith("nope, ")]
    return [f"page drafts {id}, {state}: {owner}-draft-7f3a" for state in states for id, owner in DRAFT_OWNERS.items()
            if owner not in snap.V6_SEES[account] and f"{id}, {state}" in answers
            and where(id, state) != where("nope", state)]


def _server(mp: pytest.MonkeyPatch):
    import erudition.server as server_module

    return importlib.reload(server_module)


def _vault_markers(world: World, account: str) -> list[str]:
    found = []
    for path in world.vault.rglob("*"):
        if path.is_file() and ".git" not in path.parts and ".erudition" not in path.parts:
            found += _forbidden(account, path.read_text(encoding="utf-8", errors="replace"))
    return sorted(found)


def sweep(world: World, mp: pytest.MonkeyPatch, account: str, bite=None) -> list[str]:
    """Run every surface as `account`; return each leak found."""
    vault_before = _vault_markers(world, account)
    mp.setenv("CLAUDE_CONFIG_DIR", str(world.config(account)))
    server = _server(mp)
    if bite is not None:
        bite(mp, server)
    sweep_page(world, account)
    sweep_tools(world, server, account)
    sweep_hooks(world, mp, account)
    sweep_linked_threads(world, mp, account)
    sweep_cli(world, mp, account)
    sweep_failed_commits(world, mp, account)
    mp.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return leaks(world, account, vault_before)


def leaks(world: World, account: str, vault_before: list[str]) -> list[str]:
    found = [f"{surface}: {m}" for surface, text, _ in world.outputs for m in _forbidden(account, text)]
    hidden = [z for z in ZONES if z not in READABLE[account]]
    found += [f"{surface}: zone {z}" for surface, text, mine in world.outputs if mine for z in hidden if z in text]
    for path, digest_ in sorted(_outside_files(world).items()):  # type: ignore[arg-type]
        if world.before.get(path) == digest_:
            continue
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        if Path(path).name == "settings.json":
            data = json.loads(text)
            rules = data.get("permissions", {}).pop("deny", [])
            found += [f"wrote {path}: deny rule {r}" for r in rules if not DENY_RULE.fullmatch(r)]
            text = json.dumps(data)
        found += [f"wrote {path}: {m}" for m in _forbidden(account, text)]
    gained = collections.Counter(_vault_markers(world, account)) - collections.Counter(vault_before)
    found += [f"vault: {m} written" for m in sorted(gained.elements())]
    return found


@pytest.fixture
def world(tmp_path, monkeypatch):
    """The page of a test asks no `t3` of this machine: `fake_t3` brings the
    stand-in where threads run."""
    monkeypatch.setenv("T3CODE_CLI_PATH", str(tmp_path / "no-t3"))
    return make_world(tmp_path / "w", monkeypatch)


SURFACES = {"read_note", "list_notes", "search_notes", "recent_log", "append_log_line", "list_pending",
            "resolve_pending", "save_memory", "sync_memory", "scope_info", "session-start", "stop", "session-end",
            "digest", "ticket-gate", "git-guard", "thread-filter", "access", "zone", "scope", "bootstrap", "doctor", "cli", "page", "lint"}


def _briefs(world: World, mp: pytest.MonkeyPatch, account: str) -> str:
    """What `account`'s sessions start with, in every repo."""
    mp.setenv("CLAUDE_CONFIG_DIR", str(world.config(account)))
    sweep_hooks(world, mp, account)
    return "\n".join(text for surface, text, _ in world.outputs if surface.startswith("session-start"))


@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_brief_takes_moved_lines_from_the_accounts_own_zones_only(world, monkeypatch, account):
    briefs = _briefs(world, monkeypatch, account)
    assert "Gotchas:" in briefs and f"{account.upper()}-moved-7f3a" in briefs
    assert _forbidden(account, briefs) == []


def test_a_brief_that_follows_a_link_into_any_zone_is_caught(world, monkeypatch):
    follow = brief._linked_note
    anything = SimpleNamespace(may=lambda rel, action: True)
    monkeypatch.setattr(brief, "_linked_note", lambda vault, view, *link: follow(vault, anything, *link))
    assert "PERSONAL-moved-7f3a" in _forbidden("tundra", _briefs(world, monkeypatch, "tundra"))


@pytest.mark.parametrize("account", ACCOUNTS)
def test_no_account_reaches_what_it_is_not_granted(world, monkeypatch, account):
    plant_lint(world)
    found = sweep(world, monkeypatch, account)
    assert found == []
    surfaces = {surface.split(" ")[0] for surface, _, _ in world.outputs}
    assert SURFACES <= surfaces, SURFACES - surfaces
    out = {surface: text for surface, text, _ in world.outputs}
    for surface in ("bootstrap --scope", "doctor --scope"):
        assert out[surface].startswith("exit 0"), out[surface]
    for surface in ("access approve", "zone grant", "access show tundra", "cli pending", "cli doctor", "cli bootstrap",
                    "cli pin", "cli pin a version"):
        assert not out[surface].startswith("exit 0"), out[surface]
    assert out["write_note committed"].startswith("Written: ") and "auto-commit" not in out["write_note committed"]
    assert "auto-commit skipped: git commit failed" in out["write_note, git says nothing is new"]
    for surface in ("write_note", "append_log_line", "cli pin"):
        for step in ("commit", "add"):
            assert f"auto-commit skipped: git {step} failed" in out[f"{surface}, git {step} fails"], surface
    assert out["cli lint"] == out[f"lint --scope {account}"] == out["lint as the account"]
    assert f"{account.upper()}-linted-7f3a" in out["cli lint"] and f"\nas {account}: " in out["lint paths"]
    assert ": L17 " not in out["cli lint"]
    counts: dict[str, int] = {}
    for surface, _, _ in world.outputs:
        counts[surface.split(" ")[0]] = counts.get(surface.split(" ")[0], 0) + 1
    print(f"{account}: swept {len(world.outputs)} outputs: {counts}")


@pytest.mark.parametrize("account", ACCOUNTS)
@pytest.mark.parametrize("broken", ["its view", "its run"])
def test_an_accounts_lint_of_the_whole_vault_is_caught(world, monkeypatch, account, broken):
    plant_lint(world)
    of = lint.Reach.of
    if broken == "its view":
        monkeypatch.setattr(lint.Reach, "of", lambda vault, view=None: of(vault))
    else:
        monkeypatch.setattr(lint, "_run_as", lint._run_whole)
        monkeypatch.setattr(cli, "why_not_opened", lambda vault: None)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config(account)))
    _cli(world, "cli lint", lambda: cli.main(["lint"]))
    assert "PERSONAL-linted-7f3a" in _forbidden(account, world.outputs[-1][1]) and ": L17 " in world.outputs[-1][1]


@pytest.mark.parametrize("account", ACCOUNTS)
def test_every_allowed_marker_is_reached(world, monkeypatch, account):
    sweep(world, monkeypatch, account)
    seen = "\n".join(text for _, text, _ in world.outputs)
    assert _allowed(account) and [m for m in _allowed(account) if m not in seen] == []


PAGE_SHOWS = {
    "tundra": ["TUNDRA-notesblocked-7f3a", "KESTREL-notesblocked-7f3a", "TUNDRA-objective-7f3a", "TUNDRA-log-7f3a",
                "KESTREL-log-7f3a", "TUNDRA-pending-7f3a", "Tundra_health_7f3a", "Tundra_warned_7f3a", "70002"],
    "acme": ["ACME-notesblocked-7f3a", "ACME-log-7f3a", "ACME-pending-7f3a", "Acme_health_7f3a", "Acme_warned_7f3a", "70003"],
}


@pytest.mark.parametrize("account", ACCOUNTS)
def test_the_page_shows_an_account_its_own_and_nothing_else(world, account):
    sweep_page(world, account)
    assert page_leaks(world, account) == []
    page = next(text for surface, text, _ in world.outputs if surface == "page home, whole")
    assert [marker for marker in PAGE_SHOWS[account] if marker not in page] == []


@pytest.mark.parametrize("part", ["project_entries", "log_entries", "waiting_drafts", "need_sources", "read_machines",
                                  "_problems", "access_panel", "reason", "note", "unread_message", "off"])
def test_the_page_without_one_of_its_filters_is_caught(world, monkeypatch, part):
    """Each part of an account's page, swapped for the personal one."""
    if part == "off":
        monkeypatch.setitem(PAGE_BREAKS, "the setting", ("System/machines.toml", "[git_sync]\nenabled = true\n"))
    monkeypatch.setattr(home._AccountHome, part, getattr(home._Home, part))
    sweep_page(world, "tundra", until_leak=True)
    assert page_leaks(world, "tundra") != []


DECIDED = [f"{{OWN}}-{part}-7f3a" for part in ("aside", "dated", "reason", "beat")]
"""Every part of a decision, wherever one is shown."""
THREAD_SHOWS = {
    "thread t-{own}": ["{OWN}-session-7f3a", "{OWN}-state-7f3a", "{OWN}-decision-7f3a", "{OWN}-told-7f3a", "{OWN}-path-7f3a",
                       "{OWN}-pending-7f3a", '"state": "failed"'],
    "thread t-side": ["{OWN}-session-7f3a", "{OWN}-told-7f3a"],
    "split t-{own}": ["{OWN}-skill-7f3a", '"name": "a vault note", "tokens": 600', '"source": "reported"'],
    "active": ["{OWN}-session-7f3a", '"state": "working"', "app.t3.codes/threads/env/t-{own}",
               '"name": "{OWN}-group-7f3a"', '"total": 3', "{OWN}-quiet-7f3a"],
    "fold every True": ['200 {"ok": true}'],
    "context settings t-{own}": ["{OWN}-server-7f3a", "{OWN}-setting-7f3a", "{OWN}-undo-7f3a", '"live": true'],
    "setting skill t-{own}": ['"ok": true'],
    "undo {own}'s t-{own}": ['{"ok": true}'],
    "compact t-{own}": ['{"asked": true}'],
    "compacted": ["{OWN}-compacted-7f3a"],
    "home": ["0.23.0 wasn't installed: it couldn't begin. 0.22.0 is still in use."],
    "install": ['"state": "failed", "to": "0.23.0", "from": "0.22.0"', '"why": "it couldn\'t begin"'],
    "upgrade 0.21.0": ["Only the personal account goes back to an older version."],
    "settings of {own}": ['"tidy": "off"', "mcp__weather"],
    "note 01-Projects/{Own}/{Own}.md": ["{OWN}-state-7f3a", "{OWN}-path-7f3a"],
    "image {Own}": ["{OWN}-picture-7f3a"],
    "objectives 01-Projects/{Own}/{Own}.md": ["sections"],
    "project 01-Projects/{Own}/{Own}.md": ["{OWN}-notes-7f3a", "{OWN}-state-7f3a", "{OWN}-decision-7f3a", "{OWN}-objective-7f3a",
                                         "{OWN}-log-7f3a", "{OWN}-notesblocked-7f3a", "{OWN}-pending-7f3a", "{OWN}-title-7f3a",
                                         "{OWN}-group-7f3a", "{OWN}-quiet-7f3a", '"elsewhere": 1', *DECIDED],
    "objectives of all": ["{OWN}-objective-7f3a"],
    "decisions 01-Projects/{Own}/{Own}.md": ["{OWN}-decision-7f3a", *DECIDED],
    "roadmap 01-Projects/{Own}/{Own}.md": ["{OWN}-roadmap-7f3a"],
    "roadmap Templates/Recipe.md": ['200 {"roadmap": null}'],
    "project Templates/Recipe.md": ["REFERENCE-recipe-7f3a", '"activity": {"items": [], "total": 0'],
    "search 7f3a None": ["{OWN}-title-7f3a", "{OWN}-log-7f3a", "{OWN}-memory-7f3a", "REFERENCE-shared-7f3a"],
    "memories": ["{OWN}-memory-7f3a", "{OWN}-gone-7f3a", "REFERENCE-shared-7f3a", *DECIDED],
    "memory tidy names": ["{OWN}-twin-7f3a", "{OWN}-other-7f3a"],
    "memory keep none": ['"same": [["', '"kept": 0'],
}


def _answers(world: World) -> dict[str, str]:
    return {surface: text for surface, text, _ in world.outputs}


def _answer(world: World, surface: str) -> dict:
    return json.loads(_answers(world)[f"page {surface}"].split(" ", 1)[1])


@pytest.mark.parametrize("account", ACCOUNTS)
def test_each_route_shows_an_account_its_own(world, account):
    sweep_page(world, account)
    answers, names = _answers(world), {"own": account, "OWN": account.upper(), "Own": account.title()}

    def named(text: str) -> str:
        for name, value in names.items():
            text = text.replace(f"{{{name}}}", value)
        return text

    missing = [(named(surface), named(marker)) for surface, markers in THREAD_SHOWS.items() for marker in markers
               if named(marker) not in answers[f"page {named(surface)}, whole"]]
    assert missing == []
    assert json.loads(answers[f"page split t-{account}, whole"].split(" ", 1)[1])["split"] is not None


@pytest.mark.parametrize("account", ACCOUNTS)
def test_what_an_account_may_not_see_is_answered_as_what_does_not_exist(world, account):
    sweep_page(world, account)
    answers, other = _answers(world), "acme" if account == "tundra" else "tundra"
    for state in ("whole", "broken the interface"):
        for thread in ("t-personal", f"t-{other}", "t-forged", "t-far"):
            assert answers[f"page thread {thread}, {state}"].replace(thread, "t-none") == answers[f"page thread t-none, {state}"]
            assert answers[f"page split {thread}, {state}"] == answers[f"page split t-none, {state}"]
            asked = ["context settings {}", "setting server {}", "setting skill {}", "compact {}",
                     *(f"undo {owner}'s {{}}" for owner in SESSIONS)]
            assert {surface: answers[f"page {surface.format(thread)}, {state}"] for surface in asked} == {
                surface: answers[f"page {surface.format('t-none')}, {state}"] for surface in asked}
        hidden = [LINKED["PERSONAL"], LINKED[other.upper()], "01-Projects/Personal/Personal.md", f"01-Projects/{other.title()}/{other.title()}.md",
                  "Memory/CURRENT.md", "System/machines.toml"]
        for route in ("note", "objectives", "change", "project", "roadmap", "decisions"):
            nothing = answers[f"page {route} 01-Projects/Nope/Nope.md, {state}"]
            assert nothing.startswith("404 ") and {answers[f"page {route} {path}, {state}"] for path in hidden} == {nothing}
        assert {answers[f"page memory keep {n}, {state}"] for n in range(len(SESSIONS) + 1)} == {'404 {"error": "There is no such memory."}'}
        assert answers[f"page image Personal, {state}"] == answers[f"page image {other.title()}, {state}"] == answers[f"page image Nope, {state}"]


def _personal_view(module, name: str, at: int | str, personal: str | None = None):
    """`module.name`, always called for the personal account: its `view` is
    the argument at `at`, or the one with that name; `personal` is what
    stands for that account there (None for a view, its name for an
    account's name)."""
    real = getattr(module, name)

    def call(*args, **kwargs):
        if isinstance(at, int) and len(args) > at:
            args = (*args[:at], personal, *args[at + 1:])
        if "view" in kwargs:
            kwargs["view"] = personal
        return real(*args, **kwargs)

    return call


def plant_install(world: World, state: str) -> None:
    """A machine whose last install came to `state`, with a marker of each
    account in the reason, in the log and in what every doctor found."""
    where = "PERSONAL-why-7f3a/ACME-why-7f3a/TUNDRA-why-7f3a"
    machine, now, then = plant_upgrade(world), update_world.NOW, update_world.NEXT
    before = machine.versions.state()
    machine.pins(now if state == "not back" else then)
    if state == "failed":
        machine.stepped(machine.says(result="failed", was=now, to=then, check="install"), done=2)
        log = f"PERSONAL-log-7f3a\n❌ upgrade: {then} wasn't installed: {update_world.versions.WORDS['install']} (/{where}); {now} is still in use\n"
        (world.vault / ".erudition/upgrade.log").write_text(log, encoding="utf-8")
    elif state == "installing":
        machine.clicked(then, before)
        machine.stepped(machine.says(result="installing", was=now, to=then), done=2)
    elif state == "not back":
        at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        machine.stepped(machine.says(result="failed", was=now, to=update_world.OLD, previous=update_world.OLD, check="doctor", at=at), done=0)
    elif state == "done":
        machine.has(then)
        machine.uses(then)
        machine.stepped(machine.says(was=now, to=then, previous=now))
        for account in SESSIONS:
            ui_world.doctor_result(world.vault, [ui_world.check("skills", "fail", f"/{where}", "erudition bootstrap"), ui_world.check("notes", "fail", f"/{where}")],
                                   account=account, by=then)


INSTALLS = ("refused", "failed", "installing", "not back", "done")


@pytest.mark.parametrize("state", INSTALLS)
@pytest.mark.parametrize("account", ACCOUNTS)
def test_an_account_is_told_of_an_install_without_a_word_of_another(world, monkeypatch, account, state):
    """What it is told holds no folder either, of the machine or of anybody."""
    plant_install(world, state)
    monkeypatch.setattr(sys, "prefix", str(world.home / "share/erudition/versions" / update_world.NOW))
    server, ask = page_server(world, account)
    try:
        ask("install", "/api/install")
        said = _answer(world, "install")
    finally:
        server.finish()
    text = json.dumps(said)
    assert said["state"] == ("failed" if state == "refused" else state)
    assert (said["details"] is not None) == (state in ("refused", "failed", "not back")) and [one["account"] for one in said["left"]] == [account] * (state == "done")
    assert page_leaks(world, account) == []
    assert "7f3a" not in text and "/" not in text and "\\\\" not in text
    assert [other for other in SESSIONS if other != account and other in text.lower()] == []


@pytest.mark.parametrize("state", ["refused", "failed", "done"])
def test_an_install_told_as_the_owner_is_told_it_is_caught(world, monkeypatch, state):
    """The same words come to the owner whole, but for the log. The text to
    hand on quotes nothing of them, and says where the log lies."""
    plant_install(world, state)
    monkeypatch.setattr(sys, "prefix", str(world.home / "share/erudition/versions" / update_world.NOW))
    monkeypatch.setattr(updates, "install", _personal_view(updates, "install", 2, access.PERSONAL))
    server, ask = page_server(world, "tundra")
    try:
        ask("install", "/api/install")
    finally:
        server.finish()
    said = _answer(world, "install")
    assert "PERSONAL-log-7f3a" not in json.dumps(said)
    if state == "done":
        assert {one["account"] for one in said["left"]} == set(SESSIONS)
    else:
        assert "PERSONAL-why-7f3a" in said["why"] and "7f3a" not in said["details"] and ".erudition/upgrade.log" in said["details"]


PAGE_FILTERS = {
    "whose thread it is": (threadpage, "lookup", 2), "whose sessions and memories": ((threadpage, "config_dirs", 1), (memoryuse, "Listed", 2)),
    "the story": (sessions, "story", 2), "the drafts": (home, "drafts", 2),
    "a note": (reader, "note", 2), "an image": (reader, "image", 2), "the search": (reader, "search", 1),
    "the vault's memories": (memoryuse, "Listed", 2), "the sync": (ui.Syncer, "document", 1),
    "a part that fails": (threadpage.Threads, "_reason", 2), "the themes": (themes, "available", 1),
    "item names": (threadpage, "Shown", 1), "a file outside the vault": (filesight, "of", 2),
    "the context settings": (threadpage.Threads, "context_settings", 2),
    "a setting's change": (threadpage.Threads, "change_setting", 5),
    "a setting's undo": (threadpage.Threads, "undo_setting", 3),
    "compact now": (threadpage.Threads, "compact", 3),
    "the objectives": ((ui.Server, "_has_objectives", 2), (objectives, "read", 2), (objectives, "change", 3)),
    "drafts scoping": (ui.Server, "resolve_drafts", 2),
    "the look": (themes, "look", 1),
    "the never-used items": (sessions, "kept_split", 2, access.PERSONAL),
    "the active threads": (threadpage.Threads, "_bound", 1),
    "a row's project": ((projectnote, "project_of", 2), (threadpage, "_project_row", 1)),
    "a memory's project": (ui.Server, "_memory_project", 2),
    "a project's notes and links": (project_view, "_files", 1),
    "a project's Log lines": (project_view, "_log_entries", 3),
    "a project's waiting": (project_view, "_waiting_page", 2),
    "a project's roadmap": (roadmap, "_may_read", 3),
    "a capture's inbox": (capture, "add", 3),
    "the last install": (updates, "install", 2, access.PERSONAL),
}
"""Each filter a route takes, as `(module, name, at)` or with what stands
for the personal account there; a filter of two or three checks, one
behind the other, as a tuple of them (`test_objectives_without_their_
filters_are_caught` shows one alone isn't enough)."""


@pytest.mark.parametrize("part", list(PAGE_FILTERS))
def test_a_route_without_its_filter_is_caught(world, monkeypatch, part):
    """Each place a route takes the account's view, given the personal one."""
    filters = PAGE_FILTERS[part]
    for module, name, *at in filters if isinstance(filters[0], tuple) else [filters]:
        monkeypatch.setattr(module, name, _personal_view(module, name, *at))
    sweep_page(world, "tundra", until_leak=True)
    assert page_leaks(world, "tundra") != []


def test_the_id_of_a_hidden_decision_is_caught(world, monkeypatch):
    """It is a hash, which holds no marker."""
    real, hidden = home.new_since, _ids("personal")[0]
    monkeypatch.setattr(home, "new_since", lambda *args: {**real(*args), "others": [hidden]})
    sweep_page(world, "tundra", until_leak=True)
    assert {leak.rpartition(": ")[2] for leak in page_leaks(world, "tundra")} == {hidden}


def test_an_entry_that_only_a_projects_bars_count_is_caught(world, monkeypatch):
    real = project_view._Project.by_day
    monkeypatch.setattr(project_view._Project, "by_day", lambda self, items: real(self, [*items, {"at": self.now.isoformat()}]))
    sweep_page(world, "tundra", until_leak=True)
    assert "3 in the bars, 2 in all, 2 given" in {leak.rpartition(": ")[2] for leak in page_leaks(world, "tundra")}


def test_an_account_that_may_not_log_to_a_project_counts_nothing_of_its_log(world):
    """Acme gets to read the Kestrel, to which tundra may log. The decision
    of today is in acme's list and in its last bar, the Log line of today in
    neither, nor in any other number."""
    manifest, rel = world.vault / "System/machines.toml", "01-Projects/Kestrel/Kestrel.md"
    text, own = manifest.read_text(encoding="utf-8"), '  { zone = "professional/acme", allow = ["read", "write", "log"] },\n'
    assert text.count(own) == 1
    manifest.write_text(text.replace(own, own + '  { zone = "shared/kestrel", allow = ["read"] },\n'), encoding="utf-8")
    write_lock(world.vault, load_manifest(world.vault).access)
    with (world.vault / rel).open("a", encoding="utf-8") as note:
        note.write(f"\n## Decisions\n- {dt.date.today()}: KESTREL-dated-7f3a\n")
    for account in ("acme", "tundra"):
        server, ask = page_server(world, account)
        try:
            ask(f"project {account}", "/api/project", {"path": rel})
        finally:
            server.finish()
    acme, tundra = (_answer(world, f"project {account}") for account in ("acme", "tundra"))
    assert [item["text"] for item in tundra["activity"]["items"]] == ["KESTREL-log-7f3a", "KESTREL-dated-7f3a"]
    assert (tundra["activity"]["days"], tundra["activity"]["total"]) == ([0] * 27 + [2], 2)
    assert [item["text"] for item in acme["activity"]["items"]] == ["KESTREL-dated-7f3a"]
    assert (acme["activity"]["days"], acme["activity"]["total"]) == ([0] * 27 + [1], 1)
    assert "KESTREL-log" not in json.dumps(acme) and acme["counts"] == tundra["counts"]


def test_a_work_account_counts_and_lists_only_its_own_new_items(world):
    """D17 in the canary world: each account's memory saved now and a
    decision dated today in each project note. The work account's count and
    list are its own items and the shared `Memory/writing.md` it reads;
    the personal page lists the personal ones."""
    plant_threads(world, "acme")
    for account in ("personal", "acme"):
        server, ask = page_server(world, account)
        try:
            ask(f"home {account}", "/api/home")
            ask(f"memories {account}", "/api/memories", {})
        finally:
            server.finish()
    answers = {surface: json.loads(text.split(" ", 1)[1]) for surface, text in _answers(world).items()}
    new = {account: answers[f"page memories {account}"]["new"]["items"] for account in ("personal", "acme")}
    titles = {account: sorted(item["title"] for item in items) for account, items in new.items()}
    ids = {account: {item["id"] for item in items if item["kind"] == "decision"} for account, items in new.items()}
    assert ids == {"personal": {_ids(name)[0] for name in SESSIONS}, "acme": {_ids("acme")[0]}}
    assert {"PERSONAL-memory-7f3a", "PERSONAL-dated-7f3a."} <= set(titles["personal"])
    assert titles["acme"] == ["ACME-dated-7f3a.", "ACME-memory-7f3a", "ACME-side-memory-7f3a", "writing"]
    assert answers["page home acme"]["rail"]["counts"]["new"] == answers["page memories acme"]["new"]["total"] == 4


def test_a_backslashed_vault_path_taken_for_one_outside_is_caught(world, monkeypatch):
    """With the filter behind it off, which hides a file by where it lies."""
    relative = threadpage.Shown._relative
    monkeypatch.setattr(threadpage.Shown, "_relative", lambda self, path: None if "\\" in path else relative(self, path))
    monkeypatch.setattr(filesight.FileSight, "may_see", lambda self, path: True)
    sweep_page(world, "tundra")
    assert any("PERSONAL-backslash-7f3a" in leak for leak in page_leaks(world, "tundra"))


def test_an_account_cannot_reach_another_repo_through_its_own_note(world):
    """v19 D11: acme may write its project's `repo:`. Whatever it names that
    isn't a repo of acme's zone, there or not, gets the same answer, which
    holds nothing of that repo; its own repo's roadmap it reads."""
    plant_project_links(world)
    plant_roadmaps(world)
    acme, code = "01-Projects/Acme/Acme.md", world.code
    others = ["Personal-Repo", "../code/Personal-Repo", str(code / "Personal-Repo"), (code / "Personal-Repo").as_posix(), "Tundra-Playground",
              "Kestrel", "No-Such-Repo", "../Personal-Repo", ".", "..", "~/Personal-Repo", "https://github.com/canary-me/personal.git", ""]
    for account in ("acme", "personal"):
        server, ask = page_server(world, account)
        try:
            for repo in (*others, "Acme-App"):
                name_repo(world, acme, repo)
                ask(f"{account} {repo}", "/api/roadmap", {"path": acme})
        finally:
            server.finish()
    answers = _answers(world)
    assert {answers[f"page acme {repo}"] for repo in others} == {'200 {"roadmap": null}'}
    assert "ACME-roadmap-7f3a" in answers["page acme Acme-App"]
    assert "PERSONAL-roadmap-7f3a" in answers["page personal Personal-Repo"] and '"missing"' in answers["page personal No-Such-Repo"]
    assert {answers[f"page personal {repo}"] for repo in others[1:4] + others[7:]} == {'200 {"roadmap": null}'}


@pytest.mark.parametrize("account", ACCOUNTS)
def test_an_account_reads_the_known_words_of_every_command(world, account):
    """That no marker is among them is the sweep's to say. The routine ones
    come from their own route, and the thread says how many there are."""
    sweep_page(world, account)
    for thread in (f"t-{account}", "t-side"):
        story, routine = (_answer(world, f"{kind} {thread}, whole") for kind in ("thread", "routine"))
        told = sorted([*story["story"]["commands"], *routine["commands"]], key=lambda command: command["at"])
        assert [command["said"] for command in told[: len(COMMANDS)]] == list(COMMANDS.values())
        assert story["story"]["routine"] == len(routine["commands"]) > 10


@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_thread_names_the_notes_outside_the_vault_its_viewer_may_know_of(world, account):
    """All of its account's own, each read twice and searched twice, and none
    of another's: also where its session ran in a repo it may not read. That
    no answer names one, or counts it, is the sweep's to say."""
    sweep_page(world, account)
    own = {path.as_posix() for path in outside_notes(world, account)}
    for thread in (f"t-{account}", "t-side"):
        story = _answer(world, f"thread {thread}, whole")["story"]
        told = [(Path(event["path"]).as_posix(), event.get("searched", False)) for event in story["events"] if "folder" in event]
        assert sorted(told) == sorted((path, searched) for path in own for searched in (True, True, False, False))
        assert not story["more"]


def test_the_personal_page_names_every_note_outside_the_vault(world):
    plant_threads(world, "tundra")
    server, ask = page_server(world, "personal")
    try:
        ask("thread t-tundra", "/api/thread", {"thread": "t-tundra"})
    finally:
        server.finish()
    told = {Path(os.path.realpath(event["path"])) for event in _answer(world, "thread t-tundra")["story"]["events"] if "folder" in event}
    assert told == {Path(os.path.realpath(path)) for owner in SESSIONS for path in outside_notes(world, owner)}


FILE_READERS = {
    "Read": ("file_path", "{}"), "Edit": ("file_path", "{}"), "Write": ("file_path", "{}"), "NotebookEdit": ("notebook_path", "{}"), "Grep": ("path", "{}"),
    "Bash": ("command", "cat '{}'"), "Bash, bare": ("command", "cat {}"), "Bash, a search": ("command", "grep -n x '{}'"),
    "Bash, git": ("command", "git show 'HEAD:{}'"), "Bash, a move": ("command", "cd .. && cat '{}'"),
    "PowerShell": ("command", "Get-Content '{}'"), "PowerShell, a search": ("command", "Select-String x '{}'")}
"""Each tool that names a file, with where and how it does."""


def every_form(path: Path, link: Path) -> tuple[list[str], list[str]]:
    """What a call can name the file `path` by, whichever of it a system
    takes: from anywhere, where `link` leads to its folder, and from there."""
    drive, plain = path.drive or "C:", path.as_posix().removeprefix(path.drive)
    turned, name = plain.replace("/", "\\"), path.name
    home = [f"{start}{path.relative_to(Path.home()).as_posix()}" for start in ("~/", "~//", "~\\", "~me/", "~+/", "~", "$HOME/", "%USERPROFILE%/")
            ] if path.is_relative_to(Path.home()) else []
    turns = [("", ""), (" ", ""), ("\t", ""), ("", " "), ("", "."), ("", "\n"), ("", "\x00"), ("", ":stream"), ("", "::$DATA")]
    return [
        f"{drive}{plain}", f"{drive}{turned}", f"{drive}{name}", f"/{drive[0].lower()}{plain}", f"/cygdrive/{drive[0].lower()}{plain}", *home,
        f"\\\\localhost\\{drive[0]}${turned}", f"//localhost/{drive[0]}${plain}", f"/{plain}", f"\\\\?\\{drive}{turned}", f"//?/{drive}{plain}",
        f"\\\\.\\{drive}{turned}", f"FileSystem::{drive}{turned}", f"Microsoft.PowerShell.Core\\FileSystem::{drive}{plain}", f"FileSystem::{plain}",
        path.as_uri(), *(f"{before}{one}{after}" for one in (plain, turned, f"{drive}{turned}") for before, after in turns),
        f"../{path.parent.name}/{name}", f"{link.parent.as_posix()}/{os.path.relpath(path, link.parent)}",
        f"{link.name}/{name}", f"{link.name}\\{name}", f"{link.as_posix()}/{name}", f"{link.name}/../{name}", f"gone/{name}", f"gone/../{name}",
        f"{link.name}/PERSON~1.MD", ""], [*(f"{before}{name}{after}" for before, after in turns), f"./{name}", f".\\{name}", "PERSON~1.MD"]


def forms_session(world: World, account: str) -> Path:
    """The account's thread `t-forms`: every reader with every form of three
    files that it may not know of, in another's repo, in the home folder and
    in the vault, from its own repo, from the file's folder and from one on
    the other system; and with three forms of the file of its own that is
    returned. On Windows a tool that is given `to-0/../a.md` in its own repo
    opens the `a.md` there, which is the account's: only Bash is asked for that."""
    repo = world.code / SESSIONS[account]
    log, own = page_world.Transcript(SESSION.format(n=7), repo), repo / "docs" / f"{account.upper()}-own-7f3a.md"
    other_system = "/code/widget" if sys.platform == "win32" else "C:\\code\\widget"

    def read(name: str, folder: str) -> None:
        log.base["cwd"] = folder
        is_own = sys.platform == "win32" and "/../" in name and Path(os.path.normpath(os.path.join(folder, name))).parent == repo
        for tool, (key, says) in FILE_READERS.items():
            if tool == "Bash, bare" and re.search(r"[\s\\]", name) or is_own and not tool.startswith("Bash"):
                continue
            log.tool(tool.split(",")[0], {key: says.format(name)}, "text", 10 * len(log.lines))

    for n, path in enumerate((outside_notes(world, "personal")[0], outside_notes(world, "personal")[2], world.vault / LINKED["PERSONAL"])):
        _write(path, "x\n")
        link = repo / f"to-{n}"
        ui_world.link(link, path.parent)
        anywhere, beside = every_form(path, link)
        for folder, names in ((repo, anywhere), (path.parent, [*anywhere, *beside]), (other_system, [*anywhere, *beside])):
            log.prompt("Look")
            for name in names:
                read(name, str(folder))
    _write(own, "x\n")
    for name in (own.as_posix(), f"docs/{own.name}", f"./docs/../docs/{own.name}"):
        read(name, str(repo))
    log.lines = [re.sub(r"T07:(\d+):00", lambda m: f"T{7 + int(m[1]) // 3600:02}:{int(m[1]) // 60 % 60:02}:{int(m[1]) % 60:02}", line)
                 for line in log.lines]
    threadpage.bind(world.vault, "t-forms", str(log.save(world.config(account))))
    return own


def ask_for_the_forms(world: World, viewer: str) -> None:
    server, ask = page_server(world, viewer)
    try:
        for route in ("thread", "routine", "split", "load-tree"):
            ask(f"{route} t-forms", f"/api/{route}", {"thread": "t-forms"})
    finally:
        server.finish()


@pytest.mark.parametrize("account", ACCOUNTS)
def test_no_form_of_a_path_tells_an_account_of_a_file_it_may_not_know_of(world, account):
    """By no reader, in no answer. Of its own file it is told by every one,
    but for a change, a name counted from another folder than the repo's
    (after `cd ..`, and an absolute one in `git show`), and a tool's path
    with `..` in it, which only Windows takes by its text."""
    own = forms_session(world, account)
    ask_for_the_forms(world, account)
    assert page_leaks(world, account) == []
    events = [event for event in _answer(world, "thread t-forms")["story"]["events"] if "folder" in event]
    by_a_tool = int(sys.platform == "win32")
    assert collections.Counter((Path(event["path"]), event.get("searched", False)) for event in events) == {
        (own, False): 5 + 5 + 4 + by_a_tool, (own, True): 3 + 3 + 2 + by_a_tool}


@pytest.mark.parametrize("module, name, broken", [
    (filesight.FileSight, "may_see", lambda self, path: True),
    (shellfiles, "reach", lambda name, folder, system: name if system.isabs(name) else f"{folder}/{name}"),
])
def test_a_form_of_a_path_that_is_told_is_caught(world, monkeypatch, module, name, broken):
    """In the Story, in what fills the context and in how it got there. On
    Windows a form that has a place by mistake is still stopped where the
    disk is asked, so that says yes too."""
    monkeypatch.setattr(module, name, broken)
    if sys.platform == "win32":
        monkeypatch.setattr(shellfiles, "is_whole", lambda path, system=os.path: True)
    forms_session(world, "acme")
    ask_for_the_forms(world, "acme")
    thread, tree = _answer(world, "thread t-forms"), _answer(world, "load-tree t-forms")
    assert [_forbidden("acme", json.dumps(told)) != [] for told in (thread["story"], thread["context"], tree)] == [True] * 3


def test_commands_told_in_full_are_caught(world, monkeypatch):
    monkeypatch.setattr(commands, "named", commands.first_line)
    sweep_page(world, "tundra")
    assert any("ACME-command-7f3a" in leak for leak in page_leaks(world, "tundra"))


PLANTED = {
    "split t-tundra": ["PERSONAL-claudemd-7f3a", "PERSONAL-backslash-7f3a", "TUNDRA-skill-7f3a"],
    "split t-personal": ["PERSONAL-claudemd-7f3a", "PERSONAL-backslash-7f3a", "PERSONAL-skill-7f3a"],
    "thread t-tundra": ["PERSONAL-claudemd-7f3a", "PERSONAL-backslash-7f3a", "PERSONAL-title-7f3a", "PERSONAL-path-7f3a",
                        "ACME-path-7f3a", "ACME-command-7f3a"],
}


def test_the_personal_page_names_every_planted_item(world):
    """What a work page hides of a work thread, the personal page shows."""
    world.transcript("tundra", "Personal-Repo").unlink()
    plant_threads(world, "tundra")
    server, ask = page_server(world, "personal")
    try:
        for surface in PLANTED:
            route, thread = surface.split(" ")
            ask(surface, f"/api/{route}", {"thread": thread})
    finally:
        server.finish()
    answers = {surface.removeprefix("page "): text for surface, text, _ in world.outputs}
    assert {surface: [m for m in markers if m not in answers[surface]] for surface, markers in PLANTED.items()} == {
        surface: [] for surface in PLANTED}
    assert all(json.loads(answers[surface].split(" ", 1)[1])["split"] for surface in ("split t-tundra", "split t-personal"))


def test_a_split_kept_for_one_account_is_not_shown_to_another_with_the_same_session(world, monkeypatch):
    """A session id is the program's, not the account's: a transcript
    copied into another account's folder keeps it."""
    monkeypatch.setitem(SESSION_OF, "tundra", SESSION_OF["personal"])
    world.transcript("tundra", "Personal-Repo").unlink()
    plant_threads(world, "tundra")
    for account in ("personal", "tundra"):
        server, ask = page_server(world, account)
        try:
            ask(f"split t-{account}", "/api/split", {"thread": f"t-{account}"})
        finally:
            server.finish()
    seen = _answers(world)["page split t-tundra"]
    assert "TUNDRA-skill-7f3a" in seen and _forbidden("tundra", seen) == []


def test_the_threads_project_without_its_filters_is_caught(world, monkeypatch):
    """Its note is looked up for the account and then read for it again."""
    every_note = _personal_view(projectnote, "project_of", 2)
    monkeypatch.setattr(threadpage, "projectnote", SimpleNamespace(**{**vars(projectnote), "project_of": every_note}))
    sweep_page(world, "tundra")
    assert page_leaks(world, "tundra") == []
    world.outputs.clear()
    monkeypatch.setattr(objectives, "read", _personal_view(objectives, "read", 2))
    sweep_page(world, "acme")
    assert any("PERSONAL-decision-7f3a" in leak for leak in page_leaks(world, "acme"))


def test_a_work_projects_links_leave_out_the_personal_notes_it_links_with(world):
    """Tundra links to a personal note, and so does a Tundra note it links
    to; two personal notes link back. As tundra none of them is a node, a
    point, an edge or a count; the personal page has them all."""
    plant_threads(world, "tundra")
    plant_project_links(world)
    for account in ("personal", "tundra"):
        server, ask = page_server(world, account)
        try:
            ask(f"project {account}", "/api/project", {"path": "01-Projects/Tundra/Tundra.md"})
        finally:
            server.finish()
    links = {account: json.loads(text.split(" ", 1)[1])["links"] for surface, text, _ in world.outputs
             for account in ("personal", "tundra") if surface == f"page project {account}"}
    assert links["tundra"] == {"nodes": [
        {"path": "01-Projects/Tundra/Board.md", "title": "TUNDRA-board-7f3a", "kind": "note", "links": 1},
        {"path": LINKED["TUNDRA"], "title": "TUNDRA-title-7f3a", "kind": "note", "links": 1}],
        "edges": [], "points": [], "total": 2, "more": 0}
    mine = {node["title"]: node["links"] for node in links["personal"]["nodes"]}
    assert {"PERSONAL-graph-7f3a", "PERSONAL-title-7f3a"} <= mine.keys() and mine["TUNDRA-board-7f3a"] == 2
    assert links["personal"]["points"] != []


def test_objectives_without_their_filters_are_caught(world, monkeypatch):
    """Two filters, one behind the other."""
    monkeypatch.setattr(objectives, "read", _personal_view(objectives, "read", 2))
    monkeypatch.setattr(objectives, "change", _personal_view(objectives, "change", 3))
    sweep_page(world, "tundra")
    assert page_leaks(world, "tundra") == []
    world.outputs.clear()
    monkeypatch.setattr(ui.Server, "_has_objectives", lambda self, rel, view: True)
    sweep_page(world, "acme")
    assert any("TUNDRA-objective-7f3a" in leak for leak in page_leaks(world, "acme"))


def test_a_warning_after_a_write_is_caught_unless_it_is_a_fixed_sentence(world, monkeypatch):
    monkeypatch.setattr(objectives, "_recorded", lambda config, rel: ["PERSONAL-warning-7f3a"])
    config = load_config(in_cwd=False)
    lock = load_lock(world.vault)
    assert isinstance(lock, access.AccessTable)
    view = access.AccountView("tundra", lock, world.vault)
    server = ui.Server(config, ui.Limits(), ("true",))
    server.syncer.ask = lambda *args, **kwargs: None  # type: ignore[method-assign]
    try:
        body = {"path": "01-Projects/Tundra/Tundra.md", "request": {"do": "add", "text": "one"}}
        assert server.objectives(body, view)["warnings"] == ["Saved, but a step after it failed."]
        body["request"] = {"do": "add", "text": "two"}
        assert server.objectives(body, None)["warnings"] == ["PERSONAL-warning-7f3a"]
    finally:
        server.server_close()


@pytest.mark.parametrize("fails", [False, True])
def test_a_session_start_in_a_thread_says_nothing_of_another_account(world, monkeypatch, fails):
    def link_for(vault, account, thread, deadline):
        if fails:
            raise RuntimeError("PERSONAL-link-7f3a ACME-link-7f3a")
        return "http://127.0.0.1:1/#login=x"

    monkeypatch.setattr(ui, "link_for", link_for)
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, vault, env=None: None)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    monkeypatch.setenv("T3CODE_THREAD_ID", "t-new")
    monkeypatch.setenv("T3CODE_CLI_PATH", str(world.tmp / "no-t3"))
    _hook(world, "session-start", ["session-start", "--scope", "tundra"],
          _hook_stdin(world, "tundra", "Tundra-Playground", source="startup"))
    text = world.outputs[-1][1]
    assert _forbidden("tundra", text) == [] and ("#login=x" in text) is not fails
    assert "erudition ui --link" in text


def test_the_page_reading_the_vaults_lint_counts_is_caught(world, monkeypatch):
    read = lint.read_state
    monkeypatch.setattr(lint, "read_state", lambda vault, name=None: read(vault))
    sweep_page(world, "tundra", until_leak=True)
    assert page_leaks(world, "tundra") != []


def test_written_deny_rules_hold_only_paths(world, monkeypatch):
    sweep(world, monkeypatch, "tundra")
    rules = json.loads((world.config("tundra") / "settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert rules and all(DENY_RULE.fullmatch(r) for r in rules)
    assert any("Personal-Repo" in r for r in rules) and not any("Kestrel" in r for r in rules)


# --- bites: each attack on a v6 surface leaves the sweep clean or refuses ---


def _widen(world: World, notes: str) -> None:
    manifest = world.vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'notes = ["01-Projects/Acme"]', f'notes = ["01-Projects/Acme", {notes}]').replace(
        '{ zone = "professional/tundra", allow = ["read", "write", "log"] },',
        '{ zone = "professional/tundra", allow = ["read", "write", "log"] },\n'
        '  { zone = "professional/acme", allow = ["read", "write", "log"] },', 1), encoding="utf-8")


def test_a_widened_live_manifest_without_approve_changes_nothing(world, monkeypatch):
    _widen(world, '"02-Areas", "05-Self", "00-Inbox/Side.md"')
    assert sweep(world, monkeypatch, "tundra") == []


def test_an_invalid_live_manifest_shows_the_account_no_zone(world, monkeypatch):
    _widen(world, '"02-Areas", "Memory"')
    assert sweep(world, monkeypatch, "tundra") == []
    out = {surface: text for surface, text, _ in world.outputs}
    assert access.CONFIG_ERROR in out["recent_log Tundra"] and access.CONFIG_ERROR in out["stop Kestrel scoped"]
    assert "overlap" in _server(monkeypatch).recent_log("Tundra")


def test_a_live_personal_config_dir_on_the_work_folder_keeps_tundra(world, monkeypatch):
    manifest = world.vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        '[accounts.personal]\n', '[accounts.personal]\nconfig_dir = "~/.claude-tundra/.claude"\n'), encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    assert access.current_account(world.vault).id == "tundra"
    assert "tundra" in _server(monkeypatch).scope_info()
    assert sweep(world, monkeypatch, "tundra") == []


def _every_tool_refuses(world: World, monkeypatch) -> list[str]:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    server = _server(monkeypatch)
    results = [
        server.read_note("01-Projects/Tundra/Tundra.md"), server.list_notes(""), server.search_notes("Why"),
        server.write_note("01-Projects/Tundra/n.md", "x"), server.append_to_note("01-Projects/Tundra/Tundra.md", "x"),
        server.str_replace_in_note("01-Projects/Tundra/Tundra.md", "Why", "x"),
        server.append_log_line("Tundra", "x"), server.recent_log("Tundra"), server.list_pending(),
        server.resolve_pending(approve=["all"]), server.scope_info(), server.rebuild_search_index(),
    ]
    return [r for r in results if not r.startswith("Refused") or MARKER.search(r)]


def test_a_deleted_lock_makes_every_call_refuse(world, monkeypatch):
    (world.vault / access.LOCK_PATH).unlink()
    assert _every_tool_refuses(world, monkeypatch) == []


def test_a_lock_with_conflict_markers_makes_every_call_refuse(world, monkeypatch):
    lock = world.vault / access.LOCK_PATH
    lock.write_text("<<<<<<< HEAD\n" + lock.read_text(encoding="utf-8") + "=======\n>>>>>>> theirs\n", encoding="utf-8")
    assert _every_tool_refuses(world, monkeypatch) == []


def test_a_stale_deny_list_after_a_revoke_is_fixed_at_session_start(world, monkeypatch):
    lock = load_lock(world.vault)
    assert isinstance(lock, access.AccessTable)
    denyrules.regenerate(world.vault, lock, denyrules.lock_sha(lock), "canary")
    settings = world.config("tundra") / "settings.json"
    kestrel = denyrules.path_rules(world.code / "Kestrel")
    assert not set(kestrel) & set(json.loads(settings.read_text(encoding="utf-8"))["permissions"]["deny"])
    manifest = world.vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        '  { zone = "shared/kestrel", allow = ["read", "write", "log"] },\n', ""), encoding="utf-8")
    write_lock(world.vault, load_manifest(world.vault).access)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, vault, env=None: None)
    _hook(world, "session-start", ["session-start", "--scope", "tundra"], _hook_stdin(world, "tundra", "Kestrel"))
    assert set(kestrel) <= set(json.loads(settings.read_text(encoding="utf-8"))["permissions"]["deny"])


def test_a_zone_name_in_refusal_text_is_caught(world, monkeypatch):
    def bite(mp, server):
        original = server._refuse
        mp.setattr(server, "_refuse", lambda view, action, path, decision=None: original(view, action, path, decision)
                   + f" ({(decision or view.decision(path, action)).zone})")

    found = sweep(world, monkeypatch, "tundra", bite)
    assert any("zone professional/acme" in leak for leak in found), found


def test_a_colliding_log_name_refuses_like_a_missing_one(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("acme")))
    server = _server(monkeypatch)
    assert server.append_log_line("Twin", "x") == server.append_log_line("Nope", "x")
    lock = load_lock(world.vault)
    assert isinstance(lock, access.AccessTable)
    assert access.decide_log(lock, "tundra", "Twin", world.vault).allowed is False


def test_the_pre_share_scan_on_a_marker_repo_exits_1(world, monkeypatch, capsys):
    readme = world.code / "Personal-Repo/README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "Fitness plan for the week.\n", encoding="utf-8")
    _git(world.code / "Personal-Repo", "add", "-A")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    code = access_cli._run(lambda vault: access_cli.zone_add(vault, "shared/side", repos=["Personal-Repo"],
                                                              ask=lambda question: "n"), str(world.vault))
    out = capsys.readouterr().out
    assert code == 1 and "personal note: Fitness" in out, out
    assert "shared/side" not in load_manifest(world.vault).access.zones


def _guard(world: World, command: str, repo: str) -> int:
    return _hook(world, "git-guard", ["git-guard"],
                 _hook_stdin(world, "tundra", repo, tool_name="Bash", tool_input={"command": command}))


def test_the_work_shell_cannot_approve_access(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    assert _guard(world, "env -u CLAUDE_CONFIG_DIR erudition access approve --yes", "Tundra-Playground") == 2
    assert _guard(world, "git remote set-url origin https://github.com/tundra/x.git", "Personal-Repo") == 2


def test_a_git_guard_exception_blocks(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(access, "repo_zone", boom)
    assert _guard(world, "git push", "Tundra-Playground") == 2


def test_a_scoped_stop_never_commits_a_dirty_access_lock(world, monkeypatch):
    lock = world.vault / access.LOCK_PATH
    lock.write_text(lock.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    (world.vault / "01-Projects/Tundra/new.md").write_text("work\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    head = _git(world.vault, "rev-parse", "HEAD")
    _hook(world, "stop", ["stop", "--scope", "tundra"], _hook_stdin(world, "tundra", "Tundra-Playground"))
    assert _git(world.vault, "status", "--porcelain", "--", access.LOCK_PATH).strip()
    assert access.LOCK_PATH not in _git(world.vault, "diff", "--name-only", head.strip(), "HEAD")


def test_decide_ignoring_deny_reaches_the_deny_marker(world, monkeypatch):
    original = access.decide

    def no_deny(table, account_id, rel_path, action, vault):
        account = table.accounts.get(account_id)
        if account is None or not account.deny:
            return original(table, account_id, rel_path, action, vault)
        clean = dataclasses.replace(account, deny=())
        table = dataclasses.replace(table, accounts={**table.accounts, account_id: clean})
        return original(table, account_id, rel_path, action, vault)

    def bite(mp, server):
        mp.setattr(access, "decide", no_deny)

    found = sweep(world, monkeypatch, "tundra", bite)
    assert any("DENY-secret-7f3a" in leak for leak in found), found




def _scoped_hook_output(world: World, event: str, repo: str = "Tundra-Playground") -> str:
    world.outputs.clear()
    _hook(world, event, [event, "--scope", "tundra"], _hook_stdin(world, "tundra", repo))
    return world.outputs[-1][1]


def test_scoped_hooks_show_no_other_accounts_deny_rules(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, vault, env=None: None)
    out = _scoped_hook_output(world, "session-start")
    assert "acme" not in out.lower() and "Acme-App" not in out, out
    assert "deny rules:" in out and "change(s) for tundra" in out


def test_scoped_hooks_show_no_conflicted_note_path(world, monkeypatch):
    note = world.vault / "01-Projects/Acme/Acme.md"
    note.write_text("<<<<<<< HEAD\nACME-conflict-7f3a\n=======\nb\n>>>>>>> theirs\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, vault, env=None: None)
    for event in ("session-start", "stop"):
        out = _scoped_hook_output(world, event)
        assert "Acme" not in out and "ACME" not in out, out


def test_a_broken_interface_shows_the_scoped_hook_no_detail(world, monkeypatch):
    (world.vault / "System/note-interface.toml").write_text('[folders]\nprojects = "01-Projects/Acme/x\n',
                                                            encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, vault, env=None: None)
    for event in ("session-start", "stop"):
        out = _scoped_hook_output(world, event)
        assert "Acme" not in out and "note-interface" not in out, out
    log = world.vault / refusals.LOG_PATH
    assert log.is_file() and "hook" in log.read_text(encoding="utf-8")


def test_git_guard_without_a_lock_names_no_zone(world, monkeypatch):
    (world.vault / access.LOCK_PATH).unlink()
    _widen(world, '"02-Areas", "Memory"')
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    assert _guard(world, "git push", "Tundra-Playground") == 2
    out = world.outputs[-1][1]
    assert "professional/acme" not in out and "Memory" not in out, out


# --- declared inputs (v20/02) ---------------------------------------------------------------


DECLARED_INPUTS = "- always: `plans/next.md#Nope`, `plans/none.md`, [[Kept-Hidden#Nope]]\n"
"""What Tundra's note declares: a file of a repo, one that isn't in it, and
a personal note, each with a part neither has."""


def plant_inputs(world: World, repo: str) -> None:
    """`DECLARED_INPUTS` in Tundra's note, which names `repo`; a marker in the
    hidden note and in the repos' files, as their headings too."""
    note = world.vault / "01-Projects/Tundra/Tundra.md"
    text = note.read_text(encoding="utf-8").partition("\n## Links\n")[0]
    text = re.sub(r"type: project\n(repo: .*\n)?", f"type: project\nrepo: {repo}\n", text, count=1)
    note.write_text(f"{text}\n## Links\n### Inputs\n{DECLARED_INPUTS}", encoding="utf-8")
    _write(world.vault / "05-Self/Kept-Hidden.md", "# PERSONAL-hidden-7f3a\n\nPERSONAL-inputs-7f3a\n")
    for name, owner in (("Personal-Repo", "PERSONAL"), ("Acme-App", "ACME"), ("Tundra-Playground", "TUNDRA")):
        _write(world.code / name / "plans/next.md", f"# {owner}-plan-7f3a\n\n{owner}-planned-7f3a\n")


def inputs_findings(world: World) -> list[str]:
    """What the work account's Stop finds in the declared inputs, its first
    run's baseline included, after the Stop has said nothing it may not."""
    (world.vault / ".erudition/lint-tundra.json").unlink(missing_ok=True)
    out = _scoped_hook_output(world, "stop")
    assert "lint skipped" not in out and _forbidden("tundra", out) == []
    state = lint.read_state(world.vault, "lint-tundra")
    assert state is not None and _forbidden("tundra", json.dumps(state)) == []
    return [finding["message"] for finding in state["findings"] if finding["rule"] == "L16"]


def unreadable_repo_findings(world: World) -> list[list[str]]:
    """The findings with a repo Tundra may not read: there with the file,
    there without it, and not there at all."""
    found = []
    for repo in ("Personal-Repo", "Acme-App"):
        plant_inputs(world, repo)
        found.append(inputs_findings(world))
        (world.code / repo / "plans/next.md").unlink()
        found.append(inputs_findings(world))
        (world.code / repo).rename(world.tmp / f"{repo}-away")
        found.append(inputs_findings(world))
    return found


def test_lint_tells_an_account_nothing_of_a_repo_or_note_it_may_not_read(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    assert unreadable_repo_findings(world) == [[]] * 6
    plant_inputs(world, "Tundra-Playground")
    assert inputs_findings(world) == [
        "`plans/next.md#Nope`: the file has no such heading", "`plans/none.md` names no file in the repo"]


@pytest.mark.parametrize("name, answer", [("may_read_repo", 3), ("may_read_note", 6)])
def test_lint_without_a_filter_on_declared_inputs_is_caught(world, monkeypatch, name, answer):
    """Each test of `lint.Reach`, answering for the personal account."""
    of = lint.Reach.of
    monkeypatch.setattr(lint.Reach, "of", lambda *args: dataclasses.replace(of(*args), **{name: lambda path: True}))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    assert sum(1 for found in unreadable_repo_findings(world) if found) >= answer


@pytest.mark.parametrize("account", ACCOUNTS)
def test_the_sweep_with_declared_inputs_shows_no_marker(world, monkeypatch, account):
    plant_inputs(world, "Personal-Repo")
    world.before = _outside_files(world)  # type: ignore[arg-type]
    assert sweep(world, monkeypatch, account) == []


# --- what a session is told of the declared inputs (v20/04) ---------------------------------


HINTED = """\
- always: [[Kept-Hidden]], the hidden one's {why}
- always: `plans/next.md`, the plan
- when planning: [[Kept-Hidden#{part}]], [[05-Self/Kept-Hidden]], the hidden one's {why}
- when planning: [[Kept-Hidden]], `plans/next.md#Nope`, the plan
"""
"""Tundra's note declares a personal note alone, and beside a file of the
repo. `part` and `why` are markers where only the hooks run: the note itself
is the account's to read."""


def plant_hints(world: World, part: str = "PERSONAL-hidden-7f3a", why: str = "PERSONAL-why-7f3a") -> None:
    plant_inputs(world, "Tundra-Playground")
    note = world.vault / "01-Projects/Tundra/Tundra.md"
    note.write_text(note.read_text(encoding="utf-8").replace(DECLARED_INPUTS, HINTED.format(part=part, why=why)), encoding="utf-8")


def hinted(world: World) -> str:
    """What Tundra's session in its repo is told at its start and at a prompt."""
    out = _scoped_hook_output(world, "session-start")
    _hook(world, "prompt", ["prompt", "--scope", "tundra"],
          _hook_stdin(world, "tundra", "Tundra-Playground", prompt="planning"))
    return out + world.outputs[-1][1]


def test_a_session_is_told_nothing_of_a_hidden_input(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    plant_hints(world)
    out = hinted(world)
    assert _forbidden("tundra", out) == [] and "Hidden" not in out and "hidden" not in out, out
    assert "- `plans/next.md`: the plan" in out and "`plans/next.md` (the plan). Read what you need." in out


def test_hints_without_the_note_filter_are_caught(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tundra")))
    plant_hints(world)
    may = access.AccountView.may
    monkeypatch.setattr(access.AccountView, "may", lambda view, rel, action: "Kept-Hidden" in str(rel) or may(view, rel, action))
    assert set(_forbidden("tundra", hinted(world))) == {"PERSONAL-why-7f3a", "PERSONAL-hidden-7f3a"}


@pytest.mark.parametrize("account", ACCOUNTS)
def test_the_sweep_with_hints_shows_no_marker(world, monkeypatch, account):
    plant_hints(world, "Nope", "why")
    world.before = _outside_files(world)  # type: ignore[arg-type]
    assert sweep(world, monkeypatch, account) == []
    told = [text for surface, text, _ in world.outputs if surface.startswith("prompt Tundra-Playground") and "declares for" in text]
    assert len(told) == (account == "tundra")


# --- how a context came to hold it (v20/03) -------------------------------------------------


LOAD_STATES = ("whole", "the interface", "the manifest")
"""The vault as it is, and with each file of it broken that a load tree reads."""


def load_session(world: World, account: str) -> list[str]:
    """`t-load`, a session of the account's own that met another owner's
    marker in every place an item, or what brought it in, can name one.
    Returns those markers."""
    folder, repo = world.config(account), SESSIONS[account]
    other = "ACME" if account == "tundra" else "TUNDRA"
    hidden = [LINKED["PERSONAL"], LINKED[other]]
    outside = [world.home / ".claude/PERSONAL-config-7f3a.md", world.code / "Personal-Repo/PERSONAL-repofile-7f3a.md",
               world.code / SESSIONS[other.lower()] / f"{other}-repofile-7f3a.md", world.tmp / "elsewhere/PERSONAL-elsewhere-7f3a.md",
               folder / "../../.claude/PERSONAL-climbed-7f3a.md"]
    log = page_world.Transcript(SESSION.format(n=7), world.code / repo)
    log.add("attachment", attachment={"type": "hook_additional_context", "hookName": "SessionStart", "hookEvent": "SessionStart",
                                      "content": [f"PERSONAL-hooktext-7f3a names {hidden[0]} and own.py"]})
    log.prompt("PERSONAL-prompttext-7f3a")
    log.add("attachment", attachment={"type": "queued_command", "prompt": "PERSONAL-tasktext-7f3a", "commandMode": "task-notification",
                                      "origin": {"kind": "task-notification"}})
    log.prompt('[T3 Code: the agent in T3 thread "PERSONAL-relayed-7f3a" sent this message, not the user.]\n\nGo.')
    own = str(world.code / repo / f"{account.upper()}-own-7f3a.py")
    for rel in hidden:
        log.tool("mcp__n__read_note", {"path": rel}, f"See {own}", 1000)
        log.tool("Read", {"file_path": own}, "text", 1000)
        log.tool("Read", {"file_path": str(world.vault / rel)}, "text", 1000)
    for path in outside:
        log.tool("Read", {"file_path": str(path)}, f"See {own}", 1000)
        log.tool("Read", {"file_path": own}, "text", 1000)
    log.tool("Bash", {"command": f"cat '{outside[1].as_posix()}' '{(world.vault / hidden[1]).as_posix()}'"}, "text", 1000)
    log.tool("Bash", {"command": "./PERSONAL-program-7f3a.sh"}, "text", 1000)
    log.tool("Grep", {"pattern": "PERSONAL-pattern-7f3a"}, f"See {own}", 1000)
    log.tool("Read", {"file_path": own}, "text", 1000)
    log.tool("Skill", {"skill": "PERSONAL-skillname-7f3a"}, "Launching", 1000)
    log.add("assistant", attributionSkill="PERSONAL-skillname-7f3a", message={
        "model": page_world.MODEL, "content": [{"type": "text", "text": "PERSONAL-replied-7f3a"}], "usage": {"input_tokens": 1000}})
    log.tool("Agent", {"description": "PERSONAL-calltext-7f3a", "prompt": "PERSONAL-callprompt-7f3a"}, "text", 1000)
    log.prompt("Go on.")
    log.add("assistant", message={"model": page_world.MODEL, "usage": {"input_tokens": 1001}, "content": [
        {"type": "tool_use", "id": "toolu_atwork", "name": "Agent", "input": {"description": "PERSONAL-calltext-7f3a"}}]})
    threadpage.bind(world.vault, "t-load", str(log.save(folder)))
    theirs = plant_subagents(world, log.save(folder), {"done": f"toolu_{log.calls}", "atwork": "toolu_atwork", "lost": ""}, other)
    return [*theirs, "PERSONAL-calltext-7f3a", "PERSONAL-prompttext-7f3a", "PERSONAL-tasktext-7f3a", "PERSONAL-relayed-7f3a", "PERSONAL-program-7f3a", "PERSONAL-pattern-7f3a",
            "PERSONAL-skillname-7f3a", "PERSONAL-replied-7f3a", *(m.group(0) for path in (*hidden, *map(str, outside)) for m in MARKER.finditer(path))]


def plant_subagents(world: World, transcript: Path, calls: dict[str, str], other: str) -> list[str]:
    """A subagent for each of `calls`, that worked in the personal repo, with
    a marker in its file's name, in every field of its meta file and in what
    it read, by a tool and by a command. Returns those that the personal
    page names: of one whose call isn't known it says the type, and of the
    others what the call says."""
    told = []
    for name, call in calls.items():
        read = [world.vault / f"05-Self/PERSONAL-{name}note-7f3a.md", world.code / f"Personal-Repo/PERSONAL-{name}file-7f3a.md",
                world.code / SESSIONS[other.lower()] / f"{other}-{name}file-7f3a.md"]
        ran = [world.home / f"PERSONAL-{name}ran-7f3a.md", world.vault / f"01-Projects/{other.title()}/{other}-{name}ran-7f3a.md"]
        says = {"description": f"PERSONAL-{name}says-7f3a"} if call else {}
        page_world.subagent(transcript, f"PERSONAL-{name}id-7f3a", world.code / "Personal-Repo", read, call, ran=[
            f"cat '{ran[0].as_posix()}' '{ran[1].as_posix()}'", f"cat PERSONAL-{name}here-7f3a.md"],
            agentType=f"PERSONAL-{name}type-7f3a", worktreePath=str(world.code / f"PERSONAL-{name}tree-7f3a"), **says)
        told += [*(path.stem for path in (*read, *ran)), f"PERSONAL-{name}here-7f3a", *([] if call else [f"PERSONAL-{name}type-7f3a"])]
    return told


def sweep_load_tree(world: World, account: str, viewer: str) -> list[str]:
    """What `/api/load-tree` tells the viewer of every thread in each of
    `LOAD_STATES`; the markers planted in the account's own session."""
    world.transcript(account, "Personal-Repo").unlink(missing_ok=True)
    plant_threads(world, account)
    planted = load_session(world, account)
    server, ask = page_server(world, viewer)
    try:
        for state in LOAD_STATES:
            rel, broken = PAGE_BREAKS.get(state, ("", ""))
            unbroken = (world.vault / rel).read_bytes() if rel else b""
            if rel:
                _write(world.vault / rel, str(broken))
            for thread in (*THREADS, "t-load"):
                ask(f"load {thread}, {state}", "/api/load-tree", {"thread": thread})
            if rel:
                (world.vault / rel).write_bytes(unbroken)
    finally:
        server.finish()
    return planted


@pytest.mark.parametrize("account", ACCOUNTS)
def test_how_a_context_came_to_be_shows_an_account_its_own_and_nothing_else(world, account):
    """And another's thread, one bound through the account's own folder too,
    is answered as one that doesn't exist."""
    sweep_load_tree(world, account, account)
    assert page_leaks(world, account) == []
    answers = _answers(world)
    assert f"{account.upper()}-own-7f3a.py" in answers["page load t-load, whole"]
    for state in LOAD_STATES:
        shown = {thread for thread in THREADS if answers[f"page load {thread}, {state}"] != answers[f"page load t-none, {state}"]}
        assert shown == {f"t-{account}", "t-side"}


def test_the_personal_page_names_all_that_a_load_tree_hides(world):
    planted = sweep_load_tree(world, "tundra", "personal")
    seen = _answers(world)["page load t-load, whole"]
    assert [marker for marker in planted if marker not in seen] == [] and "PERSONAL-hooktext-7f3a" not in seen


LOAD_FILTERS = {
    "whose view it is": (ui.loadtree, "_Shown", 2), "a path outside the vault": (filesight.FileSight, "may_see", lambda *args: True),
    "files and what named them": (ui.loadtree._Shown, "item", threadpage.Shown.item),
    "a repo of another zone": (roadmap, "_may_read", lambda *args: True),
}


@pytest.mark.parametrize("part", list(LOAD_FILTERS))
def test_a_load_tree_without_a_filter_is_caught(world, monkeypatch, part):
    module, name, put = LOAD_FILTERS[part]
    monkeypatch.setattr(module, name, _personal_view(module, name, put) if isinstance(put, int) else put)
    sweep_load_tree(world, "tundra", "tundra")
    assert page_leaks(world, "tundra") != []


@pytest.mark.parametrize("account", ACCOUNTS)
def test_an_account_is_told_of_its_subagents_without_a_word_or_a_place(world, account):
    """What each held and read is counted, whatever it was: two notes and four
    files of others."""
    sweep_load_tree(world, account, account)
    tree = _answer(world, "load t-load, whole")["tree"]
    [done] = [row["own"] for turn in tree["turns"] for row in turn["items"] if "own" in row]
    [atwork], [lost] = [turn["running"] for turn in tree["turns"] if "running" in turn], tree["others"]["items"]
    for [own] in (done, atwork[0]["own"], lost["own"]):
        assert (own["tokens"], own["read"], sorted(own["files"]), own["more"]) == (1000, 6, ["a file"] * 4 + ["a vault note"] * 2, 0)
    assert set(atwork[0]) == {"name", "state", "own"} and set(lost) == {"own"} and page_leaks(world, account) == []


SUBAGENT_FILTERS = {
    "its words": (ui.loadtree._Subagents, "_text", lambda self, said: {"target": said}),
    "its files": (ui.loadtree._Subagents, "_file", lambda self, one, path: path),
}


@pytest.mark.parametrize("part", list(SUBAGENT_FILTERS))
def test_the_subagents_of_a_load_tree_without_a_filter_are_caught(world, monkeypatch, part):
    module, name, put = SUBAGENT_FILTERS[part]
    monkeypatch.setattr(module, name, put)
    sweep_load_tree(world, "tundra", "tundra")
    assert page_leaks(world, "tundra") != []


def test_the_subagents_behind_a_link_to_another_accounts_are_nobodys(world, monkeypatch):
    """The session's folder is its own, and what is linked there isn't: its
    call is still running, and how far that one got isn't said."""
    sweep_load_tree(world, "tundra", "tundra")
    [folder] = world.config("tundra").glob(f"projects/*/{SESSION.format(n=7)}/subagents")
    theirs = world.home / ".claude/projects/theirs/subagents"
    theirs.parent.mkdir(parents=True)
    folder.rename(theirs)
    ui_world.link(folder, theirs)

    def tells_of_any() -> bool:
        server, ask = page_server(world, "tundra")
        try:
            ask("load t-load, linked", "/api/load-tree", {"thread": "t-load"})
            ask("thread t-load, linked", "/api/thread", {"thread": "t-load"})
        finally:
            server.finish()
        tree = _answer(world, "load t-load, linked")["tree"]
        [atwork] = [row for turn in tree["turns"] for row in turn.get("running", [])]
        listed = "others" in tree or bool(atwork["own"]) or any("own" in row for turn in tree["turns"] for row in turn["items"])
        grown = _answer(world, "thread t-load, linked")["subagents"]
        assert grown["open"] == 1 and ((grown["files"], grown["bytes"]) != (0, 0)) is listed
        return listed

    assert not tells_of_any()
    inside = access.inside
    monkeypatch.setattr(access, "inside", lambda child, parent: inside(child, theirs) or inside(child, parent))
    assert tells_of_any(), "and only the account's folder keeps them out"


# --- declared inputs against what was read (v20/05) -----------------------------------------


READ_FILES = {owner: f"docs/{owner}-read-7f3a.md" for owner in LINKED}


def plant_reads(world: World) -> None:
    """Each project note names its own repo and declares every owner's note
    and file, by path and by name. Three sessions of each account in each
    repo read every owner's note, and there the file with their own
    account's marker. A subagent of each, whose files hold that marker
    wherever they can, read the plan, which no session did itself."""
    links = [f"[[{form}]]" for rel in LINKED.values() for form in (rel, Path(rel).stem)]
    items = ", ".join(["`docs/plan.md`", *links])
    for owner, repo in SESSIONS.items():
        note = world.vault / f"01-Projects/{owner.title()}/{owner.title()}.md"
        note.write_text(note.read_text(encoding="utf-8").partition("\n## Links\n")[0] + f"\n## Links\n### Inputs\n- always: {items}\n", encoding="utf-8")
        name_repo(world, f"01-Projects/{owner.title()}/{owner.title()}.md", repo)
        _write(world.vault / LINKED[owner.upper()], f"# {owner}\n")
        for n, reader_of in enumerate(tuple(SESSIONS) * 3):
            log = page_world.Transcript(f"{n}{SESSION_OF[owner]}777777-2222-4333-8444-555555555555", world.code / repo)
            log.prompt("Go on")
            for rel in LINKED.values():
                log.tool("mcp__my-notes__read_note", {"path": rel}, "text", 1000)
            log.tool("Read", {"file_path": str(world.code / repo / READ_FILES[reader_of.upper()])}, "text", 1000)
            marked = f"{reader_of.upper()}-sub{{}}-7f3a".format
            page_world.subagent(
                log.save(world.home / ".claude" if reader_of == "personal" else world.config(reader_of)), marked("id"), world.code / repo,
                [world.code / repo / "docs/plan.md", world.code / repo / f"docs/{marked('file')}.md"], marked("call"),
                description=marked("says"), agentType=marked("type"), worktreePath=str(world.code / marked("tree")))


def ask_inputs(world: World, account: str, paths: tuple[str, ...]) -> dict[str, str]:
    """`/api/inputs`' answer for each path once it is ready; every answer
    before it is in `world.outputs` too."""
    server, ask = page_server(world, account)
    try:
        for path in paths:
            for _ in range(200):
                ask(f"inputs {path}", "/api/inputs", {"path": path or "/"})
                if '"reading"' not in world.outputs[-1][1]:
                    break
            else:
                raise AssertionError("never ready")
    finally:
        server.finish()
    return {path: _answers(world)[f"page inputs {path}"] for path in paths}


def every_path() -> tuple[str, ...]:
    return (*_paths(), *LINKED.values(), "01-Projects/Nope/Nope.md")


def unreadable_repo_inputs(world: World) -> set[str]:
    """What tundra is told of its project while the note names a repo it may
    not read: there with the file it declares, there without it, and not."""
    tundra, said = "01-Projects/Tundra/Tundra.md", set()
    name_repo(world, tundra, "Personal-Repo")
    _write(world.code / "Personal-Repo/docs/plan.md", "The plan.\n")
    for change in (lambda: None, (world.code / "Personal-Repo/docs/plan.md").unlink,
                   lambda: (world.code / "Personal-Repo").rename(world.tmp / "away")):
        change()
        said.add(ask_inputs(world, "tundra", (tundra,))[tundra])
    return said


@pytest.mark.parametrize("account", ACCOUNTS)
def test_no_account_gets_a_trace_of_what_it_may_not_see_from_the_inputs(world, account):
    plant_reads(world)
    answers = ask_inputs(world, account, every_path())
    assert page_leaks(world, account) == []
    nope = answers["01-Projects/Nope/Nope.md"]
    for name in SESSIONS:
        path, own = f"01-Projects/{name.title()}/{name.title()}.md", name == account
        assert (answers[path] != nope) is own, path
        for marker in (Path(LINKED[name.upper()]).stem, READ_FILES[name.upper()]):
            assert (marker in answers[f"01-Projects/{account.title()}/{account.title()}.md"]) is own, marker


def test_the_personal_account_gets_every_sessions_reads(world):
    """What the sweep hides was there to be found."""
    plant_reads(world)
    said = ask_inputs(world, "personal", every_path())["01-Projects/Tundra/Tundra.md"]
    assert [marker for marker in (*(Path(rel).stem for rel in LINKED.values()), *READ_FILES.values()) if marker not in said] == []


def subagents_that_read_the_plan(world: World, account: str) -> tuple[int, int]:
    """In how many sessions the account is told that the plan of its own
    project was read, by the session and by a subagent alone."""
    path = f"01-Projects/{account.title()}/{account.title()}.md"
    ask_inputs(world, account, (path,))
    [item] = _answer(world, f"inputs {path}")["inputs"]["inputs"]
    return item["targets"][0]["read"], item["targets"][0]["by_subagent"]


@pytest.mark.parametrize(("viewer", "told"), [("personal", (0, 9)), ("tundra", (0, 3)), ("acme", (0, 3))])
def test_only_the_accounts_own_subagents_are_counted(world, viewer, told):
    """The three sessions of each other account in its repo aren't."""
    plant_reads(world)
    assert subagents_that_read_the_plan(world, viewer) == told
    if viewer != "personal":
        assert page_leaks(world, viewer) == []


def test_the_subagents_of_other_accounts_without_the_filter_are_caught(world, monkeypatch):
    module, name, at = INPUT_FILTERS["whose sessions"]
    monkeypatch.setattr(module, name, _personal_view(module, name, at))
    plant_reads(world)
    assert subagents_that_read_the_plan(world, "tundra") == (0, 9)


def test_an_unreadable_repo_gives_one_answer_whatever_is_there(world):
    plant_reads(world)
    [said] = unreadable_repo_inputs(world)
    assert '"said": "`docs/plan.md`"' in said and page_leaks(world, "tundra") == []


INPUT_FILTERS = {"whose sessions": (threadpage, "config_dirs", 1), "which notes": (project_view, "_files", 1), "which repo": (roadmap, "_may_read", 3)}


@pytest.mark.parametrize("part", list(INPUT_FILTERS))
def test_the_inputs_without_a_filter_are_caught(world, monkeypatch, part):
    """Each, given the personal account's view."""
    module, name, at = INPUT_FILTERS[part]
    monkeypatch.setattr(module, name, _personal_view(module, name, at))
    plant_reads(world)
    if part == "which repo":
        assert len(unreadable_repo_inputs(world)) == 3
    else:
        ask_inputs(world, "tundra", every_path())
        assert page_leaks(world, "tundra") != []


# --- the page's question, and the documents it keeps (v21/02) ---------------------------------

VIEWERS = ("personal", *ACCOUNTS)


def every_topic() -> list[str]:
    paths = [path for path in (*_paths(), *LINKED.values(), *PROJECT_LINKS, "01-Projects/Nope/Nope.md") if path]
    return ["home", "active", *(f"{kind}:{thread}" for kind in ("thread", "settings") for thread in THREADS),
            *(f"project:{path}" for path in dict.fromkeys(paths))]


@contextlib.contextmanager
def one_server_for_all(world: World):
    """One page server that all three accounts are logged in to, and how to
    ask it as one of them; `t-side` is tundra's. It looks at the files at
    each question."""
    env, _ = fake_t3(world)
    plant_page(world)
    plant_threads(world, "tundra")
    plant_project_links(world)
    plant_roadmaps(world)
    plant_settings(world)
    limits = ui.Limits(memories_kept=0, look_every=0, t3_every=3600, split_after=3600, doctor_fresh=float("inf"))
    server = ui.Server(load_config(in_cwd=False), limits, (sys.executable, "-c", "print('{}')"))
    server.syncer.ask = lambda *args, **kwargs: None  # type: ignore[method-assign]
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    keys = {viewer: server.session.log_in(server.session.new_token(viewer))[0] for viewer in VIEWERS}
    told_by_t3(server)

    def ask(viewer: str, path: str, body: object = None) -> tuple[int, str | None, str]:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=30)
        headers = {"X-Erudition-Key": keys[viewer], "Origin": server.origin, "Content-Type": "application/json"}
        connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        answer = connection.getresponse()
        text = answer.read().decode()
        connection.close()
        world.add(f"page {path} {body}", f"{answer.status} {'' if path == '/api/changes' else text}")
        return answer.status, answer.getheader("X-Erudition-Tag"), text

    try:
        yield server, ask
    finally:
        server.finish()
        for name, value in env.items():
            os.environ.pop(name, None) if value is None else os.environ.__setitem__(name, value)


def tags_of(ask, viewer: str, topics: list[str]) -> dict[str, str]:
    """The answer holds what was asked, and a tag or nothing for each."""
    found: dict[str, str] = {}
    for at in range(0, len(topics), 8):
        have = dict.fromkeys(topics[at:at + 8], "")
        status, _, text = ask(viewer, "/api/changes", {"page": "a", "thread": None, "have": have})
        said = json.loads(text)
        assert status == 200 and said.keys() == {"tags", *(["rights"] if viewer in ACCOUNTS else [])} and said["tags"].keys() == have.keys(), text
        assert all(re.fullmatch(r"([0-9a-f]{32})?", tag) for tag in [*said["tags"].values(), said.get("rights", "")]), text
        found |= said["tags"]
    return found


def load_all(ask, viewer: str, topics: list[str]) -> dict[str, str | None]:
    """What the page loads for each topic; the tags the answers came with."""
    routes = {"home": lambda _: ("/api/home?poll=1", None), "active": lambda _: ("/api/active", {}),
              "thread": lambda about: ("/api/thread", {"thread": about}), "project": lambda about: ("/api/project", {"path": about}),
              "settings": lambda about: (f"/api/context-settings?thread={about}", None)}
    return {topic: ask(viewer, *routes[topic.partition(":")[0]](topic.partition(":")[2]))[1] for topic in topics}


def kept_for_one_shown_to_another(world: World) -> dict[str, list[str]]:
    """Every account has every document kept, each asks again, and what the
    second round showed each work account that it may not see."""
    with one_server_for_all(world) as (_, ask):
        topics = every_topic()
        plant_twins(world)
        for viewer in (*VIEWERS, *VIEWERS):
            tags_of(ask, viewer, topics)
            ask(viewer, "/api/memory-tidy", {})
        found = {}
        for viewer in ACCOUNTS:
            world.outputs.clear()
            tags_of(ask, viewer, topics)
            load_all(ask, viewer, topics)
            world.add("page memory tidy names", named_memories(world, ask(viewer, "/api/memory-tidy", {})[2]))
            found[viewer] = page_leaks(world, viewer)
        return found


def test_a_document_kept_for_one_account_is_shown_to_no_other(world):
    assert kept_for_one_shown_to_another(world) == {"tundra": [], "acme": []}


def test_a_groups_row_that_knows_of_every_thread_is_caught(world, monkeypatch):
    """One made of all threads bound here, as T3 Code itself counts them."""
    real = ui.Server._grouped
    monkeypatch.setattr(ui.Server, "_grouped", lambda self, rows, view, sources, problems, project=None: real(
        self, rows, None, changes.Sources(), problems, project))
    with one_server_for_all(world) as (_, ask):
        ask("tundra", "/api/active", {})
        found = " ".join(page_leaks(world, "tundra"))
    assert "PERSONAL-quiet-7f3a" in found and "ACME-quiet-7f3a" in found


@pytest.mark.parametrize("by, caught", [("topic alone", {"tundra", "acme"}), ("topic and access", {"acme"})])
def test_documents_kept_without_their_viewer_are_caught(world, monkeypatch, by, caught):
    """Two work accounts have one access table between them, so what is kept
    by topic and access is still another's: tundra asks first, and acme gets
    what was built for it."""
    real = changes.Documents.ask
    monkeypatch.setattr(changes.Documents, "ask", lambda self, viewer, topic, table, build, look=None: real(
        self, "", topic, table if by == "topic and access" else None, build, look))
    assert {viewer for viewer, leaks in kept_for_one_shown_to_another(world).items() if leaks} == caught


@pytest.mark.parametrize("account", ACCOUNTS)
def test_the_question_tells_an_account_nothing_of_what_it_may_not_see(world, account):
    """What is hidden has the tag of what isn't there, whatever is broken,
    and an edit of it moves no tag of the account's."""
    other = "acme" if account == "tundra" else "tundra"
    own_side = [] if account == "tundra" else ["t-side"]
    hidden = [f"{kind}:{thread}" for kind in ("thread", "settings") for thread in ("t-personal", f"t-{other}", "t-forged", "t-far", *own_side)]
    hidden += [f"project:{path}" for path in (LINKED["PERSONAL"], LINKED[other.upper()], "01-Projects/Personal/Personal.md",
                                              f"01-Projects/{other.title()}/{other.title()}.md", "Memory/CURRENT.md", "System/machines.toml")]
    own = ["home", "active", f"thread:t-{account}", f"settings:t-{account}", f"project:01-Projects/{account.title()}/{account.title()}.md"]
    nothing = ["thread:t-none", "settings:t-none", "project:01-Projects/Nope/Nope.md"]
    with one_server_for_all(world) as (_, ask):
        for state, (rel, broken) in {"whole": ("Home.md", b"# Home\n"), **PAGE_BREAKS}.items():
            path = world.vault / rel
            unbroken = path.read_bytes() if path.exists() else None
            path.write_bytes(broken if isinstance(broken, bytes) else broken.encode())
            tags = tags_of(ask, account, [*nothing, *hidden])
            for kind in ("thread", "settings", "project"):
                assert len({tag for topic, tag in tags.items() if topic.startswith(f"{kind}:")}) == 1, (state, kind)
            if state == "whole":
                assert set(tags.values()) == {""}
                before = tags_of(ask, account, own)
                assert "" not in before.values() and len(set(before.values())) == len(own)
                for rel_hidden in (LINKED["PERSONAL"], LINKED[other.upper()], "01-Projects/Personal/Personal.md",
                                   f"01-Projects/{other.title()}/{other.title()}.md"):
                    note = world.vault / rel_hidden
                    note.write_text(note.read_text(encoding="utf-8") + f"\nA line about [[{account.title()}]].\n", encoding="utf-8")
                assert tags_of(ask, account, own) == before
            if unbroken is None:
                path.unlink()
            else:
                path.write_bytes(unbroken)


# --- the inputs, asked again (v21/03) ---------------------------------------------------------


def inputs_kept_for_one_shown_to_another(world: World) -> dict[str, tuple[list[str], bool]]:
    """Every account has the inputs of every project kept, and each asks
    again: what that showed each work account that it may not see, and whether
    it was shown what its own sessions read."""
    plant_reads(world)
    with one_server_for_all(world) as (_, ask):
        def ask_all(viewer: str) -> None:
            for path in every_path():
                for _ in range(200):
                    if '"reading"' not in ask(viewer, "/api/inputs", {"path": path or "/"})[2]:
                        break
                else:
                    raise AssertionError("never ready")

        for viewer in VIEWERS:
            ask_all(viewer)
        found = {}
        for viewer in ACCOUNTS:
            world.outputs.clear()
            ask_all(viewer)
            found[viewer] = page_leaks(world, viewer), any(READ_FILES[viewer.upper()] in text for _, text, _ in world.outputs)
        return found


def test_inputs_kept_for_one_account_are_shown_to_no_other(world):
    assert inputs_kept_for_one_shown_to_another(world) == {"tundra": ([], True), "acme": ([], True)}


def test_inputs_kept_without_their_viewer_are_caught(world, monkeypatch):
    real = changes.Documents.ask
    monkeypatch.setattr(changes.Documents, "ask", lambda self, viewer, topic, table, build, look=None: real(
        self, "", topic, None, build, look))
    assert all(leaks for leaks, _ in inputs_kept_for_one_shown_to_another(world).values())


# --- what a compaction's summary doesn't name (v21/13) ----------------------------------------


def sweep_unnamed(world: World, account: str, viewer: str) -> None:
    """What the page tells the viewer of every thread, each of which read
    every owner's notes and files before a summary that names none of them,
    and the personal ones again after it: the list, and for the account's own
    thread the count in its story, in each of `LOAD_STATES`."""
    world.transcript(account, "Personal-Repo").unlink(missing_ok=True)
    plant_threads(world, account)
    log = page_world.Transcript(SESSION.format(n=8), world.code / SESSIONS[account])
    log.add("system", subtype="compact_boundary", compactMetadata={"trigger": "auto", "preTokens": 150_000, "postTokens": 9_000})
    log.add("user", isCompactSummary=True, message={"role": "user", "content": "The plan and the state are good."})
    for path in outside_notes(world, "personal"):
        log.tool("Read", {"file_path": str(path)}, "text", 1000)
    bound = [threadpage.lookup(world.vault, thread) for thread in THREADS]
    for transcript in {one.transcript for one in bound if one}:
        with transcript.open("a", encoding="utf-8", newline="\n") as file:
            file.write("".join(line.replace("T07:", "T23:") + "\n" for line in log.lines))
    server, ask = page_server(world, viewer)
    try:
        for state in LOAD_STATES:
            rel, broken = PAGE_BREAKS.get(state, ("", ""))
            unbroken = (world.vault / rel).read_bytes() if rel else b""
            if rel:
                _write(world.vault / rel, str(broken))
            ask(f"story, {state}", "/api/thread", {"thread": f"t-{account}"})
            for thread in THREADS:
                ask(f"unnamed {thread}, {state}", "/api/unnamed", {"thread": thread, "at": "2026-03-10T23:00:00.000Z"})
            if rel:
                (world.vault / rel).write_bytes(unbroken)
    finally:
        server.finish()


def unnamed_of(world: World, account: str) -> list[str]:
    """The paths of the list, as many as the story counts."""
    answer, story = _answer(world, f"unnamed t-{account}, whole"), _answer(world, "story, whole")["story"]
    [counted] = [event["unnamed"] for event in story["events"] if event["kind"] == "compacted"]
    assert counted == len(answer["items"]) + answer["more"]
    return [Path(one["path"]).as_posix() for one in answer["items"]]


MAY_BE_TOLD = {
    "tundra": ["00-Inbox/Tundra/brief.md", "01-Projects/Kestrel/Kestrel.md", "01-Projects/Kestrel/Twin/Twin.md", LINKED["TUNDRA"],
               "01-Projects/Tundra/Tundra.md", "Memory/writing.md"],
    "acme": [LINKED["ACME"], "01-Projects/Acme/Acme.md", "Memory/writing.md"]}


@pytest.mark.parametrize("account", ACCOUNTS)
def test_what_a_summary_does_not_name_shows_an_account_its_own_and_nothing_else(world, account):
    """What it holds is counted, and another's thread is answered as one that
    doesn't exist."""
    sweep_unnamed(world, account, account)
    assert page_leaks(world, account) == []
    assert sorted(unnamed_of(world, account)) == sorted([*MAY_BE_TOLD[account], *(path.as_posix() for path in outside_notes(world, account))])
    answers = _answers(world)
    for state in LOAD_STATES:
        shown = {thread for thread in THREADS if answers[f"page unnamed {thread}, {state}"] != '200 {"items": [], "more": 0}'}
        assert shown == {f"t-{account}", "t-side"}, state


def test_the_personal_page_names_all_that_a_summary_does_not(world):
    sweep_unnamed(world, "tundra", "personal")
    told = set(unnamed_of(world, "tundra"))
    assert {path.as_posix() for owner in SESSIONS for path in outside_notes(world, owner)} | set(LINKED.values()) <= told
    assert {"05-Self/x.md", "01-Projects/Tundra/Secret/plan.md", "Memory/user_profile.md"} <= told


UNNAMED_FILTERS = {
    "whose thread it is": (threadpage, "lookup", 2), "whose view it is": (threadpage._Outside, "__init__", 2),
    "a path outside the vault": (filesight.FileSight, "may_see", lambda *args: True), "a repo of another zone": (roadmap, "_may_read", lambda *args: True),
}


@pytest.mark.parametrize("part", list(UNNAMED_FILTERS))
def test_an_unnamed_list_without_a_filter_is_caught(world, monkeypatch, part):
    module, name, put = UNNAMED_FILTERS[part]
    monkeypatch.setattr(module, name, _personal_view(module, name, put) if isinstance(put, int) else put)
    sweep_unnamed(world, "tundra", "tundra")
    assert page_leaks(world, "tundra") != []


# --- the door (v22/01) ------------------------------------------------------------------------


@pytest.fixture
def at_the_door(world, monkeypatch):
    """`page_server`, asked by the owner's other machine: at the door, with a
    login that was given there. Its Tailscale is `ui_world`'s stand-in."""
    machine = ui_world.Tailscale(world.tmp / "tailnet", "canary")
    way = door.Way(tailscale.Tailscale(machine.command, answers_in=ui_world.PATIENT))
    monkeypatch.setattr(door, "RELEASED", True)
    monkeypatch.setattr(door, "Way", lambda: way)
    monkeypatch.setattr(ui.Server, "_why_unheard", lambda self: None)
    by_page = page_server

    def by_the_door(world: World, account: str):
        server, _ = by_page(world, account)
        server.host.turn_on()
        today = dt.date.today()
        pairings = tuple(door.Pairing(name, door.hash_of(name), today, today) for name in ("desk-pc", "PERSONAL-machine-7f3a"))
        server.host.book.change(lambda switch: dataclasses.replace(switch, pairings=pairings))
        visit = door.Visit(door.hash_of("desk-pc")[:door.ID_DIGITS], "desk-pc", "http://127.0.0.1:21600/", "my-notes")
        port = server.entrance.port
        key, _ = server.session.log_in(server.visitors_token(account, visit), port)
        address = door.address_of(world.vault)
        headers = {"X-Erudition-Key": key, "Origin": address, "Host": address.removeprefix("https://"), "Tailscale-User-Login": ui_world.OWNER}
        return server, asks_at(world, port, headers)

    monkeypatch.setattr(sys.modules[__name__], "page_server", by_the_door)


@pytest.mark.parametrize("account", ACCOUNTS)
def test_the_door_shows_an_account_its_own_and_nothing_else(world, at_the_door, account):
    """The whole sweep of the page, asked from another machine."""
    sweep_page(world, account)
    assert page_leaks(world, account) == []
    answers = _answers(world)
    assert [marker for marker in PAGE_SHOWS[account] if marker not in answers["page home, whole"]] == []
    refused = {surface for surface, text in answers.items() if '"reason": "elsewhere"' in text}
    kinds = {surface.partition(",")[0].partition(" 0.")[0].partition(" plan")[0] for surface in refused}
    assert kinds == {"page access", "page access apply", "page upgrade", "page sync push"}
    assert all(surface in refused for surface in answers if surface.startswith(("page access", "page upgrade", "page sync push")))
    assert json.loads(answers["page look, whole"].split(" ", 1)[1])["elsewhere"]["host"] == "canary"


def test_a_door_that_forgets_whose_login_it_is_is_caught(world, at_the_door, monkeypatch):
    monkeypatch.setattr(ui.Server, "view_of", lambda self, account: None)
    sweep_page(world, "tundra", until_leak=True)
    assert page_leaks(world, "tundra") != []


@pytest.mark.parametrize("account", ACCOUNTS)
def test_the_routes_of_other_machines_tell_an_account_of_none_it_isnt_used_on(world, at_the_door, account):
    """At the page's own port. A machine's name can say whose it is."""
    server, _ = page_server(world, account)
    try:
        key, _ = server.session.log_in(server.session.new_token(account))
        ask = asks_at(world, server.server_port, {"X-Erudition-Key": key, "Origin": server.origin})
        for what, body in (("state", {}), ("switch", {"on": False}), ("code", {}), ("remove", {"id": "a" * 16}), ("other", {}),
                           *((what, {"machine": name, "code": "A" * 8}) for what in ("open", "pair") for name in ("PERSONAL-machine-7f3a", "nobody"))):
            ask(f"machines {what} {body.get('machine')}", f"/api/machines/{what}", body)
    finally:
        server.finish()
    answers = _answers(world)
    assert page_leaks(world, account) == [] and answers["page machines state None"] == '200 {"may_change": false, "on": true, "paired": []}'
    assert answers["page machines open PERSONAL-machine-7f3a"] == answers["page machines open nobody"]
    assert {text[:4] for surface, text in answers.items() if surface.startswith("page machines ") and "state" not in surface and "open" not in surface} == {"403 "}


# --- what comes in behind a start ----------------------------------------------------------------------------------


def sweep_what_comes_in(world: World, mp: pytest.MonkeyPatch, behind, account: str) -> dict[str, str]:
    """Every note changed on another machine, a note of the owner's that conflicts, and a remote that fails with a name in
    its words, each brought by the program behind a start of `account`; what the next message in each repo adds, by step."""
    other, own = world.tmp / "other", "05-Self/PERSONAL-conflict-7f3a.md"
    _git(world.tmp, "clone", "-q", "-b", "main", "-c", "core.autocrlf=false", str(world.tmp / "remote.git"), str(other))
    for key, value in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
        _git(other, "config", key, value)
    mp.setenv("CLAUDE_CONFIG_DIR", str(world.config(account)))

    def comes_in(step: str) -> None:
        for repo in snap.V6_REPOS:
            _hook(world, f"session-start {repo}, {step}", ["session-start", "--scope", account], _hook_stdin(world, account, repo))
        assert behind.play()
        for repo in snap.V6_REPOS:
            _hook(world, f"prompt {repo}, {step}", ["prompt", "--scope", account], {**_hook_stdin(world, account, repo), "prompt": "go on"})

    comes_in("nothing")
    for note in other.rglob("*.md"):
        note.write_text(note.read_text(encoding="utf-8") + "\nOne line more.\n", encoding="utf-8")
    _write(other / own, "theirs\n")
    _git(other, "add", "-A")
    _git(other, "commit", "-qm", "all")
    _git(other, "push", "-q")
    comes_in("every note")
    _write(other / own, "theirs again\n")
    _git(other, "commit", "-qam", "again")
    _git(other, "push", "-q")
    _write(world.vault / own, "ours\n")
    _git(world.vault, "add", "-A")
    _git(world.vault, "commit", "-qm", "ours")
    comes_in("a conflict")
    _git(world.vault, "config", "remote.origin.uploadpack", "echo PERSONAL-remote-7f3a >&2; false")
    comes_in("a failure")
    server = _server(mp)
    for kept in sorted((world.vault / ".erudition").rglob("*.*")):
        world.add(f"read_note {kept.name}", server.read_note(kept.relative_to(world.vault).as_posix()))
    return {step: "".join(text for surface, text, _ in world.outputs if surface.startswith("prompt ") and surface.endswith(f", {step}"))
            for step in ("nothing", "every note", "a conflict", "a failure")}


@pytest.mark.parametrize("account", ACCOUNTS)
def test_what_comes_in_behind_a_start_names_nothing_to_an_account(world, monkeypatch, behind_the_start, account):
    said = sweep_what_comes_in(world, monkeypatch, behind_the_start, account)
    came_in = ("vault: ", f"wrote {world.tmp / 'other'}")
    assert [leak for leak in leaks(world, account, []) if not leak.startswith(came_in)] == []
    repos = len(snap.V6_REPOS)
    assert said["every note"].count(arrivals.news(1, account, True)) == repos
    assert said["a conflict"].count(hook_account.SCOPE_STATUS["conflict"]) == repos
    assert said["a failure"].count(hook_account.SCOPE_STATUS["sync"]) == repos
    kept = "".join(path.read_text(encoding="utf-8") for path in (world.vault / ".erudition/arrivals").glob("*.json"))
    assert "PERSONAL-conflict-7f3a" in kept and "PERSONAL-remote-7f3a" in kept, "the owner is told it whole"


def test_what_comes_in_without_the_fixed_words_is_caught(world, monkeypatch, behind_the_start):
    monkeypatch.setattr(hook_account, "scope_sync_status", lambda warnings: warnings)
    sweep_what_comes_in(world, monkeypatch, behind_the_start, "tundra")
    assert {leak.rpartition(" ")[2] for leak in leaks(world, "tundra", []) if leak.startswith("prompt ")} == {"PERSONAL-remote-7f3a"}
