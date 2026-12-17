"""`erudition ui` for an account that isn't personal (v14/03), over HTTP on
real processes. `ui_world` approves one such account, acme, which may use
the Bakery project. What its page holds is checked in tests/test_home.py and,
with a marker in every place it must not show, in tests/test_canary_v6.py."""

from __future__ import annotations

import datetime as dt
import importlib
import json
import shutil
from pathlib import Path

import pytest

import erudition
import ui_world
from erudition import access, doctor, refusals, ui
from erudition.manifest import DEFAULT_MANIFEST_PATH, load_manifest
from test_ui_drafts import answer, left_behind
from test_ui_server import Ui, result_from, start, state, vault  # noqa: F401  (fixtures)

DRAFTS = {"b1": "- [[Bakery]] Planned the menu (auto:session, acme) ^b1", "g1x": "- [[Garden]] Pruned (auto:session) ^g1x"}


@pytest.fixture
def start_as(start, tmp_path, monkeypatch):
    """Start a server process as an account; "" is personal."""
    def _start(account: str = "", **options) -> Ui:
        with monkeypatch.context() as env:
            if account:
                folder = tmp_path / f"home/.claude-{account}"
                folder.mkdir(exist_ok=True)
                env.setenv("CLAUDE_CONFIG_DIR", str(folder))
            return start(**options)

    return _start


def names(server: Ui) -> list[str]:
    return sorted(project["name"] for project in server.home()["projects"]["projects"])


def draft_today(vault: Path) -> Path:
    day = dt.date.today().isoformat()
    return ui_world.daily(vault, day, "", "".join(f"{line}\n" for line in DRAFTS.values()))


def send(server: Ui, **body) -> tuple[int, str]:
    ids = [*body.get("approve", []), *body.get("discard", []), *body.get("edits", {})]
    return server.ask("POST", "/api/drafts", {"expected": {id: DRAFTS.get(id, "x") for id in ids}, **body})[:2]


@pytest.mark.parametrize("first, second", [("", "acme"), ("acme", "")])
def test_two_accounts_share_a_server_and_see_their_own(start_as, vault, first, second):
    one = start_as(first).login()
    two = start_as(second).login()
    assert two.ends() == 0 and two.port == one.port
    pages = {first: one, second: two}
    assert names(pages[""]) == ["Bakery", "Garden"] and names(pages["acme"]) == ["Bakery"]
    assert "viewer" not in pages[""].home() and pages["acme"].home()["viewer"] == "acme"


def test_a_personal_page_on_a_work_shells_server_runs_the_real_doctor(start_as, vault):
    """The doctor's child must not run as the shell's account, which is
    refused. And nothing it finds reaches that shell."""
    result_from(vault, hours_ago=30)
    old = doctor.read_cached(vault, ui_world.HOST, "personal")
    shell = start_as("acme", real_doctor=True).login()
    assert shell.home()["doctor_running"] is False
    page = start_as("").login()
    assert page.home()["doctor_running"] is True
    assert "gave no result" not in (page.settled()["health"]["message"] or "")
    new = doctor.read_cached(vault, ui_world.HOST, "personal")
    assert isinstance(old, dict) and isinstance(new, dict) and new["generated_at"] > old["generated_at"]
    shell.process.terminate()
    shell.ends()
    assert shell.process.stdout is not None and shell.process.stdout.read() == ""


def test_the_doctor_gets_none_of_the_shells_settings(start_as, vault):
    result_from(vault, hours_ago=30)
    start_as("acme").ready()
    page = start_as("").login()
    page.home()
    page.settled()
    assert Path(f"{page.log}.env").read_text(encoding="utf-8").splitlines()[0] == "ERUDITION_HOST"


def test_an_accounts_page_never_starts_doctor(start_as, vault):
    result_from(vault, hours_ago=30)
    server = start_as("acme").login()
    server.home()
    assert server.ask("POST", "/api/refresh", {})[0] == 200
    assert server.runs() == []


def test_an_account_that_loses_its_place_is_out_at_once(start_as, vault):
    server, personal = start_as("acme").login(), start_as("").login()
    server.home()
    lock = (vault / access.LOCK_PATH).read_bytes()
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8").split("[accounts.acme]")[0], encoding="utf-8")
    access.write_lock(vault, load_manifest(vault).access)
    for method, path, body in (("GET", "/api/home", None), ("POST", "/api/refresh", {}), ("POST", "/api/ping", {"page": "a"}),
                               ("POST", "/api/drafts", {"approve": ["d1"], "expected": {"d1": "x"}})):
        status, text, _ = server.ask(method, path, body)
        assert status == 403 and json.loads(text) == {"error": "This account no longer has access.", "reason": "access"}
    personal.home()
    (vault / access.LOCK_PATH).write_text("<<<<<<< ours\n", encoding="utf-8")
    assert server.ask("GET", "/api/home")[0] == 403 and personal.home()["access"]["state"] == "error"
    (vault / access.LOCK_PATH).write_bytes(lock)
    server.home()


def test_another_company_is_a_change_to_the_lock_alone(start_as, vault):
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8") + """
[accounts.zeta]
config_dir = "~/.claude-zeta"
grants = [{ zone = "professional/zeta", allow = ["read", "write", "log"] }, { zone = "shared/recipes", allow = ["read"] }]

[zones."professional/zeta"]
notes = ["01-Projects/Florist"]
""", encoding="utf-8")
    ui_world.write(vault, "01-Projects/Florist/Florist.md", ui_world.project("active", "", "- [ ] Order ribbon\n"))
    access.write_lock(vault, load_manifest(vault).access)
    server = start_as("zeta").login()
    assert server.home()["viewer"] == "zeta" and names(server) == ["Florist", "Garden"]
    assert names(start_as("acme").login()) == ["Bakery", "Garden"]


# --- drafts ---------------------------------------------------------------------------


@pytest.mark.parametrize("verb", [{"approve": ["{}"]}, {"discard": ["{}"]}, {"edits": {"{}": "Mine now"}}])
def test_a_draft_it_may_not_touch_looks_like_one_that_does_not_exist(start_as, vault, verb):
    note = draft_today(vault)
    before, server = note.read_bytes(), start_as("acme").login()
    theirs, nobodys = (send(server, **json.loads(json.dumps(verb).replace("{}", id))) for id in ("g1x", "zzz"))
    assert theirs[0] == nobodys[0] == 200 and theirs[1] == nobodys[1].replace("zzz", "g1x")
    assert json.loads(theirs[1]) == answer(gone=["g1x"]) and note.read_bytes() == before
    assert [(e["account"], e["path"], e["surface"]) for e in refusals.read(vault)] == [
        ("acme", "id g1x", "ui"), ("acme", "id zzz", "ui")]


@pytest.mark.parametrize("body", [{"approve": ["b1"]}, {"discard": ["b1"]}, {"edits": {"b1": "Planned a short menu → Sent"}}])
def test_its_own_draft_ends_as_over_mcp(start_as, vault, tmp_path, monkeypatch, body):
    draft_today(vault)
    twin = tmp_path / "twin"
    shutil.copytree(vault, twin)
    status, said = send(start_as("acme").login(), **body)
    assert status == 200 and json.loads(said)["failed"] == json.loads(said)["gone"] == []

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home/.claude-acme"))
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(twin))
    import erudition.server as mcp

    mcp = importlib.reload(mcp)
    assert "b1" in mcp.resolve_pending(**body)
    assert left_behind(vault) == left_behind(twin) and left_behind(vault)["verdicts"]


def test_a_failure_names_no_note(start_as, vault, monkeypatch):
    note = draft_today(vault)
    monkeypatch.setenv("ERUDITION_AUTO_COMMIT", "true")
    server = start_as("acme").login()
    _, said = send(server, approve=["b1"])
    assert json.loads(said) == answer(approved=["b1"], warnings=["Saved, but a step after it failed."])
    note.write_bytes(b"\xff")
    reason = "a Daily note can't be read or written"
    assert json.loads(send(server, approve=["b1"])[1]) == answer(failed=[{"id": "b1", "reason": reason}])
    ui_world.write(vault, "System/note-interface.toml", "[folders\n")
    status, said = send(server, approve=["b1"])
    assert status == 500 and "note-interface" not in said and json.loads(said)["error"].startswith("Something went wrong.")
    rules = [entry["rule"] for entry in refusals.read(vault)]
    assert any("auto-commit skipped" in rule for rule in rules) and any("note-interface" in rule for rule in rules)


# --- the two processes ------------------------------------------------------------------


@pytest.mark.parametrize("body", [{}, {"account": ""}, {"account": 3}])
def test_a_link_is_for_a_named_account(start_as, vault, body):
    server = start_as("").ready()
    status, text, _ = server.ask("POST", "/control/login-link", body, X_Erudition_Control=state(vault)["control"])
    assert status == 400 and "link" not in json.loads(text)


@pytest.mark.parametrize("named, taken", [("acme", True), ("personal", False), (None, False)])
def test_a_link_for_another_account_is_not_taken(vault, monkeypatch, named, taken):
    """Stands in for a running server that answers a link for `named`."""
    path = vault / ".erudition/ui.json"
    path.write_text(json.dumps({"port": 4000, "control": "c", "version": erudition.__version__, "protocol": ui.PROTOCOL}),
                    encoding="utf-8")
    link = "http://127.0.0.1:4000/#login=x"
    monkeypatch.setattr(ui, "_ask", lambda *args: {"link": link, "account": named})
    assert ui._running_link(path, ui.Limits(), "acme") == (link if taken else None)
