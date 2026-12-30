"""Every route of `erudition ui` on `page_world`, over HTTP on a real
process, for the personal account and for acme. The whole visit is
`tests/fixtures/page/<viewer>.json`; what isn't an answer's shape is below.
`page_world`'s `claude` stands in for the real one."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import threading
import time
import types
from pathlib import Path

import pytest

import erudition
import page_world
import ui_world
from erudition import logline, refusals, syncing, themes, threadpage, ui, updates
from erudition.access import LOCK_PATH, AccountView, load_lock
from erudition.config import load_config
from erudition.dailynote import Place
from erudition.manifest import DEFAULT_MANIFEST_PATH
from page_world import git
from test_ui_server import Ui, start  # noqa: F401  (fixture)

FIXTURES = Path(__file__).parent / "fixtures" / "page"
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d")
BAKERY, GARDEN = "01-Projects/Bakery/Bakery.md", "01-Projects/Garden/Garden.md"


@pytest.fixture
def vault(tmp_path, monkeypatch):
    vault = page_world.build(tmp_path, monkeypatch)
    monkeypatch.setenv("UI_WORLD_CLOCK", "1")
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).parent))
    return vault


@pytest.fixture
def visit(start, vault, tmp_path, monkeypatch):  # noqa: F811
    """Log in as an account; "" is personal. Later visits use the first one's server."""
    def _visit(account: str = "", thread: str | None = None, **limits: float) -> Ui:
        with monkeypatch.context() as env:
            if account:
                env.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / f"home/.claude-{account}"))
            server = start(**limits).login()
        if thread:
            log_in(server, vault, account or "personal", thread)
        return server

    return _visit


def control(vault: Path, action: str, **body: object) -> dict:
    state = json.loads((vault / ".erudition/ui.json").read_text(encoding="utf-8"))
    answer = ui._ask(state, action, 10, body)
    assert answer is not None
    return answer


def log_in(server: Ui, vault: Path, account: str, thread: str) -> tuple[int, str]:
    """Use a thread's link, as the tab that T3 Code opens does."""
    link = control(vault, "login-link", account=account, thread=thread)["link"]
    status, text, _ = server.ask("POST", "/api/login", {"token": link.split("#login=")[1]}, X_Erudition_Key=None)
    server.key = json.loads(text).get("key", "")
    return status, text


def post(server: Ui, path: str, body: object) -> tuple[int, dict]:
    status, text, _ = server.ask("POST", path, body)
    return status, json.loads(text)


def synced(server: Ui) -> dict:
    """The document once no sync runs."""
    for _ in range(600):
        document = server.home()
        if document["sync"] is None or document["sync"]["state"] != "syncing":
            return document
        time.sleep(0.05)
    raise AssertionError("the sync never ended")


def settled(server: Ui) -> None:
    """Until the background refresh has T3 Code's word on every listed
    thread, so the answers don't race it."""
    for _ in range(600):
        rows = json.loads(server.ask("POST", "/api/active", {})[1])["threads"]
        if rows and all(row["waiting_known"] for row in rows):
            return
        time.sleep(0.05)
    raise AssertionError("T3 Code's word never came")


def plain(answer: object, vault: Path) -> object:
    """An answer with what differs between runs replaced by its name."""
    places = {str(vault): "<vault>", str(vault.parent / "code"): "<code>"}

    def put(value: object, key: str = "") -> object:
        if isinstance(value, dict):
            return {name: put(kept, name) for name, kept in value.items()}
        if isinstance(value, list):
            return [put(kept, key) for kept in value]
        if not isinstance(value, str):
            return value
        for place, name in places.items():
            if value.startswith(place):
                return name + value[len(place):].replace("\\", "/")
        if key == "key" and len(value) == 43:
            return "<key>"
        if key == "plan" and len(value) == 22:
            return "<plan>"
        if key in ("at", "generated_at", "deleted") and TIME.fullmatch(value):
            return "<time>"
        if key in ("access_mark", "machines_mark") and re.fullmatch(r"[0-9a-f]{16}", value):
            return "<mark>"
        if key == "rights" and re.fullmatch(r"[0-9a-f]{32}", value):
            return "<rights>"
        return "<version>" if key in ("erudition", "installed", "version") and value == erudition.__version__ else value

    return put(answer)


@pytest.mark.parametrize("viewer, thread", [("personal", "thread-garden"), ("acme", "thread-bakery")])
def test_every_route_answers_as_written(visit, vault, viewer, thread):
    """`PAGE_FIXTURES=write` writes the answers down, to be read and then
    committed when a shape changes on purpose."""
    target = FIXTURES / f"{viewer}.json"
    steps = json.loads(target.read_text(encoding="utf-8"))
    server = visit("" if viewer == "personal" else viewer, sync_join=0.1, split_after=3600)
    told = []
    for step in steps:
        method, path = step["route"].split(" ")
        synced(server)
        if path == "/api/login":
            status, text = log_in(server, vault, viewer, thread)
        else:
            status, text, _ = server.ask(method, path, step.get("request") if method == "POST" else None)
        told.append({**step, "status": status, "answer": plain(json.loads(text), vault)})
        if path in ("/api/login", "/api/sync"):
            synced(server)
        if path == "/api/login":
            settled(server)
    if os.environ.get("PAGE_FIXTURES") == "write":
        target.write_text(json.dumps(told, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return
    for step, got in zip(steps, told, strict=True):
        assert got == step


def test_the_0_17_threads_route_is_gone(visit):
    """Home lists `/api/active`; nothing reads 0.17's recent sessions."""
    assert post(visit(""), "/api/threads", {})[0] == 404


def test_an_image_is_served_to_run_nothing(visit, vault):
    server = visit("acme")
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=20)
    connection.request("GET", "/api/image?path=01-Projects%2FBakery%2Foven.png", headers={"X-Erudition-Key": server.key})
    answer = connection.getresponse()
    assert (answer.status, answer.read()) == (200, page_world.PIXEL)
    assert answer.getheader("Content-Type") == "image/png"
    assert answer.headers.get_all("Content-Security-Policy") == ["sandbox; default-src 'none'; style-src 'unsafe-inline'"]
    connection.close()
    (vault / "01-Projects/Garden/plan.png").write_bytes(page_world.PIXEL)
    hidden, missing = (server.ask("GET", f"/api/image?path=01-Projects/Garden/{name}.png")[:2] for name in ("plan", "nope"))
    assert hidden == missing and hidden[0] == 404


HALF = "cut \ud83d"
"""Half an emoji: JSON carries it, UTF-8 can't."""


def test_half_a_character_in_a_transcript_breaks_no_answer(visit, vault):
    """In its title, a note's path, the words of a change and a Log line."""
    server = visit(thread="thread-garden")
    bound = threadpage.lookup(vault, "thread-garden")
    assert bound
    log = page_world.Transcript(page_world.GARDEN, vault.parent / "code/Garden")
    log.tool("mcp__my-notes__read_note", {"path": f"01-Projects/Garden/{HALF}.md"}, HALF, 20_000)
    log.tool("Edit", {"file_path": str(vault / "01-Projects/Garden/Beds.md"), "old_string": HALF, "new_string": HALF}, "ok", 30_000)
    log.tool("mcp__my-notes__append_log_line", {"project": "Garden", "what": HALF, "outcome": HALF}, "Logged to …", 50_000)
    log.title(HALF)
    with bound.transcript.open("a", encoding="utf-8", newline="\n") as file:
        file.write("".join(line + "\n" for line in log.lines))
    status, document = post(server, "/api/thread", {"thread": "thread-garden"})
    assert (status, document["title"], document["problems"]) == (200, "cut ?", [])
    assert "cut ?" in json.dumps(document["story"])
    status, listed = post(server, "/api/active", {})
    assert status == 200 and "cut ?" in [row["title"] for row in listed["threads"]]
    assert post(server, "/api/split", {"thread": "thread-garden"})[0] == 200


@pytest.mark.parametrize("path, body", [
    ("/api/search", {"query": HALF}), ("/api/search", {"query": "oven", "project": HALF}), ("/api/note", {"path": f"{HALF}.md"}),
    ("/api/decisions", {"path": f"{HALF}.md"}),
    ("/api/roadmap", {"path": f"{HALF}.md"}), ("/api/inputs", {"path": f"{HALF}.md"}), ("/api/load-tree", {"thread": HALF}),
    ("/api/unnamed", {"thread": HALF, "at": HALF}),
    ("/api/thread", {"thread": HALF}), ("/api/split", {"thread": HALF}), ("/api/objectives", {"path": f"{HALF}.md"}),
    ("/api/objectives", {"path": BAKERY, "request": {"do": "add", "text": HALF}}),
    ("/api/memories/change", {"id": HALF, "version": HALF, "text": HALF}), ("/api/memories/delete", {"id": HALF, "version": HALF}),
    ("/api/memories/undo", {"undo": HALF}), ("/api/ping", {"page": HALF, "thread": HALF}), ("/api/sync", {"push_access": HALF}),
    ("/api/drafts", {"approve": [HALF], "expected": {HALF: HALF}}),
    ("/api/capture", {"id": HALF, "text": "Order seeds"}), ("/api/capture", {"id": "a", "text": HALF}),
    ("/api/memory-tidy", {HALF: HALF}), ("/api/memory-keep", {"id": HALF, "keep": True}),
    ("/api/access", {HALF: HALF}), ("/api/access/plan", {"grants": [{"account": HALF, "zone": HALF, "allow": []}]}),
    ("/api/access/apply", {"plan": HALF, "offers": []})])
@pytest.mark.parametrize("account", ["", "acme"])
def test_half_a_character_in_a_request_breaks_no_answer(visit, account, path, body):
    assert post(visit(account), path, body)[0] != 500


def test_a_project_note_that_ends_in_capitals_opens_without_boxes_to_tick(visit, vault):
    server = visit("")
    note = vault / "01-Projects/Bakery/PLAN.MD"
    note.write_text((vault / BAKERY).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    status, said = post(server, "/api/note", {"path": "01-Projects/Bakery/PLAN.MD"})
    assert (status, said["path"], said["objectives"]) == (200, "01-Projects/Bakery/PLAN.MD", None)
    assert post(server, "/api/note", {"path": BAKERY})[1]["objectives"]["sections"]


def test_a_split_runs_under_the_login_of_the_threads_account(visit, vault, tmp_path):
    """The stand-in for `claude` writes down the config folder it was given."""
    told = tmp_path / "told"
    script = tmp_path / "bin/fake.py"
    script.write_text(f"import os, pathlib\npathlib.Path({str(told)!r}).write_text(os.environ.get('CLAUDE_CONFIG_DIR', 'none'))\n"
                      + script.read_text(encoding="utf-8"), encoding="utf-8")
    personal = visit()
    for thread, folder in (("thread-bakery", str(tmp_path / "home/.claude-acme")), ("thread-garden", "none")):
        assert post(personal, "/api/split", {"thread": thread})[1]["split"]
        assert told.read_text(encoding="utf-8") == folder


def test_search_names_the_projects_the_viewer_may_see(visit):
    personal, acme = visit(), visit("acme")
    for query in ("oven", ""):
        assert post(personal, "/api/search", {"query": query})[1]["projects"] == ["Bakery", "Garden"]
        assert post(acme, "/api/search", {"query": query})[1]["projects"] == ["Bakery"]


def test_home_counts_only_the_personal_accounts_own_clicks(visit):
    personal, acme = visit(), visit("acme")
    assert post(acme, "/api/count", {"what": "open"})[1] == {"ok": True}
    assert post(personal, "/api/count", {"what": "open"})[1] == {"ok": True}
    assert personal.home()["counts"] == {"open": 1, "search": 0, "obsidian": 0}


def test_a_tick_is_stamped_with_the_servers_day(visit):
    """The server's clock stands at `NOW`; `date.today()` would be the real day."""
    _, answer = post(visit(), "/api/objectives", {"path": BAKERY, "request": {"do": "tick", "line": "- [ ] Holiday menu page"}})
    assert "- [x] Holiday menu page ✅ 2026-03-10" in [item["line"] for section in answer["sections"] for item in section["items"]]


@pytest.mark.parametrize("path, body", [
    ("/api/thread", {}), ("/api/thread", {"thread": 3}), ("/api/thread", {"thread": "t" * 1025}), ("/api/split", {}),
    ("/api/unnamed", {"at": "2026-03-10T07:05:00Z"}), ("/api/unnamed", {"thread": "x"}), ("/api/unnamed", {"thread": "x", "at": 3}),
    ("/api/unnamed", {"thread": "x", "at": "2" * 65}),
    ("/api/load-tree", {}), ("/api/load-tree", {"thread": 3}), ("/api/inputs", {}), ("/api/inputs", {"path": 3}),
    ("/api/note", {"path": ["x"]}), ("/api/roadmap", {}), ("/api/roadmap", {"path": 3}), ("/api/roadmap", {"path": "01-Projects/Bakery/Oven.md"}),
    ("/api/decisions", {}), ("/api/decisions", {"path": 3}), ("/api/decisions", {"path": "01-Projects/Bakery/Oven.md"}),
    ("/api/search", {}), ("/api/search", {"query": "x", "archive": 1}),
    ("/api/objectives", {"path": BAKERY, "request": "tick"}), ("/api/memories/change", {"id": "a", "version": "b"}),
    ("/api/memories/undo", {"undo": None}), ("/api/sync", {"push_access": 1}), ("/api/settings", {}),
    ("/api/settings", {"open_in_threads": "no"}), ("/api/settings", {"accent": "blue"}), ("/api/settings", {"appearance": "sepia"}),
    ("/api/settings", {"theme": ""}), ("/api/settings", {"theme": "x", "accent": "#zzzzzz"}), ("/api/count", {"what": "steps"}), ("/api/ping", {"page": "a", "thread": 3}),
    ("/api/fold-group", {}), ("/api/fold-group", {"group": "bread"}), ("/api/fold-group", {"group": "bread", "open": 1}), ("/api/fold-group", {"open": True}),
    ("/api/fold-group", {"group": 3, "open": True}), ("/api/fold-group", {"group": "", "open": True}), ("/api/fold-group", {"group": "a b", "open": True}),
    ("/api/fold-group", {"group": "g" * 129, "open": True}),
    ("/api/capture", {"id": "a"}), ("/api/capture", {"text": "x"}), ("/api/capture", {"id": "a", "text": " \n"}),
    ("/api/capture", {"id": "a", "text": "x" * 501}), ("/api/capture", {"id": "a" * 129, "text": "x"}),
    ("/api/memory-keep", {}), ("/api/memory-keep", {"id": "a"}), ("/api/memory-keep", {"id": "a", "keep": "yes"}),
    ("/api/memory-keep", {"keep": True}), ("/api/memory-keep", {"id": 3, "keep": True}), ("/api/memory-keep", {"id": "a" * 129, "keep": True}),
    ("/api/memory-keep", {"all": True, "keep": True}), ("/api/memory-keep", {"all": 1, "keep": False}), ("/api/memory-keep", {"all": True}),
    ("/api/access/plan", {}), ("/api/access/plan", {"grants": {}}), ("/api/access/plan", {"grants": [{"account": "acme"}]}),
    ("/api/access/apply", {}), ("/api/access/apply", {"plan": 3, "offers": []}), ("/api/access/apply", {"plan": "x", "offers": [True]}),
])
def test_a_body_of_another_shape_is_refused(visit, path, body):
    status, answer = post(visit(), path, body)
    assert status == 400 and answer["error"]


# --- changes ---------------------------------------------------------------------------


def test_what_an_account_may_not_change_is_in_the_refusal_log(visit, vault):
    acme = visit("acme")
    hidden = post(acme, "/api/objectives", {"path": GARDEN, "request": {"do": "tick", "line": "- [ ] Order seeds"}})
    missing = post(acme, "/api/objectives", {"path": "01-Projects/Nope/Nope.md", "request": {"do": "tick", "line": "x"}})
    assert hidden == missing and hidden[0] == 404
    personal = threadpage.lookup(vault, "thread-garden")
    assert personal and personal.account == "personal"
    assert post(acme, "/api/memories/delete", {"id": "ac8aadfe64c50bc978fce51dc0f8e770", "version": "x"})[0] == 404
    told = [(r["account"], r["action"], r["surface"], r["path"]) for r in refusals.read(vault)]
    assert ("acme", "write", "ui", GARDEN) in told
    assert ("acme", "write", "ui", "memory ac8aadfe64c50bc978fce51dc0f8e770") in told
    assert "- [ ] Order seeds" in (vault / GARDEN).read_text(encoding="utf-8")


def test_a_step_that_fails_after_the_write_is_a_fixed_sentence_for_an_account(visit, vault):
    (vault / "System/note-interface.toml").write_text("[folders\nprivate-reason", encoding="utf-8")
    body = {"path": BAKERY, "request": {"do": "tick", "line": "- [ ] Holiday menu page"}}
    _, own = post(visit("acme"), "/api/objectives", body)
    assert own["state"] == "done" and own["warnings"] in ([], ["Saved, but a step after it failed."])
    assert "private-reason" not in json.dumps(own)


def test_a_vault_another_program_writes_to_is_busy_and_answered(visit, vault):
    server = visit()
    with logline.vault_lock(vault):
        status, answer = post(server, "/api/objectives", {"path": BAKERY, "request": {"do": "add", "text": "Late"}})
    assert (status, answer["state"]) == (200, "busy")


def test_a_page_says_that_its_vault_was_moved_and_makes_none(visit, vault):
    """It showed an empty vault, and what was typed was "done" in a new folder at the old place. Every route that
    looks into the vault says so; back at its place, the page goes on with the same login."""
    server, elsewhere = visit(), vault.with_name("elsewhere")
    vault.rename(elsewhere)
    asked = [("GET", "/api/home", None), ("GET", "/api/context-settings?thread=thread-garden", None), ("GET", "/api/image?path=a.png", None),
             ("POST", "/api/capture", {"id": "a", "text": "Buy string"}), ("POST", "/api/changes", {"have": {"home": "x"}}),
             ("POST", "/api/objectives", {"path": BAKERY, "request": {"do": "add", "text": "Late"}}), ("POST", "/api/note", {"path": BAKERY}),
             ("POST", "/api/refresh", {}), ("POST", "/api/sync", {}), ("POST", "/api/machines/state", {}), ("POST", "/api/access/state", {})]
    for method, path, body in asked:
        status, said = server.ask(method, path, body)[:2]
        assert (status, json.loads(said)["reason"]) == (503, "vault"), (path, said)
    assert post(server, "/api/bye", {})[0] != 503 and server.ask("GET", "/")[0] == 200
    status, answer = post(server, "/api/bye", {"page": "a", "thread": None, "sign_out": True})
    assert (status, answer["reason"]) == (503, "vault"), "a login whose end can't be written down comes back with the next server"
    assert not vault.exists()
    elsewhere.rename(vault)
    assert server.home()["rail"]["projects"] and post(server, "/api/capture", {"id": "a", "text": "Buy string"})[1]["state"] == "done"


def test_a_page_shows_no_other_folder_in_place_of_its_vault(visit, vault):
    """One that a program made at the old place showed as an empty vault, and what was typed went there."""
    server, elsewhere = visit(), vault.with_name("elsewhere")
    vault.rename(elsewhere)
    vault.mkdir()
    for method, path, body in (("GET", "/api/home", None), ("POST", "/api/capture", {"id": "a", "text": "Buy string"})):
        status, said = server.ask(method, path, body)[:2]
        assert (status, json.loads(said)["reason"]) == (503, "vault"), (path, said)
    assert not (vault / "00-Inbox").exists()
    vault.rename(vault.with_name("stray"))
    elsewhere.rename(vault)
    assert server.home()["rail"]["projects"]


def test_the_page_knows_its_vault_by_the_manifest_that_the_config_names(visit, vault, tmp_path):
    ui_world.write(tmp_path / "home", ".config/erudition/erudition.toml", 'manifest_path = "machines.toml"\n')
    (vault / DEFAULT_MANIFEST_PATH).rename(vault / "machines.toml")
    (vault / ".git").rename(tmp_path / "git")
    server = visit()
    assert server.home()["rail"]["projects"]
    vault.rename(vault.with_name("elsewhere"))
    vault.mkdir()
    status, said = server.ask("GET", "/api/home")[:2]
    assert (status, json.loads(said)["reason"]) == (503, "vault")


def test_a_page_whose_vault_was_moved_leaves_nothing_at_its_old_place(visit, vault):
    """A sync that runs at the move still writes how it ended; none begins later."""
    server, state = visit(sync_join=0.01), json.loads((vault / ".erudition/ui.json").read_text(encoding="utf-8"))
    synced(server)
    link = control(vault, "login-link", account="personal", thread="t-1")["link"]
    vault.rename(vault.with_name("elsewhere"))
    vault.mkdir()
    assert server.ask("POST", "/api/login", {"token": link.split("#login=")[1]}, X_Erudition_Key=None)[0] == 200
    assert ui._ask(state, "stop", 10, {}) == {"stopping": True} and server.ends() == 0
    assert [path.relative_to(vault).as_posix() for path in vault.rglob("*")] == []


def test_an_accounts_page_whose_vault_was_moved_ends_as_before(visit, vault):
    """Nobody can tell what the account may see while the approved access isn't there."""
    acme = visit("acme")
    vault.rename(vault.with_name("elsewhere"))
    for path, body in (("/api/capture", {"id": "a", "text": "Buy string"}), ("/api/note", {"path": BAKERY})):
        status, answer = post(acme, path, body)
        assert (status, answer["reason"]) == (403, "access")
    assert not vault.exists()


def test_an_objective_added_twice_by_one_id_is_there_once(visit, vault):
    """As the page asks again when no answer came."""
    server, body = visit(), {"path": BAKERY, "request": {"do": "add", "text": "Order flour"}}
    said = [server.ask("POST", "/api/objectives", body, X_Erudition_Change="11111111-1111-4111-8111-111111111111")[:2] for _ in range(2)]
    assert said[0] == said[1] and json.loads(said[0][1])["state"] == "done"
    assert (vault / BAKERY).read_text(encoding="utf-8").count("Order flour") == 1


def test_a_capture_is_written_and_synced_once(visit, vault):
    server = visit(sync_join=0.1)
    synced(server)
    before, body = commits(vault), {"id": "a", "text": "Ask about\nthe seeds"}
    assert server.home()["rail"]["capture"] is True
    status, answer = post(server, "/api/capture", body)
    assert (status, answer["state"], answer["warnings"]) == (200, "done", [])
    assert re.fullmatch(r"00-Inbox/2026-03-10 \d{4} Ask about the seeds\.md", answer["path"])
    assert (vault / answer["path"]).read_text(encoding="utf-8").endswith("\n\nAsk about the seeds\n")
    assert synced(server)["sync"]["state"] == "synced" and commits(vault) == before + 1
    last = synced(server)["sync"]
    assert post(server, "/api/capture", body)[1] == {"state": "kept", "path": answer["path"], "warnings": []}
    time.sleep(0.5)
    assert synced(server)["sync"] == last


def test_an_account_with_no_inbox_is_refused_and_logged(visit, vault):
    acme = visit("acme")
    assert acme.home()["rail"]["capture"] is False
    status, answer = post(acme, "/api/capture", {"id": "a", "text": "Order seeds"})
    assert (status, answer) == (403, {"error": "This account has no inbox to add to."})
    [told] = [entry for entry in refusals.read(vault) if entry["action"] == "write"]
    assert (told["account"], told["surface"], told["path"]) == ("acme", "ui", "00-Inbox")
    assert not (vault / "00-Inbox").exists() and "Order seeds" not in json.dumps(told)


def test_a_capture_waits_for_no_vault_another_program_writes_to(visit, vault):
    server = visit()
    with logline.vault_lock(vault):
        assert post(server, "/api/capture", {"id": "a", "text": "Late"}) == \
            (503, {"error": "Another program is writing to the vault. Try again."})
    assert post(server, "/api/capture", {"id": "a", "text": "Late"})[1]["state"] == "done"


# --- sync --------------------------------------------------------------------------------


def commits(vault: Path, ref: str = "origin/main") -> int:
    return int(git(vault, "rev-list", "--count", ref))


def test_two_quick_changes_are_one_sync(visit, vault):
    server = visit(sync_join=1.5)
    synced(server)
    before = commits(vault)
    for text in ("Ask the baker", "Buy flour"):
        assert post(server, "/api/objectives", {"path": BAKERY, "request": {"do": "add", "text": text}})[1]["state"] == "done"
        time.sleep(0.5)
    assert synced(server)["sync"]["state"] == "synced"
    assert commits(vault) == before + 1 and "Buy flour" in git(vault, "show", f"origin/main:{BAKERY}")


def test_changed_access_files_wait_for_the_personal_page(visit, vault):
    personal, acme = visit(sync_join=0.1), visit("acme")
    synced(personal)
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n# a change\n", encoding="utf-8")
    before = commits(vault)

    post(acme, "/api/objectives", {"path": BAKERY, "request": {"do": "add", "text": "Ask the baker"}})
    held = synced(personal)["sync"]
    assert (held["state"], held["files"], bool(held["version"])) == ("held", ["System/machines.toml"], True)
    assert synced(acme)["sync"] == {"state": "failed", "at": held["at"]}
    assert post(acme, "/api/sync", {"push_access": held["version"]})[0] == 403
    assert post(personal, "/api/sync", {"push_access": "another"})[0] == 200
    assert synced(personal)["sync"]["state"] == "held" and commits(vault) == before
    post(personal, "/api/objectives", {"path": BAKERY, "request": {"do": "add", "text": "Buy flour"}})
    post(personal, "/api/sync", {})
    assert synced(personal)["sync"]["state"] == "held" and commits(vault) == before

    post(personal, "/api/sync", {"push_access": held["version"]})
    assert synced(personal)["sync"]["state"] == "synced" and commits(vault) > before


def test_an_approval_on_the_page_goes_out_by_itself(visit, vault):
    """The owner saw what it writes, so nobody is asked again to push it."""
    personal = visit(sync_join=0.1)
    synced(personal)
    before = commits(vault)
    plan = post(personal, "/api/access/plan", {"grants": [{"account": "acme", "zone": "professional/acme", "allow": ["read"]}]})
    status, said = post(personal, "/api/access/apply", {"plan": plan[1]["plan"], "offers": []})
    assert (status, said["approved"]) == (200, True)
    assert synced(personal)["sync"]["state"] == "synced" and commits(vault) > before
    for rel in (DEFAULT_MANIFEST_PATH, LOCK_PATH):
        assert git(vault, "show", f"origin/main:{Path(rel).as_posix()}") == (vault / rel).read_text(encoding="utf-8")


@pytest.mark.parametrize("changed_since", [False, True])
def test_only_the_bytes_an_approval_wrote_go_out_with_it(vault, monkeypatch, changed_since):
    """Another program's change right after the approval waits for the owner's
    yes. A stand-in notes what the sync is asked."""
    config = load_config(in_cwd=False)
    server = ui.Server(config, ui.Limits(), ("true",), (0,), False, "personal")
    asked = []
    monkeypatch.setattr(server, "syncer", types.SimpleNamespace(ask=lambda version, at_once: asked.append((version, at_once))))
    try:
        plan = server.access_desk.plan("tab", {"grants": [{"account": "acme", "zone": "professional/acme", "allow": ["read"]}]})
        send = server.access_desk.applied
        manifest = vault / DEFAULT_MANIFEST_PATH

        def meanwhile(written):
            if changed_since:
                manifest.write_text(manifest.read_text(encoding="utf-8") + "\n# another program's\n", encoding="utf-8")
            send(written)

        server.access_desk.applied = meanwhile
        server.access_desk.apply("tab", {"plan": plan["plan"], "offers": []})
        shown = syncing._access_change(config, None)
        assert shown is not None and shown.version and asked == [(None if changed_since else shown.version, True)]
    finally:
        server.server_close()


def test_a_change_made_as_the_server_ends_still_goes_out(visit, vault):
    server = visit(sync_join=30, bye=0.2)
    post(server, "/api/ping", {"page": "a"})
    post(server, "/api/objectives", {"path": BAKERY, "request": {"do": "add", "text": "Last words"}})
    post(server, "/api/bye", {"page": "a"})
    assert server.ends() == 0
    assert "Last words" in git(vault, "show", f"origin/main:{BAKERY}")


@pytest.mark.parametrize("account", [None, "acme"])
def test_a_sync_that_ends_while_its_result_is_read_isnt_told_by_the_one_before_it(monkeypatch, vault, account):
    """The page would show the older result as the latest, and stop asking."""
    config, may_end, read = load_config(in_cwd=False), threading.Event(), syncing.last
    syncer = ui.Syncer(config, ui.Limits(sync_join=0.01), Place(vault, config.manifest_path))
    view = AccountView(account, load_lock(vault), vault) if account else None

    def ends_with(state):
        return syncing._keep(vault, syncing.SyncResult(state, [], [], "2026-03-14T09:00:00Z", ""))

    def sync(config, *, push_access=None):
        assert may_end.wait(20)
        return ends_with("held")

    def last(vault):
        found = read(vault)
        may_end.set()
        syncer.finish(20)
        return found

    ends_with("synced")
    monkeypatch.setattr(syncing, "sync", sync)
    monkeypatch.setattr(syncing, "last", last)
    syncer.ask()
    assert syncer.document(view)["state"] == "syncing"
    assert syncer.document(view)["state"] == ("failed" if account else "held")


@pytest.mark.parametrize("account", [None, "acme"])
def test_a_sync_that_starts_while_the_last_result_is_read_is_told(monkeypatch, vault, account):
    """Another tab's change starts it. The page asks again soon only while
    it is told that a sync runs."""
    may_end, read = threading.Event(), syncing.last
    syncer = ui.Syncer(load_config(in_cwd=False), ui.Limits(sync_join=0.01), Place(vault, DEFAULT_MANIFEST_PATH))
    view = AccountView(account, load_lock(vault), vault) if account else None

    def sync(config, *, push_access=None):
        assert may_end.wait(20)
        return syncing.SyncResult("synced", [], [], "2026-03-14T09:00:00Z", "")

    def last(vault):
        found = read(vault)
        syncer.ask()
        return found

    syncing._keep(vault, syncing.SyncResult("synced", [], [], "2026-03-14T08:00:00Z", ""))
    monkeypatch.setattr(syncing, "sync", sync)
    monkeypatch.setattr(syncing, "last", last)
    said = syncer.document(view)
    may_end.set()
    syncer.finish(20)
    assert said["state"] == "syncing"


def test_a_sync_kept_waiting_by_another_program_is_asked_for_again(monkeypatch, vault):
    asked, answers = [], [syncing.SyncResult("failed", [syncing.BUSY], [], "", ""), syncing.SyncResult("synced", [], [], "", "")]

    def sync(config, *, push_access=None):
        asked.append(push_access)
        return answers.pop(0)

    monkeypatch.setattr(syncing, "sync", sync)
    syncer = ui.Syncer(load_config(in_cwd=False), ui.Limits(sync_join=0.01), Place(vault, DEFAULT_MANIFEST_PATH))
    syncer.ask("the version the user saw", at_once=True)
    syncer.finish(5)
    assert asked == ["the version the user saw"] * 2 and syncer.worker is None


def test_a_vault_without_git_sync_says_nothing_to_an_account(visit, vault):
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8").replace("enabled = true", "enabled = false"), encoding="utf-8")
    assert synced(visit())["sync"]["state"] == "off" and synced(visit("acme"))["sync"] is None


# --- whose tab, and how long a link lasts ---------------------------------------------------


def test_a_work_session_in_a_thread_ends_the_personal_tab_there(visit, vault):
    personal, elsewhere = visit(thread="thread-garden"), visit(thread="thread-other")
    home, work = visit(), visit("acme", thread="thread-garden")
    waiting = control(vault, "login-link", account="personal", thread="thread-garden")["link"].split("#login=")[1]
    control(vault, "bind", account="acme", thread="thread-garden")

    status, text, _ = personal.ask("GET", "/api/home")
    assert status == 403 and json.loads(text)["reason"] == "login"
    assert personal.ask("POST", "/api/login", {"token": waiting}, X_Erudition_Key=None)[0] == 403
    for server in (elsewhere, home, work):
        server.home()


@pytest.mark.parametrize("closes_a_tab", [False, True])
def test_a_threads_link_outlives_the_wait_for_a_page_and_a_closed_tab(closes_a_tab):
    """The server's process ends when `wait` does. The link is good for the
    900 s it has by default, the rest for a tenth of a second."""
    session = ui.Session(ui.Limits(no_page=0.1, bye=0.1, idle=0.1, tick=0.02))
    token = session.new_token("personal", "thread-garden")
    if closes_a_tab:
        session.seen("a", ui.Login("personal"))
        session.closed("a")
    ending = threading.Thread(target=session.wait, daemon=True)
    ending.start()
    ending.join(0.5)
    assert ending.is_alive()
    _, login = session.log_in(token)
    assert login == ui.Login("personal", "thread-garden")
    ending.join(20)
    assert not ending.is_alive()


def test_a_threads_link_runs_out_and_the_server_with_it():
    """By the clock that a login ends by: on Windows two clocks can be 16 ms apart."""
    begun = time.time()
    session = ui.Session(ui.Limits(no_page=0.1, thread_login=0.6, tick=0.02))
    token = session.new_token("personal", "thread-garden")
    ending = threading.Thread(target=session.wait, daemon=True)
    ending.start()
    ending.join(20)
    assert not ending.is_alive() and time.time() >= begun + 0.6
    assert session.log_in(token) is None


def test_a_page_is_open_for_its_thread_until_it_closes_or_falls_silent(visit, vault):
    def is_open(account: str = "acme", thread: str = "thread-bakery") -> bool:
        return control(vault, "thread-open", account=account, thread=thread)["open"]

    server = visit("acme", page_silent=3)
    assert not is_open()
    post(server, "/api/ping", {"page": "a", "thread": "thread-bakery"})
    assert is_open() and not is_open("personal") and not is_open(thread="thread-garden")
    time.sleep(3.2)
    assert not is_open()
    post(server, "/api/ping", {"page": "a", "thread": "thread-bakery"})
    post(server, "/api/bye", {"page": "a", "thread": "thread-bakery"})
    assert not is_open()
    personal = visit()
    post(personal, "/api/ping", {"page": "b", "thread": "thread-bakery"})
    assert is_open("personal") and not is_open("acme")
    control(vault, "bind", account="acme", thread="thread-bakery")
    assert not is_open("personal")


def test_the_first_login_from_a_threads_link_marks_it_opened(visit, vault):
    server = visit()
    assert not threadpage.was_opened(vault, "thread-garden")
    log_in(server, vault, "personal", "thread-garden")
    assert threadpage.was_opened(vault, "thread-garden")


# --- the look --------------------------------------------------------------------------


def _theme_files(vault):
    folder = vault / themes.FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Mine.json").write_text('{"name": "Mine", "canvas": "#f5f4f0", "accent": "#aa3355"}', encoding="utf-8")


def test_the_look_follows_the_saved_settings(visit, vault):
    _theme_files(vault)
    personal = visit()
    status, answer = post(personal, "/api/look", {})
    assert status == 200 and answer["look"]["theme"] == themes.DEFAULT
    assert "vault/Mine" in [t["id"] for t in answer["look"]["themes"]]
    status, answer = post(personal, "/api/settings", {"theme": "vault/Mine", "appearance": "dark", "accent": "#13837a"})
    assert status == 200 and answer["settings"]["appearance"] == "dark"
    assert answer["look"]["theme"] == "vault/Mine"
    assert answer["look"]["palettes"]["dark"] == post(personal, "/api/look", {})[1]["look"]["palettes"]["dark"]
    assert answer["look"]["palettes"]["light"]["accent"] != post(visit(), "/api/settings", {"accent": ""})[1]["look"]["palettes"]["light"]["accent"]


def test_the_look_names_a_kept_vault_theme_whose_file_is_gone(visit, vault):
    """Any tab can say which file went, not only the one that chose it."""
    _theme_files(vault)
    personal = visit()
    assert post(personal, "/api/settings", {"theme": "vault/Mine"})[1]["look"]["missing"] is None
    (vault / themes.FOLDER / "Mine.json").unlink()
    status, answer = post(visit(), "/api/look", {})
    assert status == 200 and answer["look"]["theme"] == themes.DEFAULT and answer["look"]["missing"] == "vault/Mine"
    threadpage.save_settings(vault, "personal", {"theme": "slate"})
    assert post(personal, "/api/look", {})[1]["look"]["missing"] is None


def test_an_account_never_gets_a_theme_it_may_not_read(visit, vault):
    _theme_files(vault)
    acme = visit("acme")
    assert post(acme, "/api/settings", {"theme": "vault/Mine"}) == post(acme, "/api/settings", {"theme": "vault/Nope"})
    assert post(acme, "/api/settings", {"theme": "vault/Mine"})[0] == 400
    threadpage.save_settings(vault, "acme", {"theme": "vault/Mine"})
    status, answer = post(acme, "/api/look", {})
    assert status == 200 and answer["look"]["theme"] == answer["settings"]["theme"] == themes.DEFAULT
    assert "Mine" not in json.dumps(answer) and "System/" not in json.dumps(answer)
    (vault / themes.FOLDER / "Mine.json").unlink()
    assert post(acme, "/api/look", {}) == (status, answer)


# --- declared inputs (v20/05) ----------------------------------------------------------


def inputs_read(server: Ui) -> dict:
    """What `/api/inputs` says of the Bakery once every session was read."""
    for _ in range(200):
        status, answer = post(server, "/api/inputs", {"path": BAKERY})
        assert status == 200, answer
        if answer["inputs"]["state"] == "ready":
            return answer["inputs"]
    raise AssertionError("never ready")


def test_the_inputs_are_what_each_viewer_may_see(visit, vault):
    """acme has one session of its own there, and reads the same repo."""
    page_world.declare_inputs(vault)

    def told(sessions: int, version: int, oven: int, plan: int) -> list[dict]:
        def target(said: str, kind: str, read: int, **more: object) -> dict:
            return {"said": said, "kind": kind, "read": read, "by_subagent": 0, **more}

        return [
            {"label": "always", "why": "how it bakes", "matched": sessions, "targets": [
                target("[[Oven|the oven]]", "note", oven, path="01-Projects/Bakery/Oven.md", tokens=22)]},
            {"label": "when planning, version", "why": "", "matched": version, "targets": [
                target("`specs/vN/plan.md`", "repo", plan, tokens=23), target("`specs/board.md`", "repo", 0, tokens=137),
                target("`WHY.md`", "repo", 0, tokens=6000), *([target("[[Nowhere]]", "note", 0, missing=True)] if sessions > 1 else [])]},
            {"label": "when frost", "why": "", "matched": 0, "targets": [target("`README.md`", "repo", 0, missing=True)]}]

    mine, theirs = visit(), visit("acme")
    frame = {"state": "ready", "days": 30, "repo": "here", "more": 0}
    assert inputs_read(mine) == {**frame, "done": 5, "of": 5, "sessions": 5, "inputs": told(5, 3, 1, 2),
                                 "undeclared": [{"name": "docs/ovens.md", "sessions": 4, "tokens": 1500}]}
    assert inputs_read(theirs) == {**frame, "done": 1, "of": 1, "sessions": 1, "inputs": told(1, 0, 1, 0), "undeclared": []}
    assert post(theirs, "/api/inputs", {"path": GARDEN}) == post(theirs, "/api/inputs", {"path": "01-Projects/Nope/Nope.md"})
    assert post(theirs, "/api/inputs", {"path": GARDEN})[0] == 404 and post(mine, "/api/inputs", {"path": GARDEN}) == (200, {"inputs": None})
    assert post(theirs, "/api/inputs", {"path": "01-Projects/Bakery/Oven.md"})[0] == 400


# --- memories to tidy (v21/15) ---------------------------------------------------------


def test_memories_to_tidy_are_each_viewers_own(visit, vault):
    """The answer to a Keep is the one to the question after it, and an id
    that is another account's is one that isn't there."""
    words = " ".join(f"word{n}" for n in range(30))
    for account, project in (("", "-code-garden"), ("", "-code-attic"), ("-acme", "-code-shop")):
        ui_world.write(vault.parent, f"home/.claude{account}/projects/{project}/memory/frost.md", f"{words}\n")
    mine, theirs = visit(), visit("acme")
    listed = {memory["id"]: memory["account"] for memory in post(mine, "/api/memories", {})[1]["memories"] if memory["title"] == "frost"}
    status, told = post(mine, "/api/memory-tidy", {})
    assert (status, told["state"], [set(group) for group in told["same"]]) == (200, "ready", [set(listed)])
    assert post(theirs, "/api/memory-tidy", {})[1]["same"] == []
    group = hashlib.sha256("".join(sorted(listed)).encode()).hexdigest()[:16]
    for id in (group, *listed, "0" * 32):
        if listed.get(id) != "acme":
            assert post(theirs, "/api/memory-keep", {"id": id, "keep": True}) == (404, {"error": "There is no such memory."})
    kept = post(mine, "/api/memory-keep", {"id": group, "keep": True})
    assert kept == (200, {**told, "same": [], "kept": 1}) == post(mine, "/api/memory-tidy", {})
    assert post(theirs, "/api/memory-tidy", {})[1]["kept"] == 0
    assert post(mine, "/api/memory-keep", {"all": True, "keep": False}) == (200, told)


@pytest.mark.parametrize("asked", [{"all": True, "keep": False}, {"id": "0" * 32, "keep": True}])
def test_a_keep_while_another_is_written_is_busy_and_answered(visit, vault, monkeypatch, asked):
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.05)
    server = visit()
    with logline.file_lock(vault / ".erudition/memory-keep-personal.lock"):
        status, answer = post(server, "/api/memory-keep", asked)
    assert status == 503 and "Try again" in answer["error"]


def test_an_upgrade_that_began_is_said_though_its_row_cant_be_told(vault, monkeypatch):
    """The page asks for the row again with the Home document."""
    begun = []
    monkeypatch.setattr(updates, "begin", lambda *args: begun.append(args[2]))
    monkeypatch.setattr(updates, "row", lambda *args: (_ for _ in ()).throw(PermissionError(13, "in use", "state.json")))
    server = ui.Server(load_config(in_cwd=False), ui.Limits(), ("true",), started_as="personal")
    try:
        assert server.upgrade({"to": "9.9.9"}, None) == {"update": None} and begun == ["9.9.9"]
    finally:
        server.server_close()


# --- what a summary doesn't name (v21/13) --------------------------------------------------


def test_the_route_answers_what_a_compactions_summary_does_not_name(visit, vault):
    """And nothing to an account whose thread it isn't, not even of a note
    that account may read."""
    bound = threadpage.lookup(vault, "thread-garden")
    assert bound
    log = page_world.Transcript(page_world.GARDEN, vault.parent / "code/Garden")
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Garden/Beds.md"}, "x" * 400, 20_000)
    log.tool("Read", {"file_path": str(vault.parent / "code/Garden/beds.py")}, "x" * 40, 30_000)
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Bakery/Oven.md"}, "x" * 20, 35_000)
    log.compaction(167_000, 12_000)
    log.add("user", isCompactSummary=True, message={"role": "user", "content": "Nothing is named."})
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Garden/Beds.md"}, "x", 40_000)
    log.save(bound.config_dir)
    server = visit(thread="thread-garden")
    _, document = post(server, "/api/thread", {"thread": "thread-garden"})
    [compacted] = [event for event in document["story"]["events"] if event["kind"] == "compacted"]
    assert compacted["unnamed"] == 3
    assert post(server, "/api/unnamed", {"thread": "thread-garden", "at": compacted["at"]}) == (200, {"items": [
        {"path": "01-Projects/Garden/Beds.md", "tokens": 100, "times": 1, "again": True},
        {"path": str(vault.parent / "code/Garden/beds.py"), "folder": "Garden", "tokens": 10, "times": 1, "again": False},
        {"path": "01-Projects/Bakery/Oven.md", "tokens": 5, "times": 1, "again": False}], "more": 0})
    assert post(visit("acme"), "/api/unnamed", {"thread": "thread-garden", "at": compacted["at"]}) == (200, {"items": [], "more": 0})
