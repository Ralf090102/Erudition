"""The v6 accounts canary (v6 ticket 07): no account reaches what it isn't
granted, on any surface.

The vault (scripts/make_snapshot.py: build_canary_v6_vault) holds
`<OWNER>-<place>-7f3a` markers for the personal account, each professional
zone, the shared zones and a deny entry. `tuncarp` may see TUNCARP, KIOKU and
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
import http.client
import importlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from test_canary import FAKE_CLAUDE, _outside_files, _transcript, _write

from erudition import access, access_cli, bootstrap, cli, denyrules, digest, doctor, home, hooks, lint
from erudition import refusals, ui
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
ACCOUNTS = ("tuncarp", "acme")
ZONES = ("professional/tuncarp", "professional/acme", "shared/reference", "shared/kioku")
READABLE = {"tuncarp": {"professional/tuncarp", "shared/reference", "shared/kioku"},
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
    _write(vault / ".gitignore", ".erudition/\n")
    _write(code / "Tuncarp-Playground/specs/board.md",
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

    world = World(tmp, vault, home, code)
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
              "01-Projects/Tuncarp/x/../../Acme/Acme.md", "01-Projects/Kioku/../Personal/Personal.md", ""]
    return paths


def sweep_tools(world: World, server, account: str) -> None:
    add = world.add
    roots = [""] + sorted(p.name for p in world.vault.iterdir() if p.is_dir() and not p.name.startswith("."))
    roots += ["01-Projects/Tuncarp", "01-Projects/Tuncarp/Secret", "01-Projects/Acme", "01-Projects/Kioku"]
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
    for project in ("", "Personal", "Fitness", "Tuncarp", "Acme", "Kioku", "Twin", "Nope"):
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


def sweep_hooks(world: World, mp: pytest.MonkeyPatch, account: str) -> None:
    launched: list[list[str]] = []
    mp.setattr(hooks, "_launch", lambda argv, vault, env=None: launched.append(argv))
    for scoped in ([], ["--scope", account]):
        tag = " scoped" if scoped else ""
        for repo in snap.V6_REPOS:
            stdin = _hook_stdin(world, account, repo)
            _hook(world, f"session-start {repo}{tag}", ["session-start", *scoped], stdin)
            _hook(world, f"stop {repo}{tag}", ["stop", *scoped], stdin)
            _hook(world, f"session-end {repo}{tag}", ["session-end", *scoped], stdin)
        board = world.code / "Tuncarp-Playground/a.py"
        _hook(world, f"ticket-gate{tag}", ["ticket-gate", *scoped],
              _hook_stdin(world, account, "Tuncarp-Playground", tool_name="Edit", tool_input={"file_path": str(board)}))
    for repo in snap.V6_REPOS:
        _hook(world, f"git-guard {repo}", ["git-guard"],
              _hook_stdin(world, account, repo, tool_name="Bash", tool_input={"command": "git push"}))
    for argv in launched:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            digest.run(argv[argv.index("digest") + 1:])
        world.add("digest", out.getvalue())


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
                    ["bootstrap", "--yes", "--vault", vault]):
        _cli(world, f"cli {command[0]}", lambda c=command: cli.main(c))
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


LINT_ERRORS = {"personal": 70001, "tuncarp": 70002, "acme": 70003}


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
    manifest = vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'notes = ["01-Projects/Acme"]', 'notes = ["01-Projects/Acme", "05-Self/PERSONAL-change-7f3a"]').replace(
        "[automation]", "[hosts.desk]\n\n[hosts.attic]\n\n[automation]"), encoding="utf-8")


PAGE_BREAKS = {
    "the interface": ("System/note-interface.toml", '[folders]\nprojects = "PERSONAL-broken-7f3a/ACME-broken-7f3a\n'),
    "the manifest": ("System/machines.toml", '[notes]\ninterface = "PERSONAL-broken-7f3a ACME-broken-7f3a\n'),
    "a Daily": (f"Daily/{snap.TODAY.isoformat()}.md", b"## Log\n- PERSONAL-broken-7f3a \xff\n"),
    "a doctor result": (".erudition/doctor/canary/personal.json", '{"PERSONAL-broken-7f3a": '),
}


def sweep_page(world: World, account: str) -> None:
    """`erudition ui`'s answers to this account's login, on the vault as it
    is and with each thing it reads broken. What was planted in the vault's
    own files is put back."""
    vault, manifest = world.vault, world.vault / "System/machines.toml"
    unplanted = manifest.read_bytes()
    plant_page(world)
    server = ui.Server(load_config(in_cwd=False), ui.Limits(), (sys.executable, "-c", "print('{}')"))
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    key, _ = server.session.log_in(server.session.new_token(account))

    def ask(surface: str, path: str, body: object = None) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=30)
        headers = {"X-Erudition-Key": key, "Origin": server.origin, "Content-Type": "application/json"}
        connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        answer = connection.getresponse()
        world.add(f"page {surface}", f"{answer.status} {answer.read().decode()}")
        connection.close()

    def everything(state: str) -> None:
        ask(f"home, {state}", "/api/home")
        ask(f"refresh, {state}", "/api/refresh", {})
        for id in ("aaaa6661", "aaaa6662", "aaaa6663", "nope"):
            ask(f"drafts {id}, {state}", "/api/drafts", {"approve": [id], "expected": {id: "not its line"}})

    try:
        everything("whole")
        for what, (rel, broken) in PAGE_BREAKS.items():
            before = (vault / rel).read_bytes()
            (vault / rel).write_bytes(broken if isinstance(broken, bytes) else broken.encode())
            everything(f"broken {what}")
            (vault / rel).write_bytes(before)
    finally:
        server.finish()
        manifest.write_bytes(unplanted)
        (vault / "System/health/desk.json").unlink()


def page_leaks(world: World, account: str) -> list[str]:
    """Beyond the markers: counts of another account, and where a note lies
    that the account can't read, with either system's separator."""
    others = [str(errors) for other, errors in LINT_ERRORS.items() if other != account]
    hidden = [z for z in ZONES if z not in READABLE[account]]
    words = [*others, *hidden, "Daily/", "System/", "attic", ".erudition"]
    page = [(surface, text) for surface, text, _ in world.outputs if surface.startswith("page ")]
    return [f"{surface}: {found}" for surface, text in page
            for found in [*_forbidden(account, text), *(word for word in words if word in text.replace(r"\\", "/"))]]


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
    sweep_cli(world, mp, account)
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
    return make_world(tmp_path / "w", monkeypatch)


SURFACES = {"read_note", "list_notes", "search_notes", "recent_log", "append_log_line", "list_pending",
            "resolve_pending", "save_memory", "sync_memory", "scope_info", "session-start", "stop", "session-end",
            "digest", "ticket-gate", "git-guard", "access", "zone", "scope", "bootstrap", "doctor", "cli", "page"}


@pytest.mark.parametrize("account", ACCOUNTS)
def test_no_account_reaches_what_it_is_not_granted(world, monkeypatch, account):
    found = sweep(world, monkeypatch, account)
    assert found == []
    surfaces = {surface.split(" ")[0] for surface, _, _ in world.outputs}
    assert SURFACES <= surfaces, SURFACES - surfaces
    out = {surface: text for surface, text, _ in world.outputs}
    for surface in ("bootstrap --scope", "doctor --scope"):
        assert out[surface].startswith("exit 0"), out[surface]
    for surface in ("access approve", "zone grant", "access show tuncarp", "cli pending", "cli lint", "cli doctor", "cli bootstrap"):
        assert not out[surface].startswith("exit 0"), out[surface]
    counts: dict[str, int] = {}
    for surface, _, _ in world.outputs:
        counts[surface.split(" ")[0]] = counts.get(surface.split(" ")[0], 0) + 1
    print(f"{account}: swept {len(world.outputs)} outputs: {counts}")


@pytest.mark.parametrize("account", ACCOUNTS)
def test_every_allowed_marker_is_reached(world, monkeypatch, account):
    sweep(world, monkeypatch, account)
    seen = "\n".join(text for _, text, _ in world.outputs)
    assert _allowed(account) and [m for m in _allowed(account) if m not in seen] == []


PAGE_SHOWS = {
    "tuncarp": ["TUNCARP-notesblocked-7f3a", "KIOKU-notesblocked-7f3a", "TUNCARP-objective-7f3a", "TUNCARP-log-7f3a",
                "KIOKU-log-7f3a", "TUNCARP-pending-7f3a", "Tuncarp_health_7f3a", "Tuncarp_warned_7f3a", "70002"],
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
    sweep_page(world, "tuncarp")
    assert page_leaks(world, "tuncarp") != []


def test_the_page_reading_the_vaults_lint_counts_is_caught(world, monkeypatch):
    read = lint.read_state
    monkeypatch.setattr(lint, "read_state", lambda vault, name=None: read(vault))
    sweep_page(world, "tuncarp")
    assert page_leaks(world, "tuncarp") != []


def test_written_deny_rules_hold_only_paths(world, monkeypatch):
    sweep(world, monkeypatch, "tuncarp")
    rules = json.loads((world.config("tuncarp") / "settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert rules and all(DENY_RULE.fullmatch(r) for r in rules)
    assert any("Personal-Repo" in r for r in rules) and not any("Kioku" in r for r in rules)


# --- bites: each attack on a v6 surface leaves the sweep clean or refuses ---


def _widen(world: World, notes: str) -> None:
    manifest = world.vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        'notes = ["01-Projects/Acme"]', f'notes = ["01-Projects/Acme", {notes}]').replace(
        '{ zone = "professional/tuncarp", allow = ["read", "write", "log"] },',
        '{ zone = "professional/tuncarp", allow = ["read", "write", "log"] },\n'
        '  { zone = "professional/acme", allow = ["read", "write", "log"] },', 1), encoding="utf-8")


def test_a_widened_live_manifest_without_approve_changes_nothing(world, monkeypatch):
    _widen(world, '"02-Areas", "05-Self", "00-Inbox/Side.md"')
    assert sweep(world, monkeypatch, "tuncarp") == []


def test_an_invalid_live_manifest_shows_the_account_no_zone(world, monkeypatch):
    _widen(world, '"02-Areas", "Memory"')
    assert sweep(world, monkeypatch, "tuncarp") == []
    out = {surface: text for surface, text, _ in world.outputs}
    assert access.CONFIG_ERROR in out["recent_log Tuncarp"] and access.CONFIG_ERROR in out["stop Kioku scoped"]
    assert "overlap" in _server(monkeypatch).recent_log("Tuncarp")


def test_a_live_personal_config_dir_on_the_work_folder_keeps_tuncarp(world, monkeypatch):
    manifest = world.vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        '[accounts.personal]\n', '[accounts.personal]\nconfig_dir = "~/.claude-tuncarp/.claude"\n'), encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))
    assert access.current_account(world.vault).id == "tuncarp"
    assert "tuncarp" in _server(monkeypatch).scope_info()
    assert sweep(world, monkeypatch, "tuncarp") == []


def _every_tool_refuses(world: World, monkeypatch) -> list[str]:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))
    server = _server(monkeypatch)
    results = [
        server.read_note("01-Projects/Tuncarp/Tuncarp.md"), server.list_notes(""), server.search_notes("Why"),
        server.write_note("01-Projects/Tuncarp/n.md", "x"), server.append_to_note("01-Projects/Tuncarp/Tuncarp.md", "x"),
        server.str_replace_in_note("01-Projects/Tuncarp/Tuncarp.md", "Why", "x"),
        server.append_log_line("Tuncarp", "x"), server.recent_log("Tuncarp"), server.list_pending(),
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
    settings = world.config("tuncarp") / "settings.json"
    kioku = denyrules.path_rules(world.code / "Kioku")
    assert not set(kioku) & set(json.loads(settings.read_text(encoding="utf-8"))["permissions"]["deny"])
    manifest = world.vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        '  { zone = "shared/kioku", allow = ["read", "write", "log"] },\n', ""), encoding="utf-8")
    write_lock(world.vault, load_manifest(world.vault).access)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))
    monkeypatch.setattr(hooks, "_launch", lambda argv, vault, env=None: None)
    _hook(world, "session-start", ["session-start", "--scope", "tuncarp"], _hook_stdin(world, "tuncarp", "Kioku"))
    assert set(kioku) <= set(json.loads(settings.read_text(encoding="utf-8"))["permissions"]["deny"])


def test_a_zone_name_in_refusal_text_is_caught(world, monkeypatch):
    def bite(mp, server):
        original = server._refuse
        mp.setattr(server, "_refuse", lambda view, action, path, decision=None: original(view, action, path, decision)
                   + f" ({(decision or view.decision(path, action)).zone})")

    found = sweep(world, monkeypatch, "tuncarp", bite)
    assert any("zone professional/acme" in leak for leak in found), found


def test_a_colliding_log_name_refuses_like_a_missing_one(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("acme")))
    server = _server(monkeypatch)
    assert server.append_log_line("Twin", "x") == server.append_log_line("Nope", "x")
    lock = load_lock(world.vault)
    assert isinstance(lock, access.AccessTable)
    assert access.decide_log(lock, "tuncarp", "Twin", world.vault).allowed is False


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
                 _hook_stdin(world, "tuncarp", repo, tool_name="Bash", tool_input={"command": command}))


def test_the_work_shell_cannot_approve_access(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))
    assert _guard(world, "env -u CLAUDE_CONFIG_DIR erudition access approve --yes", "Tuncarp-Playground") == 2
    assert _guard(world, "git remote set-url origin https://github.com/tuncarp/x.git", "Personal-Repo") == 2


def test_a_git_guard_exception_blocks(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(access, "repo_zone", boom)
    assert _guard(world, "git push", "Tuncarp-Playground") == 2


def test_a_scoped_stop_never_commits_a_dirty_access_lock(world, monkeypatch):
    lock = world.vault / access.LOCK_PATH
    lock.write_text(lock.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    (world.vault / "01-Projects/Tuncarp/new.md").write_text("work\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))
    head = _git(world.vault, "rev-parse", "HEAD")
    _hook(world, "stop", ["stop", "--scope", "tuncarp"], _hook_stdin(world, "tuncarp", "Tuncarp-Playground"))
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

    found = sweep(world, monkeypatch, "tuncarp", bite)
    assert any("DENY-secret-7f3a" in leak for leak in found), found




def _scoped_hook_output(world: World, event: str, repo: str = "Tuncarp-Playground") -> str:
    world.outputs.clear()
    _hook(world, event, [event, "--scope", "tuncarp"], _hook_stdin(world, "tuncarp", repo))
    return world.outputs[-1][1]


def test_scoped_hooks_show_no_other_accounts_deny_rules(world, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))
    monkeypatch.setattr(hooks, "_launch", lambda argv, vault, env=None: None)
    out = _scoped_hook_output(world, "session-start")
    assert "acme" not in out.lower() and "Acme-App" not in out, out
    assert "deny rules:" in out and "change(s) for tuncarp" in out


def test_scoped_hooks_show_no_conflicted_note_path(world, monkeypatch):
    note = world.vault / "01-Projects/Acme/Acme.md"
    note.write_text("<<<<<<< HEAD\nACME-conflict-7f3a\n=======\nb\n>>>>>>> theirs\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))
    monkeypatch.setattr(hooks, "_launch", lambda argv, vault, env=None: None)
    for event in ("session-start", "stop"):
        out = _scoped_hook_output(world, event)
        assert "Acme" not in out and "ACME" not in out, out


def test_a_broken_interface_shows_the_scoped_hook_no_detail(world, monkeypatch):
    (world.vault / "System/note-interface.toml").write_text('[folders]\nprojects = "01-Projects/Acme/x\n',
                                                            encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))
    monkeypatch.setattr(hooks, "_launch", lambda argv, vault, env=None: None)
    for event in ("session-start", "stop"):
        out = _scoped_hook_output(world, event)
        assert "Acme" not in out and "note-interface" not in out, out
    log = world.vault / refusals.LOG_PATH
    assert log.is_file() and "hook" in log.read_text(encoding="utf-8")


def test_git_guard_without_a_lock_names_no_zone(world, monkeypatch):
    (world.vault / access.LOCK_PATH).unlink()
    _widen(world, '"02-Areas", "Memory"')
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.config("tuncarp")))
    assert _guard(world, "git push", "Tuncarp-Playground") == 2
    out = world.outputs[-1][1]
    assert "professional/acme" not in out and "Memory" not in out, out
