"""Which vault and which manifest each entry point reads, and what it says when
that manifest can't be read (v19/08).

Most tests name their vault by ERUDITION_VAULT_PATH, which outranks every
config file, and keep its manifest at the default place. Neither difference
shows there, so here no variable names the vault."""

from __future__ import annotations

import importlib
import json
import shutil
from pathlib import Path

import pytest

import ui_world
from conftest import approve
from erudition import cli, home, hooks, objectives, project, roadmap, syncing, threadpage, ui
from erudition.access import AccessTable, AccountView, load_lock
from erudition.config import load_config
from erudition.manifest import DEFAULT_MANIFEST_PATH

BROKEN = "not = [toml\n"
ELSEWHERE = "System/this-vault.toml"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A machine set up for `mine`, whose manifest is fine, and a shell in a
    folder of its own."""
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERUDITION_SCOPE", "ERUDITION_LOCAL_MEMORY_DIR",
                 "ERU_AUTOMATION", "CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path.resolve()
    monkeypatch.setenv("HOME", str(root / "home"))
    monkeypatch.setenv("USERPROFILE", str(root / "home"))
    for name in ("mine", "other"):
        _write(root / name / DEFAULT_MANIFEST_PATH, "")
        (root / name / ".obsidian").mkdir()
    (root / "shell").mkdir()
    monkeypatch.chdir(root / "shell")
    _user_config(root)
    return root


def _user_config(root: Path, more: str = "") -> None:
    _write(root / "home/.config/erudition/erudition.toml", f"vault_path = '{root / 'mine'}'\n{more}")


def _the_folders_vault_is_broken(root: Path) -> Path:
    """`./erudition.toml` names `other`, whose manifest can't be read."""
    _write(root / "shell/erudition.toml", f"vault_path = '{root / 'other'}'\n")
    return _write(root / "other" / DEFAULT_MANIFEST_PATH, BROKEN)


def _the_manifest_elsewhere_is_broken(root: Path) -> Path:
    """The config's `manifest_path` names a file that can't be read, beside a
    good one at the default place."""
    _user_config(root, f"manifest_path = '{ELSEWHERE}'\n")
    return _write(root / "mine" / ELSEWHERE, BROKEN)


def _said(capsys, *argv: str) -> tuple[object, str, str]:
    with pytest.raises(SystemExit) as end:
        cli.main(list(argv))
    captured = capsys.readouterr()
    return end.value.code, captured.out, captured.err


@pytest.mark.parametrize("broken", [_the_folders_vault_is_broken, _the_manifest_elsewhere_is_broken])
@pytest.mark.parametrize("argv, code, stream, before", [
    (("lint",), 2, "err", "⚠️ "),
    (("pending", "list"), 1, "out", "⚠️ "),
    (("digest", "--backfill"), 1, "out", "⚠️ digest: "),
])
def test_a_command_reads_the_folders_config_and_its_manifest(machine, capsys, broken, argv, code, stream, before):
    manifest = broken(machine)
    ended, out, err = _said(capsys, *argv)
    assert ended == code
    assert (err if stream == "err" else out).startswith(f"{before}Can't read the machine manifest {manifest}: ")
    assert (out if stream == "err" else err) == ""


def test_an_access_command_reads_the_folders_config(machine, capsys):
    manifest = _the_folders_vault_is_broken(machine)
    ended, out, _ = _said(capsys, "access", "show", "personal")
    assert ended == 1 and out.startswith(f"Can't read the machine manifest {manifest}: ")


def test_the_verdict_counts_are_those_of_the_folders_vault(machine, capsys):
    _write(machine / "shell/erudition.toml", f"vault_path = '{machine / 'gone'}'\n")
    ended, out, _ = _said(capsys, "digest", "--stats")
    assert ended == 1 and out.startswith("⚠️ digest: ") and str(machine / "gone") in out


def _knows_acme(root: Path, monkeypatch, vault: str) -> None:
    """`vault` approves the account `acme`, and the shell runs as it."""
    (root / "home/.claude-acme").mkdir(parents=True)
    _write(root / vault / DEFAULT_MANIFEST_PATH, """\
[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{ zone = "professional/acme", allow = ["read"] }]

[zones."professional/acme"]
notes = ["Acme"]
""")
    approve(root / vault)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(root / "home/.claude-acme"))


def test_a_refused_command_names_the_account_of_the_folders_vault(machine, monkeypatch, capsys):
    _write(machine / "shell/erudition.toml", f"vault_path = '{machine / 'other'}'\n")
    _knows_acme(machine, monkeypatch, "other")
    assert _said(capsys, "bootstrap")[1].strip().endswith("(this is acme).")


def test_an_accounts_session_start_reads_the_configs_manifest(machine, monkeypatch, capsys):
    _knows_acme(machine, monkeypatch, "mine")
    _user_config(machine, f"manifest_path = '{ELSEWHERE}'\n")
    _write(machine / "mine" / ELSEWHERE, 'erudition_version = "9.9.9"\n')
    assert hooks.run_hook_cli(["hook", "session-start", "--scope", "acme"], stdin_text="{}") == 0
    assert "differs from the pinned 9.9.9." in json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("broken", [_the_folders_vault_is_broken, _the_manifest_elsewhere_is_broken])
def test_the_ticket_gate_allows_and_says_why(machine, capsys, broken):
    manifest = broken(machine)
    edit = json.dumps({"tool_input": {"file_path": str(machine / "x.py")}})
    assert hooks.run_hook_cli(["hook", "ticket-gate"], stdin_text=edit) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith(
        f"erudition hook ticket-gate failed (allowing): Can't read the machine manifest {manifest}: ")


@pytest.mark.parametrize("broken", [_the_folders_vault_is_broken, _the_manifest_elsewhere_is_broken])
def test_a_session_end_says_why_and_ends(machine, capsys, broken):
    manifest = broken(machine)
    ended = json.dumps({"session_id": "s1", "cwd": str(machine / "shell")})
    assert hooks.run_hook_cli(["hook", "session-end"], stdin_text=ended) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {}
    assert captured.err.startswith(f"erudition hook session-end failed: Can't read the machine manifest {manifest}: ")


@pytest.mark.parametrize("broken", [_the_folders_vault_is_broken, _the_manifest_elsewhere_is_broken])
def test_the_servers_log_tool_is_off_and_says_why(machine, broken):
    manifest = broken(machine)
    from erudition import server

    importlib.reload(server)
    said = server.append_log_line("Garden", "watered the beds")
    assert said.startswith(f"append_log_line is off: ⚠️ Can't read the machine manifest {manifest}: ")


def _at_home_in_the_vault(root: Path, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root / "mine"))
    _write(root / "mine/Memory/CURRENT.md", "Checkpoint.\n")


def test_the_vaults_session_start_shows_the_note_and_why_the_rest_is_missing(machine, monkeypatch, capsys):
    _at_home_in_the_vault(machine, monkeypatch)
    manifest = _the_manifest_elsewhere_is_broken(machine)
    assert hooks.run_hook_cli(["hook", "session-start"], stdin_text="") == 0
    context = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"].splitlines()
    why = f"Can't read the machine manifest {manifest}: "
    assert context[0] == "Checkpoint."
    assert [line.split(why)[0] for line in context[2:]] == ["⚠️ ", "⚠️ ", "⚠️ digest skipped: "]


def test_each_part_of_the_vaults_stop_says_why_it_was_skipped(machine, monkeypatch, capsys):
    _at_home_in_the_vault(machine, monkeypatch)
    manifest = _the_manifest_elsewhere_is_broken(machine)
    assert hooks.run_hook_cli(["hook", "stop"], stdin_text="") == 0
    said = json.loads(capsys.readouterr().out)["systemMessage"].splitlines()
    why = f"Can't read the machine manifest {manifest}: "
    assert [line.split(why)[0] for line in said] == [
        "sync refused: can't tell which Claude config folders belong to other accounts (",
        "lint skipped: ", "dashboard render skipped: ", "git sync skipped: "]


def test_a_sync_and_a_pull_fail_by_the_configs_manifest(machine):
    manifest = _the_manifest_elsewhere_is_broken(machine)
    config = load_config(in_cwd=False)
    result = syncing.sync(config)
    assert result.state == "failed"
    for said in (result.lines[0], syncing.pull(config)):
        assert said is not None and said.startswith(f"Can't read the machine manifest {manifest}: ")


# --- the page ------------------------------------------------------------------------------


BAKERY = "Work/Bakery/Bakery.md"
DRAFT = {"approve": ["d2"], "expected": {"d2": "- [[Garden]] Labelled the photos → 41 photos (auto:session) ^d2"}}


@pytest.fixture
def shop(tmp_path, monkeypatch):
    """`ui_world`'s vault with its projects in `Work`, a repo for one of them,
    and an order for a project note's sections: what only the manifest and the
    note interface can tell the page."""
    vault = ui_world.build(tmp_path, monkeypatch)
    monkeypatch.delenv("ERUDITION_VAULT_PATH")
    monkeypatch.chdir(tmp_path)
    (vault / "01-Projects").rename(vault / "Work")
    _write(tmp_path / "code/Shop-Site/specs/v1/plan.md", "---\nstatus: done\n---\n\n# v1: the order form\n")
    manifest = vault / DEFAULT_MANIFEST_PATH
    text = manifest.read_text(encoding="utf-8").replace("01-Projects/", "Work/")
    host = f"[hosts.{ui_world.HOST}]\n"
    _write(manifest, text.replace(host, f"{host}projects_root = '{tmp_path / 'code'}'\n"))
    approve(vault)
    _write(vault / BAKERY, (vault / BAKERY).read_text(encoding="utf-8").replace("status:", "repo: Shop-Site\nstatus:"))
    _write(vault / "Work/Shed/Shed.md", "---\ntype: project\n---\n\n## Why\nTools.\n\n## Links\n")
    folders = ui_world.INTERFACE.replace("[folders]\n", '[folders]\nprojects = "Work"\n')
    _write(vault / "System/note-interface.toml", folders + (
        '\n[locations]\n"Work/*/{folder}.md" = "project"\n'
        '\n[types.project]\nsections = ["Why", "Objectives", "Links"]\n'))
    return vault


def _page_parts(vault: Path) -> dict[str, object]:
    """The answer of every part of the page that needs the manifest or the
    note interface."""
    config = ui_world.config()
    lock = load_lock(vault)
    assert isinstance(lock, AccessTable)
    acme = AccountView("acme", lock, vault)
    server = ui.Server(config, ui.Limits(), ("true",))
    try:
        parts: dict[str, object] = {
            "search": server.search({"query": "holiday", "project": "Bakery"}, None),
            "drafts": server.resolve_drafts(DRAFT, None),
            "an account's drafts": server.resolve_drafts(DRAFT, acme),
        }
    finally:
        server.server_close()
    objectives.change(config, "Work/Shed/Shed.md", {"do": "add", "text": "Sweep it", "section": None})
    of_the_repo = threadpage.project_of(config, str(vault.parent / "code/Shop-Site"), None)
    return parts | {
        "home": home.build(config, ui_world.NOW, home.SeenStore(vault)),
        "project": project.document(config, BAKERY, None, ui_world.NOW, home.Live()),
        "roadmap": roadmap.document(config, BAKERY, None),
        "a new section": (vault / "Work/Shed/Shed.md").read_text(encoding="utf-8"),
        "the repo's project": of_the_repo.rel if of_the_repo else None,
        "the projects folder": threadpage.Threads(config)._projects_root(),
    }


def test_the_page_follows_the_configs_manifest(shop, tmp_path):
    """The same vault twice, its manifest at the default place and then at the
    config's `manifest_path`: every part of the page gives the same answer."""
    config, kept = tmp_path / "home/.config/erudition/erudition.toml", tmp_path / "kept"
    shutil.copytree(shop, kept)
    _write(config, f"vault_path = '{shop}'\n")
    usual = _page_parts(shop)
    shutil.rmtree(shop)
    shutil.copytree(kept, shop)
    (shop / DEFAULT_MANIFEST_PATH).rename(shop / ELSEWHERE)
    _write(config, f"vault_path = '{shop}'\nmanifest_path = '{ELSEWHERE}'\n")

    moved = _page_parts(shop)

    assert usual["roadmap"] and usual["the repo's project"] == BAKERY and usual["the projects folder"] == "Work"
    assert "## Objectives\n- [ ] Sweep it\n\n## Links\n" in str(usual["a new section"])
    for part, answer in usual.items():
        assert json.dumps(moved[part]).replace(ELSEWHERE, DEFAULT_MANIFEST_PATH) == json.dumps(answer), part


BOARD = """\
## v1: the order form

| Ticket | Status |
|---|---|
| 01 basket | done |
| 02 pay-by-card | ready |
"""


@pytest.mark.parametrize("hook", ["session-start", "stop"])
def test_a_hook_in_the_vault_renders_the_dashboard_by_the_configs_manifest(shop, tmp_path, monkeypatch, capsys, hook):
    """The manifest tells where the repos are, and with them each board."""
    _write(tmp_path / "code/Shop-Site/specs/board.md", BOARD)
    (shop / DEFAULT_MANIFEST_PATH).rename(shop / ELSEWHERE)
    _write(tmp_path / "home/.config/erudition/erudition.toml", f"vault_path = '{shop}'\nmanifest_path = '{ELSEWHERE}'\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(shop))
    assert hooks.run_hook_cli(["hook", hook], stdin_text="{}") == 0
    dashboard = (shop / "Dashboard.md").read_text(encoding="utf-8")
    assert "02 pay-by-card" in dashboard, (dashboard, capsys.readouterr())
