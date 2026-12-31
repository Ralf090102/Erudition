"""Approving, editing and discarding drafts through the server (v13/07). The
page's own part (undo, the bar, what comes back) is in scripts/ui_check.py."""

from __future__ import annotations

import json
import shutil
import threading
import time
from pathlib import Path

import pytest

import ui_world
from erudition import dailynote, home, logline, pending, state, verdicts
from erudition.git_utils import run_git
from erudition.interface import load_interface
from erudition.manifest import load_manifest
from test_ui_server import Ui, start, vault  # noqa: F401  (fixtures)

D1 = ui_world.DRAFTS["2026-03-05"].strip()
D2 = ui_world.DRAFTS["2026-03-10"].strip()
LINES = {"d1": D1, "d2": D2}


@pytest.fixture
def server(start, monkeypatch):
    monkeypatch.setenv("UI_WORLD_CLOCK", "1")
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).parent))
    return start().login()


def send(server: Ui, **body) -> tuple[int, dict]:
    ids = [*body.get("approve", []), *body.get("discard", []), *body.get("edits", {})]
    body.setdefault("expected", {id: LINES[id] for id in ids if id in LINES})
    status, text, _ = server.ask("POST", "/api/drafts", body)
    return status, json.loads(text)


def answer(**filled) -> dict:
    return {"approved": [], "discarded": [], "changed": [], "gone": [], "failed": [], "warnings": [], **filled}


def left_behind(vault: Path) -> dict:
    """Everything a review changes, times aside."""
    records, broken = verdicts.read(vault)
    return {
        "dailies": {p.name: p.read_bytes() for p in (vault / "Daily").iterdir()},
        "verdicts": [(r.id, r.project, r.draft, r.final, r.verdict, r.date) for r in records], "broken": broken,
        "state": {id: entry["status"] for id, entry in state.load(vault)["sessions"].items()}}


@pytest.mark.parametrize("body, said", [
    ({"approve": ["d2"]}, {"approved": ["d2"]}),
    ({"discard": ["d1"]}, {"discarded": ["d1"]}),
    ({"approve": ["d2", "d1"]}, {"approved": ["d1", "d2"]}),
    ({"edits": {"d1": "Planned the spring menu → Two\nquestions ^x"}}, {"approved": ["d1"]}),
    ({"edits": {"d2": "Labelled them"}, "discard": ["d1"]}, {"approved": ["d2"], "discarded": ["d1"]}),
])
def test_the_page_leaves_what_resolve_pending_leaves(server, vault, tmp_path, body, said):
    twin = tmp_path / "twin"
    shutil.copytree(vault, twin)

    assert send(server, **body) == (200, answer(**said))

    interface = load_interface(twin, load_manifest(twin))
    pending.resolve_pending(twin, interface, body.get("approve", []), body.get("discard", []), body.get("edits"),
                            today=ui_world.NOW.date())
    assert left_behind(vault) == left_behind(twin)
    assert left_behind(vault)["verdicts"]


def test_an_edit_of_an_accounts_draft_keeps_its_tag(server, vault):
    send(server, edits={"d1": "Planned the spring menu → Two questions ^x"})
    text = (vault / "Daily/2026-03-05.md").read_text(encoding="utf-8")
    assert "- [[Bakery]] Planned the spring menu → Two questions x (auto:session, acme) ^d1" in text.splitlines()


def test_a_changed_draft_and_one_resolved_elsewhere(server, vault):
    path = vault / "Daily/2026-03-10.md"
    path.write_text(path.read_text(encoding="utf-8").replace("41 photos", "42 photos"), encoding="utf-8")
    interface = load_interface(vault, load_manifest(vault))
    pending.resolve_pending(vault, interface, ["d1"], today=ui_world.NOW.date())
    before = left_behind(vault)

    assert send(server, approve=["d1", "d2"]) == (200, answer(changed=["d2"], gone=["d1"]))
    assert left_behind(vault) == before


@pytest.mark.parametrize("body", [
    {"approve": ["all"], "expected": {"all": "x"}},
    {"approve": ["d1"], "expected": {}},
    {"edits": {"d1": " → done"}},
    {"edits": {"d1": "[[Garden]] Planned"}},
    {"approve": ["d1"], "discard": ["d1"]},
    {"approve": "d1"},
    {"edits": {"d1": 3}},
    {},
])
def test_a_request_the_page_never_makes_changes_nothing(server, vault, body):
    before = left_behind(vault)
    status, said = send(server, **body)
    assert status == 400 and "error" in said and left_behind(vault) == before


def test_an_unreadable_daily_is_a_failure_not_gone(server, vault):
    (vault / "Daily/2026-03-05.md").write_bytes(b"\xff\xfe")
    _, said = send(server, approve=["d1"])
    assert said["gone"] == [] and [f["id"] for f in said["failed"]] == ["d1"]
    assert "2026-03-05" in said["failed"][0]["reason"]


def test_a_busy_vault_gives_the_draft_back(server, vault):
    before = left_behind(vault)
    with logline.vault_lock(vault):
        _, said = send(server, approve=["d1"])
    assert said["failed"] == [{"id": "d1", "reason": "another program is writing to the vault; try again"}]
    assert left_behind(vault) == before


@pytest.mark.parametrize("auto_commit, commits", [("true", 2), ("false", 1)])
def test_auto_commit_commits_the_daily(start, vault, monkeypatch, auto_commit, commits):
    for args in (("init", "-q"), ("config", "user.name", "t"), ("config", "user.email", "t@example.com"), ("add", "-A"),
                 ("commit", "-qm", "init")):
        assert run_git(vault, *args).returncode == 0
    monkeypatch.setenv("ERUDITION_AUTO_COMMIT", auto_commit)
    monkeypatch.setenv("UI_WORLD_CLOCK", "1")
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).parent))
    _, said = send(start().login(), approve=["d1"])
    log = run_git(vault, "log", "--format=%s").stdout.splitlines()
    assert said["warnings"] == [] and len(log) == commits
    if commits == 2:
        assert log[0] == "erudition: review Daily/2026-03-05.md"


@pytest.mark.parametrize("ending", ["bye", "stop"])
def test_a_write_that_waits_for_the_vault_outlives_the_page(start, vault, monkeypatch, ending):
    """The tab closes (or the server is told to stop, as Ctrl-C does) while
    the approve still waits for another writer."""
    monkeypatch.setenv("UI_WORLD_CLOCK", "1")
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).parent))
    server = start(bye=0.2).login()
    server.ask("POST", "/api/ping", {"page": "a"})
    said: list[tuple[int, dict]] = []
    sending = threading.Thread(target=lambda: said.append(send(server, approve=["d1"])))
    with logline.vault_lock(vault):
        sending.start()
        time.sleep(0.5)
        if ending == "bye":
            server.ask("POST", "/api/bye", {"page": "a"})
        else:
            control = json.loads((vault / ".erudition/ui.json").read_text(encoding="utf-8"))["control"]
            server.ask("POST", "/control/stop", {}, X_Erudition_Control=control)
        time.sleep(2)
        assert server.process.poll() is None
    sending.join(20)
    assert said == [(200, answer(approved=["d1"]))] and server.ends() == 0
    text, _ = dailynote.read(vault / "Daily/2026-03-05.md")
    assert D1 in text.partition("## Log (pending)")[0] and D1 not in text.partition("## Log (pending)")[2]
    assert home.DRAFT_DAYS == 60
