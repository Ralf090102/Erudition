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
from erudition import cli, contextsettings, denyrules, home, hooks, objectives, project, projectnote, roadmap, syncing, threadpage, ui
from erudition.access import AccessTable, AccountView, load_lock
from erudition.config import load_config
from erudition.manifest import DEFAULT_MANIFEST_PATH, host_key
from repo_world import git, guard

BROKEN = "not = [toml\n"
ELSEWHERE = "System/this-vault.toml"
ACME = """\
[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{ zone = "professional/acme", allow = ["read"] }]

[zones."professional/acme"]
notes = ["Acme"]
"""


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


def test_an_access_command_reads_the_folders_config_only_where_the_machine_has_none(machine, capsys):
    manifest = _the_folders_vault_is_broken(machine)
    ended, out, _ = _said(capsys, "access", "show", "personal")
    assert ended == 1 and out.startswith("The erudition.toml in this folder names another vault (") and "--vault" in out
    (machine / "home/.config/erudition/erudition.toml").unlink()
    ended, out, _ = _said(capsys, "access", "show", "personal")
    assert ended == 1 and out.startswith(f"Can't read the machine manifest {manifest}: ")


def test_the_verdict_counts_are_those_of_the_folders_vault(machine, capsys):
    _write(machine / "shell/erudition.toml", f"vault_path = '{machine / 'gone'}'\n")
    ended, out, _ = _said(capsys, "digest", "--stats")
    assert ended == 1 and out.startswith("⚠️ digest: ") and str(machine / "gone") in out


def _knows_acme(root: Path, monkeypatch, vault: str) -> None:
    """`vault` approves the account `acme`, and the shell runs as it."""
    (root / "home/.claude-acme").mkdir(parents=True)
    _write(root / vault / DEFAULT_MANIFEST_PATH, ACME)
    approve(root / vault)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(root / "home/.claude-acme"))


@pytest.mark.parametrize("knows_it, said", [("mine", "(this is acme)."), ("other", f"Refused: {cli.NOBODY_SAYS}.")])
def test_a_refused_command_names_the_account_of_this_machines_vault(machine, monkeypatch, capsys, knows_it, said):
    """Never that of the vault an `erudition.toml` in the folder leads to (v21/22)."""
    _write(machine / "shell/erudition.toml", f"vault_path = '{machine / 'other'}'\n")
    _knows_acme(machine, monkeypatch, knows_it)
    assert _said(capsys, "bootstrap")[1].strip().endswith(said)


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


def _a_session_ends(root: Path, capsys) -> str:
    ended = json.dumps({"session_id": "s1", "cwd": str(root / "shell")})
    assert hooks.run_hook_cli(["hook", "session-end"], stdin_text=ended) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {}
    return captured.err


def test_a_session_end_says_why_and_ends(machine, capsys):
    manifest = _the_manifest_elsewhere_is_broken(machine)
    said = _a_session_ends(machine, capsys)
    assert said.startswith(f"erudition hook session-end failed: Can't read the machine manifest {manifest}: ")


def test_a_session_end_reads_nothing_of_the_folders_config(machine, capsys):
    """It is the repo's that the session was open in."""
    _the_folders_vault_is_broken(machine)
    assert _a_session_ends(machine, capsys) == ""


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


def test_a_sync_and_a_start_in_a_repo_fail_by_the_configs_manifest(machine, capsys):
    manifest = _the_manifest_elsewhere_is_broken(machine)
    result = syncing.sync(load_config(in_cwd=False))
    assert result.state == "failed"
    assert hooks.run_hook_cli(["hook", "repo-start"], stdin_text="") == 0
    context = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
    for said in (result.lines[0], context.removeprefix("⚠️ Vault not pulled: ")):
        assert said.startswith(f"Can't read the machine manifest {manifest}: ")


# --- what reads the manifest at the default place, whatever the config says -------------


@pytest.fixture
def two_manifests(machine):
    """A vault with a good manifest at the default place, of one work account
    and a repo that needs a reviewer, and a broken one where the config says."""
    _the_manifest_elsewhere_is_broken(machine)
    (machine / "home/.claude-acme").mkdir()
    _write(machine / "mine" / DEFAULT_MANIFEST_PATH, f"""\
[hosts.{host_key()}]
projects_root = '{machine / "code"}'

{ACME}""")
    _write(machine / "mine/01-Projects/Bakery/Bakery.md", "---\ntype: project\nrepo: Shop-Site\nreview: required\n---\n")
    return machine


@pytest.mark.parametrize("argv", [
    ("access", "show", "personal"), ("bootstrap", "--dry-run", "--vault", "mine"), ("upgrade", "--check", "--vault", "mine"),
    ("lint", "--vault", "mine")])
def test_a_command_given_a_vault_reads_the_default_place(two_manifests, monkeypatch, capsys, argv):
    monkeypatch.chdir(two_manifests)
    _, out, err = _said(capsys, *argv)
    assert out + err and "Can't read the machine manifest" not in out + err


def test_the_context_settings_and_the_deny_rules_read_the_default_place(two_manifests):
    vault = two_manifests / "mine"
    manifest = vault / DEFAULT_MANIFEST_PATH
    (two_manifests / "home/.claude").mkdir()
    _write(manifest, manifest.read_text(encoding="utf-8")
           + '\n[bootstrap]\nmcp_name = "notes"\n\n[automation.projects]\nShop-Site = "Bakery"\n')
    assert "notes" in contextsettings.account(vault, "personal").protected.servers
    assert denyrules.live_hints(vault)[0] == {"Shop-Site": "Bakery"}


def test_git_guard_finds_the_repos_by_the_default_place(two_manifests, capsys):
    """Before a table is approved, the live manifest says where the repos are."""
    repo = two_manifests / "code/Shop-Site"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    code, err = guard(capsys, "gh pr merge 5", repo, str(two_manifests / "home/.claude/projects/x/t.jsonl"))
    assert code == 2 and "Shop-Site needs a reviewer" in err


# --- which vault a hook means -----------------------------------------------------------


def test_the_vaults_own_hooks_take_the_other_keys_from_the_working_folder(machine, monkeypatch, capsys):
    """`$CLAUDE_PROJECT_DIR` names the vault; `./erudition.toml` still says the rest."""
    _at_home_in_the_vault(machine, monkeypatch)
    _write(machine / "mine/Memory/HELLO.md", "Hello.\n")
    _write(machine / "shell/erudition.toml", f"vault_path = '{machine / 'other'}'\nsession_start_note = 'Memory/HELLO.md'\n")
    assert hooks.run_hook_cli(["hook", "session-start"], stdin_text="") == 0
    assert json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"].startswith("Hello.")


def test_the_memory_mirror_copies_the_configured_vault_never_the_folders(machine, capsys):
    _user_config(machine, 'memory_mirror = "everywhere"\n')
    _write(machine / "shell/erudition.toml", f"vault_path = '{machine / 'other'}'\nmemory_mirror = 'everywhere'\n")
    for name in ("mine", "other"):
        _write(machine / name / f"Memory/of-{name}.md", f"---\nname: of-{name}\ndescription: x\n---\n")
    kept = machine / "home/.claude/projects/shell"
    kept.mkdir(parents=True)
    event = {"cwd": str(machine / "shell"), "transcript_path": str(kept / "t.jsonl")}
    assert hooks.run_hook_cli(["hook", "stop"], stdin_text=json.dumps(event)) == 0
    assert [path.name for path in (kept / "memory").glob("of-*")] == ["of-mine.md"], capsys.readouterr()


# --- read for each call ------------------------------------------------------------------


def test_the_server_and_the_page_read_the_interface_for_each_call(machine):
    from erudition import server

    importlib.reload(server)
    threads = threadpage.Threads(load_config(in_cwd=False))
    assert "declares no note interface" in server.append_log_line("Garden", "watered the beds")
    before = threads._projects_root()
    page = ui.Server(load_config(in_cwd=False), ui.Limits(), ("true",))
    _write(machine / "mine/Work/Garden/Garden.md", "---\ntype: project\n---\n\nBeds.\n")
    asked = {"query": "beds"}
    found = [page.search(asked, None)["projects"]]
    _write(machine / "mine" / DEFAULT_MANIFEST_PATH, '[notes]\ninterface = "System/notes.toml"\n')
    _write(machine / "mine/System/notes.toml", ui_world.INTERFACE.replace("[folders]\n", '[folders]\nprojects = "Work"\n'))
    assert "is off" not in server.append_log_line("Garden", "watered the beds")
    assert (before, threads._projects_root()) == ("01-Projects", "Work")
    found.append(page.search(asked, None)["projects"])
    page.server_close()
    assert found == [[], ["Garden"]]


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
    of_the_repo = projectnote.project_of(config, str(vault.parent / "code/Shop-Site"), None)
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
