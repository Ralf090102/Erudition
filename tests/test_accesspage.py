"""Settings' "Account and access" (v21/20): the owner looks at a change of
access and applies it from the page. Who may ask is asked over HTTP of real
server processes, as in tests/test_ui_accounts.py, on `ui_world`, whose
manifest lets acme read one zone more than was approved. What a plan says and
writes is asked of `accesspage.Desk`, which the three routes lead to, on the
vault of tests/test_access_runs.py. How the tab looks is checked in
scripts/ui_checks/settings.py."""

from __future__ import annotations

import http.client
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

import own_temp
from erudition import access, access_plan, accesspage, changes, logline, syncing, ui
from erudition.config import load_config
from erudition.manifest import DEFAULT_MANIFEST_PATH
from test_access_plan import needs_modes, shut
from test_access_runs import HITS, LINKED_HIT, RUNS, Run, World, another_table, build, crafted, played, wider
from test_ui_accounts import session_starts, start_as, tab  # noqa: F401  (fixture)
from test_ui_server import Ui, start, state, vault  # noqa: F401  (fixtures)

READ_RECIPES = {"account": "acme", "zone": "shared/recipes", "allow": ["read", "log"]}
BODIES = ({}, {"grants": [READ_RECIPES]}, {"plan": "x", "offers": []}, b"[1]", b"{", b"")


def files(vault: Path) -> dict[str, bytes]:
    """What an approval writes: the manifest and the lock, and what is in the
    accounts' config folders."""
    folders = [path for path in Path.home().rglob("*") if path.is_file()]
    return {path.as_posix(): path.read_bytes() for path in (vault / DEFAULT_MANIFEST_PATH, vault / access.LOCK_PATH, *folders) if path.exists()}


def asked(page: Ui, path: str, body: object = None, **headers: str | None) -> tuple[int, dict]:
    status, text, _ = page.ask("POST", path, {} if body is None else body, **headers)
    return status, json.loads(text)


# --- who may ask ------------------------------------------------------------------------


@pytest.fixture
def owned(vault) -> Path:
    """Everything here can change who may read what."""
    assert own_temp.holds(Path.home(), vault)
    return vault


def refusals_of(page: Ui) -> set[tuple[int, str]]:
    """Every answer that every route gives to every body, a broken one too."""
    return {(status, json.dumps(said)) for path in [*accesspage.ROUTES, "/api/access/nothing"] for body in BODIES
            for status, said in [asked(page, path, body)]}


def test_only_a_personal_login_on_a_personal_server_may_ask(start_as, owned):
    personal = start_as("").login()
    status, said = asked(personal, "/api/access")
    assert status == 200 and said["state"] == "ok"
    acme, before = tab(personal, owned, "acme"), files(owned)
    refused = {(403, json.dumps({"error": accesspage.REFUSED}))}
    assert refusals_of(acme) == refusals_of(tab(personal, owned, "acme", "t-1")) == refused
    assert files(owned) == before


def test_on_a_work_sessions_server_nobody_may(start_as, owned):
    server = start_as("acme").login()
    personal, before = tab(server, owned, "personal"), files(owned)
    refused = {(403, json.dumps({"error": accesspage.REFUSED}))}
    assert refusals_of(personal) == refusals_of(server) == refused and files(owned) == before


def test_without_a_login_nobody_may(start_as, owned):
    server, before = start_as("").login(), files(owned)
    for path in accesspage.ROUTES:
        for key in (None, "wrong"):
            status, said = asked(server, path, {"grants": [READ_RECIPES]}, X_Erudition_Key=key)
            assert status == 403 and said["reason"] == "login"
    assert files(owned) == before


def test_a_login_for_a_thread_that_is_acmes_now_may_not(start_as, owned, tmp_path):
    """The agent of a work session sees the tab beside its thread. The session
    is bound in the file alone, as when the server wasn't told of it."""
    personal = start_as("").login()
    beside = tab(personal, owned, "personal", "t-1")
    session_starts(tmp_path, owned, ".claude", "t-1")
    assert asked(beside, "/api/access")[0] == 200
    session_starts(tmp_path, owned, ".claude-acme", "t-1")
    assert refusals_of(beside) == {(403, json.dumps({"error": accesspage.REFUSED}))}
    assert asked(personal, "/api/access")[0] == 200


# --- what a plan says -------------------------------------------------------------------
# In this process, on the vault that tests/test_access_runs.py builds: acme and zed, and
# three shared zones that nobody was granted.

ALPHA = {"account": "acme", "zone": "shared/alpha"}


@pytest.fixture
def world(tmp_path, monkeypatch) -> World:
    folder = tmp_path / "runs"
    folder.mkdir()
    built = build(folder, monkeypatch)
    assert own_temp.holds(Path.home(), built.vault)
    built.approve()
    return built


@pytest.fixture
def desk(world) -> accesspage.Desk:
    return accesspage.Desk(world.vault, 600, lambda written: None)


def says(lists: list[dict]) -> list[tuple[str, list[str], int]]:
    return [(one["says"], one["names"], one["count"]) for one in lists]


def test_a_grant_says_what_it_opens_and_what_could_join(desk):
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})
    notes = ["Shared/Alpha/Alpha.md", "Shared/Alpha/More.md"]
    assert plan["yours"] == ["acme gets access to shared/alpha: read"]
    assert plan["waiting"] == plan["dropped"] == plan["losses"] == plan["found"] == plan["opens"] == plan["others"] == []
    assert says(plan["gains"]) == [("acme can read 2 more notes", notes, 2)] and plan["nothing"] is False
    zone, file = plan["offers"]
    assert (zone["number"], zone["says"], zone["holds"]["names"]) == (0, "Let acme read all of shared/beta", ["Shared/Beta/One.md"])
    assert says(zone["gains"]) == [("acme can then read 2 more notes", ["Shared/Beta/One.md", "Shared/Beta/Two.md"], 2)]
    assert (file["number"], file["says"], file["from"]["names"]) == (1, "Add Notes/Linked.md to shared/alpha", ["Shared/Alpha/Alpha.md"])
    assert says(file["gains"]) == [("Everyone with access to shared/alpha then has it to this file too: acme (read)", [], 0)]


def test_a_file_offered_to_a_zone_names_whom_another_offer_lets_into_it(desk, world):
    """acme gets alpha and zed beta. A note of alpha links into beta, and one of beta links a file of nobody's."""
    world.write("Shared/Alpha/Alpha.md", "# Alpha\n\n[[One]]\n")
    world.write("Shared/Beta/One.md", "# One\n\n[[Linked]]\n")
    plan = desk.plan("tab", {"grants": [READS, {"account": "zed", "zone": "shared/beta", "allow": ["read"]}]})
    zone, file = plan["offers"]
    assert zone["says"] == "Let acme read all of shared/beta" and file["says"] == "Add Notes/Linked.md to shared/beta"
    assert says(file["gains"]) == [(
        "Everyone with access to shared/beta then has it to this file too: zed (read), and acme (read) if you let it read shared/beta", [], 0)]
    apply(desk, plan, 0, 1)
    lock = access.load_lock(world.vault)
    assert isinstance(lock, access.AccessTable)
    assert all(access.decide(lock, account, "Notes/Linked.md", "read", world.vault).allowed for account in ("acme", "zed"))


def test_a_plan_takes_several_rows_and_says_what_closes(desk):
    plan = desk.plan("tab", {"grants": [{"account": "acme", "zone": "professional/acme", "allow": ["read"]},
                                        {"account": "zed", "zone": "shared/garden", "allow": ["read", "write"]}]})
    assert plan["yours"] == ["acme's access to professional/acme changes to: read (before: read, write, add Log lines)",
                             "zed gets access to shared/garden: read, write"]
    note, garden = "01-Projects/Acme/Acme.md", "01-Projects/Garden/Garden.md"
    assert says(plan["losses"]) == [("acme can no longer change 1 note", [note], 1),
                                    ("acme can no longer add Log lines about 1 note", [note], 1)]
    assert says(plan["gains"]) == [("zed can read 1 more note", [garden], 1), ("zed can open 1 more repo", ["Garden"], 1),
                                   ("zed can change 1 more note", [garden], 1), ("zed can change files in 1 more repo", ["Garden"], 1)]


def test_an_offered_zone_opens_what_the_plan_with_it_would(desk, world):
    """Of a zone with a repo and a note that stays closed. `access_plan` says
    it of the whole vault."""
    world.write("Shared/Alpha/Alpha.md", "# Alpha\n\n[[Garden]]\n")
    world.write("01-Projects/Garden/Closed.md", "# Closed\n")
    world.write("01-Projects/Garden/Beds/Beds.md", "# Beds\n")
    world.write("01-Projects/Garden-Shed.md", "# Shed\n")
    world.swap("grants = [\n", 'deny = ["01-Projects/Garden/Closed.md"]\ngrants = [\n')
    world.approve()
    (offer,) = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})["offers"]
    plan = access_plan.plan_grants(world.vault, {("acme", "shared/alpha"): ["read"]})
    had, has = (one.gains["acme"]["read"] for one in (plan, access_plan.with_offers(plan, plan.offers.zone_offers)))
    assert says(offer["gains"]) == [
        ("acme can then read 2 more notes", [path for path in has.paths if path not in had.paths], has.count - had.count),
        ("acme can then open 1 more repo", list(has.repos), 1)]


def test_the_vault_is_not_gone_through_again_for_each_offer(desk, world, monkeypatch):
    """Ten zones are linked to; there are 300 notes in no zone."""
    world.write("Shared/Alpha/Alpha.md", "# Alpha\n\n" + "".join(f"[[Tool {n}]]\n" for n in range(10)))
    for n in range(300):
        world.write(f"Notes/Many/n{n}.md", "# Note\n")
    for n in range(10):
        world.write(f"Tools/{n}/Tool {n}.md", "# Tool\n")
    world.manifest.write_bytes(world.manifest.read_bytes() + "".join(f'\n[zones."shared/tool-{n}"]\nnotes = ["Tools/{n}"]\n' for n in range(10)).encode())
    world.approve()
    judged, decide = [], access.decide
    monkeypatch.setattr(access, "decide", lambda table, account, rel, *rest: judged.append(rel) or decide(table, account, rel, *rest))
    access_plan.plan_grants(world.vault, {("acme", "shared/alpha"): ["read"]}).gains  # noqa: B018
    once = len(judged)
    judged.clear()
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})
    assert len(plan["offers"]) == 10 and len(judged) < 1.5 * once


def test_what_the_content_scan_finds_is_said_of_the_plan_and_of_each_offer(desk, world):
    HITS(world)
    LINKED_HIT(world)
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})
    assert says(plan["found"]) == [("Look at 2 places that may be private:", [
        "Shared/Alpha/More.md:3: email: someone@example.com", "Shared/Alpha/More.md:4: personal note: Rowing"], 2)]
    zone, file = plan["offers"]
    assert zone["found"] == [] and says(file["found"]) == [
        ("Look at 1 place that may be private:", ["Notes/Linked.md:3: personal note: Rowing"], 1)]


def test_what_could_not_be_searched_is_said(desk, world):
    (world.vault / "Shared/Alpha/pic.png").write_bytes(b"\x89PNG\x00\x00")
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})
    assert says(plan["found"]) == [("1 file or folder couldn't be searched for private things:", ["Shared/Alpha/pic.png: not scanned: not text"], 1)]


def test_the_links_of_what_waits_are_offered_with_a_grant_of_another_zone(desk, world):
    """What waits is approved with it, and its links wouldn't be offered again."""
    world.write("Shared/Alpha/Alpha.md", "# Alpha\n")
    world.write("Shared/Beta/One.md", "# One\n\n[[Second]]\n")
    world.swap('allow = ["read", "write", "log"] }]\n', 'allow = ["read", "write", "log"] }, { zone = "shared/beta", allow = ["read"] }]\n')
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})
    assert plan["waiting"] == ["zed gets access to shared/beta: read"]
    assert [offer["says"] for offer in plan["offers"]] == ["Add Notes/Second.md to shared/beta"]


def test_a_long_list_is_counted_whole_and_named_in_part(desk, world):
    for number in range(250):
        world.write(f"Shared/Alpha/n{number:03}.md", "# Note\n")
    (gain,) = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})["gains"]
    assert (gain["says"], gain["count"], len(gain["names"])) == ("acme can read 252 more notes", 252, 200)


def test_a_file_the_manifest_has_no_room_for_is_named_without_a_box(desk, world):
    """The zone of the offer is spelled in a way only a person can change."""
    world.swap('[zones."shared/alpha"]\nnotes = ["Shared/Alpha"]   # the shared notes\n',
               '[zones."shared/alpha"]\nnotes = ["Shared/Alpha"]\n[zones."shared/alpha".extra]\n')
    world.swap('[zones."shared/alpha".extra]\n', "")
    world.swap('[zones."shared/alpha"]\nnotes = ["Shared/Alpha"]\n', "")
    world.swap("[accounts.personal]\n", '[zones]\n"shared/alpha" = { notes = ["Shared/Alpha"] }\n\n[accounts.personal]\n')
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})
    assert [offer["number"] for offer in plan["offers"]] == [0]
    ((what, (why,), count),) = says(plan["others"])
    assert (what, count) == ("1 linked file can't be added here:", 1)
    assert why.startswith('Notes/Linked.md: [zones."shared/alpha"] isn\'t one plain table')
    before = world.tree()
    with pytest.raises(accesspage.Refusal) as refused:
        desk.apply("tab", {"plan": plan["plan"], "offers": [1]})
    assert refused.value.status == 400 and world.tree() == before


def test_a_repo_that_opens_to_everyone_is_said(desk, world):
    garden = world.home / "Code/Garden"
    subprocess.run(["git", "-C", str(garden), "remote", "add", "origin", "https://github.com/else/lib.git"], check=True, timeout=60)
    world.swap('repos = ["Garden"]\n', "")
    plan = desk.plan("tab", {"grants": []})
    assert plan["waiting"] == ["shared/garden, its repos: Garden -> none"]
    assert plan["opens"] == [f"{garden} opens to acme, zed: no zone claims it any more."]


@pytest.mark.parametrize("edit, first", [
    (lambda world: world.lock.unlink(), "Nothing was approved yet, so this lists all the access there would be."),
    (lambda world: world.lock.write_text("<<<<<<< ours\n", encoding="utf-8"),
     "What was approved before can't be read, so this lists all the access there would be.")])
def test_without_a_readable_approval_all_there_would_be_is_listed(desk, world, edit, first):
    edit(world)
    waiting = desk.table("tab", {})["waiting"]
    assert waiting[0] == first and "acme gets access to professional/acme: read, write, add Log lines" in waiting
    assert desk.plan("tab", {"grants": []})["waiting"] == waiting


def test_every_line_of_a_change_has_its_sentence(desk, world):
    """As many as the command that approves has lines, in its order."""
    another_table(world)
    world.swap('notes = ["Shared/Beta"]', 'notes = ["Shared/Beta", "Shared/More"]\nlabel = "Second"')
    plan = access_plan.plan_approve(world.vault)
    said = desk.table("tab", {})["waiting"]
    assert len(said) == len(plan.lines) and not set(said) & set(plan.lines)
    assert said == [
        "The projects folder on testbox: ~/Code -> ~/Work",
        "shared/beta, its name: beta -> Second", "shared/beta, its notes: Shared/Beta -> Shared/Beta,Shared/More",
        "The zone shared/garden goes", "shared/garden, its notes until now: 01-Projects/Garden", "shared/garden, its repos until now: Garden",
        "acme, what stays closed to it: none -> 01-Projects/Acme/Contracts",
        "New account: yew", "yew gets access to shared/beta: add Log lines"]


def every_text(value: object) -> list[str]:
    if isinstance(value, dict):
        return [text for one in value.values() for text in every_text(one)]
    return [text for one in value for text in every_text(one)] if isinstance(value, list) else [value] if isinstance(value, str) else []


def test_a_crafted_name_moves_nothing_on_the_page(desk, world):
    crafted(world)
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}, {"account": "acme", "zone": "shared/garden", "allow": ["read"]}]})
    texts = [text for part in (plan, desk.table("tab", {})) for text in every_text(part)]
    assert len(texts) > 30 and [text for text in texts if not text.isprintable()] == []


# --- the table --------------------------------------------------------------------------


def test_the_table_says_what_the_manifest_allows_and_what_is_in_force(desk, world):
    wider(world)
    said = desk.table("tab", {})
    own = {"professional/acme": ["read", "write", "log"]}
    assert said["accounts"][0] == {"account": "acme", "allow": {**own, "shared/alpha": ["read"]}, "in_force": own}
    assert [account["account"] for account in said["accounts"]] == ["acme", "zed"]
    assert {zone["zone"]: zone["holds"] for zone in said["zones"] if zone["zone"] != "professional/zed"} == {
        "professional/acme": ["01-Projects/Acme", "github.com/acme-corp"], "shared/alpha": ["Shared/Alpha"], "shared/beta": ["Shared/Beta"],
        "shared/garden": ["01-Projects/Garden", "Garden"]}
    assert said["waiting"] == ["acme gets access to shared/alpha: read"]


def test_the_table_says_which_zones_hold_a_project(desk, world):
    """A right to log does something there alone. Where that can't be told,
    none is said to have no project."""
    def with_projects() -> set[str]:
        return {zone["zone"] for zone in desk.table("tab", {})["zones"] if zone["has_project"]}

    note = "---\ntype: {}\n---\n\n# A note\n"
    assert with_projects() == {"professional/acme", "professional/zed", "shared/garden"}
    for rel in ("01-Projects/Acme/Acme.md", "01-Projects/Zed/Zed.md", "01-Projects/Garden/Garden.md"):
        world.write(rel, note.format("resource"))
    world.write("Shared/Alpha/Alpha.md", note.format("project"))
    assert with_projects() == set(), "a project's note lies in a folder of its own name, below the projects folder"
    world.write("01-Projects/Garden/Garden.md", note.format("project"))
    assert with_projects() == {"shared/garden"}
    world.write("01-Projects/Acme/Client/Client.md", note.format("project"))
    assert with_projects() == {"shared/garden", "professional/acme"}
    world.write("System/note-interface.toml", "[folders\n")
    assert with_projects() == {zone["zone"] for zone in desk.table("tab", {})["zones"]} > {"shared/garden", "professional/acme"}


@pytest.mark.parametrize("change", [
    lambda world: wider(world),
    lambda world: world.swap('"Shared/Beta"', '"Shared/Beta", "Shared/Gamma"'),
    lambda world: world.write("System/note-interface.toml", '[folders]\nprojects = "Shared/"\n'),
    lambda world: world.write("01-Projects/Garden/Garden.md", "---\ntype: resource\n---\n\n# Done\n"),
    lambda world: world.write("System/machines.toml", "[not toml"),
    lambda world: world.write("System/note-interface.toml", "[folders\n"),
    lambda world: world.lock.unlink(),
], ids=["a right", "a folder of a zone", "another folder of projects", "a project that is one no more", "a broken manifest", "a broken interface", "no lock"])
def test_the_mark_is_another_whenever_the_table_is(desk, world, change):
    """Home gives it, and an open table is read again when it is another."""
    documents = changes.Documents(world.vault)

    def both() -> tuple[str, dict]:
        return accesspage.mark(world.vault, DEFAULT_MANIFEST_PATH, changes.Sources(documents.look())), desk.table("tab", {})

    mark, table = both()
    text = (world.vault / DEFAULT_MANIFEST_PATH).read_text(encoding="utf-8")
    world.write("Shared/Alpha/Prices.md", "# Prices\n")
    world.write(DEFAULT_MANIFEST_PATH, text)
    assert both() == (mark, table)
    change(world)
    now = both()
    assert now[0] != mark and now[1] != table


def test_a_vault_of_one_account_waits_for_nothing(desk, world):
    world.write("System/machines.toml", "")
    world.lock.unlink()
    assert desk.table("tab", {}) == {"state": "ok", "accounts": [], "zones": [], "waiting": []}


@pytest.mark.parametrize("text, why", [("[not toml", "Expected"), ('[scopes]\nshared = ["A"]\n', "scopes")])
def test_a_broken_manifest_is_told_of_with_its_reason(desk, world, text, why):
    world.write("System/machines.toml", text)
    said = desk.table("tab", {})
    assert set(said) == {"state", "message"} and said["state"] == "error" and why in said["message"]
    with pytest.raises(accesspage.Refusal) as refused:
        desk.plan("tab", {"grants": []})
    assert refused.value.status == 409 and why in str(refused.value)


# --- one apply of what was seen ---------------------------------------------------------


def apply(desk: accesspage.Desk, plan: dict, *offers: int, login: str = "tab") -> dict:
    return desk.apply(login, {"plan": plan["plan"], "offers": list(offers)})


def refusal(ask) -> tuple[int, str]:
    with pytest.raises(accesspage.Refusal) as refused:
        ask()
    return refused.value.status, str(refused.value)


def in_force(world: World, account: str) -> dict[str, tuple[str, ...]]:
    lock = access.load_lock(world.vault)
    assert isinstance(lock, access.AccessTable)
    return {grant.zone: grant.allow for grant in lock.accounts[account].grants}


def test_what_waits_is_first_in_every_plan_and_approved_only_once_seen(desk, world):
    """Another program lets zed read beta while the owner grants acme alpha."""
    world.swap('allow = ["read", "write", "log"] }]\n', 'allow = ["read", "write", "log"] }, { zone = "shared/beta", allow = ["read"] }]\n')
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})
    assert plan["waiting"] == ["zed gets access to shared/beta: read"]
    assert plan["yours"] == ["acme gets access to shared/alpha: read"]
    assert [gain["says"] for gain in plan["gains"]] == ["acme can read 2 more notes", "zed can read 2 more notes"]
    apply(desk, plan)
    assert in_force(world, "zed")["shared/beta"] == in_force(world, "acme")["shared/alpha"] == ("read",)


def test_a_change_made_after_the_look_is_not_approved_with_it(desk, world):
    """Between plan and apply another program lets zed read beta: what would be
    written is no longer what was seen."""
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})
    world.swap('allow = ["read", "write", "log"] }]\n', 'allow = ["read", "write", "log"] }, { zone = "shared/beta", allow = ["read"] }]\n')
    before = world.tree()
    assert refusal(lambda: apply(desk, plan)) == (409, "Access changed since you looked. Look again.")
    assert world.tree() == before
    assert desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]})["waiting"] == ["zed gets access to shared/beta: read"]


def test_an_approval_made_after_the_look_ends_the_plan_too(desk, world):
    wider(world)
    plan = desk.plan("tab", {"grants": []})
    world.approve()
    before = world.tree()
    assert refusal(lambda: apply(desk, plan)) == (409, "Access changed since you looked. Look again.")
    assert world.tree() == before


def test_clearing_what_waits_says_that_it_goes(desk, world):
    """It isn't listed as if it were approved with the rest."""
    lock = world.lock.read_bytes()
    wider(world)
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": []}]})
    assert (plan["waiting"], plan["yours"], plan["dropped"]) == ([], [], ["acme gets access to shared/alpha: read"])
    assert plan["nothing"] is False and plan["gains"] == plan["losses"] == []
    assert apply(desk, plan)["approved"] is False
    assert world.lock.read_bytes() == lock and desk.table("tab", {})["waiting"] == []


def test_ticks_that_change_nothing_say_so(desk):
    plan = desk.plan("tab", {"grants": [{**ALPHA, "allow": []}]})
    assert plan["nothing"] is True and plan["yours"] == plan["waiting"] == plan["dropped"] == []


def test_a_plan_is_for_one_login_and_one_apply(desk, world):
    plan, before = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]}), world.tree()
    assert refusal(lambda: apply(desk, plan, login="another")) == (409, accesspage.OVER) and world.tree() == before
    apply(desk, plan)
    after = world.tree()
    assert after != before and refusal(lambda: apply(desk, plan)) == (409, accesspage.OVER) and world.tree() == after


def test_a_plan_runs_out_and_a_new_one_takes_its_place(world):
    before = world.tree()
    brief, desk = accesspage.Desk(world.vault, 0, lambda written: None), accesspage.Desk(world.vault, 600, lambda written: None)
    ask = {"grants": [{**ALPHA, "allow": ["read"]}]}
    late = brief.plan("tab", ask)
    assert refusal(lambda: apply(brief, late)) == (409, accesspage.OVER)
    first, _ = desk.plan("tab", ask), desk.plan("tab", {"grants": []})
    assert refusal(lambda: apply(desk, first)) == (409, accesspage.OVER) and world.tree() == before


@needs_modes
@pytest.mark.parametrize("rel", [DEFAULT_MANIFEST_PATH, access.LOCK_PATH])
def test_a_file_held_at_the_apply_is_named_and_the_plan_is_spent(desk, world, rel):
    """As on Windows while another program has it open."""
    plan, before = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]}), world.tree()
    with shut(world.vault / rel):
        assert refusal(lambda: apply(desk, plan)) == (409, f"Can't read {rel} (Permission denied), so nothing was changed.")
    assert world.tree() == before and refusal(lambda: apply(desk, plan)) == (409, accesspage.OVER)


@pytest.mark.parametrize("offers", [[2], [-1], [0, 9], [True], ["0"], [None], "0", None, {"0": 0}])
def test_an_offer_that_was_not_in_the_plan_writes_nothing(desk, world, offers):
    plan, before = desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]}), world.tree()
    assert refusal(lambda: desk.apply("tab", {"plan": plan["plan"], "offers": offers}))[0] == 400
    assert world.tree() == before


@pytest.mark.parametrize("grants", [
    None, {}, "x", [3], [[]], [{}], [{**ALPHA}], [{**ALPHA, "allow": "read"}], [{**ALPHA, "allow": ["delete"]}], [{**ALPHA, "allow": [["read"]]}],
    [{**ALPHA, "allow": ["read"]}] * 2, [{"account": 3, "zone": "shared/alpha", "allow": []}],
    [{**ALPHA, "allow": ["read"]}, {"account": "acme", "zone": ["shared/beta"], "allow": []}]])
def test_only_accounts_zones_and_actions_are_taken(desk, world, grants):
    before = world.tree()
    assert refusal(lambda: desk.plan("tab", {"grants": grants}))[0] == 400 and world.tree() == before


@pytest.mark.parametrize("row", [{"account": "personal", "zone": "shared/alpha"}, {"account": "nobody", "zone": "shared/alpha"},
                                 {"account": "acme", "zone": "shared/nowhere"}, {"account": "acme", "zone": "../System"}])
def test_what_the_table_does_not_list_is_refused(desk, world, row):
    before = world.tree()
    assert refusal(lambda: desk.plan("tab", {"grants": [{**row, "allow": ["read"]}]}))[0] == 409 and world.tree() == before


KEPT = "What you approved is kept in System/access.lock."


def test_what_was_done_is_said_in_words(desk):
    said = apply(desk, desk.plan("tab", {"grants": [{"account": "acme", "zone": "shared/garden", "allow": ["read"]}]}))
    kept, rules, claude_md, others = said["lines"]
    assert said["failed"] == [] and said["approved"] is True and kept == KEPT
    assert rules == "Rules changed that keep each account out of what isn't its own: 1."
    assert claude_md == "acme's CLAUDE.md now says what it may do."
    assert others == "Your other machines follow once this has reached them."


def test_a_template_that_is_gone_is_said_in_words(desk, world):
    (world.vault / "System/Claude/CLAUDE.scope.md").unlink()
    said = apply(desk, desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]}))
    assert said["failed"] == ["acme's CLAUDE.md wasn't updated: acme has no template at System/Claude/CLAUDE.scope.md"]


def test_what_was_not_done_is_told_apart_from_what_was(world):
    """The approval stands though acme's rules couldn't be written."""
    (world.acme / "settings.json").write_bytes(b"{ not json")
    written = []
    desk = accesspage.Desk(world.vault, 600, written.append)
    said = apply(desk, desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]}))
    assert len(said["failed"]) == 1 and said["failed"][0].startswith("The rules that keep acme out of what isn't its own weren't updated: ")
    assert said["lines"][0] == KEPT and not [line for line in said["lines"] if "weren't" in line]
    assert in_force(world, "acme")["shared/alpha"] == ("read",) and written == [access_plan.plan_approve(world.vault).before]


def test_an_apply_while_another_program_writes_is_answered(world, monkeypatch):
    """A connection that just closes would leave the page not knowing. The
    server is one of this process, for its wait to be a short one."""
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(world.vault))
    server = ui.Server(load_config(in_cwd=False), ui.Limits(), ("true",), started_as="personal")
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    try:
        key, _ = server.session.log_in(server.session.new_token("personal"))

        def post(path: str, body: dict) -> tuple[int, dict]:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=30)
            connection.request("POST", path, json.dumps(body), {
                "X-Erudition-Key": key, "Origin": server.origin, "Content-Type": "application/json"})
            answer = connection.getresponse()
            return answer.status, json.loads(answer.read())

        plan = post("/api/access/plan", {"grants": [{**ALPHA, "allow": ["read"]}]})[1]
        before = world.manifest.read_bytes(), world.lock.read_bytes()
        with logline.vault_lock(world.vault):
            assert post("/api/access/apply", {"plan": plan["plan"], "offers": []}) == (
                503, {"error": "Another program is writing to the vault. Try again."})
        assert (world.manifest.read_bytes(), world.lock.read_bytes()) == before
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("since", [None, "another grant", "the lock"])
def test_only_what_was_approved_here_is_sent_to_the_other_machines(world, tmp_path, monkeypatch, since):
    """What another program makes of the two files after the apply waits for a yes of its own."""
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(world.vault))
    git = ("git", "-C", str(world.vault), "-c", "commit.gpgsign=false")
    for args in (["git", "init", "-q", "--bare", str(tmp_path / "remote.git")], [*git, "init", "-q", "-b", "main"], [*git, "add", "-A"], [*git, "commit", "-q", "-m", "x"],
                 [*git, "remote", "add", "origin", str(tmp_path / "remote.git")], [*git, "push", "-q", "-u", "origin", "main"]):
        subprocess.run(args, check=True, capture_output=True, timeout=60)
    written: list[access_plan.Digests] = []
    desk = accesspage.Desk(world.vault, 600, written.append)
    apply(desk, desk.plan("tab", {"grants": [{**ALPHA, "allow": ["read"]}]}))
    if since == "another grant":
        world.swap('{ zone = "shared/alpha", allow = ["read"] }', '{ zone = "shared/alpha", allow = ["read", "write"] }')
    elif since == "the lock":
        world.lock.write_bytes(world.lock.read_bytes() + b"\n")
    asked_for: list[tuple[str | None, bool]] = []
    server = ui.Server(load_config(in_cwd=False), ui.Limits(), ("true",), started_as="personal")
    try:
        monkeypatch.setattr(server.syncer, "ask", lambda version, at_once: asked_for.append((version, at_once)))
        server._send_approved(*written)
    finally:
        server.server_close()
    change = syncing._access_change(load_config(in_cwd=False), None)
    assert change is not None and set(change.files) == {DEFAULT_MANIFEST_PATH, access.LOCK_PATH}
    assert asked_for == [(None if since else change.version, True)]


# --- the page and the commands end in the same files ------------------------------------

READS = {**ALPHA, "allow": ["read"]}
SAME: dict[str, tuple[list[Run], list[dict], list[int]]] = {
    "what waits is approved": ([RUNS["approve-wider-yes"]], [], []),
    "a first approval": ([RUNS["approve-first-yes"]], [], []),
    "with both linked files": ([RUNS["approve-offers-taken"]], [], [0, 1]),
    "with one linked file": ([Run("access approve", ("n", "y", "y"), edit=wider)], [], [1]),
    "many changes": ([RUNS["approve-many-changes-yes"]], [], []),
    "a lock in conflict": ([RUNS["approve-lock-in-conflict"]], [], []),
    "a grant": ([RUNS["grant-offers-listed-yes"], Run("access approve --yes", approved=False)], [READS], []),
    "a grant with its linked files": (
        [Run("zone grant acme shared/alpha read", ("n", "n")), Run("access approve", ("y", "y", "y"), approved=False)], [READS], [0, 1]),
    "a grant of a repo's zone": ([Run("zone grant acme shared/garden read,log --yes"), Run("access approve --yes", approved=False)],
                                 [{"account": "acme", "zone": "shared/garden", "allow": ["read", "log"]}], []),
    "a grant in a CRLF manifest": ([Run("zone grant acme shared/alpha read --yes", edit=RUNS["grant-crlf"].edit),
                                    Run("access approve --yes", approved=False)], [READS], []),
    "two accounts at once": ([Run("zone grant acme shared/alpha read --yes"), Run("zone grant zed shared/beta read,write --yes", approved=False),
                              Run("access approve --yes", approved=False)],
                             [READS, {"account": "zed", "zone": "shared/beta", "allow": ["read", "write"]}], []),
    "a zone revoked": ([Run("zone revoke acme professional/acme"), Run("access approve --yes", approved=False)],
                       [{"account": "acme", "zone": "professional/acme", "allow": []}], []),
    "one action revoked": ([RUNS["revoke-one-action"], Run("access approve --yes", approved=False)],
                           [{"account": "acme", "zone": "professional/acme", "allow": ["read", "log"]}], []),
    "rules that can't be written": ([RUNS["approve-settings-not-json"]], [], []),
}


@pytest.mark.parametrize("name", SAME)
def test_the_page_leaves_the_files_the_commands_leave(tmp_path, monkeypatch, name):
    """Both on the same vault in the same place, each from its first state, so
    that every byte compares, those that hold a path or a hash of one too."""
    runs, grants, offers = SAME[name]
    (tmp_path / "runs").mkdir()
    world = build(tmp_path / "runs", monkeypatch)
    assert own_temp.holds(Path.home(), world.vault)
    shutil.copytree(tmp_path / "runs", tmp_path / "first", symlinks=True)
    for run in runs:
        said = played(world, run, monkeypatch)
        assert said["exit"] == (1 if name == "rules that can't be written" else 0), said
    by_commands = world.tree()
    (tmp_path / "runs").rename(tmp_path / "by commands")
    shutil.copytree(tmp_path / "first", tmp_path / "runs", symlinks=True)

    if runs[0].approved:
        world.approve()
    runs[0].edit(world)
    before, desk = world.tree(), accesspage.Desk(world.vault, 600, lambda written: None)
    plan = desk.plan("tab", {"grants": grants})
    assert world.tree() == before
    apply(desk, plan, *offers)
    assert world.tree() == by_commands != before


# --- taking over ------------------------------------------------------------------------


def as_account(tmp_path: Path, monkeypatch, account: str) -> None:
    folder = tmp_path / f"home/.claude-{account}"
    folder.mkdir(exist_ok=True)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))


def rights(page: Ui) -> tuple[int, int, str]:
    """What the page's tab gets of Home and of access, and whose Home it is."""
    home, access_status = page.ask("GET", "/api/home"), asked(page, "/api/access")[0]
    return home[0], access_status, json.loads(home[1]).get("viewer", "personal")


def test_the_owners_page_takes_over_a_work_sessions_server(start_as, owned):
    """At the same address, so that each tab's key opens again what it did,
    and the owner's then changes access."""
    server = start_as("acme").login()
    personal, beside = tab(server, owned, "personal"), tab(server, owned, "acme", "t-1")
    assert rights(personal) == (200, 403, "personal") and personal.home()["access_here"] is False
    assert "access_mark" not in personal.home() and not {"access_mark", "machines_mark"} & server.home().keys()
    before = state(owned)["pid"]
    taking = start_as("").ready()
    assert server.ends() == 0 and taking.port == server.port
    assert state(owned)["account"] == "personal" and state(owned)["pid"] != before
    assert rights(personal) == (200, 200, "personal") and personal.home()["access_here"] is True
    assert rights(server) == rights(beside) == (200, 403, "acme") and not {"access_here", "access_mark", "machines_mark"} & server.home().keys()
    assert len(personal.home()["access_mark"]) == 16


def test_a_work_session_replaces_no_server_of_the_same_version(start_as, owned):
    personal = start_as("").login()
    before = state(owned)
    acme = start_as("acme").login()
    assert acme.ends() == 0 and state(owned) == before and personal.process.poll() is None
    assert rights(personal) == (200, 200, "personal") and rights(acme) == (200, 403, "acme")
    again = start_as("").login()
    assert again.ends() == 0 and state(owned) == before


def test_a_work_session_that_meets_an_older_page_starts_its_own(start_as, owned):
    """As whoever comes first did before. The owner's tab is told how to take
    over by `access_here`. The older version stands in as this one, whose
    `ui.json` names 0.0.1."""
    older = start_as("").login()
    path = owned / ".erudition/ui.json"
    path.write_text(json.dumps({**state(owned), "version": "0.0.1"}), encoding="utf-8")
    acme = start_as("acme").login()
    assert older.ends() == 0 and acme.port == older.port and state(owned)["account"] == "acme"
    assert rights(older) == (200, 403, "personal") and older.home()["access_here"] is False


def test_the_link_of_a_personal_session_takes_over_and_that_of_a_work_session_does_not(start_as, owned, tmp_path, monkeypatch):
    """`link_for` is what a session start and `erudition ui --link` ask."""
    server = start_as("acme").login()
    started = []
    monkeypatch.setattr(ui.launch, "launch_server", lambda vault: started.append(start_as("")))
    with monkeypatch.context() as env:
        as_account(tmp_path, env, "acme")
        assert ui.link_for(owned, "acme", "t-1", time.monotonic() + 20).startswith(f"http://127.0.0.1:{server.port}/")
    assert started == []
    link = ui.link_for(owned, "personal", "t-2", time.monotonic() + 20)
    assert len(started) == 1 and server.ends() == 0 and link.startswith(f"http://127.0.0.1:{server.port}/")
    assert state(owned)["account"] == "personal"
