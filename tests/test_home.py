"""The home screen's data (v13/04): `home.build` over `ui_world`, a vault with
every case in it. The expected document is written by hand."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os

import pytest
from hypothesis import given
from hypothesis import strategies as st

import erudition
import ui_world
from erudition import access, door, home, logline, pending, render
from erudition.manifest import load_manifest
from ui_world import NOW

FROM_SOURCE = {"state": "source", "message": None, "fix": None, "line": "Runs from source; update it there.", "installed": erudition.__version__, "to": None, "button": None, "looked": None}
"""What this machine's row says of the Erudition that runs the tests."""


@pytest.fixture
def vault(tmp_path, monkeypatch):
    return ui_world.build(tmp_path, monkeypatch)


def build(vault, minutes: float = 0) -> dict:
    return home.build(ui_world.config(), NOW + dt.timedelta(minutes=minutes), home.SeenStore(vault))


def add_log(vault, line: str, day: str = "2026-03-10") -> None:
    path = vault / f"Daily/{day}.md"
    path.write_text(path.read_text(encoding="utf-8").replace("## Log\n", f"## Log\n{line}\n"), encoding="utf-8")


def new_lines(doc: dict) -> list[str]:
    found = [line["what"] for day in doc["activity"]["days"] for group in day["projects"]
             for line in group["lines"] if line["new"]]
    assert doc["activity"]["new_count"] == len(found)
    return found


# --- the whole document ------------------------------------------------------------


def test_the_document(vault):
    doc = build(vault)
    json.dumps(doc)

    def note(rel: str) -> dict:
        return {"path": rel, "open": str(vault / rel)}

    here = {"host": "my-laptop", "account": "personal", "checked_at": "2026-03-10T06:00:00Z"}
    ok = {"state": "ok", "message": None, "fix": None}

    def line(key, what, outcome="", source="manual", account=""):
        return {"key": key, "what": what, "outcome": outcome, "source": source, "account": account, "at": "2026-03-10", "new": False}

    by_hand = hashlib.sha256(b"2026-03-10 - [[Bakery]] Fixed the form rejecting long names (manual)").hexdigest()[:16]
    assert doc["activity"] == {**ok, "new_count": 0, "days": [{
        "date": "2026-03-10", "note": note("Daily/2026-03-10.md"), "projects": [
            {"name": "Bakery", "note": note("01-Projects/Bakery/Bakery.md"), "commits": 22, "lines": [
                line(by_hand, "Fixed the form rejecting long names"),
                line("s1", "Fixed the order form", "Live, two orders resent", "session", "acme")]},
            {"name": "Garden", "note": note("01-Projects/Garden/Garden.md"), "commits": 0, "lines": [
                line("g1", "Checked the frost dates", "Last frost around 20 April")]},
        ]}]}

    diff = ["+ zone shared/recipes", "+ notes shared/recipes 01-Projects/Garden", "+ grant acme shared/recipes read"]
    assert sorted(doc["access"].pop("pending_lines")) == sorted(diff)
    assert doc["access"] == {**ok, "in_force": [
        {"account": "personal", "everything": True, "zones": []},
        {"account": "acme", "everything": False,
         "zones": [{"zone": "professional/acme", "allow": ["read", "write", "log"]}]}]}

    items = doc["needs_you"].pop("items")
    assert doc["needs_you"] == ok
    assert sorted(items[3].pop("detail").splitlines()) == [
        "New zone: shared/recipes", "acme gets access to shared/recipes: read", "shared/recipes, its notes: 01-Projects/Garden"]
    draft1 = "- [[Bakery]] Planned the holiday menu (auto:session, acme) ^d1"
    draft2 = "- [[Garden]] Labelled the photos → 41 photos (auto:session) ^d2"
    assert items == [
        {"kind": "check", "title": "Skills failed on this machine", "detail": "not linked: recipes", "note": None,
         "command": "erudition bootstrap", "fix": "erudition bootstrap", **here},
        {"kind": "check", "title": "Commands failed on this machine", "detail": "git not found", "note": None,
         "command": None, "fix": "install it: brew install git", **here},
        {"kind": "check", "title": "Settings failed on desk-pc", "note": None,
         "detail": "This is my-laptop. Run it on desk-pc; the result arrives with the vault's next sync.",
         "command": "erudition doctor", "fix": None, "host": "desk-pc", "account": "personal",
         "checked_at": "2026-03-09T20:00:00Z"},
        {"kind": "access", "title": "An access change waits for your approval", "note": None, "command": None},
        {"kind": "blocked", "title": "Bakery is blocked", "detail": "Waiting for the price list",
         "note": note("01-Projects/Bakery/Bakery.md"), "command": None, "project": "Bakery"},
        {"kind": "machine", "title": "attic has never reported", "note": None, "detail": (
            "This is my-laptop. Run it on attic, with Erudition 0.13.0 or newer; the result arrives with the vault's next "
            "sync.\nIf attic was renamed or is gone, remove [hosts.attic] from System/machines.toml."),
         "command": "erudition doctor", "host": "attic", "checked_at": None},
        {"kind": "machine", "title": "old-pc has stopped reporting", "note": None, "detail": (
            "This is my-laptop. Run it on old-pc, with Erudition 0.13.0 or newer; the result arrives with the vault's next "
            "sync.\nIf old-pc was renamed or is gone, remove [hosts.old-pc] from System/machines.toml."),
         "command": "erudition doctor", "host": "old-pc", "checked_at": "2026-03-01T07:00:00Z"},
        {"kind": "draft", "title": "Planned the holiday menu", "detail": None, "note": note("Daily/2026-03-05.md"),
         "command": None, "id": "d1", "date": "2026-03-05", "project": "Bakery", "what": "Planned the holiday menu",
         "outcome": "", "account": "acme", "line": draft1},
        {"kind": "draft", "title": "Labelled the photos", "detail": "41 photos", "note": note("Daily/2026-03-10.md"),
         "command": None, "id": "d2", "date": "2026-03-10", "project": "Garden", "what": "Labelled the photos",
         "outcome": "41 photos", "account": "", "line": draft2},
    ]

    def reported(host, state, checked_at=None, failed=(), warned=(), version="0.12.0"):
        accounts = {"personal": {"checked_at": checked_at, "failed": list(failed), "warned": list(warned)}}
        return {"host": host, "this_machine": host == "my-laptop", "state": state, "pin": "0.13.0",
                "erudition": version if checked_at else None, "accounts": accounts if checked_at else {}}

    problem = {"account": "personal", "checked_at": "2026-03-10T06:00:00Z"}
    assert doc["health"] == {
        **ok, "pin": "0.13.0", "installed": erudition.__version__, "doctor_checked_at": "2026-03-10T06:00:00Z",
        "lint": {"errors": 0, "warnings": 0, "checked_at": "2026-03-10T03:00:00Z"},
        "machines": [
            reported("my-laptop", "failed", "2026-03-10T06:00:00Z", ["Skills", "Commands"], ["Version"], "0.13.0"),
            reported("attic", "never"),
            reported("desk-pc", "failed", "2026-03-09T20:00:00Z", ["Settings"], ["Version"]),
            reported("old-pc", "silent", "2026-03-01T07:00:00Z", ["Settings"])],
        "problems": [
            {"name": "Skills", "status": "fail", "detail": "not linked: recipes", "fix": "erudition bootstrap", **problem},
            {"name": "Commands", "status": "fail", "detail": "git not found", "fix": "install it: brew install git",
             **problem},
            {"name": "Version", "status": "warn", "detail": "0.12.0 installed, the vault expects 0.13.0", "fix": None,
             **problem}]}

    assert doc["projects"] == {**ok, "projects": [
        {"name": "Garden", "note": note("01-Projects/Garden/Garden.md"), "status": "building", "blocked": "",
         "next": ["Check the two beds", "Order seeds", "Compost"], "open_count": 4, "next_count": 2, "board": None},
        {"name": "Bakery", "note": note("01-Projects/Bakery/Bakery.md"), "status": "paused",
         "blocked": "Waiting for the price list", "next": ["Holiday menu page"], "open_count": 1, "next_count": 1, "board": None}]}
    assert {key: doc[key] for key in ("schema", "generated_at", "day", "host", "erudition")} == {
        "schema": 2, "generated_at": "2026-03-10T09:00:00+01:00", "day": "2026-03-10", "host": "my-laptop", "erudition": erudition.__version__}


def acme(vault) -> access.AccountView:
    lock = access.load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    return access.AccountView("acme", lock, vault)


def test_the_day_is_the_one_where_the_page_runs(vault):
    """Half past midnight there is still yesterday in UTC."""
    now = NOW.replace(hour=0, minute=30)
    assert now.astimezone(dt.timezone.utc).date() < now.date()
    assert home.build(ui_world.config(), now, home.SeenStore(vault, None))["day"] == now.date().isoformat()


def test_the_document_of_a_work_account(vault):
    ui_world.with_acme(vault)
    doc = home.build(ui_world.config(), NOW, home.SeenStore(vault, "acme"), acme(vault))
    json.dumps(doc)
    ok = {"state": "ok", "message": None, "fix": None}
    bakery = {"path": "01-Projects/Bakery/Bakery.md", "open": str(vault / "01-Projects/Bakery/Bakery.md")}
    advice = "Run `erudition doctor --scope acme` from the personal account."
    by_hand = hashlib.sha256(b"2026-03-10 - [[Bakery]] Fixed the form rejecting long names (manual)").hexdigest()[:16]
    here = {"account": "acme", "checked_at": "2026-03-10T05:00:00Z", "detail": advice, "fix": None}
    assert {key: value for key, value in doc.items() if key not in ("rail", "waiting", "about")} == {
        "update": FROM_SOURCE,
        "viewer": "acme", "schema": 2, "generated_at": "2026-03-10T09:00:00+01:00", "day": "2026-03-10", "host": "my-laptop",
        "erudition": erudition.__version__,
        "needs_you": {**ok, "items": [
            {"kind": "check", "title": "Settings failed on this machine", "note": None, "command": None, "host": "my-laptop",
             **here},
            {"kind": "check", "title": "Skills failed on desk-pc", "note": None, "command": None, "host": "desk-pc",
             **here, "checked_at": "2026-03-09T20:00:00Z"},
            {"kind": "blocked", "title": "Bakery is blocked", "detail": "Waiting for the price list", "note": bakery,
             "command": None, "project": "Bakery"},
            {"kind": "draft", "title": "Planned the holiday menu", "detail": None, "note": None, "command": None, "id": "d1",
             "date": "2026-03-05", "project": "Bakery", "what": "Planned the holiday menu", "outcome": "",
             "account": "acme", "line": "- [[Bakery]] Planned the holiday menu (auto:session, acme) ^d1"}]},
        "activity": {**ok, "new_count": 0, "days": [{"date": "2026-03-10", "note": None, "projects": [
            {"name": "Bakery", "note": bakery, "commits": 22, "lines": [
                {"key": by_hand, "what": "Fixed the form rejecting long names", "outcome": "", "source": "manual",
                 "account": "", "at": "2026-03-10", "new": False},
                {"key": "s1", "what": "Fixed the order form", "outcome": "Live, two orders resent", "source": "session",
                 "account": "acme", "at": "2026-03-10", "new": False}]}]}]},
        "health": {
            **ok, "pin": "0.13.0", "installed": erudition.__version__, "doctor_checked_at": "2026-03-10T05:00:00Z",
            "lint": {"errors": 0, "warnings": 0, "checked_at": "2026-03-10T07:00:00Z"},
            "machines": [
                {"host": "my-laptop", "this_machine": True, "state": "failed", "pin": "0.13.0", "erudition": "0.13.0",
                 "accounts": {"acme": {"checked_at": "2026-03-10T05:00:00Z", "failed": ["Settings"], "warned": ["Version"]}}},
                {"host": "desk-pc", "this_machine": False, "state": "failed", "pin": "0.13.0", "erudition": "0.12.0",
                 "accounts": {"acme": {"checked_at": "2026-03-09T20:00:00Z", "failed": ["Skills"], "warned": []}}}],
            "problems": [{"name": "Settings", "status": "fail", **here}, {"name": "Version", "status": "warn", **here}]},
        "access": {**ok, "pending_lines": [], "in_force": [
            {"account": "acme", "everything": False,
             "zones": [{"zone": "professional/acme", "allow": ["read", "write", "log"]}]}]},
        "projects": {**ok, "projects": [
            {"name": "Bakery", "note": bakery, "status": "paused", "blocked": "Waiting for the price list",
             "next": ["Holiday menu page"], "open_count": 1, "next_count": 1, "board": None}]}}


def test_a_line_that_starts_with_a_time_carries_it(vault):
    add_log(vault, "- [[Garden]] 9:05 Watered the beds (manual) ^t1")
    add_log(vault, "- [[Garden]] 25:99 is no time (manual) ^t2")
    add_log(vault, "- [[Garden]] 14:20-15:00 Planted (manual) ^t3")
    found = {line["key"]: (line["at"], line["what"]) for day in build(vault)["activity"]["days"] for group in day["projects"]
             for line in group["lines"]}
    assert found["t1"] == ("2026-03-10T09:05", "Watered the beds"), "the page shows the time beside the line"
    assert found["t2"] == ("2026-03-10", "25:99 is no time") and found["g1"][0] == "2026-03-10"
    assert found["t3"] == ("2026-03-10T14:20", "14:20-15:00 Planted")


def test_what_is_new_is_kept_per_account(vault):
    def acmes(minutes: float) -> dict:
        return home.build(ui_world.config(), NOW + dt.timedelta(minutes=minutes), home.SeenStore(vault, "acme"), acme(vault))

    build(vault)
    add_log(vault, "- [[Bakery]] A (manual) ^a")
    assert new_lines(acmes(1)) == []
    add_log(vault, "- [[Bakery]] B (manual) ^b")
    assert new_lines(acmes(5)) == ["B"]
    assert sorted(new_lines(build(vault, 6))) == ["A", "B"]


def test_a_zone_to_read_and_not_to_log_shows_the_project_alone(vault):
    """The live manifest grants acme `read` on Garden's zone; approve it."""
    access.write_lock(vault, load_manifest(vault).access)
    doc = home.build(ui_world.config(), NOW, home.SeenStore(vault, "acme"), acme(vault))
    assert [p["name"] for p in doc["projects"]["projects"]] == ["Garden", "Bakery"]
    assert [i["id"] for i in doc["needs_you"]["items"] if i["kind"] == "draft"] == ["d1"]
    assert [g["name"] for day in doc["activity"]["days"] for g in day["projects"]] == ["Bakery"]


def test_a_build_writes_only_the_seen_store(vault):
    def hashes() -> dict[str, str]:
        return {p.relative_to(vault).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in vault.rglob("*") if p.is_file()}

    before = hashes()
    build(vault)
    assert {rel for rel, value in hashes().items() if before.get(rel) != value} == {".erudition/ui-seen.json"}
    assert before.keys() <= hashes().keys()


# --- one broken part ----------------------------------------------------------------


def boom(*args, **kwargs):
    raise RuntimeError("broken on purpose")


@pytest.mark.parametrize("module, name, panels, item", [
    (logline, "read_log_lines", ["activity"], None),
    (home.health, "read_all", ["health"], "doctor's results"),
    (access, "approval_line", ["access"], "the access change"),
    (render, "build_model", ["projects"], "blocked projects"),
    (pending, "list_pending", [], "drafts"),
])
def test_a_broken_source_stays_in_its_panel(vault, monkeypatch, module, name, panels, item):
    """A source Needs you shares costs it that kind only, replaced by an
    item naming it."""
    normal = build(vault)
    monkeypatch.setattr(module, name, boom)
    doc = build(vault)

    for panel in ("activity", "health", "access", "projects"):
        if panel in panels:
            assert doc[panel] == {"state": "error", "message": "broken on purpose", "fix": None}
        else:
            assert doc[panel] == normal[panel]
    errors = [i for i in doc["needs_you"]["items"] if i["kind"] == "error"]
    assert [i for i in doc["needs_you"]["items"] if i["kind"] != "error"] == [
        i for i in normal["needs_you"]["items"] if i["kind"] not in {
            "doctor's results": ("check", "machine"), "the access change": ("access",),
            "blocked projects": ("blocked",), "drafts": ("draft",)}.get(item or "", ())]
    assert (f"Couldn't read {item}" in [i["title"] for i in errors]) == bool(item)


def test_needs_you_itself_failing_leaves_the_other_panels(vault, monkeypatch):
    normal = build(vault)
    monkeypatch.setattr(home._Home, "needs_you", boom)
    doc = build(vault)
    assert doc["needs_you"]["state"] == "error"
    assert all(doc[p] == normal[p] for p in ("activity", "health", "access", "projects"))


def test_a_manifest_that_cannot_be_read_is_named_in_every_panel(vault):
    (vault / "System/machines.toml").write_text("erudition_version = \n", encoding="utf-8")
    doc = build(vault)
    for panel in ("needs_you", "activity", "health", "access", "projects"):
        assert doc[panel]["state"] == "error" and "machines.toml" in doc[panel]["message"], panel


def test_a_daily_that_cannot_be_read_is_named(vault):
    (vault / "Daily/2026-03-08.md").write_bytes(b"## Log\n- \xff\xfe\n")
    doc = build(vault)
    assert doc["activity"]["state"] == "ok" and doc["activity"]["message"] == "Couldn't read Daily/2026-03-08.md"
    assert [i["title"] for i in doc["needs_you"]["items"] if i["kind"] == "error"] == [
        "Couldn't read a Daily note that may hold drafts"]


def test_a_broken_lock_is_an_item_and_an_error(vault):
    (vault / access.LOCK_PATH).write_text("<<<<<<< ours\n", encoding="utf-8")
    doc = build(vault)
    assert doc["access"]["state"] == "error" and "unreadable" in doc["access"]["message"]
    assert doc["access"]["fix"] == "erudition access approve"
    item, = [i for i in doc["needs_you"]["items"] if i["kind"] == "access"]
    assert "unreadable" in item["detail"]


# --- vaults that set less up ----------------------------------------------------------


def test_a_vault_without_a_note_interface(vault):
    manifest = vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        '[notes]\ninterface = "System/note-interface.toml"\n', ""), encoding="utf-8")
    doc = build(vault)
    assert doc["activity"]["state"] == doc["projects"]["state"] == "off"
    assert "[notes] interface" in doc["activity"]["message"]
    assert doc["health"]["state"] == doc["access"]["state"] == "ok"
    assert {i["kind"] for i in doc["needs_you"]["items"]} == {"check", "access", "machine"}
    assert doc["rail"]["state"] == "ok" and doc["rail"]["counts"]["log_today"] is None
    assert doc["rail"]["projects"] == [] and doc["rail"]["machines"]


def test_a_vault_without_a_manifest_or_an_access_table(tmp_path, monkeypatch):
    vault = tmp_path / "plain"
    (vault / "Memory").mkdir(parents=True)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    doc = build(vault)
    assert [doc[p]["state"] for p in ("needs_you", "activity", "health", "access", "projects")] == [
        "ok", "off", "off", "off", "off"]
    assert doc["needs_you"]["items"] == [] and doc["access"]["message"] == "one account, nothing to show"


def test_this_machine_without_a_result_is_not_an_item(vault):
    (vault / ".erudition/doctor/my-laptop/personal.json").unlink()
    doc = build(vault)
    assert doc["health"]["machines"][0]["state"] == "never" and doc["health"]["doctor_checked_at"] is None
    assert not [i for i in doc["needs_you"]["items"] if i.get("host") == "my-laptop"]


# --- what is new ------------------------------------------------------------------------


def test_new_means_not_shown_in_an_earlier_visit(vault):
    assert new_lines(build(vault)) == []
    add_log(vault, "- [[Garden]] A (manual) ^a")
    assert new_lines(build(vault, 5)) == ["A"]
    assert new_lines(build(vault, 10)) == ["A"]
    assert new_lines(build(vault, 45)) == []
    add_log(vault, "- [[Garden]] B (manual) ^b")
    assert new_lines(build(vault, 50)) == ["B"]


def test_a_rewritten_line_and_a_git_line_are_not_new(vault):
    build(vault)
    path = vault / "Daily/2026-03-10.md"
    path.write_text(path.read_text(encoding="utf-8").replace("Fixed the order form", "Rewrote the order form"),
                    encoding="utf-8")
    add_log(vault, "- [[Garden]] 3 commits → latest: x (auto:git) ^git-9")
    doc = build(vault, 5)
    assert new_lines(doc) == []
    assert {g["name"]: g["commits"] for g in doc["activity"]["days"][0]["projects"]} == {"Garden": 3, "Bakery": 22}


def test_the_days_since_the_last_visit_and_older_days_with_news(vault):
    """Back after two days: the commit-only day shows, the quiet older day
    doesn't until a new line lands in it."""
    two_days_ago = NOW - dt.timedelta(days=2)
    home.build(ui_world.config(), two_days_ago, home.SeenStore(vault))
    doc = build(vault)
    assert [day["date"] for day in doc["activity"]["days"]] == ["2026-03-10", "2026-03-08"]
    assert len(new_lines(doc)) == 3
    add_log(vault, "- [[Garden]] Found later (manual) ^late", "2026-03-05")
    assert [day["date"] for day in build(vault, 1)["activity"]["days"]] == ["2026-03-10", "2026-03-08", "2026-03-05"]


def test_lines_of_odd_shapes_are_listed(vault):
    home.build(ui_world.config(), NOW - dt.timedelta(days=5), home.SeenStore(vault))
    doc = build(vault)
    groups = {g["name"]: g["lines"] for g in doc["activity"]["days"][-1]["projects"]}
    assert doc["activity"]["days"][-1]["date"] == "2026-03-05"
    assert groups[""][0]["what"] == "a line by hand"
    assert (groups["Garden"][0]["what"], groups["Garden"][0]["outcome"]) == (
        "Moved the seed list", "Old list archived → kept a copy")


def test_copies_of_one_id_are_one_line_and_one_draft(vault):
    add_log(vault, "- [[Garden]] Checked the frost dates again (manual) ^g1")
    path = vault / "Daily/2026-03-10.md"
    path.write_text(path.read_text(encoding="utf-8") + ui_world.DRAFTS["2026-03-10"], encoding="utf-8")
    doc = build(vault)
    keys = [line["key"] for g in doc["activity"]["days"][0]["projects"] for line in g["lines"]]
    assert len(keys) == len(set(keys)) == 3
    assert [i["id"] for i in doc["needs_you"]["items"] if i["kind"] == "draft"] == ["d1", "d2"]


@pytest.mark.parametrize("text", ["", "[]", '{"schema": 1}', '{"schema": 1, "baseline": [], "shown": {}, "visit": '
                                  '"2026-03-01", "previous_visit": "2026-03-01", "last_build": "2026-03-01T00:00:00"}'])
def test_an_unusable_store_makes_nothing_new(vault, text):
    (vault / ".erudition/ui-seen.json").write_text(text, encoding="utf-8")
    assert new_lines(build(vault)) == []
    add_log(vault, "- [[Garden]] A (manual) ^a")
    assert new_lines(build(vault, 5)) == ["A"]


def test_a_store_that_cannot_be_written_still_gives_the_page(vault, monkeypatch):
    build(vault)
    add_log(vault, "- [[Garden]] A (manual) ^a")

    def refuse(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(home.dailynote, "write_atomic", refuse)
    doc = build(vault, 5)
    assert doc["activity"]["state"] == "ok" and new_lines(doc) == []


def test_the_store_forgets_lines_older_than_the_window_only(vault):
    build(vault)
    unreadable = vault / "Daily/2026-03-05.md"
    text = unreadable.read_bytes()
    unreadable.write_bytes(b"\xff")
    build(vault, 60)
    unreadable.write_bytes(text)
    assert new_lines(build(vault, 120)) == []
    build(vault, 20 * 24 * 60)
    assert json.loads((vault / ".erudition/ui-seen.json").read_text(encoding="utf-8"))["shown"] == {}


# --- parsing ----------------------------------------------------------------------------


def test_every_log_line_of_the_vault_survives_a_round_trip():
    lines = [line for text in [*ui_world.LOG.values(), *ui_world.DRAFTS.values()] for line in text.splitlines()]
    parsed = [(line, logline.parse_line(line)) for line in lines]
    assert [line for line, p in parsed if p is None] == ["- a line by hand"]
    for line, p in parsed:
        if p:
            assert logline.format_line(p.project, p.what, p.outcome, p.source, p.id, p.account) == line


_text = st.text(st.characters(blacklist_categories=("Cs", "Cc", "Zl", "Zp")), min_size=1).map(
    lambda s: logline.neutralise(s)).filter(bool)
_name = st.from_regex(r"[a-z0-9-]{1,12}", fullmatch=True)


@given(project=_text.map(lambda s: s.replace("[", "").replace("]", "").strip()).filter(bool), what=_text,
       outcome=st.just("") | _text, source=st.sampled_from(["manual", "session", "auto:git"]), id=st.just("") | _name,
       account=st.just("") | _name)
def test_any_line_survives_a_round_trip(project, what, outcome, source, id, account):
    p = logline.parse_line(logline.format_line(project, what, outcome, source, id, account))
    assert p is not None
    assert (p.project, p.what, p.outcome, p.source, p.id, p.account) == (project, what, outcome, source, id, account)


def test_home_never_loads_the_mcp_server(vault):
    import subprocess
    import sys

    code = "import erudition.home, sys; sys.exit('erudition.server' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], env=os.environ, timeout=60).returncode == 0


# --- the machines whose page can be opened (v22/01) -------------------------------------


DOOR = "https://desk-pc.tail0000.ts.net:21712"


def rows(vault, monkeypatch, viewer: access.AccountView | None = None) -> dict[str, dict]:
    doc = home.build(ui_world.config(), NOW, home.SeenStore(vault), viewer)
    assert "tail0000" not in json.dumps(doc)
    return {row["name"]: {key: row[key] for key in ("has_page", "paired") if key in row} for row in doc["rail"]["machines"]}


def test_a_machine_says_whether_its_page_can_be_opened_and_never_where(vault, monkeypatch):
    monkeypatch.setattr(door, "RELEASED", True)
    neither, unknown = {"has_page": False, "paired": False}, {"my-laptop": {}, "attic": {"has_page": False, "paired": False}}
    assert rows(vault, monkeypatch) == {**unknown, "desk-pc": neither, "old-pc": neither}
    ui_world.with_page(vault, "desk-pc", DOOR)
    ui_world.paired(vault, "desk-pc", "old-pc")
    assert rows(vault, monkeypatch) == {**unknown, "desk-pc": {"has_page": True, "paired": True}, "old-pc": {"has_page": False, "paired": True}}
    seen = rows(vault, monkeypatch, acme(vault))
    assert seen["my-laptop"] == {} and all(row == {"has_page": name == "desk-pc", "paired": name in ("desk-pc", "old-pc")} for name, row in seen.items() if name != "my-laptop")
    monkeypatch.setattr(door, "RELEASED", False)
    assert rows(vault, monkeypatch)["desk-pc"] == neither


def test_the_rail_says_that_pages_can_be_opened_only_once_that_is_released(vault, monkeypatch):
    """v22/06: by it the page draws the switch, and asks for its state. Until
    then a document is what it was, for either account."""
    def rail(viewer: access.AccountView | None = None) -> dict:
        return home.build(ui_world.config(), NOW, home.SeenStore(vault), viewer)["rail"]

    assert door.RELEASED is False and "opens_pages" not in rail() and "opens_pages" not in rail(acme(vault))
    monkeypatch.setattr(door, "RELEASED", True)
    assert rail()["opens_pages"] is rail(acme(vault))["opens_pages"] is True
