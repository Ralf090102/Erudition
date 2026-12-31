"""`erudition ui` for an account that isn't personal (v14/03), over HTTP on
real processes. `ui_world` approves one such account, acme, which may use
the Bakery project. What its page holds is checked in tests/test_home.py and,
with a marker in every place it must not show, in tests/test_canary_v6.py."""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import hmac
import http.client
import importlib
import json
import os
import re
import shutil
import socket
import ssl
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import erudition
import ui_world
from erudition import access, doctor, door, refusals, threadpage, ui
from erudition.manifest import DEFAULT_MANIFEST_PATH, load_manifest
from test_ui_drafts import answer, left_behind
from test_ui_server import (  # noqa: F401  (fixtures)
    OWN_PORTS,
    Client,
    OpenDoor,
    Taken,
    Ui,
    _own_doors,
    open_door,
    quits,
    released,
    result_from,
    start,
    state,
    vault,
)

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


def test_two_accounts_share_a_server_and_see_their_own(start_as, vault):
    """The other way round the owner's page takes over (tests/test_accesspage.py)."""
    personal = start_as("").login()
    acme = start_as("acme").login()
    assert acme.ends() == 0 and acme.port == personal.port
    assert names(personal) == ["Bakery", "Garden"] and names(acme) == ["Bakery"]
    assert "viewer" not in personal.home() and acme.home()["viewer"] == "acme"


def test_a_personal_page_on_a_work_shells_server_runs_the_real_doctor(start_as, vault):
    """The doctor's child must not run as the shell's account, which is
    refused. And nothing it finds reaches that shell. The page is a tab from
    before: one that is opened now takes the server over."""
    result_from(vault, hours_ago=30)
    old = doctor.read_cached(vault, ui_world.HOST, "personal")
    shell = start_as("acme", real_doctor=True).login()
    assert shell.home()["doctor_running"] is False
    page = tab(shell, vault, "personal")
    assert page.home()["doctor_running"] is True
    assert "gave no result" not in (page.settled()["health"]["message"] or "")
    new = doctor.read_cached(vault, ui_world.HOST, "personal")
    assert isinstance(old, dict) and isinstance(new, dict) and new["generated_at"] > old["generated_at"]
    shell.process.terminate()
    shell.ends()
    assert shell.process.stdout is not None and shell.process.stdout.read() == ""


def test_the_doctor_gets_none_of_the_shells_settings(start_as, vault):
    result_from(vault, hours_ago=30)
    shell = start_as("acme").ready()
    page = tab(shell, vault, "personal")
    page.home()
    page.settled()
    assert Path(f"{shell.log}.env").read_text(encoding="utf-8").splitlines()[0] == "ERUDITION_HOST"


def test_an_accounts_page_never_starts_doctor(start_as, vault):
    result_from(vault, hours_ago=30)
    server = start_as("acme").login()
    server.home()
    assert server.ask("POST", "/api/refresh", {})[0] == 200
    assert server.runs() == []


def test_an_account_that_loses_its_place_is_out_at_once(start_as, vault):
    """For good: its key opens nothing when the account comes back, here or
    after a restart. A lock that can't be read ends nothing. Every request a
    tab makes at once is told the same."""
    personal, server = start_as("").login(), start_as("acme").login()
    lock = (vault / access.LOCK_PATH).read_bytes()
    (vault / access.LOCK_PATH).write_text("<<<<<<< ours\n", encoding="utf-8")
    assert answers(server) == (403, "access") and personal.home()["access"]["state"] == "error"
    (vault / access.LOCK_PATH).write_bytes(lock)
    other = tab(server, vault, "acme")
    server.home()
    approved_without_acme(vault)
    for method, path, body in (("GET", "/api/home", None), ("POST", "/api/refresh", {}), ("POST", "/api/ping", {"page": "a"}),
                               ("POST", "/api/drafts", {"approve": ["d1"], "expected": {"d1": "x"}})):
        status, text, _ = server.ask(method, path, body)
        assert status == 403 and json.loads(text) == {"error": "This account no longer has access.", "reason": "access"}
    assert answers(other) == (403, "access") and whose(vault) == [("personal", None)]
    personal.home()
    (vault / access.LOCK_PATH).write_bytes(lock)
    assert answers(server) == answers(other) == (403, "login") and names(tab(server, vault, "acme")) == ["Bakery"]
    personal.process.kill()
    personal.process.wait(10)
    start_as("").ready()
    assert answers(server) == (403, "login") and answers(personal) == (200, None)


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


def test_an_approval_sent_twice_is_no_refusal(start_as, vault):
    """A tab that closes sends what has no answer yet once more; doctor counts
    the refusals, as signs of an account that tries ids it doesn't have."""
    draft_today(vault)
    server = start_as("acme").login()
    first, again = (json.loads(send(server, approve=["b1"])[1]) for _ in range(2))
    assert (first, again) == (answer(approved=["b1"]), answer(gone=["b1"])) and refusals.read(vault) == []
    send(server, approve=["g1x"])
    assert [entry["path"] for entry in refusals.read(vault)] == ["id g1x"]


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
    reason = "a note can't be read or written now"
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


# --- logins outlive a restart (v21/01) ----------------------------------------------------

DAY = 24 * 3600
SESSION = "11111111-2222-4333-8444-555555555555"


def kept(vault: Path) -> list[dict]:
    """The logins, without the links nobody used yet."""
    path = vault / ".erudition/ui-logins.json"
    return [entry for entry in json.loads(path.read_text(encoding="utf-8")) if "link" not in entry] if path.exists() else []


def whose(vault: Path) -> list[tuple[str, str | None]]:
    return sorted(((entry["account"], entry["thread"]) for entry in kept(vault)), key=str)


def control(vault: Path, action: str, **body: object) -> dict:
    answer = ui._ask(state(vault), action, 10, body)
    assert answer is not None
    return answer


def tab(server: Ui, vault: Path, account: str, thread: str | None = None) -> Ui:
    """Another tab on `server`, logged in with a link of its own."""
    made = Ui.__new__(Ui)
    made.port, made.link, made.key = server.port, control(vault, "login-link", account=account, thread=thread)["link"], ""
    status, text, _ = made.use_link()
    assert status == 200, text
    made.key = json.loads(text)["key"]
    return made


def answers(page: Ui) -> tuple[int, str | None]:
    status, text, _ = page.ask("GET", "/api/home")
    return status, json.loads(text).get("reason")


def session_starts(tmp_path: Path, vault: Path, folder: str, thread: str) -> None:
    """What the hook of a session in the config folder `folder` leaves of it."""
    threadpage.bind(vault, thread, str(tmp_path / "home" / folder / "projects/-code" / f"{SESSION}.jsonl"))


def approved_without_acme(vault: Path) -> None:
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8").split("[accounts.acme]")[0], encoding="utf-8")
    access.write_lock(vault, load_manifest(vault).access)


@pytest.mark.parametrize("ends", ["stopped", "killed"])
def test_a_tab_stays_logged_in_when_the_server_starts_again(start_as, vault, ends):
    personal = start_as("").login()
    acme, beside = tab(personal, vault, "acme"), tab(personal, vault, "acme", "t-1")
    if ends == "stopped":
        quits(personal, vault)
    else:
        personal.process.kill()
        personal.process.wait(10)
    start_as("").ready()
    assert names(personal) == ["Bakery", "Garden"] and names(acme) == names(beside) == ["Bakery"]
    assert acme.home()["viewer"] == "acme"


def test_the_disk_holds_no_key_and_only_its_owner_reads_the_logins(start_as, vault):
    """Nor does what the server prints, which a server in the background
    writes to a log file."""
    server = start_as("").login()
    tabs = [server, tab(server, vault, "acme"), tab(server, vault, "acme", "t-1")]
    entries = {entry["hash"]: entry for entry in kept(vault)}
    assert set(entries) == {hashlib.sha256(page.key.encode()).hexdigest() for page in tabs}
    assert all(set(entry) == {"hash", "account", "thread", "until", "port"} for entry in entries.values())
    assert {entry["port"] for entry in entries.values()} == {server.port}
    assert whose(vault) == [("acme", "t-1"), ("acme", None), ("personal", None)]
    assert all(abs(entry["until"] - time.time() - 7 * DAY) < 60 for entry in entries.values())
    if sys.platform != "win32":
        assert (vault / ".erudition/ui-logins.json").stat().st_mode & 0o777 == 0o600
    for path in vault.rglob("*"):
        if path.is_file():
            written = path.read_bytes()
            assert not any(page.key.encode() in written for page in tabs), path
    server.home()
    server.ask("POST", "/api/bye", {"page": "a", "sign_out": True})
    quits(server, vault)
    assert server.process.stdout is not None
    printed = "".join([*server.said, server.process.stdout.read()])
    assert server.link in printed and not any(page.key in printed for page in tabs)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_the_logins_are_private_from_their_first_byte(tmp_path):
    """Looked at after every step of the program, so that a file which is
    open to all when it is made and private before it gets its name fails."""
    folder = tmp_path / "vault"
    folder.mkdir()
    seen: dict[str, set[int]] = {}

    def look(frame: object, event: str, arg: object):
        for path in folder.iterdir():
            seen.setdefault(path.name, set()).add(path.stat().st_mode & 0o777)
        return look

    session = ui.Session(ui.Limits(), file=ui.LoginFile(folder / "ui-logins.json"))
    token = session.new_token("personal")
    old, before = os.umask(0), sys.gettrace()
    sys.settrace(look)
    try:
        session.log_in(token)
    finally:
        sys.settrace(before)
        os.umask(old)
    assert len(seen) == 2 and "ui-logins.json" in seen, "it was not seen before it had its name"
    assert set().union(*seen.values()) == {0o600}


def test_a_login_is_good_for_seven_days_and_no_longer(tmp_path):
    """In the server that made it, and in one that starts later. The clock is
    a number here."""
    now = [1_000_000.0]
    file = ui.LoginFile(tmp_path / "ui-logins.json")

    def server() -> ui.Session:
        session = ui.Session(ui.Limits(), file=file, clock=lambda: now[0])
        session.restore(lambda login: False)
        return session

    first = server()
    key, login = first.log_in(first.new_token("acme", "t-1"))
    now[0] += 7 * DAY - 1
    later = server()
    assert first.login_of(key) == later.login_of(key) == login == ui.Login("acme", "t-1")
    assert later.is_open(login)
    now[0] += 1
    assert first.login_of(key) is None and later.login_of(key) is None and server().login_of(key) is None
    assert not later.is_open(login) and json.loads(file.path.read_text(encoding="utf-8")) == []


def test_a_login_made_before_the_clock_was_set_back_ends(tmp_path):
    """In the server that made it too: it would last longer than any login
    made now. The clock is a number here."""
    now = [1_000_000.0]
    file = ui.LoginFile(tmp_path / "ui-logins.json")
    session = ui.Session(ui.Limits(), file=file, clock=lambda: now[0])
    key, login = session.log_in(session.new_token("acme", "t-1"))
    assert session.login_of(key) == login
    now[0] -= DAY
    later, _ = session.log_in(session.new_token("personal"))
    assert session.login_of(key) is None and session.proof(id_of(key), NONCE, "here") is None and not session.is_open(login)
    assert [entry["account"] for entry in json.loads(file.path.read_text(encoding="utf-8"))] == ["personal"]
    now[0] += DAY
    assert session.login_of(key) is None and session.login_of(later) == ui.Login("personal")


def test_a_login_counts_only_at_the_port_it_was_made_at(start_as, vault):
    """Another program had the address, and with it perhaps what the tab's
    storage holds. The key opens nothing at the new address, nor at the old
    one when a server is there again."""
    server = start_as("").login()
    beside, theirs = tab(server, vault, "acme", "t-1"), f"{id_of(server.key)} {proof_for(server.key, f'http://127.0.0.1:{server.port}', 'leaving')}"
    old = server.port
    quits(server, vault)
    with Taken(old):
        moved = start_as("").ready()
        assert moved.port != old
        for page in (server, beside):
            page.port = moved.port
            assert answers(page) == (403, "login") and hello(page, id_of(page.key))[1]["proof"] is None
        assert leaves(moved, server.key, "/api/capture", CAPTURED, theirs)[0] == 403
        assert control(vault, "thread-open", account="acme", thread="t-1") == {"open": False}
        assert kept(vault) == []
        assert answers(tab(moved, vault, "personal")) == (200, None)
        quits(moved, vault)
    ui_world.write(vault, ".erudition/ui-address.json", json.dumps({"port": old}))
    assert start_as("").ready().port == old
    server.port = beside.port = old
    assert answers(server) == answers(beside) == (403, "login")


def test_a_login_that_runs_out_leaves_the_file_with_nobody_asking(start, vault):
    server = start(kept_login=1).login()
    assert len(kept(vault)) == 1
    for _ in range(100):
        if not kept(vault):
            break
        time.sleep(0.05)
    assert kept(vault) == [] and server.ask("GET", "/api/home")[0] == 403


@pytest.mark.parametrize("until", [float("nan"), float("inf"), 1e12, "soon", None, True])
def test_a_login_without_a_believable_end_is_none(tmp_path, until):
    file = tmp_path / "ui-logins.json"
    key = "k" * 43
    file.write_text(json.dumps([{"hash": hashlib.sha256(key.encode()).hexdigest(), "account": "personal", "thread": None,
                                 "until": until, "port": 0}]), encoding="utf-8")
    session = ui.Session(ui.Limits(), file=ui.LoginFile(file))
    session.restore(lambda login: False)
    assert session.login_of(key) is None


def test_signing_out_holds_after_a_restart(start_as, vault):
    server = start_as("").login()
    gone, stays = tab(server, vault, "acme", "t-1"), tab(server, vault, "acme", "t-2")
    assert gone.ask("POST", "/api/bye", {"page": "a", "sign_out": True})[0] == 200
    assert whose(vault) == [("acme", "t-2"), ("personal", None)]
    server.process.kill()
    server.process.wait(10)
    start_as("").ready()
    assert answers(gone) == (403, "login") and names(stays) == ["Bakery"]


def over(connection: socket.socket, server: Ui, path: str, body: dict, **headers: str) -> int:
    """The status of a request over a connection that was open before."""
    host, data = f"127.0.0.1:{server.port}", json.dumps(body).encode()
    said = {"Host": host, "Origin": f"http://{host}", "Content-Type": "application/json", "Content-Length": str(len(data)), **headers}
    head = [f"POST {path} HTTP/1.1", *(f"{name}: {value}" for name, value in said.items()), "", ""]
    connection.sendall("\r\n".join(head).encode() + data)
    got = b""
    while more := connection.recv(65536):
        got += more
    return int(got.split(b" ", 2)[1])


def test_a_server_that_ends_gives_and_ends_no_login(start_as, vault):
    """A browser opens connections ahead of need. One to the old server is
    still served while the next one runs with the logins it read."""
    old = start_as("").login()
    beside, was = tab(old, vault, "acme", "t-1"), state(vault)
    token = control(vault, "login-link", account="personal")["link"].split("#login=")[1]
    spare = [socket.create_connection(("127.0.0.1", old.port), 5) for _ in range(5)]
    time.sleep(0.3)
    ui._ask(was, "stop", 5, {})
    new = start_as("").ready()
    assert new.port == old.port and old.process.poll() is None
    fresh, logins = tab(new, vault, "personal"), whose(vault)
    secret = {"X-Erudition-Control": was["control"]}
    assert over(spare[0], old, "/api/bye", {"page": "a", "sign_out": True}, **{"X-Erudition-Key": beside.key}) == 503
    assert over(spare[1], old, "/api/login", {"token": token}) == 503
    assert over(spare[2], old, "/control/login-link", {"account": "personal"}, **secret) == 503
    assert over(spare[3], old, "/control/bind", {"account": "personal", "thread": "t-1"}, **secret) == 503
    assert over(spare[4], old, "/api/ping", {"page": "a"}, **{"X-Erudition-Key": beside.key}) == 200
    assert whose(vault) == logins and answers(beside)[0] == answers(fresh)[0] == 200


def test_an_ending_server_writes_no_logins(tmp_path):
    """Its own list is from before: the file is the next server's, and holds
    a login that this one never heard of."""
    now, path = [1_000.0], tmp_path / "ui-logins.json"
    ending, following = (ui.Session(ui.Limits(), file=ui.LoginFile(path), clock=lambda: now[0]) for _ in range(2))
    key = ending.log_in(ending.new_token("acme", "t-1"))[0]
    ending.hand_over()
    now[0] += ui.Limits().kept_login + 1
    following.log_in(following.new_token("acme", "t-2"))
    written = path.read_text(encoding="utf-8")
    assert ending.login_of(key) is None
    assert path.read_text(encoding="utf-8") == written != "[]"


def test_an_account_that_left_the_lock_while_no_server_ran_is_logged_out_for_good(start_as, vault):
    personal = start_as("").login()
    acme = tab(personal, vault, "acme")
    lock = (vault / access.LOCK_PATH).read_bytes()
    quits(personal, vault)
    approved_without_acme(vault)
    second = start_as("").ready()
    assert answers(acme) == (403, "login") and whose(vault) == [("personal", None)]
    (vault / access.LOCK_PATH).write_bytes(lock)
    assert answers(acme) == (403, "login")
    quits(second, vault)
    start_as("").ready()
    assert answers(acme) == (403, "login") and names(personal) == ["Bakery", "Garden"]


@pytest.mark.parametrize("before, folder, stays", [
    ("personal", ".claude-acme", False), ("acme", ".claude", False), ("acme", ".claude-acme", True),
    ("personal", ".claude", True), ("personal", ".claude-nobodys", False)])
def test_a_session_that_started_while_no_server_ran_ends_the_others_tab(start_as, vault, tmp_path, before, folder, stays):
    """Its agent sees the tab beside its thread. Tabs of other threads, and
    of none, stay."""
    server = start_as("").login()
    beside, elsewhere = tab(server, vault, before, "t-1"), tab(server, vault, before, "t-2")
    quits(server, vault)
    session_starts(tmp_path, vault, folder, "t-1")
    start_as("").ready()
    assert answers(beside) == ((200, None) if stays else (403, "login"))
    assert answers(elsewhere) == answers(server) == (200, None)
    assert ((before, "t-1") in whose(vault)) is stays


def test_a_lock_that_cannot_be_read_ends_no_login_and_lets_none_pass(start_as, vault, tmp_path):
    """The server starts while the lock is half merged. Whose session runs in
    `t-1` can't be told until it can be read; then it is acme's, so the
    personal tab beside it ends, and has shown nothing meanwhile. Nor has one
    that is opened now, by a link from before."""
    server = start_as("").login()
    acme, beside, own = (tab(server, vault, *of) for of in (("acme", "t-2"), ("personal", "t-1"), ("personal", "t-3")))
    late = Ui.__new__(Ui)
    late.port, late.link, late.key = server.port, control(vault, "login-link", account="personal", thread="t-1")["link"], ""
    lock = (vault / access.LOCK_PATH).read_bytes()
    quits(server, vault)
    session_starts(tmp_path, vault, ".claude-acme", "t-1")
    session_starts(tmp_path, vault, ".claude", "t-3")
    ui_world.break_lock(vault)
    start_as("").ready()
    assert answers(server) == answers(own) == (200, None)
    late.key = json.loads(late.use_link()[1])["key"]
    assert acme.ask("GET", "/api/home")[0] == 403 and beside.ask("GET", "/api/home")[0] == late.ask("GET", "/api/home")[0] == 503
    assert len(kept(vault)) == 5
    (vault / access.LOCK_PATH).write_bytes(lock)
    assert names(acme) == ["Bakery"] and answers(own) == (200, None)
    assert answers(beside) == answers(late) == (403, "login") and ("personal", "t-1") not in whose(vault)


@pytest.mark.parametrize("text", [
    "", "[{", "{}", "[1]", '[{"hash": "x", "account": "personal", "thread": null, "until": 9e9, "port": 1}]', '[{"account": "personal"}]',
    f'[{{"hash": "{"a" * 64}", "account": "personal", "thread": null, "until": 9e9}}]',
    f'[{{"hash": "{"a" * 64}", "account": "personal", "thread": null, "until": 9e9, "port": true}}]',
    "[" * 100_000, "\udcff"], ids=["empty", "cut", "object", "number", "hash", "bare", "no port", "odd port", "deep", "bytes"])
def test_a_logins_file_that_cannot_be_read_is_no_logins(start_as, vault, text):
    server = start_as("").login()
    quits(server, vault)
    (vault / ".erudition/ui-logins.json").write_bytes(text.encode(errors="surrogateescape"))
    again = start_as("").ready()
    assert answers(server) == (403, "login")
    fresh = tab(again, vault, "personal")
    assert answers(fresh) == (200, None) and whose(vault) == [("personal", None)]
    again.process.kill()
    said = "".join([*again.said, again.process.stdout.read() if again.process.stdout else ""])
    assert len(re.findall(r"^erudition ui: .*logins.*$", said, re.MULTILINE)) == 1


def test_a_tab_ended_by_a_work_session_stays_ended_after_a_crash(start_as, vault):
    server = start_as("").login()
    beside = tab(server, vault, "personal", "t-1")
    control(vault, "bind", account="acme", thread="t-1")
    server.process.kill()
    server.process.wait(10)
    start_as("").ready()
    assert answers(beside) == (403, "login") and answers(server) == (200, None)


@pytest.mark.parametrize("who", ["acme", "(not approved)"])
def test_a_session_start_that_finds_no_server_ends_the_others_logins_itself(start_as, vault, who):
    """Nothing records whose session that was when nobody approved it."""
    server = start_as("").login()
    tab(server, vault, "personal", "t-1")
    theirs, elsewhere = tab(server, vault, "acme", "t-1"), tab(server, vault, "personal", "t-2")
    server.process.kill()
    server.process.wait(10)
    ui.tell_bound(vault, who, "t-1")
    stay = [("personal", "t-2"), ("personal", None)]
    assert whose(vault) == [*([("acme", "t-1")] if who == "acme" else []), *stay]
    start_as("").ready()
    assert answers(theirs)[0] == (200 if who == "acme" else 403) and answers(elsewhere) == (200, None)


def test_a_logout_that_cannot_be_written_leaves_no_file_to_come_back_from(tmp_path, monkeypatch, capsys):
    file = ui.LoginFile(tmp_path / "ui-logins.json")
    session = ui.Session(ui.Limits(), file=file)
    key, _ = session.log_in(session.new_token("personal"))

    def full(*_: object) -> None:
        raise OSError(28, "No space left on device", str(tmp_path / "private-words"))

    monkeypatch.setattr(ui.os, "replace", full)
    session.sign_out(key)
    assert session.login_of(key) is None and not file.path.exists()
    said = capsys.readouterr().err
    assert len(said.splitlines()) == 1 and "private-words" not in said


def test_logins_made_at_once_are_all_kept(tmp_path):
    file = ui.LoginFile(tmp_path / "ui-logins.json")
    session = ui.Session(ui.Limits(), file=file)
    tokens = [session.new_token("personal") for _ in range(24)]
    threads = [threading.Thread(target=session.log_in, args=(token,)) for token in tokens]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert len(json.loads(file.path.read_text(encoding="utf-8"))) == 24


def test_a_thread_whose_login_lives_counts_as_open_after_a_restart(start_as, vault):
    server = start_as("").login()
    beside = tab(server, vault, "acme", "t-1")

    def is_open(account: str = "acme", thread: str = "t-1") -> bool:
        return control(vault, "thread-open", account=account, thread=thread)["open"]

    assert is_open()
    quits(server, vault)
    start_as("").ready()
    assert is_open() and not is_open("personal") and not is_open(thread="t-2")
    assert beside.ask("POST", "/api/bye", {"page": "a", "thread": "t-1"})[0] == 200
    assert is_open(), "a closed tab keeps its login"
    assert beside.ask("POST", "/api/bye", {"page": "a", "thread": "t-1", "sign_out": True})[0] == 200
    assert not is_open()


@pytest.mark.parametrize("ends", ["stopped", "killed"])
def test_a_link_nobody_used_yet_opens_the_next_server_and_once_only(start_as, vault, ends):
    """The owner's page takes over while a thread's agent still has its link."""
    server = start_as("").login()
    unused = Ui.__new__(Ui)
    unused.port, unused.link, unused.key = server.port, control(vault, "login-link", account="acme", thread="t-1")["link"], ""
    if ends == "stopped":
        quits(server, vault)
    else:
        server.process.kill()
        server.process.wait(10)
    second = start_as("").ready()
    assert not control(vault, "thread-open", account="acme", thread="t-1")["open"], "a link is no open tab"
    status, text, _ = unused.use_link()
    assert status == 200 and unused.use_link()[0] == 403
    unused.key = json.loads(text)["key"]
    assert names(unused) == ["Bakery"]
    quits(second, vault)
    start_as("").ready()
    assert unused.use_link()[0] == 403 and names(unused) == ["Bakery"]


def test_a_kept_link_is_good_no_longer_than_it_was_and_is_no_key(tmp_path):
    """The clock is a number here."""
    now, file = [1_000_000.0], ui.LoginFile(tmp_path / "ui-logins.json")

    def server(over=lambda login: False, port: int = 0) -> ui.Session:
        session = ui.Session(ui.Limits(), file=file, clock=lambda: now[0], port=port)
        session.restore(over)
        return session

    first = server()
    link, beside = first.new_token("acme"), first.new_token("acme", "t-1")
    assert not any(token in file.path.read_text(encoding="utf-8") for token in (link, beside))
    now[0] += 59
    second = server()
    assert second.login_of(beside) is None and not second.is_open(ui.Login("acme", "t-1"))
    assert second.log_in(link) is not None
    now[0] += 2
    assert first.log_in(link) is None
    now[0] += 900 - 62
    kept = file.path.read_text(encoding="utf-8")
    assert server().log_in(beside) is not None
    for at, over, port in ((now[0] + 1, None, 0), (now[0] - 7200, None, 0), (now[0], lambda login: login.thread == "t-1", 0), (now[0], None, 5)):
        file.path.write_text(kept, encoding="utf-8")
        before, now[0] = now[0], at
        assert server(over or (lambda login: False), port).log_in(beside) is None, (at, port)
        now[0] = before


def test_a_work_session_that_starts_in_a_thread_ends_the_others_link_there(tmp_path):
    file = ui.LoginFile(tmp_path / "ui-logins.json")
    session, later = (ui.Session(ui.Limits(), file=file) for _ in range(2))
    theirs, own = session.new_token("personal", "t-1"), session.new_token("acme", "t-1")
    session.bound("acme", "t-1")
    later.restore(lambda login: False)
    assert later.log_in(theirs) is None and later.log_in(own) is not None


# --- proof before the key (v21/01) ----------------------------------------------------------

NONCE = "0123456789abcdef" * 2


def id_of(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def proof_for(key: str, origin: str, nonce: str = NONCE) -> str:
    """What only a holder of the key, or of its hash, can say to `nonce`."""
    return hmac.new(hashlib.sha256(key.encode()).digest(), f"{nonce} {origin}".encode(), hashlib.sha256).hexdigest()


def hello(server: Ui, id: object, nonce: object = NONCE, **headers: str | None) -> tuple[int, dict]:
    status, text, _ = server.ask("POST", "/api/hello", {"id": id, "nonce": nonce}, **{"X_Erudition_Key": None, **headers})
    return status, json.loads(text)


def test_hello_proves_that_the_server_knows_the_login(start_as, vault):
    server = start_as("").login()
    acme, origin = tab(server, vault, "acme"), f"http://127.0.0.1:{server.port}"
    for page in (server, acme):
        said = {"version": erudition.__version__, "proof": proof_for(page.key, origin)}
        assert hello(server, id_of(page.key)) == (200, said)
        assert hello(server, id_of(page.key), X_Erudition_Key="wrong") == (200, said)
    assert hello(server, id_of(server.key), "f" * 32)[1]["proof"] == proof_for(server.key, origin, "f" * 32)
    nobody = (200, {"version": erudition.__version__, "proof": None})
    assert hello(server, id_of("x")) == nobody == hello(server, id_of("x"), X_Erudition_Key=server.key)
    acme.ask("POST", "/api/bye", {"page": "a", "sign_out": True})
    assert hello(server, id_of(acme.key)) == nobody


def test_hello_after_a_restart_and_without_the_logins(start_as, vault):
    server = start_as("").login()
    origin = f"http://127.0.0.1:{server.port}"
    quits(server, vault)
    second = start_as("").ready()
    assert hello(server, id_of(server.key))[1]["proof"] == proof_for(server.key, origin)
    quits(second, vault)
    (vault / ".erudition/ui-logins.json").unlink()
    start_as("").ready()
    assert hello(server, id_of(server.key))[1]["proof"] is None


@pytest.mark.parametrize("headers, status", [
    ({"Origin": "http://evil.example"}, 403), ({"Origin": None}, 403), ({"Host": "evil.example"}, 403),
    ({"Origin": "http://localhost:{port}"}, 403), ({"Content_Type": "text/plain"}, 415)])
def test_hello_checks_who_asks_as_the_others_do(start, headers, status):
    server = start().login()
    given = {name: value and value.format(port=server.port) for name, value in headers.items()}
    got, said = hello(server, id_of(server.key), **given)
    assert got == status and "proof" not in said


@pytest.mark.parametrize("id, nonce", [
    (None, NONCE), ("", NONCE), ("a" * 15, NONCE), ("a" * 64, NONCE), ("G" * 16, NONCE), (7, NONCE), ("a" * 16 + "\n", NONCE),
    ("a" * 16, None), ("a" * 16, ""), ("a" * 16, "a" * 31), ("a" * 16, "a" * 32 + " "), ("a" * 16, ["a" * 32])])
def test_hello_takes_only_what_a_tab_sends(start, id, nonce):
    status, said = hello(start().login(), id, nonce)
    assert status == 400 and "proof" not in said


def test_a_question_passed_on_gets_the_proof_of_another_address(start):
    """A program at the tab's address that asks the real server, elsewhere
    now, as a page of that server would."""
    server = start().login()
    tabs_origin = "http://127.0.0.1:1"
    assert hello(server, id_of(server.key))[1]["proof"] != proof_for(server.key, tabs_origin)
    assert hello(server, id_of(server.key), Origin=tabs_origin, Host="127.0.0.1:1")[0] == 403


def test_hello_is_no_use_of_the_server(start):
    """Asked all the time, with a key's header too, it ends as if nobody asked."""
    server = start(idle=1.5).login()
    server.home()
    begun = time.monotonic()
    while server.process.poll() is None and time.monotonic() - begun < 20:
        try:
            hello(server, id_of(server.key), X_Erudition_Key=server.key)
        except OSError:
            break
        time.sleep(0.05)
    assert server.ends() == 0 and time.monotonic() - begun < 10


# --- what a closing or reloading tab sends instead of its key (v21/01) ------------------------

CAPTURED = {"id": "aaaaaaaa-2222-4333-8444-555555555555", "text": "Buy string"}


def leaves(server: Ui, key: str, path: str, body: dict | None = None, value: str | None = None, method: str = "POST") -> tuple[int, dict]:
    """What `key`'s tab sends as it closes: never the key itself."""
    said = value if value is not None else f"{id_of(key)} {proof_for(key, f'http://127.0.0.1:{server.port}', 'leaving')}"
    status, text, _ = server.ask(method, path, {} if body is None and method == "POST" else body, X_Erudition_Key=None, X_Erudition_Leaving=said)
    return status, json.loads(text)


def test_a_closing_tab_says_goodbye_and_sends_what_it_held(start_as, vault):
    """As the login it has, which goes on: the tab may only be reloading."""
    draft_today(vault)
    server = start_as("").login()
    acme = tab(server, vault, "acme")
    assert leaves(server, server.key, "/api/capture", CAPTURED)[1]["state"] == "done"
    assert leaves(server, acme.key, "/api/capture", CAPTURED) == (403, json.loads(acme.ask("POST", "/api/capture", CAPTURED)[1]))
    status, said = leaves(server, acme.key, "/api/drafts", {"approve": ["b1", "g1x"], "expected": DRAFTS})
    assert status == 200 and said == answer(approved=["b1"], gone=["g1x"]), "it may do more than its account"
    assert leaves(server, acme.key, "/api/bye", {"page": "a"}) == (200, {"ok": True})
    assert answers(acme) == answers(server) == (200, None)


def test_the_goodbye_of_a_closing_tab_opens_nothing_else(start_as, vault):
    server = start_as("").login()
    asked = [("GET", "/api/home", None), ("GET", "/api/image?path=x.png", None), ("GET", "/api/context-settings", None),
             ("POST", "/api/refresh", {}), ("POST", "/api/ping", {"page": "a"}), ("POST", "/api/nothing", {}),
             *(("POST", path, {}) for path in ui._ROUTES if path not in ("/api/capture", "/api/drafts"))]
    assert len(asked) > 20
    for method, path, body in asked:
        status, said = leaves(server, server.key, path, body, method=method)
        assert status == 403 and set(said) == {"error", "reason"}, path
    status, said = leaves(server, server.key, "/api/bye", {"page": "a", "sign_out": True})
    assert status == 403 and answers(server) == (200, None), "it ended the login"


def test_only_the_goodbye_made_here_for_a_living_login_is_taken(start_as, vault):
    server = start_as("").login()
    acme, gone = tab(server, vault, "acme"), tab(server, vault, "personal")
    gone.ask("POST", "/api/bye", {"page": "a", "sign_out": True})
    here = f"http://127.0.0.1:{server.port}"
    right, proof = f"{id_of(server.key)} {proof_for(server.key, here, 'leaving')}", hello(server, id_of(server.key))[1]["proof"]
    wrong = {
        "another address": f"{id_of(server.key)} {proof_for(server.key, 'http://127.0.0.1:1', 'leaving')}",
        "another login": f"{id_of(server.key)} {proof_for(acme.key, here, 'leaving')}",
        "signed out": f"{id_of(gone.key)} {proof_for(gone.key, here, 'leaving')}", "nobody's": f"{'a' * 16} {'0' * 64}",
        "the server's own proof": f"{id_of(server.key)} {proof}", "the key": server.key,
        "no id": f" {proof_for(server.key, here, 'leaving')}", "a short id": right[1:], "no proof": f"{id_of(server.key)} ", "nothing": "",
        "more": f"{right} x", "not ASCII": f"{id_of(server.key)} \u00e9"}
    for name, value in wrong.items():
        status, said = leaves(server, server.key, "/api/capture", CAPTURED, value)
        assert (status, said.get("reason")) == (403, "login"), name
    assert not [path for path in vault.rglob("*.md") if "Buy string" in path.read_text(encoding="utf-8")]
    assert leaves(server, server.key, "/api/capture", CAPTURED, right)[0] == 200
    assert hello(server, id_of(server.key), "leaving")[0] == 400, "anyone can ask the server for it"


def test_a_closing_tab_is_judged_as_its_key_would_be(start_as, vault, tmp_path):
    """Another account's session began in its thread while no server ran, and
    the server starts while nobody can tell whose thread that is."""
    server = start_as("").login()
    beside, theirs = tab(server, vault, "personal", "t-1"), tab(server, vault, "acme")
    lock = (vault / access.LOCK_PATH).read_bytes()
    quits(server, vault)
    session_starts(tmp_path, vault, ".claude-acme", "t-1")
    ui_world.break_lock(vault)
    again = start_as("").ready()
    assert leaves(again, beside.key, "/api/capture", CAPTURED)[0] == 503
    (vault / access.LOCK_PATH).write_bytes(lock)
    assert leaves(again, beside.key, "/api/capture", CAPTURED)[1]["reason"] == "login"
    approved_without_acme(vault)
    assert leaves(again, theirs.key, "/api/capture", CAPTURED)[1]["reason"] == "access"


# --- what a tab that nobody uses sends each second instead of its key (v23/10) ---------------


def stands(server: Ui, key: str, path: str = "/api/ping", body: dict | None = None, value: str | None = None, method: str = "POST") -> tuple[int, dict]:
    said = value if value is not None else f"{id_of(key)} {proof_for(key, f'http://127.0.0.1:{server.port}', 'standing')}"
    given = body if body is not None or method == "GET" else {"page": "a", "nonce": NONCE}
    status, text, _ = server.ask(method, path, given, X_Erudition_Key=None, X_Erudition_Standing=said)
    return status, json.loads(text)


def test_a_tab_hears_that_its_login_stands_with_the_servers_proof(start_as, vault):
    """In one request, where any other takes two. An account is told by which
    rights, as after a question of what changed."""
    server = start_as("").login()
    acme, origin = tab(server, vault, "acme"), f"http://127.0.0.1:{server.port}"
    rights = json.loads(acme.ask("POST", "/api/changes", {"page": "a", "have": {}})[1])["rights"]
    for page, more in ((server, {}), (acme, {"rights": rights})):
        proven = {"version": erudition.__version__, "proof": proof_for(page.key, origin)}
        assert stands(server, page.key) == (200, {"ok": True, **more, **proven})
        assert stands(server, page.key, body={"page": "a"}) == (200, {"ok": True, **more})
    for nonce in ("", "a" * 31, "G" * 32, "leaving", "standing", 7, [NONCE]):
        status, said = stands(server, server.key, body={"page": "a", "nonce": nonce})
        assert status == 400 and "proof" not in said, nonce


def test_what_such_a_tab_sends_opens_nothing_else(start_as, vault):
    server = start_as("").login()
    asked = [("GET", "/api/home", None), ("GET", "/api/image?path=x.png", None), ("GET", "/api/context-settings", None), ("POST", "/api/refresh", {}),
             ("POST", "/api/changes", {"page": "a", "have": {}}), ("POST", "/api/bye", {"page": "a"}), *(("POST", path, {}) for path in ui._ROUTES)]
    assert len(asked) > 20
    for method, path, body in asked:
        status, said = stands(server, server.key, path, body, method=method)
        assert status == 403 and set(said) == {"error", "reason"}, path


def test_such_a_tab_is_open_beside_its_logins_own_thread_alone(start_as, vault):
    """Whatever it says of a thread: that thread's agent would get no link for a page that isn't there."""
    server = start_as("").login()
    beside = tab(server, vault, "personal", "t-1")
    for page, key in (("a", server.key), ("b", beside.key)):
        assert stands(server, key, body={"page": page, "nonce": NONCE, "thread": "t-2"})[0] == 200
    assert [ui.thread_is_open(vault, "personal", thread) for thread in ("t-1", "t-2")] == [True, False]


def test_only_what_was_made_here_for_a_living_login_says_that_it_stands(start_as, vault):
    server = start_as("").login()
    acme, gone = tab(server, vault, "acme"), tab(server, vault, "personal")
    gone.ask("POST", "/api/bye", {"page": "a", "sign_out": True})
    here = f"http://127.0.0.1:{server.port}"
    wrong = {
        "another address": f"{id_of(server.key)} {proof_for(server.key, 'http://127.0.0.1:1', 'standing')}",
        "another login": f"{id_of(server.key)} {proof_for(acme.key, here, 'standing')}",
        "signed out": f"{id_of(gone.key)} {proof_for(gone.key, here, 'standing')}",
        "the goodbye": f"{id_of(server.key)} {proof_for(server.key, here, 'leaving')}",
        "the server's own proof": f"{id_of(server.key)} {proof_for(server.key, here)}", "the key": server.key, "nothing": ""}
    for name, value in wrong.items():
        status, said = stands(server, server.key, value=value)
        assert (status, said.get("reason")) == (403, "login") and "proof" not in said, name
    assert hello(server, id_of(server.key), "standing")[0] == 400, "anyone can ask the server for it"


def test_a_tab_that_nobody_uses_is_judged_as_its_key_would_be(start_as, vault, tmp_path):
    """At once while the server runs, and after one that wasn't there when the
    other account's session began."""
    server = start_as("").login()
    beside, later, theirs = tab(server, vault, "personal", "t-1"), tab(server, vault, "personal", "t-2"), tab(server, vault, "acme")
    assert {stands(server, page.key)[0] for page in (beside, later, theirs)} == {200}
    ui.tell_bound(vault, "acme", "t-1")
    assert stands(server, beside.key)[1]["reason"] == "login" and stands(server, later.key)[0] == 200
    lock = (vault / access.LOCK_PATH).read_bytes()
    quits(server, vault)
    session_starts(tmp_path, vault, ".claude-acme", "t-2")
    ui_world.break_lock(vault)
    again = start_as("").ready()
    assert stands(again, later.key)[0] == 503
    (vault / access.LOCK_PATH).write_bytes(lock)
    assert stands(again, later.key)[1]["reason"] == "login"
    approved_without_acme(vault)
    assert stands(again, theirs.key)[1]["reason"] == "access"


# --- logins of the door (v22/01) --------------------------------------------------------------
#
# `open_door` is tests/test_ui_server.py's: my-laptop with its switch on, and desk-pc paired with it.


def looks(tab: Client) -> tuple[int, str | None]:
    status, text = tab.ask("GET", "/api/home?poll=1")
    return status, json.loads(text).get("reason")


def of_the_door(vault: Path) -> list[str]:
    return [entry["account"] for entry in kept(vault) if "visit" in entry]


def test_a_key_and_a_link_open_only_at_the_door_they_were_given_at(open_door):
    """At the other port each is refused as one nobody gave, and still stands."""
    there, here = open_door.tab(), open_door.tab_here()
    ways, links = open_door.ways_in, {"door": open_door.link(), "page": open_door.server.session.new_token("personal")}
    ports = {"door": open_door.door, "page": open_door.server.server_port}
    addresses = {"door": open_door.address, "page": open_door.server.origin}
    for at, other, key in (("page", "door", there.key), ("door", "page", here.key)):
        stranger = Client(ports[at], ways[at])
        assert looks(Client(ports[at], ways[at], key)) == (403, "login")
        assert stranger.ask("POST", "/api/login", {"token": links[other]})[0] == 403
        assert stranger.told("/api/hello", {"id": id_of(key), "nonce": NONCE})["proof"] is None
        for address in addresses.values():
            goodbye = ("X-Erudition-Leaving", f"{id_of(key)} {proof_for(key, address, 'leaving')}")
            assert stranger.ask("POST", "/api/bye", {"page": "a"}, goodbye)[0] == 403
    assert looks(there) == looks(here) == (200, None)
    for at in ("door", "page"):
        assert Client(ports[at], ways[at]).told("/api/login", {"token": links[at]})["key"]


def removed(opened: OpenDoor) -> None:
    owner = opened.tab_here()
    for one in owner.told("/api/machines/state")["paired"]:
        owner.told("/api/machines/remove", {"id": one["id"]})


def off_and_on_again(opened: OpenDoor) -> None:
    owner, door_was = opened.tab_here(), opened.door
    owner.told("/api/machines/switch", {"on": False})
    with pytest.raises(OSError):
        Client(door_was, []).ask("GET", "/")
    assert owner.told("/api/machines/switch", {"on": True})["on"] is True and opened.door == door_was


def off_and_on_at_once(opened: OpenDoor) -> None:
    """Two requests that were both let in before either was answered."""
    for is_on in (False, True):
        assert opened.server.turn_door({"on": is_on}, ui.Login("personal"))["on"] is is_on


def seven_days_on(opened: OpenDoor) -> None:
    now = time.time()
    opened.server.session.clock = lambda: now + 7 * DAY + 60


@pytest.mark.parametrize("end", [removed, off_and_on_again, off_and_on_at_once, seven_days_on, lambda opened: opened.pairs(opened.visitor)],
                         ids=["the pairing is removed", "the switch is off", "off and on at once", "seven days", "the visitor is paired anew"])
def test_a_login_of_the_door_ends_at_its_next_request(open_door, vault, end):
    """And a link to it that nobody used yet with it. It doesn't come back
    with the switch."""
    tab, link, here = open_door.tab(), open_door.link(), open_door.tab_here()
    assert looks(tab) == (200, None) and of_the_door(vault) == ["personal"]
    end(open_door)
    assert looks(tab) == (403, "login") and tab.ask("POST", "/api/login", {"token": link})[0] == 403
    assert of_the_door(vault) == [] and looks(here) == ((403, "login") if end is seven_days_on else (200, None))


@contextlib.contextmanager
def is_held(book: door.Book, monkeypatch, why: type[OSError] | OSError = PermissionError) -> Iterator[None]:
    """Another program holds the file with the switch: Windows then refuses
    to open it, and to put another in its place."""
    def refuses(path: Path, *args: object) -> str:
        raise PermissionError(13, "Permission denied", str(path)) if why is PermissionError else why

    with monkeypatch.context() as patch:
        patch.setattr(door, "read_text", refuses)
        patch.setattr(door, "write_private", refuses)
        book._kept = None
        yield


def test_a_machine_that_cant_be_removed_now_stays_and_says_why(open_door, monkeypatch):
    """The answer is the state, with the switch's own sentence for a file that
    is held; `is_held` says that `paired` then tells nothing."""
    owner, book = open_door.tab_here(), open_door.server.host.book
    [one] = owner.told("/api/machines/state")["paired"]
    with is_held(book, monkeypatch):
        said = owner.told("/api/machines/remove", {"id": one["id"]})
        assert (said["why"], said["is_held"], said["may_change"]) == (door.HELD, True, True)
        assert owner.told("/api/machines/state")["is_held"] is True
    after = owner.told("/api/machines/state")
    assert after["paired"] == [one] and after["is_held"] is False
    full = OSError(28, "No space left on device", str(book.path))
    with monkeypatch.context() as patch:
        patch.setattr(door, "write_private", lambda *args: (_ for _ in ()).throw(full))
        said = owner.told("/api/machines/remove", {"id": one["id"]})
    assert said["why"] == "That can't be saved (No space left on device). Try again." and said["paired"] == [one]
    gone = owner.told("/api/machines/remove", {"id": one["id"]})
    assert (gone["why"], gone["paired"]) == (None, [])


def test_the_state_says_that_the_switch_is_still_turning(open_door, monkeypatch):
    """And no longer once the turn ended, also one that failed."""
    owner, host, may_end = open_door.tab_here(), open_door.server.host, threading.Event()
    assert owner.told("/api/machines/state")["turning"] is None

    def slowly(real: Callable[[], object]) -> Callable[[], object]:
        def turn() -> object:
            assert may_end.wait(10)
            return real()
        return turn

    def fails() -> None:
        raise door.Cannot("Tailscale isn't there.")

    for is_on, name, real in ((False, "turn_off", host.turn_off), (True, "turn_on", fails)):
        may_end.clear()
        monkeypatch.setattr(host, name, slowly(real))
        turns = threading.Thread(target=owner.told, args=("/api/machines/switch", {"on": is_on}))
        turns.start()
        ui_world.until(lambda is_on=is_on: owner.told("/api/machines/state")["turning"] is is_on)
        may_end.set()
        turns.join()
        said = owner.told("/api/machines/state")
        assert (said["turning"], said["on"]) == (None, False)


def test_home_says_to_the_owner_alone_that_the_machine_pages_changed(open_door, monkeypatch):
    """By a word that is another one, and tells nothing else: the page of
    another machine has it too. A tab that shows them asks again then."""
    owner, acme, host = open_door.tab_here(), open_door.tab("acme"), open_door.server.host

    def mark(tab: Client = owner) -> str | None:
        return json.loads(tab.ask("GET", "/api/home?poll=1")[1]).get("machines_mark")

    def turn_off() -> None:
        assert owner.told("/api/machines/switch", {"on": False})["on"] is False

    [one] = owner.told("/api/machines/state")["paired"]
    code = owner.told("/api/machines/code", {})["code"]
    marks = [mark()]
    assert mark() == marks[0] == mark(open_door.tab()) and mark(acme) is None
    for change in (lambda: owner.told("/api/machines/code", {}), lambda: setattr(host, "trouble", "Something stands against it."),
                   lambda: owner.told("/api/machines/remove", {"id": one["id"]}), turn_off):
        ui_world.let_the_clock_tick()
        change()
        marks.append(mark())
    assert len(set(marks)) == len(marks) - 1, "a code in place of an open one says the same"
    assert all(len(one) == 16 for one in marks) and code not in marks
    monkeypatch.setattr(door, "RELEASED", False)
    host.trouble = "Something else stands against it."  # Home is kept until something that it names changes
    assert mark() is None


def test_a_login_of_the_door_ends_with_its_accounts_place(open_door, vault):
    acme, personal = open_door.tab("acme"), open_door.tab()
    approved_without_acme(vault)
    assert looks(acme) == (403, "access") and looks(personal) == (200, None)
    assert of_the_door(vault) == ["personal"]
    answer = open_door.visitor.open("my-laptop", open_door.address, "acme", f"{open_door.server.origin}/", "my-notes")
    assert (answer.reason, answer.link) == ("account", None)


def test_a_login_of_the_door_lives_beside_the_pages_own(open_door, vault):
    """Through a request at the page's port, a link given there and one that
    is used, each of which looks at every login, and a server that starts."""
    tab, unused = open_door.tab("acme"), open_door.link()
    here = open_door.tab_here()
    open_door.server.session.new_token("personal")
    assert looks(here) == looks(tab) == (200, None)
    for _ in range(2):
        was = open_door.door
        open_door.restarts()
        assert open_door.door == was and looks(here) == looks(tab) == (200, None)
    assert tab.told("/api/look")["elsewhere"]["visitor"] == "desk-pc"
    assert Client(open_door.door, open_door.ways_in["door"]).told("/api/login", {"token": unused})["elsewhere"]["visitor"] == "desk-pc"


def test_the_owners_server_goes_on_with_the_door_of_a_work_sessions(vault, tmp_path, released):
    """Whoever starts a server opens the door that the switch says is open;
    only the owner's own may turn it."""
    opened = OpenDoor(tmp_path, account="acme")
    try:
        opened.server.host.turn_on()
        opened.pairs(opened.visitor)
        tab, was = opened.tab("acme"), opened.door
        assert opened.tab_here().ask("POST", "/api/machines/switch", {"on": False})[0] == 403
        opened.restarts("personal")
        assert opened.door == was and looks(tab) == (200, None)
        assert opened.tab_here().told("/api/machines/state")["on"] is True
    finally:
        opened.closes()


def test_a_tab_at_the_door_keeps_its_machine_paired(open_door):
    tab, now = open_door.tab(), time.time()
    open_door.server.session.clock = lambda: now + 6 * DAY
    assert looks(tab) == (200, None)
    assert [one.used for one in open_door.server.host.pairings()] == [dt.datetime.fromtimestamp(now + 6 * DAY, dt.timezone.utc).date()]


def test_a_tab_at_the_door_that_nobody_uses_is_heard_there_and_counts_as_open(open_door):
    tab, session = open_door.tab(), open_door.server.session
    keyless = Client(open_door.door, open_door.ways_in["door"])

    def pings(origin: str) -> int:
        standing = ("X-Erudition-Standing", f"{id_of(tab.key)} {proof_for(tab.key, origin, 'standing')}")
        return keyless.ask("POST", "/api/ping", {"page": "a", "nonce": NONCE}, standing)[0]

    assert pings(open_door.server.origin) == 403 and not session.has_pages()
    assert pings(open_door.address) == 200 and session.has_pages()
    removed(open_door)
    assert pings(open_door.address) == 403


def test_a_tab_that_closes_at_the_door_sends_what_it_held(open_door, vault):
    """An approved draft and a line for the inbox, for the door's address."""
    draft_today(vault)
    tab, page = open_door.tab(), open_door.server.origin
    keyless = Client(open_door.door, open_door.ways_in["door"])
    assert keyless.told("/api/hello", {"id": id_of(tab.key), "nonce": NONCE})["proof"] == proof_for(tab.key, open_door.address)
    held = {"approve": ["b1"], "expected": DRAFTS}
    for origin, status in ((page, 403), (open_door.address, 200)):
        goodbye = ("X-Erudition-Leaving", f"{id_of(tab.key)} {proof_for(tab.key, origin, 'leaving')}")
        said = [keyless.ask("POST", path, body, goodbye) for path, body in (("/api/capture", CAPTURED), ("/api/drafts", held), ("/api/bye", {"page": "a"}))]
        assert [one[0] for one in said] == [status] * 3
        inbox = "".join(note.read_text(encoding="utf-8") for note in (vault / "00-Inbox").rglob("*.md"))
        assert (CAPTURED["text"] in inbox, bool(left_behind(vault)["verdicts"])) == (status == 200,) * 2
    assert json.loads(said[1][1]) == answer(approved=["b1"]) and looks(tab) == (200, None)


# --- two machines (v22/01) --------------------------------------------------------------------
#
# Two server processes, my-laptop's and desk-pc's, each with a vault of its own, and between them
# `ui_world`'s made-up tailnet in place of Tailscale. What the real one does is the ticket's check 14.


class Browser(Client):
    """Desk-pc's browser at the address that a link leads to."""

    def __init__(self, tailnet: ui_world.Tailnet, link: str):
        self.address, _, self.token = link.partition("/#login=")
        self.name, _, port = self.address.removeprefix("https://").partition(":")
        super().__init__(int(port), [("Host", f"{self.name}:{port}"), ("Origin", self.address)])
        self.tailnet = tailnet

    def connect(self) -> http.client.HTTPConnection:
        connection = http.client.HTTPConnection(self.name, self.port, timeout=20)
        trusts = ssl.create_default_context(cafile=self.tailnet.trusted)
        connection.sock = trusts.wrap_socket(ui_world.dialer(self.tailnet.folder, self.tailnet.port)(self.name, self.port, 5), server_hostname=self.name)
        return connection

    def logs_in(self) -> dict:
        said = self.told("/api/login", {"token": self.token})
        self.key = said["key"]
        return said


@pytest.fixture
def machines(tmp_path, vault, monkeypatch):
    both = ui_world.Machines(tmp_path, vault, range(*OWN_PORTS), _own_doors()[1])
    both.within = ui_world.PATIENT
    for name, its_vault in both.vaults.items():
        with monkeypatch.context() as its:
            its.setenv("ERUDITION_HOST", name)
            for account in ("personal", "acme"):
                result_from(its_vault, 1, failed=False, account=account, host=name)
    yield both
    both.closes()


def of_machine(server: Ui, what: str, **body: object) -> dict:
    status, text, _ = server.ask("POST", f"/api/machines/{what}", body)
    assert status == 200, text
    return json.loads(text)


def pairs(machines: ui_world.Machines, host: Ui, visitor: Ui, name: str) -> None:
    """Desk-pc, say, with my-laptop, as a person does it at both."""
    assert of_machine(host, "switch", on=True)["why"] is None
    machines.sync()
    code = of_machine(host, "code")["code"]
    assert of_machine(visitor, "pair", machine=name, code=code) == {"reason": None, "detail": None}


def test_each_machine_opens_the_others_page_for_whoever_asks(start, machines):
    ui_world.write(machines.vaults["desk-pc"], "01-Projects/Orchard/Orchard.md", ui_world.project("active", "", "- [ ] Prune\n"))
    servers = {name: start(env=machines.environment(name)) for name in machines.vaults}
    for server in servers.values():
        server.login()
    for name, other in (("my-laptop", "desk-pc"), ("desk-pc", "my-laptop")):
        host, visitor, vaults = servers[name], servers[other], machines.vaults
        assert next(row for row in visitor.home()["rail"]["machines"] if row["name"] == name)["paired"] is False
        pairs(machines, host, visitor, name)
        row = next(row for row in visitor.home()["rail"]["machines"] if row["name"] == name)
        assert (row["has_page"], row["paired"]) == (True, True)
        for account, projects in (("personal", {"Bakery", "Garden", *(["Orchard"] if name == "desk-pc" else [])}), ("acme", {"Bakery"})):
            link = of_machine(tab(visitor, vaults[other], account), "open", machine=name)["link"]
            assert link.startswith(f"https://{name}.{ui_world.TAILNET}:")
            opened = Browser(machines.tailnet, link)
            assert opened.logs_in()["elsewhere"] == {"host": name, "visitor": other, "page": f"http://127.0.0.1:{visitor.port}/", "vault": vaults[other].name}
            there = json.loads(opened.ask("GET", "/api/home")[1])
            assert {project["name"] for project in there["projects"]["projects"]} == projects and there.get("viewer") == (None if account == "personal" else account)
            assert opened.ask("POST", "/api/machines/open", {"machine": other})[0] == 403
    assert {state(vault)["port"] for vault in machines.vaults.values()} == {server.port for server in servers.values()}


def test_why_another_machines_page_didnt_open(start, machines):
    """The seven reasons, each for its cause and in 6 s. A work account is
    told the reason and no word of the system's."""
    machines.within = 5
    host, visitor = (start(env=machines.environment(name)) for name in ("my-laptop", "desk-pc"))
    host.login(), visitor.login()
    pairs(machines, host, visitor, "my-laptop")
    acme, seen = tab(visitor, machines.vaults["desk-pc"], "acme"), {}
    laptop, desk = (machines.tailnet.machine(name) for name in ("my-laptop", "desk-pc"))

    def opens(cause: str, by: Ui = acme) -> None:
        begun = time.monotonic()
        said = of_machine(by, "open", machine="my-laptop")
        assert time.monotonic() - begun < 6 and set(said) == {"link", "reason", "detail"}, cause
        assert (said["link"] is None) == (said["reason"] is not None) and (by is visitor or said["detail"] is None)
        seen[cause] = said["reason"]

    opens("nothing")
    desk.becomes(backend="Stopped")
    opens("Tailscale is stopped here")
    desk.becomes(backend="Running")
    laptop.becomes(online=False)
    opens("it sleeps")
    laptop.becomes(online=True)
    serve = laptop.is_now["serve"]
    laptop.becomes(serve={**serve, "Web": {at: {"Handlers": {**web["Handlers"], "/x": {"Proxy": "http://127.0.0.1:9"}}} for at, web in serve["Web"].items()}})
    opens("something else is at the entry too")
    opens("the same, for the owner", visitor)
    laptop.becomes(serve=serve)
    approved_without_acme(machines.vaults["my-laptop"])
    opens("the account has no access there")
    of_machine(host, "switch", on=False)
    opens("it was turned off")
    laptop.plays("drops")
    opens("off, on a machine that doesn't say no")
    laptop.plays()
    of_machine(host, "switch", on=True)
    host.process.kill()
    host.process.wait(10)
    opens("the page's server crashed")
    host = start(env=machines.environment("my-laptop")).login()
    [pairing] = of_machine(host, "state")["paired"]
    of_machine(host, "remove", id=pairing["id"])
    opens("the pairing was removed there")
    opens("and it is known here now")
    assert seen == {"nothing": None, "Tailscale is stopped here": "here", "it sleeps": "away", "something else is at the entry too": "other", "the same, for the owner": "other",
                    "the account has no access there": "account", "it was turned off": "off", "off, on a machine that doesn't say no": "off",
                    "the page's server crashed": "stopped", "the pairing was removed there": "unpaired", "and it is known here now": "unpaired"}


def test_who_may_ask_about_other_machines(start, machines):
    """A work login is told whether the page is open and may open another's;
    the browser of a thread is its agent's too, and opens none (D20)."""
    host, visitor = (start(env=machines.environment(name)) for name in ("my-laptop", "desk-pc"))
    host.login(), visitor.login()
    pairs(machines, host, visitor, "my-laptop")
    vault = machines.vaults["desk-pc"]
    assert of_machine(tab(host, machines.vaults["my-laptop"], "acme"), "state")["paired"] == [], "nothing there says yet that acme is used on desk-pc"
    of_machine(visitor, "switch", on=True)
    machines.sync()
    acme, thread = tab(host, machines.vaults["my-laptop"], "acme"), tab(visitor, vault, "acme", "t-1")
    assert of_machine(acme, "state") == {"may_change": False, "on": True, "paired": [{"name": "desk-pc"}]}
    whole = of_machine(host, "state")
    assert whole["may_change"] is True and whole["address"].startswith("https://my-laptop.") and [one["name"] for one in whole["paired"]] == ["desk-pc"]
    for what, body in (("switch", {"on": False}), ("code", {}), ("remove", {"id": whole["paired"][0]["id"]}), ("pair", {"machine": "desk-pc", "code": "A" * 8}), ("other", {})):
        status, text, _ = acme.ask("POST", f"/api/machines/{what}", body)
        assert status == 403 and "reason" not in json.loads(text), what
    assert of_machine(host, "state") == whole
    for page in (thread, tab(visitor, vault, "personal", "t-2")):
        status, text, _ = page.ask("POST", "/api/machines/open", {"machine": "my-laptop"})
        assert (status, json.loads(text)["reason"]) == (403, "thread")
    for name in ("nobody", "desk-pc", "../my-laptop"):
        assert visitor.ask("POST", "/api/machines/open", {"machine": name})[0] == visitor.ask("POST", "/api/machines/pair", {"machine": name, "code": "A" * 8})[0] == 404
    assert host.ask("POST", "/api/machines/other", {})[0] == 404 and host.ask("POST", "/api/machines/switch", {"on": 1})[0] == 400


@pytest.mark.parametrize("released", [False, True])
def test_while_it_is_off_nothing_changes(start, tmp_path, vault, released):
    """No door, no call of Tailscale and no word to other machines, however
    the page is used. In a release that shuts it nothing turns it on: neither
    the page, nor a file that somebody wrote, nor a pairing."""
    machines = ui_world.Machines(tmp_path, vault, range(*OWN_PORTS), _own_doors()[1], released)
    try:
        if not released:
            switch = {"on": True, "port": _own_doors()[1].start, "name": f"my-laptop.{ui_world.TAILNET}", "entries": [], "pairings": []}
            ui_world.write(vault, ".erudition/ui-machines.json", json.dumps(switch))
            ui_world.paired(vault, "desk-pc")
            ui_world.with_page(vault, "desk-pc", f"https://desk-pc.{ui_world.TAILNET}:{_own_doors()[1].start}")
        files = {path.name: path.read_bytes() for path in [*vault.glob(".erudition/ui-[mp]*"), *vault.glob("System/health/*")]}
        server = start(env=machines.environment("my-laptop"), door_look=0.1).login()
        server.home()
        for what, body in (("switch", {"on": True}), ("code", {}), ("pair", {"machine": "desk-pc", "code": "A" * 8}), ("open", {"machine": "desk-pc"}), ("state", {})):
            if not released:
                status, text, _ = server.ask("POST", f"/api/machines/{what}", body)
                assert (status, json.loads(text)["reason"]) == (403, "unreleased")
        if released:
            assert of_machine(server, "state")["on"] is False and of_machine(server, "code")["code"] is None
        assert server.home()["rail"]["machines"][0].get("paired") in (None, False)
        time.sleep(0.5)
        assert machines.tailnet.machine("my-laptop").asked == [] and machines.tailnet.passed == []
        for port in _own_doors()[1]:
            with pytest.raises(OSError):
                socket.create_connection(("127.0.0.1", port), 0.2).close()
        assert {path.name: path.read_bytes() for path in [*vault.glob(".erudition/ui-[mp]*"), *vault.glob("System/health/*")]} == files
    finally:
        machines.closes()


def is_open(opened: Browser) -> bool:
    try:
        return opened.ask("GET", "/api/home?poll=1")[0] == 200
    except OSError:
        return False


@pytest.mark.parametrize("ends", ["killed", "another version", "the owner takes over"])
def test_the_door_comes_back_at_its_address(start, machines, ends):
    """With the server before it slow to leave: it looks once a second whether
    it was told to stop, and holds the door's port until then. A tab that is
    open on the other machine goes on."""
    vault, laptop = machines.vaults["my-laptop"], machines.tailnet.machine("my-laptop")
    host, visitor = start(env=machines.environment("my-laptop"), tick=1).login(), start(env=machines.environment("desk-pc")).login()
    pairs(machines, host, visitor, "my-laptop")
    opened = Browser(machines.tailnet, of_machine(visitor, "open", machine="my-laptop")["link"])
    opened.logs_in()
    before, asked = (of_machine(host, "state")["address"], laptop.entries), len(laptop.changes)
    if ends == "killed":
        host.process.kill()
        host.process.wait(10)
    elif ends == "another version":
        (vault / ".erudition/ui.json").write_text(json.dumps({**state(vault), "version": "0.1.0"}), encoding="utf-8")
    else:
        quits(host, vault)
        host = start(env=machines.environment("my-laptop", ".claude-acme"), tick=1).login()
        ui_world.until(lambda: is_open(opened))
        assert of_machine(host, "state")["on"] is True and "address" not in of_machine(host, "state")
    after = start(env=machines.environment("my-laptop")).login()
    ui_world.until(lambda: is_open(opened))
    assert (of_machine(after, "state")["address"], laptop.entries) == before and len(laptop.changes) == asked
    host.ends()
    assert is_open(opened) and of_machine(visitor, "open", machine="my-laptop")["reason"] is None


@pytest.mark.parametrize("argv", [(), ("--background", "--no-open")], ids=["in a terminal", "in the background"])
def test_a_server_stays_while_other_machines_may_open_its_page(start, machines, argv):
    """The switch is on before a server begins that would end so soon: a busy
    machine can need longer than that to press it."""
    vault = machines.vaults["my-laptop"]
    before = start(env=machines.environment("my-laptop")).login()
    of_machine(before, "switch", on=True)
    quits(before, vault)
    host = start(*argv, env=machines.environment("my-laptop"), bye=0.3, unused=1)
    if argv:
        ui_world.until(lambda: (vault / ".erudition/ui.json").exists())
        host.port = state(vault)["port"]
        host.key = tab(host, vault, "personal").key
    else:
        host.login()
    host.ask("POST", "/api/bye", {"page": "a"})
    time.sleep(2)
    assert host.process.poll() is None and of_machine(host, "switch", on=False)["on"] is False
    assert host.ends() == 0


def test_back_finds_the_server_that_another_page_was_opened_from(start, machines):
    """The visitor's own, in a terminal: its only tab went to the other
    machine. One that opened nothing ends."""
    host = start(env=machines.environment("my-laptop")).login()
    visitor = start(env=machines.environment("desk-pc"), bye=0.3).login()
    pairs(machines, host, visitor, "my-laptop")
    assert of_machine(visitor, "open", machine="my-laptop")["link"]
    visitor.ask("POST", "/api/bye", {"page": "a"})
    time.sleep(2)
    assert visitor.process.poll() is None and visitor.home()["rail"]
    quits(visitor, machines.vaults["desk-pc"])
    again = start(env=machines.environment("desk-pc"), bye=0.3).login()
    of_machine(host, "switch", on=False)
    assert of_machine(again, "open", machine="my-laptop")["reason"] == "off"
    again.ask("POST", "/api/bye", {"page": "a"})
    assert again.ends() == 0
