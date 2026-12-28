"""`access_plan` (v21/19): what a plan says before anything is written, and that
`apply` writes that plan or nothing. The commands built on it are held by
`test_access_runs.py`, two at once and a kill by `test_access_at_once.py`."""

from __future__ import annotations

import contextlib
import dataclasses
import errno
import hashlib
import itertools
import json
import os
import random
import re
import shutil
import subprocess
import sys
import textwrap
import time
import traceback
from collections.abc import Callable, Iterator
from pathlib import Path

import pace
import pytest
import ui_world
from test_access_runs import (
    ACME_OWN, ALPHA, BETA, HITS, LINKED_HIT, NO_LINKS, NOW, RUNS, World, build, clock, crafted, placed, played, really_held,
    refused, wider,
)

from erudition import access, access_cli, access_plan, bootstrap, dailynote, denyrules, lint, suggest
from erudition.access import ACTIONS
from erudition.access_plan import AccessCliError, Changed, Plan, Reach
from erudition.manifest import load_manifest


@pytest.fixture
def world(tmp_path, monkeypatch) -> World:
    built = build(tmp_path, monkeypatch)
    built.approve()
    return built


needs_modes = pytest.mark.skipif(getattr(os, "geteuid", lambda: 0)() == 0, reason="nothing here is shut by its mode")


@contextlib.contextmanager
def shut(path: Path) -> Iterator[None]:
    """`path` as nobody may open it."""
    mode = path.stat().st_mode
    path.chmod(0)
    try:
        yield
    finally:
        path.chmod(mode)


def _state(world: World) -> dict[str, tuple[int, bytes | None]]:
    """Every file and folder with its time and its bytes."""
    return {str(p): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
            for root in (world.vault, world.home) for p in (root, *sorted(root.rglob("*")))}


def _seen(plan: Plan) -> Plan:
    """`plan` after all it holds was looked at."""
    for name in ("before", "text", "lines", "waiting", "gains", "losses", "hits", "offers"):
        getattr(plan, name)
    for offer in plan.offers.personal_offers:
        plan.hits_in(offer)
    return plan


PLANS: dict[str, Callable[[World], Plan]] = {
    "approve": lambda w: access_plan.plan_approve(w.vault),
    "grant": lambda w: access_plan.plan_grant(w.vault, "acme", "shared/beta", ["read", "write"]),
    "revoke": lambda w: access_plan.plan_revoke(w.vault, "acme", "professional/acme", ["write"]),
    "suggest": lambda w: access_plan.plan_suggest(w.vault, "shared/alpha"),
    "grants": lambda w: access_plan.plan_grants(w.vault, {("acme", "shared/beta"): "read", ("zed", "professional/zed"): []}),
}


@pytest.mark.parametrize("approved", [True, False], ids=["approved", "never approved"])
@pytest.mark.parametrize("kind", PLANS)
def test_a_plan_writes_nothing(tmp_path, monkeypatch, kind, approved):
    world = build(tmp_path, monkeypatch)
    if approved:
        world.approve()
    wider(world)
    before = _state(world)
    plan = _seen(PLANS[kind](world))
    if offers := plan.offers.offers():
        _seen(access_plan.with_offers(plan, offers))
    assert _state(world) == before


def test_a_grants_plan_says_what_it_would_change(world):
    before = world.manifest.read_text(encoding="utf-8")
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    assert plan.kind == "grant" and plan.lines == ("+ grant acme shared/alpha read",) and plan.waiting == ()
    assert plan.gains == {"acme": {"read": Reach(2, ("Shared/Alpha/Alpha.md", "Shared/Alpha/More.md"))}}
    assert plan.losses == {}
    assert plan.offers.kinds() == {"Notes/Linked.md": "personal", "Shared/Beta/One.md": "zone shared/beta"}
    assert plan.hits.lines == []
    assert access_plan.table_of(plan.text).accounts["acme"].allows("shared/alpha", "read")
    assert world.manifest.read_text(encoding="utf-8") == before


def test_a_revokes_plan_says_what_is_lost(world):
    plan = access_plan.plan_revoke(world.vault, "acme", "professional/acme", None)
    acme = Reach(1, ("01-Projects/Acme/Acme.md",))
    assert plan.losses == {"acme": {"read": acme, "write": acme, "log": acme}} and plan.gains == {}
    assert plan.lines == ("- grant acme professional/acme read,write,log",)
    part = access_plan.plan_revoke(world.vault, "acme", "professional/acme", ["log"])
    assert part.losses == {"acme": {"log": acme}}


def test_a_first_approvals_plan_counts_all_an_account_gets(tmp_path, monkeypatch):
    world = build(tmp_path, monkeypatch)
    plan = access_plan.plan_approve(world.vault)
    assert plan.lines == plan.waiting == ("first approval", *ALL_OF_IT) and plan.before.lock is None
    assert {account: sorted(gained) for account, gained in plan.gains.items()} == {
        "acme": ["log", "read", "write"], "zed": ["log", "read", "write"]}
    assert plan.gains["zed"]["read"].paths == ("01-Projects/Zed/Zed.md",)


ALL_OF_IT = (
    "~ projects_root testbox none -> ~/Code",
    "+ zone professional/acme", "+ notes professional/acme 01-Projects/Acme",
    "+ remotes professional/acme github.com/acme-corp",
    "+ zone professional/zed", "+ notes professional/zed 01-Projects/Zed",
    "+ zone shared/alpha", "+ notes shared/alpha Shared/Alpha",
    "+ zone shared/beta", "+ notes shared/beta Shared/Beta",
    "+ zone shared/garden", "+ notes shared/garden 01-Projects/Garden", "+ repos shared/garden Garden",
    "+ account acme", "+ grant acme professional/acme read,write,log",
    "+ claude_md acme System/Claude/CLAUDE.scope.md", "+ config_dir acme ~/.claude-acme/.claude",
    "~ github personal none -> someone",
    "+ account zed", "+ grant zed professional/zed read,write,log", "+ config_dir zed ~/.claude-zed/.claude",
)


def _a_repo_of(world: World, name: str, origin: str) -> None:
    repo = world.home / "Code" / name
    for words in (["init", "-q", str(repo)], ["-C", str(repo), "remote", "add", "origin", origin]):
        subprocess.run(["git", *words], check=True, capture_output=True)


def test_a_new_zone_and_a_new_account_are_shown_with_all_they_open(world):
    """The yes is given to what is opened, and a zone's name says none of it."""
    _a_repo_of(world, "Shed", "https://github.com/yard/shed.git")
    world.swap("[accounts.zed]", '[accounts.yew]\nconfig_dir = "~/.claude-yew"\ndeny = ["02-Areas/Rowing/x.md"]\n'
               'grants = [{ zone = "shared/yard", allow = ["read"] }]\n\n[accounts.zed]')
    world.swap('[zones."shared/alpha"]', '[zones."shared/yard"]\nnotes = ["Notes", "02-Areas"]\nrepos = ["Private"]\n'
               'remotes = ["github.com/yard"]\n\n[zones."shared/alpha"]')
    plan = access_plan.plan_approve(world.vault)
    assert plan.lines == (
        "+ zone shared/yard", "+ notes shared/yard 02-Areas,Notes", "+ remotes shared/yard github.com/yard",
        "+ repos shared/yard Private",
        "+ account yew", "+ grant yew shared/yard read", "+ config_dir yew ~/.claude-yew", "+ deny yew 02-Areas/Rowing/x.md")
    assert plan.gains == {"yew": {"read": Reach(3, ("02-Areas/Rowing/Rowing.md", "Notes/Linked.md", "Notes/Second.md"),
                                                ("Private", "Shed"))}}
    assert plan.losses == {account: {action: Reach(0, (), ("Shed",)) for action in ("read", "write")} for account in ("acme", "zed")}


def test_the_repos_a_grant_opens_and_a_revoke_closes_are_in_the_plan(world):
    """By the repo's name and by the origin it has on this machine; one that
    is on another machine only, by what its zone says."""
    _a_repo_of(world, "Shed", "https://github.com/yard/shed.git")
    world.swap('repos = ["Garden"]\n', 'repos = ["Garden", "Elsewhere"]\nremotes = ["github.com/yard"]\n')
    world.approve()
    repos = ("Elsewhere", "Garden", "Shed")
    note = ("01-Projects/Garden/Garden.md",)
    unread = access_plan.plan_grant(world.vault, "acme", "shared/garden", ["write"])
    assert unread.gains == {"acme": {"write": Reach(1, note)}}
    granted = access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "log"])
    assert granted.gains == {"acme": {"read": Reach(1, note, repos), "log": Reach(1, note)}} and granted.losses == {}
    access_plan.apply(granted, approve=True)
    revoked = access_plan.plan_revoke(world.vault, "acme", "shared/garden")
    assert revoked.losses == granted.gains and revoked.gains == {}


def test_a_repo_that_becomes_the_persons_own_is_lost_to_every_account(world):
    """By the login it is known by, though no zone and no grant changes."""
    _a_repo_of(world, "Shed", "https://github.com/me-too/shed.git")
    world.swap('github = ["someone"]', 'github = ["someone", "me-too"]')
    plan = access_plan.plan_approve(world.vault)
    assert plan.lines == ("~ github personal someone -> me-too,someone",) and plan.gains == {}
    assert plan.losses == {account: {action: Reach(0, (), ("Shed",)) for action in ("read", "write")} for account in ("acme", "zed")}



def test_no_word_of_a_plan_holds_a_sign_that_moves_or_hides_it(world):
    """The page and the hooks show them without the commands."""
    crafted(world)
    wider(world)
    for words in (["init", "-q"], ["remote", "add", "origin", "https://github.com/else/lib.git"]):
        subprocess.run(["git", "-C", str(world.home / "Code/Private"), *words], check=True, capture_output=True)
    world.swap("deny_terms", 'projects = { Private = "a\\u009bb\\u202ec" }\ndeny_terms')
    plan = access_plan.plan_approve(world.vault)
    words = [*plan.lines, *plan.waiting, *plan.closed_by_map, *plan.hits.lines, *map(suggest.Report.line, plan.offers.reports)]
    for offer in plan.offers.personal_offers:
        words += plan.hits_in(offer).lines
    outcome = access_plan.apply(plan, approve=True)
    assert plan.closed_by_map and plan.hits.hits and plan.offers.reports and outcome.failed
    assert [word for word in (*words, *outcome.lines, *outcome.failed) if not word.isprintable()] == []


def test_a_refusal_is_one_line_whatever_it_names(world):
    twice = 'repos = ["a\\u009bb\\nc"]\n'
    world.swap('notes = ["01-Projects/Zed"]\n', 'notes = ["01-Projects/Zed"]\n' + twice)
    world.swap('notes = ["01-Projects/Acme"]\n', 'notes = ["01-Projects/Acme"]\n' + twice)
    with pytest.raises(AccessCliError, match=r"both claim repo folder a\\x9bb\\nc$"):
        access_plan.plan_approve(world.vault)


def test_what_waits_for_approval_is_in_the_plan_and_named_apart(world):
    """The page approves a grant in the same step: a change made elsewhere is
    never approved unseen."""
    world.swap('notes = ["Shared/Beta"]', 'notes = ["Shared/Beta", "Notes"]')
    world.swap('grants = [{ zone = "professional/zed", allow = ["read", "write", "log"] }]',
               'grants = [{ zone = "professional/zed", allow = ["read"] }, { zone = "shared/beta", allow = ["read"] }]')
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    waiting = ("~ notes shared/beta Shared/Beta -> Notes,Shared/Beta",
               "+ grant zed shared/beta read", "~ grant zed professional/zed read,write,log -> read")
    assert set(plan.waiting) == set(waiting) and set(plan.lines) == {*waiting, "+ grant acme shared/alpha read"}
    assert plan.gains["zed"]["read"].paths == (
        "Notes/Linked.md", "Notes/Second.md", "Shared/Beta/One.md", "Shared/Beta/Two.md")
    assert set(plan.losses["zed"]) == {"write", "log"}


def test_an_approvals_plan_offers_only_what_it_widens(world):
    wider(world)
    plan = access_plan.plan_approve(world.vault)
    assert plan.lines == plan.waiting == ("+ grant acme shared/alpha read",)
    assert [type(offer) for offer in plan.offers.offers()] == [suggest.ZoneOffer, suggest.PersonalOffer]
    world.approve()
    plan = access_plan.plan_approve(world.vault)
    assert plan.lines == () and plan.gains == plan.losses == {} and plan.offers.offers() == []


def test_of_many_notes_the_first_200_are_named(world):
    for number in range(250):
        world.write(f"Shared/Alpha/deep/{number:03}.md", "x\n")
    gained = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]).gains["acme"]["read"]
    assert gained.count == 252 and len(gained.paths) == 200
    assert gained.paths[:3] == ("Shared/Alpha/Alpha.md", "Shared/Alpha/More.md", "Shared/Alpha/deep/000.md")


def test_a_note_in_a_dot_folder_counts_as_the_tools_open_it(world):
    world.write("Shared/Alpha/.drafts/hidden.md", "x\n")
    gained = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]).gains["acme"]["read"]
    assert "Shared/Alpha/.drafts/hidden.md" in gained.paths


def hits_after(world, first_line: str, second_line: str) -> list[str]:
    world.write("Shared/Alpha/long.md", f"{first_line}\n{second_line}\n")
    return access_plan.prescan(world.vault, load_manifest(world.vault).access, "shared/alpha").hits


@pytest.mark.parametrize("times", [9_000, 99_000])
def test_one_long_word_is_scanned_as_fast_as_many_short_ones(world, times):
    """And what stands after it is found. The time is the next test's."""
    for words in ("abcd efgh ", "abcdefghij"):
        assert "Shared/Alpha/long.md:2: email: someone@example.com" in hits_after(world, words * (times // 100), "x" * 100 + " someone@example.com")


@pytest.mark.speed
@pytest.mark.parametrize("times", [9_000, 99_000])
def test_the_scan_of_one_long_word_takes_no_longer(world, within, times):
    """A picture pasted into a note is one word of nearly a megabyte, the most
    that is scanned. A pattern that takes more than ten minutes over that takes
    half a minute over the shorter one, so its failure is seen."""
    took, found = [], []
    for words in ("abcd efgh ", "abcdefghij"):
        begun = time.perf_counter()
        found.append(hits_after(world, words * times, "x" * 100 + " someone@example.com"))
        took.append(time.perf_counter() - begun)
    within(took[1], 3 * took[0] + 1)
    assert ["Shared/Alpha/long.md:2: email: someone@example.com" in hits for hits in found] == [True, True]


SIGNS = [" 1.", "(1.", " 1a", "1 ", "+1(", "-1_", "+1", "1-", "a1 "]


@pytest.mark.parametrize("sign", SIGNS)
def test_a_row_made_to_look_like_a_phone_number_is_scanned_at_once(world, sign):
    """And a real one after it is found. The time is the next test's."""
    assert "Shared/Alpha/long.md:2: phone: +63 912 345 6789" in hits_after(world, sign * (600 // len(sign)), "Call +63 912 345 6789 now")


@pytest.mark.speed
@pytest.mark.parametrize("sign", SIGNS)
def test_the_scan_of_a_row_like_a_phone_number_takes_no_time(world, within, sign):
    """Each digit was tried as the beginning of a number up to the row's end: a note of 1 MB took a quarter of an hour."""
    found = within.passes(lambda: hits_after(world, sign * (60_000 // len(sign)), "Call +63 912 345 6789 now"), pace.SLOW)
    assert "Shared/Alpha/long.md:2: phone: +63 912 345 6789" in found


def test_a_phone_number_is_found_wherever_one_pattern_for_it_would_find_it():
    pattern = re.compile(r"(?<![\w.])\+?\(?\d[\d ().-]{5,}\d(?![\w.])")
    some, found = random.Random(17), 0
    for _ in range(40_000):
        line = "".join(some.choices("0123 ().-+a_", (3, 3, 3, 3, 4, 1, 1, 2, 2, 1, 1, 1), k=some.randrange(28)))
        wanted = [match.group(0) for match in pattern.finditer(line)]
        assert list(access_plan._phone_numbers(line)) == wanted, line
        found += len(wanted)
    assert found > 10_000


def test_the_hits_are_of_what_is_gained(world):
    HITS(world)
    world.write("01-Projects/Garden/Garden.md", "---\ntype: project\n---\n\n# Garden\n\nMail someone@example.com.\n")
    said = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]).hits
    assert said.hits == ["Shared/Alpha/More.md:3: email: someone@example.com",
                         "Shared/Alpha/More.md:4: personal note: Rowing"]
    garden = access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read"]).hits.hits
    assert garden[0] == "01-Projects/Garden/Garden.md:7: email: someone@example.com"
    assert len(garden) == 2 and garden[1].endswith(":1: deny term: Exampleco") and garden[1].startswith("Garden@")
    wider(world)
    world.approve()
    assert access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["write"]).hits.lines == []
    assert access_plan.plan_grant(world.vault, "acme", "shared/garden", ["log"]).hits.lines == []


def test_a_file_under_two_entries_of_its_zone_is_named_once(world):
    world.write("Shared/Alpha/Sub/mail.md", "someone@example.com\n")
    world.write("Shared/Alpha/Sub/pic.png", "\0")
    world.swap('notes = ["Shared/Alpha"]', 'notes = ["Shared/Alpha", "Shared/Alpha/Sub"]')
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    assert plan.hits.hits == ["Shared/Alpha/Sub/mail.md:1: email: someone@example.com"]
    assert plan.hits.unread == ["Shared/Alpha/Sub/pic.png: not scanned: not text"]


def test_a_note_counts_whatever_the_case_of_its_ending(world):
    """`list_notes` names it on Windows, and `search_notes` quotes it."""
    world.write("Shared/Alpha/UP.MD", "x\n")
    gained = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]).gains["acme"]["read"]
    assert gained == Reach(3, ("Shared/Alpha/Alpha.md", "Shared/Alpha/More.md", "Shared/Alpha/UP.MD"))


def test_a_zone_that_grows_is_gained_by_who_already_held_it(world):
    """The commonest edit: no grant changes."""
    wider(world)
    world.approve()
    world.swap('notes = ["Shared/Alpha"]', 'notes = ["Shared/Alpha", "Notes"]')
    plan = access_plan.plan_approve(world.vault)
    assert plan.lines == ("~ notes shared/alpha Shared/Alpha -> Notes,Shared/Alpha",)
    assert plan.gains == {"acme": {"read": Reach(2, ("Notes/Linked.md", "Notes/Second.md"))}} and plan.losses == {}
    world.approve()
    world.swap('notes = ["Shared/Alpha", "Notes"]', 'notes = ["Notes"]')
    alpha = Reach(2, ("Shared/Alpha/Alpha.md", "Shared/Alpha/More.md"))
    assert access_plan.plan_approve(world.vault).losses == {"acme": {"read": alpha}}


def test_a_file_the_scan_cant_judge_is_named_with_the_hits(world):
    (world.vault / "Shared/Alpha/pic.png").write_bytes(b"\x89PNG\x00\x00")
    hits = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]).hits
    assert hits.hits == [] and hits.unread == ["Shared/Alpha/pic.png: not scanned: not text"]


@pytest.mark.parametrize(("zone", "folder"), [("shared/alpha", "Shared/Alpha"), ("shared/garden", "01-Projects/Garden")])
def test_a_folder_that_leads_back_into_its_own_zone_is_not_scanned(world, monkeypatch, zone, folder):
    """A junction does on Windows, and listing it ends in an error that is no
    PermissionError. Here a refused `os.scandir` stands in for it."""
    world.write(f"{folder}/loop/in.md", "x\n")
    world.write(f"{folder}/mail.md", "someone@example.com\n")
    scandir = os.scandir

    def refusing(path="."):
        if Path(os.fsdecode(path)).name == "loop":
            raise OSError(errno.ELOOP, "Too many levels of symbolic links", str(path))
        return scandir(path)

    monkeypatch.setattr(os, "scandir", refusing)
    hits = access_plan.plan_grant(world.vault, "acme", zone, ["read"]).hits
    assert hits.unread == [f"{folder}/loop: not scanned: can't be read (OSError)"]
    assert f"{folder}/mail.md:1: email: someone@example.com" in hits.hits


def _links_as_junctions(monkeypatch) -> None:
    """Links to folders as Windows' junctions are: a walk takes them for plain
    folders. One that ends up in a circle fails here before it runs away."""
    walk = os.walk

    def through(top, topdown=True, onerror=None, followlinks=False):
        for count, step in enumerate(walk(top, topdown, onerror, followlinks=True)):
            assert count < 500, "the walk goes in circles"
            yield step

    monkeypatch.setattr(os, "walk", through)
    monkeypatch.setattr(lint, "is_junction", os.path.islink)


def _linked(world: World, link: str, to: str) -> None:
    (world.vault / link).symlink_to(world.vault / to, target_is_directory=True)


def _junction(world: World, link: str, to: str) -> None:
    import _winapi

    _winapi.CreateJunction(str(world.vault / to), str(world.vault / link))


@pytest.mark.parametrize("make", [
    pytest.param(_linked, marks=pytest.mark.skipif(sys.platform == "win32", reason="stands in for a junction")),
    pytest.param(_junction, marks=pytest.mark.skipif(sys.platform != "win32", reason="a junction is Windows' own")),
], ids=["a stand-in", "a junction"])
@pytest.mark.parametrize("links", [
    ("Shared/Alpha/back",), ("Shared/Alpha/back", "Shared/Alpha/again"), ("02-Areas/Rowing/back", "02-Areas/again"),
    ("01-Projects/Zed/back", "01-Projects/Garden/again"),
], ids=["one in the zone", "two in the zone", "the areas", "the projects"])
def test_the_scan_goes_through_no_junction(world, monkeypatch, make, links):
    """Two that lead back in never ended; one gave a copy of each hit for
    every turn it could take."""
    world.write("Shared/Alpha/mail.md", "someone@example.com about Rowing\n")
    plain = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]).hits
    assert plain.hits == ["Shared/Alpha/mail.md:1: email: someone@example.com", "Shared/Alpha/mail.md:1: personal note: Rowing"]
    if make is _linked:
        _links_as_junctions(monkeypatch)
    for link in links:
        make(world, link, link.rpartition("/")[0])
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    assert (plan.hits.hits, plan.hits.unread) == (plain.hits, []) and plan.gains["acme"]["read"].count == 3


@pytest.mark.skipif(sys.platform == "win32", reason="a link needs a privilege there")
def test_a_linked_project_folder_still_lends_the_names_of_its_notes(world):
    """It is entered once, as the folder it stands for would be."""
    world.write("Archive/Kayak/Kayak.md", "# Kayak\n")
    _linked(world, "01-Projects/Kayak", "Archive/Kayak")
    world.write("Shared/Alpha/More.md", "Bring the Kayak\n")
    hits = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]).hits
    assert hits.hits == ["Shared/Alpha/More.md:1: personal note: Kayak"]


@needs_modes
def test_a_folder_closed_in_the_areas_is_named_with_an_offered_file_too(world):
    """The offered file is searched for the names in there. The names in the
    zone's own folders are never searched for, wherever the zone lies."""
    world.write("01-Projects/Garden/Garden.md", "# Garden\n\n[[Linked]]\n")
    world.write("01-Projects/Garden/Sub/x.md", "x\n")
    plan = access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read"])
    [offer] = plan.offers.personal_offers
    with shut(world.vault / "02-Areas/Rowing"), shut(world.vault / "01-Projects/Garden/Sub"):
        assert plan.hits_in(offer).unread == ["02-Areas/Rowing: not scanned: can't be read (PermissionError)"]


# With offers


def test_a_chosen_file_joins_the_plan_and_the_first_plan_stays(world):
    LINKED_HIT(world)
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    beta, linked = plan.offers.offers()
    assert plan.hits_in(linked).hits == ["Notes/Linked.md:3: personal note: Rowing"]
    text = plan.text
    taken = access_plan.with_offers(plan, [linked])
    assert taken.gains["acme"]["read"].paths == ("Notes/Linked.md", "Shared/Alpha/Alpha.md", "Shared/Alpha/More.md")
    assert taken.hits.hits == ["Notes/Linked.md:3: personal note: Rowing"]
    assert taken.lines == ("~ notes shared/alpha Shared/Alpha -> Notes/Linked.md,Shared/Alpha",
                           "+ grant acme shared/alpha read")
    assert taken.offers.offers() == [beta] and taken.before == plan.before
    assert plan.text == text and plan.gains["acme"]["read"].count == 2
    assert access_plan.with_offers(plan, [linked, beta]).text == access_plan.with_offers(taken, [beta]).text != taken.text
    assert access_plan.with_offers(plan, []).text == plan.text


def test_a_file_that_joined_brings_no_offers_of_its_own(world):
    """Offers go one hop: what the granted notes link to, and no further."""
    world.write("Notes/Linked.md", "# Linked\n\n[[Second]]\n")
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    taken = access_plan.with_offers(plan, plan.offers.personal_offers)
    assert "Notes/Linked.md" in taken.table.zones["shared/alpha"].notes
    assert "Notes/Second.md" not in {**plan.offers.kinds(), **taken.offers.kinds()} and taken.offers.personal_offers == ()


def test_a_revoke_offers_nothing_though_a_wider_grant_waits(world):
    wider(world)
    assert access_plan.plan_approve(world.vault).offers.offers()
    plan = access_plan.plan_revoke(world.vault, "acme", "professional/acme", ["log"])
    assert plan.offers.offers() == [] and plan.offers.kinds() == {}


def test_several_grants_offer_only_what_is_linked_from_a_zone_newly_read(world):
    world.write("Shared/Beta/One.md", "# One\n\n[[Second]]\n")
    wider(world)
    world.approve()
    plan = access_plan.plan_grants(world.vault, {("acme", "shared/alpha"): "read,write", ("acme", "shared/beta"): "read"})
    assert plan.table.accounts["acme"].allows("shared/alpha", "write") and set(plan.offers.kinds()) == {"Notes/Second.md"}
    assert access_plan.plan_grants(world.vault, {("acme", "shared/alpha"): "read,write"}).offers.kinds() == {}


def test_a_term_that_is_never_shared_is_found_in_an_offered_file(world):
    world.write("Notes/Linked.md", "# Linked\n\nFor Exampleco only.\n")
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    assert plan.hits_in(plan.offers.personal_offers[0]).hits == ["Notes/Linked.md:3: deny term: Exampleco"]


def _offers_of_two_zones(world: World) -> Plan:
    """acme newly reads alpha and beta: both link Linked, alpha a note of
    garden, and beta Second."""
    world.swap(ACME_OWN, ACME_OWN + ALPHA + BETA)
    world.write("Shared/Alpha/Alpha.md", "# Alpha\n\n[[Linked]] [[Garden]]\n")
    world.write("Shared/Beta/One.md", "# One\n\n[[Linked]] [[Second]]\n")
    return access_plan.plan_approve(world.vault)


def test_offers_taken_together_end_where_one_after_another_does(world):
    """One after another, each is held against the table the last one left. The
    second zone's offer of a file that has just joined the first is moot."""
    plan = _offers_of_two_zones(world)
    offers = plan.offers.offers()
    assert [(offer.zone, None) if isinstance(offer, suggest.ZoneOffer) else (offer.source_zone, offer.target) for offer in offers] == [
        ("shared/garden", None), ("shared/alpha", "Notes/Linked.md"), ("shared/beta", "Notes/Linked.md"),
        ("shared/beta", "Notes/Second.md")]
    for number in range(1, 2 ** len(offers)):
        chosen = [offer for at, offer in enumerate(offers) if number >> at & 1]
        one_by_one = plan
        for offer in chosen:
            if live := one_by_one.offers.same(offer):
                one_by_one = access_plan.with_offers(one_by_one, [live])
        together = access_plan.with_offers(plan, reversed(chosen))
        assert together.text == one_by_one.text and together.table == one_by_one.table, chosen


def test_the_links_are_sorted_once_for_a_plan(world, monkeypatch):
    classify, sorted_for = suggest.classify, []
    monkeypatch.setattr(suggest, "classify", lambda *args: (sorted_for.append(1), classify(*args))[1])
    plan = _offers_of_two_zones(world)
    taken = access_plan.with_offers(plan, plan.offers.offers())
    assert len(sorted_for) == 1
    assert taken.offers.offers() == [] and len(sorted_for) == 2


def test_a_file_that_was_not_offered_is_refused_without_its_name(world):
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    stranger = suggest.PersonalOffer("shared/alpha", "02-Areas/Rowing/Rowing.md", ("Shared/Alpha/Alpha.md",))
    with pytest.raises(AccessCliError) as caught:
        access_plan.with_offers(plan, [stranger])
    assert "Rowing" not in str(caught.value)


def test_an_offer_reaches_no_reader_it_did_not_name(world):
    """Taking the first offer gives acme `read` on beta, whose note links into
    delta: that second offer was shown for zed alone, and stays zed's."""
    world.swap('[zones."shared/garden"]', '[zones."shared/delta"]\nnotes = ["Delta"]\n\n[zones."shared/garden"]')
    world.swap(ACME_OWN, ACME_OWN + ALPHA)
    world.swap('{ zone = "professional/zed", allow = ["read", "write", "log"] }',
               '{ zone = "professional/zed", allow = ["read"] }, { zone = "shared/beta", allow = ["read"] }')
    world.write("Shared/Alpha/Alpha.md", "# Alpha\n\n[[One]]\n")
    world.write("Shared/Beta/One.md", "# One\n\n[[Four]]\n")
    world.write("Delta/Four.md", "# Four\n")
    plan = access_plan.plan_approve(world.vault)
    shown = {offer.zone: offer.readers for offer in plan.offers.zone_offers}
    assert shown == {"shared/beta": ("acme",), "shared/delta": ("zed",)}
    taken = access_plan.table_of(access_plan.with_offers(plan, plan.offers.offers()).text)
    assert taken.accounts["acme"].allows("shared/beta", "read") and taken.accounts["zed"].allows("shared/delta", "read")
    assert not taken.accounts["acme"].allows("shared/delta", "read")


# Several grants


def _grants(vault: Path) -> dict[tuple[str, str], set[str]]:
    return {(account.id, grant.zone): set(grant.allow)
            for account in load_manifest(vault).access.accounts.values() for grant in account.grants}


def test_one_plan_adds_and_takes_away_and_leaves_the_rest(world):
    """A row of the page, or several, is one approval."""
    world.swap(ACME_OWN, ACME_OWN + BETA)
    world.approve()
    before = _grants(world.vault)
    plan = access_plan.plan_grants(world.vault, {
        ("acme", "shared/alpha"): "read", ("acme", "professional/acme"): ["read", "write"],
        ("acme", "shared/beta"): [], ("zed", "shared/garden"): ["write", "read"]})
    assert plan.kind == "grants" and plan.waiting == ()
    assert set(plan.lines) == {
        "+ grant acme shared/alpha read", "~ grant acme professional/acme read,write,log -> read,write",
        "- grant acme shared/beta read,log", "+ grant zed shared/garden read,write"}
    assert plan.gains["acme"]["read"].paths == ("Shared/Alpha/Alpha.md", "Shared/Alpha/More.md")
    assert plan.losses["acme"]["read"].paths == ("Shared/Beta/One.md", "Shared/Beta/Two.md")
    assert set(plan.losses["acme"]) == {"read", "log"} and set(plan.gains["zed"]) == {"read", "write"}
    assert plan.offers.kinds()["Notes/Linked.md"] == "personal"
    outcome = _both(plan)
    assert outcome.failed == () and outcome.lines[0].startswith("Approved: wrote ")
    assert access.load_lock(world.vault) == load_manifest(world.vault).access
    assert _grants(world.vault) == {
        **{key: allow for key, allow in before.items() if key != ("acme", "shared/beta")}, ("acme", "shared/alpha"): {"read"},
        ("acme", "professional/acme"): {"read", "write"}, ("zed", "shared/garden"): {"read", "write"}}


def test_grants_that_stand_already_change_nothing(world):
    before = _state(world)
    for wanted in ({}, {("acme", "professional/acme"): "log,read,write", ("acme", "shared/alpha"): []}):
        plan = access_plan.plan_grants(world.vault, wanted)
        assert not plan.rewrites and plan.lines == () and plan.offers.offers() == []
        assert access_plan.apply(plan, approve=False).lines == ()
    assert _state(world) == before


@pytest.mark.parametrize(("key", "allow", "said"), [
    (("yew", "shared/alpha"), ["read"], "Unknown account 'yew'"), (("acme", "shared/none"), ["read"], "Unknown zone 'shared/none'"),
    (("acme", "shared/none"), [], "Unknown zone 'shared/none'"), (("acme", "shared/alpha"), ["own"], "Actions are"),
    (("personal", "shared/alpha"), ["read"], "The personal account holds every grant"),
])
def test_one_grant_that_cant_be_set_refuses_them_all(world, key, allow, said):
    before = _state(world)
    with pytest.raises(AccessCliError, match=f"^{said}"):
        access_plan.plan_grants(world.vault, {("acme", "shared/beta"): ["read"], key: allow})
    assert _state(world) == before


@pytest.mark.parametrize("seed", range(25))
def test_random_grants_are_what_was_asked_and_the_rest_stands(linked_world, seed):
    world, rng = linked_world, random.Random(1000 + seed)
    _random_manifest(world, rng)
    table = load_manifest(world.vault).access
    accounts = sorted(set(table.accounts) - {access.PERSONAL})
    wanted = {(account, zone): rng.sample(ACTIONS, rng.randint(0, 3))
              for account in accounts for zone in table.zones if rng.random() < 0.6}
    before = _grants(world.vault)
    _both(access_plan.plan_grants(world.vault, wanted))
    now = load_manifest(world.vault).access
    assert _grants(world.vault) == {key: set(allow) for key, allow in {**before, **wanted}.items() if allow}
    assert now.zones == table.zones and access.load_lock(world.vault) == now
    assert {a: now.accounts[a].deny for a in accounts} == {a: table.accounts[a].deny for a in accounts}


# Applying


def _both(plan: Plan) -> access_plan.Outcome:
    return access_plan.apply(plan, approve=True, now=NOW)


def _of_another_plan(plan: Plan, other: Plan) -> dict[str, Plan]:
    accounts = {**plan.table.accounts}
    bent = dataclasses.replace(plan, table=dataclasses.replace(plan.table, accounts=accounts))
    accounts.update(other.table.accounts)
    return {"another table": dataclasses.replace(plan, table=other.table), "another text": dataclasses.replace(plan, text=other.text),
            "a table changed in place": bent}


@pytest.mark.parametrize("approve", [True, False], ids=["with its approval", "the manifest alone"])
@pytest.mark.parametrize("how", ["another table", "another text", "a table changed in place"])
def test_a_plan_whose_table_is_not_its_texts_is_refused(world, how, approve):
    plan, other = (access_plan.plan_grant(world.vault, "acme", zone, ["read"]) for zone in ("shared/alpha", "shared/garden"))
    before = _state(world)
    with pytest.raises(AccessCliError, match=r"^The plan's table isn't the one its manifest declares; look again\.$"):
        access_plan.apply(_of_another_plan(plan, other)[how], approve=approve)
    assert _state(world) == before


@pytest.mark.parametrize("approve", [True, False], ids=["with its approval", "the manifest alone"])
def test_a_plan_that_hides_its_change_of_the_manifest_is_refused(world, approve):
    """Applied, it would approve a table that no manifest declares."""
    plan = dataclasses.replace(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]), rewrites=False)
    before = world.tree()
    with pytest.raises(AccessCliError, match=r"^The plan's text isn't the manifest's; look again\.$"):
        access_plan.apply(plan, approve=approve)
    assert world.tree() == before


def test_a_plan_of_offers_alone_is_applied_whatever_the_manifest_lacks(world):
    """Without `[access]` its text has that table added."""
    world.swap("[access]\nschema = 2\n", "")
    plan = access_plan.plan_suggest(world.vault, "shared/alpha")
    access_plan.apply(plan, approve=False)
    assert plan.text.count("[access]") == 1 and world.manifest.read_text(encoding="utf-8") == plan.text


def test_a_plan_stays_with_its_vault_when_the_working_folder_changes(world, monkeypatch):
    monkeypatch.chdir(world.vault.parent)
    plans = [PLANS[kind](dataclasses.replace(world, vault=Path(world.vault.name))) for kind in PLANS]
    plans.append(access_plan.plan_grants(Path(world.vault.name), {("acme", "shared/alpha"): "read"}))
    monkeypatch.chdir(world.home)
    assert {plan.vault for plan in plans} == {world.vault}
    _both(plans[-1])
    assert access.load_lock(world.vault) == plans[-1].table and not (world.home / "vault").exists()


def test_what_was_shown_is_what_is_written(world):
    """The notes change in between: the linked file is no longer linked, and
    another note has come into the zone. Neither the text nor the approved
    table is worked out again."""
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    plan = access_plan.with_offers(plan, plan.offers.offers())
    NO_LINKS(world)
    world.write("Shared/Alpha/New.md", "# New\n\n[[Second]]\n")
    world.write("System/note-interface.toml", "[folders]\nprojects = \"Elsewhere\"\n")
    (world.vault / "Notes/Linked.md").unlink()
    _both(plan)
    assert world.manifest.read_text(encoding="utf-8") == plan.text
    assert access.load_lock(world.vault) == access_plan.table_of(plan.text)
    assert load_manifest(world.vault).access.zones["shared/alpha"].notes == ("Shared/Alpha", "Notes/Linked.md")


CHANGES: dict[str, tuple[Callable[[World], object], str]] = {
    "a manifest edited": (lambda w: w.swap("# Machine manifest", "# My manifest"), "manifest"),
    "a manifest with other line ends": (
        lambda w: w.manifest.write_bytes(w.manifest.read_bytes().replace(b"\n", b"\r\n")), "manifest"),
    "a manifest gone": (lambda w: w.manifest.unlink(), "manifest"),
    "a lock approved elsewhere": (
        lambda w: access.write_lock(w.vault, load_manifest(w.vault).access, now=NOW), "approved access"),
    "a lock in conflict": (lambda w: w.lock.write_text("<<<<<<< ours\n", encoding="utf-8"), "approved access"),
    "a lock gone": (lambda w: w.lock.unlink(), "approved access"),
}


@pytest.mark.parametrize("approve", [True, False], ids=["with its approval", "the manifest alone"])
@pytest.mark.parametrize("change", CHANGES)
@pytest.mark.parametrize("kind", ["approve", "grant", "revoke"])
def test_a_change_in_between_refuses_the_plan(world, kind, change, approve):
    wider(world)
    plan = PLANS[kind](world)
    edit, what = CHANGES[change]
    edit(world)
    before = _state(world)
    with pytest.raises(Changed) as caught:
        access_plan.apply(plan, approve=approve)
    assert str(caught.value) == f"The {what} changed meanwhile; look again."
    workdir = str(world.vault / ".erudition")
    assert {k: v for k, v in _state(world).items() if k != workdir} == {k: v for k, v in before.items() if k != workdir}


def test_a_lock_that_appears_in_between_refuses_a_first_approval(tmp_path, monkeypatch):
    world = build(tmp_path, monkeypatch)
    plan = access_plan.plan_approve(world.vault)
    world.approve()
    with pytest.raises(Changed):
        _both(plan)


def test_a_manifest_saved_while_ours_is_on_its_way_to_the_disk_is_kept(world, monkeypatch):
    """An editor takes no lock of ours."""
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    flushed, saved = os.fsync, []

    def saving(file):
        flushed(file)
        if not saved:
            saved.append(world.manifest.read_bytes() + b"\n# theirs\n")
            world.manifest.write_bytes(saved[0])

    monkeypatch.setattr(os, "fsync", saving)
    with pytest.raises(Changed) as caught:
        _both(plan)
    assert str(caught.value) == "The manifest changed meanwhile; look again."
    assert world.manifest.read_bytes() == saved[0]


@needs_modes
@pytest.mark.parametrize("kind", PLANS)
def test_a_lock_that_cant_be_read_gives_no_plan(world, kind):
    """Unreadable now and unreadable at the apply would look like the same
    lock, and an approval made in between would be overwritten unseen."""
    wider(world)
    before = _state(world)
    with shut(world.lock), pytest.raises(AccessCliError) as caught:
        PLANS[kind](world)
    assert str(caught.value) == f"Can't read {access.LOCK_PATH} (Permission denied), so nothing was changed."
    assert _state(world) == before


@needs_modes
@pytest.mark.parametrize("approve", [True, False], ids=["with its approval", "the manifest alone"])
@pytest.mark.parametrize("rel", ["System/machines.toml", access.LOCK_PATH])
def test_a_file_that_cant_be_read_at_the_apply_refuses_the_plan(world, rel, approve):
    """It is held or shut, which isn't a change: looking again wouldn't help."""
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    before = world.tree()
    with shut(world.vault / rel), pytest.raises(access_plan.Unreadable) as caught:
        access_plan.apply(plan, approve=approve)
    assert str(caught.value) == f"Can't read {rel} (Permission denied), so nothing was changed."
    assert world.tree() == before


@pytest.mark.parametrize("data", [b"<<<<<<< ours\n", b"\xff\xfe not text", b"not a lock"], ids=["in conflict", "not UTF-8", "not TOML"])
def test_a_broken_lock_is_known_by_its_bytes_and_all_the_table_opens_is_shown(world, data):
    world.lock.write_bytes(data)
    plan = access_plan.plan_approve(world.vault)
    assert plan.before.lock == hashlib.sha256(data).hexdigest()
    assert plan.lines == ("first approval (access.lock unreadable)", *ALL_OF_IT)
    world.lock.write_bytes(data + b"\n")
    with pytest.raises(Changed):
        _both(plan)
    _both(access_plan.plan_approve(world.vault))
    assert access.load_lock(world.vault) == plan.table


def test_a_manifest_held_for_a_moment_after_its_rename_is_read_back(world, monkeypatch):
    """Windows refuses to open a file that another program holds. Two refusals
    stand in for one here."""
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    replace, read_bytes, refusals = os.replace, Path.read_bytes, []

    def renamed(source, target):
        replace(source, target)
        refusals.extend([1, 1] if Path(target) == world.manifest else [])

    def held(path):
        if path == world.manifest and refusals:
            refusals.pop()
            raise PermissionError(13, "Permission denied", str(path))
        return read_bytes(path)

    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    monkeypatch.setattr(os, "replace", renamed)
    monkeypatch.setattr(Path, "read_bytes", held)
    access_plan.apply(plan, approve=False)
    assert refusals == [] and world.manifest.read_text(encoding="utf-8") == plan.text


def test_a_manifest_with_mixed_line_ends_has_one_afterwards(world):
    world.manifest.write_bytes(world.manifest.read_bytes().replace(b"\n", b"\r\n", 1))
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    access_plan.apply(plan, approve=False)
    assert world.manifest.read_bytes() == plan.text.replace("\n", "\r\n").encode("utf-8")


@needs_modes
def test_a_command_that_cant_read_a_file_says_which(world, capsys):
    with shut(world.manifest):
        assert access_cli.run(["show", "acme", "--vault", str(world.vault)]) == 1
    said = capsys.readouterr()
    assert len(said.out.splitlines()) == 1 and world.manifest.name in said.out and said.err == ""


def test_a_command_that_cant_write_a_file_says_which(world, monkeypatch, capsys):
    def full(source, target):
        raise OSError(28, "No space left on device", str(source), None, str(target))

    before = world.tree()
    monkeypatch.setattr(os, "replace", full)
    assert access_cli.run_zone(["revoke", "acme", "professional/acme", "--vault", str(world.vault)]) == 1
    said = capsys.readouterr()
    assert len(said.out.splitlines()) == 1 and world.manifest.name in said.out and said.err == ""
    assert world.tree() == before


def test_a_file_saved_again_with_the_same_bytes_is_no_change(world):
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    for path in (world.manifest, world.lock):
        path.write_bytes(path.read_bytes())
    _both(plan)
    assert access.load_lock(world.vault) == plan.table


def test_a_plan_applies_once(world):
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    _both(plan)
    with pytest.raises(Changed):
        _both(plan)


@pytest.mark.parametrize(("commands", "planned"), [
    (("zone grant acme shared/alpha read --yes", "access approve --yes"),
     lambda w: access_plan.plan_grant(w.vault, "acme", "shared/alpha", ["read"])),
    (("zone revoke acme professional/acme write", "access approve --yes"),
     lambda w: access_plan.plan_revoke(w.vault, "acme", "professional/acme", ["write"])),
    (("access approve --yes",), lambda w: access_plan.plan_approve(w.vault)),
], ids=["grant", "revoke", "approve"])
def test_one_apply_ends_in_the_files_of_the_commands(tmp_path, monkeypatch, commands, planned):
    worlds = [build(tmp_path / name, monkeypatch) for name in ("commands", "plan")]
    trees = []
    for world, how in zip(worlds, (commands, planned), strict=True):
        monkeypatch.setenv("HOME", str(world.home))
        monkeypatch.setenv("USERPROFILE", str(world.home))
        world.approve()
        world.swap('notes = ["Shared/Beta"]', 'notes = ["Shared/Beta", "Notes"]')
        if isinstance(how, tuple):
            for command in how:
                with monkeypatch.context() as patch:
                    run = dataclasses.replace(RUNS["approve-no-change"], command=command, approved=False)
                    assert played(world, run, patch)["exit"] == 0
        else:
            _both(how(world))
        trees.append({rel: placed(world, data.decode("utf-8")) for rel, data in world.tree().items()
                      if not rel.startswith("<vault>/.erudition/deny-")})
    assert trees[0] == trees[1]


MANIFEST_CHANGED = "The manifest changed meanwhile; look again."
QUESTIONS: dict[str, tuple[Callable[[World], None], Callable[..., str], int, str]] = {
    "zone add, at its hits": (
        LINKED_HIT, lambda v, ask: access_cli.zone_add(v, "shared/letters", notes=["Notes"], ask=ask), 1, MANIFEST_CHANGED),
    "zone grant, at its hits": (
        HITS, lambda v, ask: access_cli.zone_grant(v, "acme", "shared/alpha", "read", ask=ask), 1, MANIFEST_CHANGED),
    "zone grant, at its last offer": (
        lambda _w: None, lambda v, ask: access_cli.zone_grant(v, "acme", "shared/alpha", "read", ask=ask), 2,
        "Granted read on shared/alpha to acme. Run `erudition access approve` to apply it.\n"
        f"The accepted suggestions were not written: {MANIFEST_CHANGED}"),
    "access suggest, at its first offer": (
        wider, lambda v, ask: access_cli.suggest_zone(v, "shared/alpha", ask=ask), 1, MANIFEST_CHANGED),
    "access approve, at an offer": (wider, lambda v, ask: access_cli.approve(v, ask=ask), 1, MANIFEST_CHANGED),
    "access approve, at the end": (
        wider, lambda v, ask: access_cli.approve(v, ask=ask), 3,
        "The manifest changed meanwhile; look again. Manifest updated with 2 suggestion(s); the lock was not written. "
        "Run `erudition access approve` again to apply it."),
}


@pytest.mark.parametrize("question", QUESTIONS)
def test_a_change_made_while_a_question_stands_is_kept(world, monkeypatch, question):
    """Every question is answered yes; before one of them someone else saves
    the manifest."""
    edit, command, at, said = QUESTIONS[question]
    edit(world)
    monkeypatch.setattr(access_cli.sys.stdin, "isatty", lambda: True, raising=False)
    asked: list[str] = []
    saved: list[tuple[bytes, bytes]] = []

    def ask(words: str) -> str:
        asked.append(words)
        if len(asked) == at:
            world.manifest.write_bytes(world.manifest.read_bytes() + b"\n# Someone's own line\n")
            saved.append((world.manifest.read_bytes(), world.lock.read_bytes()))
        return "y"

    with pytest.raises(AccessCliError) as caught:
        command(world.vault, ask)
    assert str(caught.value) == said and caught.value.code == 1
    assert [(world.manifest.read_bytes(), world.lock.read_bytes())] == saved


def test_a_change_made_while_an_account_is_added_is_kept(world, monkeypatch):
    """`scope add` asks nothing, and still reads the manifest a moment before
    it writes: what it compares with is what it read first."""
    interface, saved = access_cli._interface, []

    def meanwhile(vault):
        world.swap("# Machine manifest", "# Someone's own manifest")
        saved.append(world.tree())
        return interface(vault)

    monkeypatch.setattr(access_cli, "_interface", meanwhile)
    with pytest.raises(Changed, match=MANIFEST_CHANGED):
        access_cli.scope_add(world.vault, "Newco")
    assert [world.tree()] == saved


# After the lock


STANDS = "The approval stands, but this wasn't done:"


def test_settings_that_cant_be_read_are_reported_and_the_rest_goes_on(world):
    (world.acme / "settings.json").write_text("{ not json", encoding="utf-8")
    outcome = _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]))
    assert [line.partition(": can't read ")[0] for line in outcome.failed] == ["Deny rules: acme not updated"]
    assert outcome.lines[0].startswith("Approved: wrote ") and "CLAUDE.md: re-rendered for acme" in outcome.lines
    assert access.load_lock(world.vault) == load_manifest(world.vault).access


def test_an_account_whose_rules_were_skipped_is_named_though_its_file_is_free_again(world, monkeypatch):
    """Named by what happened, since a later look would find nothing wrong."""
    monkeypatch.setattr(denyrules, "HELD_SECONDS", -1.0)
    plan, left = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]), [[1]]
    _once_approved(monkeypatch, lambda: left.append(refused(monkeypatch, world.acme / "settings.json", 1)))
    outcome = _both(plan)
    assert left == [[1], []] and [line.partition(": can't read ")[0] for line in outcome.failed] == ["Deny rules: acme not updated"]


def _once_approved(monkeypatch, does: Callable[[], object]) -> None:
    """`does()` in the moment after the lock was written."""
    write_lock = access.write_lock

    def then(*args, **kwargs):
        write_lock(*args, **kwargs)
        does()

    monkeypatch.setattr(access, "write_lock", then)


def test_an_approval_that_stood_is_named_when_the_manifest_breaks_right_after_it(world, monkeypatch, capsys):
    access_plan.apply(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]), approve=False)
    _once_approved(monkeypatch, lambda: world.manifest.write_text("[not toml", encoding="utf-8"))
    assert access_cli.run(["approve", "--yes", "--vault", str(world.vault)]) == 1
    said = capsys.readouterr().out.splitlines()
    said = said[next(at for at, line in enumerate(said) if line.startswith("Approved: wrote ")):]
    missing = said[said.index(STANDS) + 1:-1]
    assert [line.partition(": can't read which repos ")[0] for line in missing[:2]] == [
        "  Deny rules: acme not updated", "  Deny rules: zed not updated"]
    assert missing[2].startswith("  The deny rules and CLAUDE.md files weren't all updated: ManifestError: ") and len(missing) == 3
    lock = access.load_lock(world.vault)
    assert isinstance(lock, access.AccessTable) and lock.accounts["acme"].has_grant_on("shared/alpha")


def _deny_of(world: World, account: str) -> set[str]:
    settings = world.home / f".claude-{account}/.claude/settings.json"
    return set(json.loads(settings.read_text(encoding="utf-8"))["permissions"]["deny"])


def test_a_config_folder_that_no_file_can_have_is_named_and_stops_no_other(world):
    garden = set(denyrules.path_rules(world.home / "Code/Garden"))
    assert garden <= _deny_of(world, "zed")
    world.swap("~/.claude-acme/.claude", "~/.claude-acme\\u0000/.claude")
    outcome = _both(access_plan.plan_grant(world.vault, "zed", "shared/garden", ["read", "write"]))
    assert outcome.lines[0].startswith("Approved: wrote ")
    assert [line.partition(": can't read ")[0] for line in outcome.failed] == ["Deny rules: acme not updated"]
    assert not garden & _deny_of(world, "zed")


def test_a_manifest_held_for_a_moment_after_the_lock_leaves_nothing_undone(world, monkeypatch):
    left: list[int] = []
    _once_approved(monkeypatch, lambda: left.extend([1, 1]))
    read_bytes = Path.read_bytes

    def held(path):
        if path == world.manifest and left:
            left.pop()
            raise PermissionError(13, "Permission denied", str(path))
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", held)
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    monkeypatch.setattr(denyrules, "regenerate", lambda *_args: denyrules.Rewritten([], {}))
    outcome = _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]))
    assert left == [] and outcome.failed == () and "CLAUDE.md: re-rendered for acme" in outcome.lines


@pytest.mark.skipif(sys.platform != "win32", reason="a file nobody else may open is Windows' own")
@pytest.mark.parametrize("held", ["manifest", "settings"])
def test_a_file_really_held_for_a_moment_after_the_lock_leaves_nothing_undone(world, monkeypatch, held):
    path = world.manifest if held == "manifest" else world.acme / "settings.json"
    _once_approved(monkeypatch, lambda: really_held(path, 0.3).__enter__())
    outcome = _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]))
    assert outcome.failed == () and "CLAUDE.md: re-rendered for acme" in outcome.lines


def _once(monkeypatch, module, name: str, does: Callable[[], object], *, before: bool = False) -> None:
    """`does()` right after `module`'s `name` returned the first time, or right
    `before` it."""
    asked, does_once = getattr(module, name), [does]

    def then(*args, **kwargs):
        if before and does_once:
            does_once.pop()()
        found = asked(*args, **kwargs)
        if does_once:
            does_once.pop()()
        return found

    monkeypatch.setattr(module, name, then)


def _rendered(world: World, account: str) -> bool:
    """Whether the account's CLAUDE.md is what its approved access renders."""
    text = bootstrap.render_scope_claude_md(world.vault, load_manifest(world.vault), account)
    path = world.home / f".claude-{account}/.claude/CLAUDE.md"
    return text is not None and path.is_file() and path.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("named_already", [False, True], ids=["after its rules", "before its rules"])
def test_a_config_folder_that_closes_during_the_approval_is_named_once(world, monkeypatch, named_already):
    """Its rules may be written by then, so no other step has named it."""
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    look, closed = Path.stat, []

    def refusing(self, **kwargs):
        if closed and self == world.acme:
            raise PermissionError(errno.EACCES, "Permission denied", str(self))
        return look(self, **kwargs)

    monkeypatch.setattr(Path, "stat", refusing)
    _once(monkeypatch, denyrules, "regenerate", lambda: closed.append(1), before=named_already)
    outcome = _both(plan)
    step = "Deny rules: acme not updated" if named_already else "CLAUDE.md: acme not re-rendered"
    assert [line.partition(": can't read its config folder: ")[0] for line in outcome.failed] == [step]


@needs_modes
def test_a_config_folder_that_shuts_while_the_rules_are_made_has_its_claude_md_named_too(world, monkeypatch):
    """The rules' line names the settings: that says nothing of the CLAUDE.md."""
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    _once_approved(monkeypatch, lambda: _once(
        monkeypatch, denyrules, "_in_line", lambda: world.acme.parent.chmod(0), before=True))
    try:
        failed = _both(plan).failed
    finally:
        world.acme.parent.chmod(0o700)
    assert [line.partition(f": can't read {world.acme}")[0].partition(": can't read its config folder")[0] for line in failed] == [
        "Deny rules: acme not updated", "CLAUDE.md: acme not re-rendered"]


def test_an_approval_that_lands_between_a_render_and_its_write_leaves_no_older_claude_md(world, monkeypatch):
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    second: list[access_plan.Outcome] = []
    _once(monkeypatch, bootstrap, "write_atomic", before=True, does=lambda: second.append(
        _both(access_plan.plan_grant(world.vault, "acme", "shared/beta", ["read"]))))
    first = _both(plan)
    for outcome in (first, *second):
        assert outcome.failed == () and "CLAUDE.md: re-rendered for acme" in outcome.lines
    assert _rendered(world, "acme") and "shared/beta" in str(access.load_lock(world.vault))


def test_a_claude_md_that_another_approval_brought_up_to_date_is_told_of(world, monkeypatch):
    """Whoever wrote it: it isn't what it was before this approval."""
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    _once(monkeypatch, bootstrap, "refresh_scope_claude_md", before=True, does=lambda: _both(
        access_plan.plan_grant(world.vault, "acme", "shared/beta", ["read"])))
    outcome = _both(plan)
    assert outcome.failed == () and "CLAUDE.md: re-rendered for acme" in outcome.lines and _rendered(world, "acme")


def test_a_claude_md_that_never_equals_its_render_is_named(world, monkeypatch):
    """An editor's plugin that saves it anew each time: no approval waits for
    the end of that."""
    write = bootstrap.write_atomic
    monkeypatch.setattr(bootstrap, "write_atomic", lambda vault, path, text, newline: write(vault, path, text + "x", newline))
    assert [line.partition(": PermissionError: ")[0] for line in _both(access_plan.plan_grant(
        world.vault, "acme", "shared/alpha", ["read"])).failed] == ["CLAUDE.md: acme not re-rendered"]


def _held_claude_md(world: World, monkeypatch) -> None:
    """acme's CLAUDE.md stays held, and the lock for a moment while zed's is made."""
    replace, refresh = os.replace, bootstrap.refresh_scope_claude_md

    def held(source, target):
        if Path(target) == world.acme / "CLAUDE.md":
            raise PermissionError(13, "Permission denied", str(target))
        replace(source, target)

    def for_zed(vault, manifest, account):
        if account == "zed" and not lock:
            lock.append(refused(monkeypatch, world.lock, 100))
        return refresh(vault, manifest, account)

    lock: list[list[int]] = []
    monkeypatch.setattr(os, "replace", held)
    monkeypatch.setattr(bootstrap, "refresh_scope_claude_md", for_zed)


def test_a_claude_md_that_stays_held_costs_no_other_its_wait(world, monkeypatch):
    """What was waited for in vain is that file, and not the lock beside it."""
    world.swap('config_dir = "~/.claude-zed/.claude"\n', 'config_dir = "~/.claude-zed/.claude"\nclaude_md = "System/Claude/CLAUDE.scope.md"\n')
    world.approve()
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    clock(monkeypatch)
    _held_claude_md(world, monkeypatch)
    assert [line.partition(": PermissionError: ")[0] for line in _both(plan).failed] == ["CLAUDE.md: acme not re-rendered"]
    assert _rendered(world, "zed")


@pytest.mark.parametrize("reads", [100, 100_000], ids=["for a moment", "for good"])
def test_a_template_that_is_held_is_waited_for_and_never_called_missing(world, monkeypatch, reads):
    plan, template = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]), world.vault / "System/Claude/CLAUDE.scope.md"
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    clock(monkeypatch)
    refused(monkeypatch, template, reads)
    failed = _both(plan).failed
    if reads == 100:
        assert failed == () and _rendered(world, "acme")
    else:
        assert [line.partition(": PermissionError: ")[0] for line in failed] == ["CLAUDE.md: acme not re-rendered"]
        assert repr(str(template)) in failed[0]


HOLDS = [(first, reads) for first in range(1, 9) for reads in (1, 2, 100)]


def _approve_while_held(world: World, monkeypatch, first: int, reads: int) -> access_plan.Outcome:
    """Every step after the read-back reads the lock anew: `reads` of them,
    from the `first` one on, find it held."""
    plan, asked = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]), itertools.count(1)

    def held(read):
        def refusing(self, *args, **kwargs):
            if self == world.lock and first <= next(asked) < first + reads:
                raise PermissionError(errno.EACCES, "Permission denied", str(self))
            return read(self, *args, **kwargs)

        return refusing

    def begins() -> None:
        for name in ("read_bytes", "read_text"):
            patch.setattr(Path, name, held(getattr(Path, name)))

    with monkeypatch.context() as patch:
        _once(patch, access_plan, "_read_back", begins)
        return _both(plan)


@pytest.mark.parametrize(("first", "reads"), HOLDS)
def test_a_claude_md_left_as_it_was_is_named_whenever_the_lock_is_held(world, monkeypatch, first, reads):
    """An account whose access can't be read looks like one with nothing to do."""
    failed = _approve_while_held(world, monkeypatch, first, reads).failed
    assert _rendered(world, "acme") or any(line.startswith(("CLAUDE.md: acme ", access.LOCK_PATH)) for line in failed)


@pytest.mark.parametrize(("first", "reads"), HOLDS)
def test_a_lock_held_for_a_moment_leaves_no_claude_md_as_it_was(world, monkeypatch, first, reads):
    monkeypatch.setattr(denyrules, "HELD_SECONDS", 5.0)
    outcome = _approve_while_held(world, monkeypatch, first, reads)
    assert outcome.failed == () and "CLAUDE.md: re-rendered for acme" in outcome.lines and _rendered(world, "acme")


def test_an_approval_that_lands_while_the_lock_is_held_is_not_passed_over(world, monkeypatch):
    """Its rules may have been overwritten with older ones."""
    plan = access_plan.plan_grant(world.vault, "zed", "shared/beta", ["log"])

    def meanwhile() -> None:
        world.swap(ACME_OWN, ACME_OWN + ALPHA)
        access.write_lock(world.vault, load_manifest(world.vault).access)
        refused(monkeypatch, world.lock, 1)

    monkeypatch.setattr(denyrules, "HELD_SECONDS", -1.0)
    _once(monkeypatch, denyrules, "regenerate", meanwhile)
    assert [line.partition(" was written and ")[0] for line in _both(plan).failed] == [access.LOCK_PATH]


def test_a_failure_after_the_lock_is_reported_and_not_undone(world, monkeypatch):
    def full(*_args):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(denyrules, "regenerate", full)
    outcome = _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]))
    assert outcome.lines[0].startswith("Approved: wrote ")
    assert outcome.failed == (
        "The deny rules and CLAUDE.md files weren't all updated: OSError: [Errno 28] No space left on device",)
    assert access.load_lock(world.vault) == load_manifest(world.vault).access
    wider_still = access_plan.plan_grant(world.vault, "acme", "shared/beta", ["log"])
    access_plan.apply(wider_still, approve=False)
    with pytest.raises(AccessCliError) as caught:
        access_cli.approve(world.vault, yes=True)
    said = str(caught.value).splitlines()
    assert said[0].startswith("Approved: wrote ") and said[-3:-1] == [STANDS, f"  {outcome.failed[0]}"]
    assert caught.value.code == 1


def test_an_error_after_the_lock_never_says_the_lock_was_not_written(world, monkeypatch):
    def full(*_args):
        raise OSError(28, "No space left on device")

    wider(world)
    monkeypatch.setattr(access_cli.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(denyrules, "regenerate", full)
    with pytest.raises(AccessCliError) as caught:
        access_cli.approve(world.vault, ask=lambda _words: "y")
    assert load_manifest(world.vault).access.accounts["acme"].has_grant_on("shared/beta")
    assert access.load_lock(world.vault) == load_manifest(world.vault).access
    assert "was not written" not in str(caught.value) and "No space left" in str(caught.value)


@needs_modes
def test_a_config_folder_that_cant_be_reached_is_reported_and_the_rest_goes_on(world):
    """Pythons differ here: up to 3.13 `is_dir` raises, later it says no."""
    world.swap('{ zone = "professional/zed", allow = ["read", "write", "log"] }',
               '{ zone = "professional/zed", allow = ["read"] }, { zone = "shared/garden", allow = ["read", "write"] }')
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    garden = set(denyrules.path_rules(world.home / "Code/Garden"))
    zed = world.home / ".claude-zed/.claude/settings.json"
    assert garden <= set(json.loads(zed.read_text(encoding="utf-8"))["permissions"]["deny"])
    with shut(world.acme.parent):
        outcome = _both(plan)
    assert access.load_lock(world.vault) == plan.table and outcome.lines[0].startswith("Approved: wrote ")
    assert [line.partition(": can't read ")[0] for line in outcome.failed] == ["Deny rules: acme not updated"]
    assert not garden & set(json.loads(zed.read_text(encoding="utf-8"))["permissions"]["deny"])


def test_a_claude_md_that_cant_be_written_is_a_failure_too(world, monkeypatch):
    replace = os.replace

    def full(source, target):
        if Path(target).name == "CLAUDE.md":
            raise OSError(28, "No space left on device")
        replace(source, target)

    monkeypatch.setattr(os, "replace", full)
    outcome = _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]))
    said = "CLAUDE.md: acme not re-rendered: OSError: [Errno 28] No space left on device"
    assert outcome.failed == (said,) and said in outcome.lines


def test_a_manifest_held_right_after_its_write_is_told_of_with_where_the_change_stands(world, monkeypatch):
    write = dailynote.write_bytes_atomic
    left: list[list[int]] = []

    def then_held(vault, path, data, was=None):
        write(vault, path, data, was)
        if path == world.manifest:
            left.append(refused(monkeypatch, path, 100))

    monkeypatch.setattr(denyrules, "HELD_SECONDS", -1.0)
    monkeypatch.setattr(dailynote, "write_bytes_atomic", then_held)
    with pytest.raises(AccessCliError) as said:
        access_cli.zone_grant(world.vault, "acme", "shared/alpha", "read", yes=True)
    left[0].clear()
    assert str(said.value).startswith("The change is in System/machines.toml and waits for `erudition access approve`, but ")
    assert "Permission denied" in str(said.value)
    assert [line for line in access_plan.plan_approve(world.vault).lines if "shared/alpha" in line]


def test_a_template_that_is_gone_is_a_failure_too(world):
    (world.vault / "System/Claude/CLAUDE.scope.md").unlink()
    outcome = _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]))
    said = "CLAUDE.md: acme has no template at System/Claude/CLAUDE.scope.md"
    assert outcome.failed == (said,) and said in outcome.lines


@pytest.mark.parametrize("error", [PermissionError(13, "Permission denied"), RuntimeError("Could not determine home directory.")],
                         ids=lambda error: type(error).__name__)
@pytest.mark.parametrize(("module", "name"), [
    (denyrules, "regenerate"), (denyrules, "survey"), (denyrules, "config_folder"), (denyrules, "_read_json"),
    (bootstrap, "scope_claude_md_path"), (bootstrap, "refresh_scope_claude_md"), (bootstrap, "render_scope_claude_md"),
], ids=lambda it: it if isinstance(it, str) else it.__name__.rpartition(".")[2])
def test_nothing_after_the_lock_raises(world, monkeypatch, module, name, error):
    """Whatever `apply` asks once the lock is written."""
    def broken(*_args, **_kwargs):
        raise error

    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    monkeypatch.setattr(module, name, broken)
    outcome = _both(plan)
    assert outcome.lines[0].startswith("Approved: wrote ") and outcome.failed
    assert any(str(error) in line for line in outcome.failed)
    assert access.load_lock(world.vault) == plan.table


@needs_modes
def test_a_lock_that_cant_be_read_back_is_a_failure_and_equals_nothing(world, monkeypatch):
    write_lock = access.write_lock

    def then_shut(*args, **kwargs):
        write_lock(*args, **kwargs)
        world.lock.chmod(0)

    monkeypatch.setattr(access, "write_lock", then_shut)
    try:
        outcome = _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]))
    finally:
        world.lock.chmod(0o600)
    assert outcome.lines[0].startswith("Approved: wrote ") and outcome.after.lock is None
    assert outcome.failed == (f"{access.LOCK_PATH} was written and can't be read back; "
                              "the CLAUDE.md files that follow from it weren't refreshed.",)


def test_nobody_waits_for_the_look_through_the_repos(world, monkeypatch):
    """With hundreds of repos it takes seconds, and every hook's Log line
    needs the vault's lock."""
    survey, held = denyrules.survey, []

    def looked(root):
        held.append((world.vault / ".erudition/log.lock").exists())
        return survey(root)

    monkeypatch.setattr(denyrules, "survey", looked)
    _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]))
    _both(access_plan.plan_approve(world.vault))
    assert held == [False, False]


@pytest.mark.parametrize("encoding", ["utf-16", "cp1252"])
@pytest.mark.parametrize(("file", "command"), [
    ("System/machines.toml", "approve --yes"), ("System/machines.toml", "show acme"),
    ("System/machines.toml", "zone grant acme shared/alpha read"),
    ("System/note-interface.toml", "zone grant acme shared/alpha read")])
def test_a_file_that_powershell_saved_its_own_way_ends_no_command_in_a_traceback(world, capsys, file, encoding, command):
    path = world.vault / file
    path.write_bytes((path.read_text(encoding="utf-8") + "\n# für alle\n").encode(encoding))
    before = world.tree()
    program, *words = command.split()
    run = {"zone": access_cli.run_zone}.get(program, access_cli.run)
    assert run([*(words if program == "zone" else [program, *words]), "--vault", str(world.vault)]) == 1
    said = "".join(capsys.readouterr())
    assert f"{file} isn't UTF-8 text" in said and "Save it as UTF-8" in said and "Traceback" not in said
    assert world.tree() == before


def test_a_manifest_with_a_byte_order_mark_is_changed_as_one_without(world):
    """The mark isn't written back: older releases, on the vault's other
    machines too, take a marked manifest for no TOML."""
    path = world.vault / "System/machines.toml"
    text = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    after = []
    for mark in (b"", b"\xef\xbb\xbf"):
        path.write_bytes(mark + text)
        assert access_plan.plan_approve(world.vault).lines == (), "the mark is no change of access"
        assert path.read_bytes() == mark + text
        access_plan.apply(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]), approve=False)
        after.append(path.read_bytes())
    assert after[0] == after[1] != text


def test_a_lock_that_cant_be_replaced_leaves_nothing_approved_and_says_so(world, monkeypatch, capsys):
    """On Windows a program that opened it without sharing its deletion."""
    access_plan.apply(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]), approve=False)
    held = PermissionError(13, "Access is denied", "a.tmp", 5, str(world.lock))
    before = world.lock.read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(access, "write_lock", lambda *_args: (_ for _ in ()).throw(held))
        assert access_cli.run(["approve", "--yes", "--vault", str(world.vault)]) == 1
    assert f"Nothing was approved: {held}" in "".join(capsys.readouterr()) and world.lock.read_bytes() == before


def test_settings_that_were_held_only_before_the_lock_are_not_called_missing(world, monkeypatch, capsys):
    """The rules' first look gives up, the second one after the lock is through."""
    _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"]))
    in_line, tried = denyrules._in_line, []

    def held_at_first(vault, table, account, *rest):
        tried.append(account)
        if tried.count("acme") == 1 and account == "acme":
            raise denyrules.DenyRulesError("can't read settings.json: it is held")
        return in_line(vault, table, account, *rest)

    monkeypatch.setattr(denyrules, "_in_line", held_at_first)
    capsys.readouterr()
    assert access_cli.run_zone(["revoke", "acme", "shared/garden", "--vault", str(world.vault)]) == 0
    assert access_cli.run(["approve", "--yes", "--vault", str(world.vault)]) == 0
    out, err = capsys.readouterr()
    assert tried.count("acme") == 2 and "not updated" not in out + err
    assert set(denyrules.path_rules(world.home / "Code/Garden")) <= _denied_in(world.acme)


def test_what_stayed_open_is_told_of_when_the_second_try_breaks_off(world, monkeypatch):
    (world.acme / "settings.json").write_text("[]", encoding="utf-8")
    monkeypatch.setattr(denyrules, "follow_the_lock", lambda *_args: (_ for _ in ()).throw(RuntimeError("no more")))
    failed = _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])).failed
    assert failed == (f"Deny rules: acme not updated: {world.acme / 'settings.json'} isn't a JSON object",
                      "The deny rules and CLAUDE.md files weren't all updated: RuntimeError: no more")


@pytest.mark.parametrize("mine", ["vault_path = '/no/such/vault'", "vault_path = ["], ids=["a vault that is gone", "no TOML"])
def test_a_machine_whose_own_vault_cant_be_told_is_asked_which_one_is_meant(world, monkeypatch, capsys, mine):
    """The working folder's file may name any vault, so it doesn't decide."""
    repo = world.home / "Code/Garden"
    for file, text in ((world.home / ".config/erudition/erudition.toml", mine),
                       (repo / "erudition.toml", f'vault_path = "{world.vault.as_posix()}"')):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"{text}\n", encoding="utf-8")
    monkeypatch.delenv("ERUDITION_VAULT_PATH", raising=False)
    monkeypatch.chdir(repo)
    assert access_cli.run(["show", "acme"]) == 1
    said = "".join(capsys.readouterr())
    assert "This machine's own vault can't be told" in said and "--vault" in said
    assert access_cli.run(["show", "acme", "--vault", str(world.vault)]) == 0


def test_a_config_file_in_the_working_folder_turns_no_command_to_another_vault(world, monkeypatch, capsys):
    """A session can write one into its repo, with a vault beside it whose
    record calls the account's rules its own."""
    repo = world.home / "Code/Garden"
    crafted = Path(shutil.copytree(world.vault, repo / "vault"))
    mine = world.home / ".config/erudition/erudition.toml"
    mine.parent.mkdir(parents=True)
    for file, vault in ((mine, world.vault), (repo / "erudition.toml", crafted)):
        file.write_text(f'vault_path = "{vault.as_posix()}"\n', encoding="utf-8")
    monkeypatch.delenv("ERUDITION_VAULT_PATH", raising=False)
    monkeypatch.chdir(repo)
    before = world.tree()
    assert access_cli.run(["approve", "--yes"]) == 1
    said = "".join(capsys.readouterr())
    assert f"erudition.toml in this folder names another vault ({crafted.resolve()})" in said and "--vault" in said
    assert world.tree() == before
    assert access_cli.run(["show", "acme", "--vault", str(crafted)]) == 0
    mine.unlink()
    assert access_cli.run(["show", "acme"]) == 0


def test_an_approval_with_another_home_folder_names_the_accounts_it_left_open(world, monkeypatch):
    _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read"]))
    settings = (world.acme / "settings.json").read_bytes()
    (world.home.parent / "other").mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(world.home.parent / "other"))
    outcome = _both(access_plan.plan_revoke(world.vault, "acme", "shared/garden", None))
    assert (world.acme / "settings.json").read_bytes() == settings
    assert sum(f"are of the home folder {world.home}" in line for line in outcome.failed) == 2


def test_only_a_repo_whose_rule_is_dropped_is_asked_while_the_vaults_lock_is_held(world, monkeypatch):
    origin_of, held = denyrules.origin_of, []

    def asked(folder):
        held.extend([folder.name] if (world.vault / ".erudition/log.lock").exists() else [])
        return origin_of(folder)

    monkeypatch.setattr(denyrules, "origin_of", asked)
    _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"]))
    assert held == ["Garden"]


def _shed_is_the_persons_now(world: World) -> None:
    subprocess.run(["git", "-C", str(world.home / "Code/Shed"), "remote", "remove", "origin"], check=True)


CLOSED_MEANWHILE: dict[str, tuple[str, Callable[[World], object]]] = {
    "a new repo": ("Late", lambda world: _a_repo_of(world, "Late", str(world.home / "elsewhere"))),
    "a repo that was open": ("Shed", _shed_is_the_persons_now),
}


@pytest.mark.parametrize("name", CLOSED_MEANWHILE)
def test_a_repo_that_a_hook_closed_since_the_look_through_them_stays_closed(world, monkeypatch, name):
    """The repos are looked through before the vault's lock is taken. What the
    approval drops, it asks about again."""
    repo, change = CLOSED_MEANWHILE[name]
    _a_repo_of(world, "Shed", "https://github.com/yard/shed.git")
    denyrules.refresh(world.vault)
    closed = set(denyrules.path_rules(world.home / "Code" / repo))
    assert not closed & _denied_in(world.acme)
    plan = access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"])

    def meanwhile() -> None:
        change(world)
        denyrules.refresh(world.vault)
        assert closed <= _denied_in(world.acme)

    _once(monkeypatch, denyrules, "survey", meanwhile)
    _both(plan)
    assert not set(denyrules.path_rules(world.home / "Code/Garden")) & _denied_in(world.acme)
    assert closed <= _denied_in(world.acme)


def test_an_approval_that_lands_meanwhile_keeps_its_own_deny_rules(world, monkeypatch):
    """The second one takes the repo's zone away again, and is through before
    the first one's rules are written."""
    regenerate, later = denyrules.regenerate, []

    def slow(*args):
        if not later:
            later.append(True)
            _both(access_plan.plan_revoke(world.vault, "acme", "shared/garden", None))
        return regenerate(*args)

    monkeypatch.setattr(denyrules, "regenerate", slow)
    _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"]))
    settings = (world.acme / "settings.json").read_bytes()
    monkeypatch.setattr(denyrules, "regenerate", regenerate)
    assert not load_manifest(world.vault).access.accounts["acme"].has_grant_on("shared/garden")
    assert denyrules.refresh(world.vault) == [] and (world.acme / "settings.json").read_bytes() == settings


def _garden_closed_in_each(world: World, monkeypatch) -> list[bool]:
    """Of each settings file written for acme from now on: whether it denies
    the whole repo."""
    write, closed = dailynote.write_bytes_atomic, []
    garden = set(denyrules.path_rules(world.home / "Code/Garden"))

    def noted(vault, target, *rest):
        write(vault, target, *rest)
        if target == world.acme / "settings.json":
            closed.append(garden <= _deny_of(world, "acme"))

    monkeypatch.setattr(dailynote, "write_bytes_atomic", noted)
    return closed


def test_a_repo_that_only_the_projects_map_closes_is_named_with_the_reason(world, capsys):
    """So that a person sees where its rules come from, also when there is
    nothing to approve."""
    assert access_plan.plan_approve(world.vault).closed_by_map == ()
    repo = world.home / "Code/Lib"
    for words in (["init", "-q", str(repo)], ["-C", str(repo), "remote", "add", "origin", "https://github.com/else/lib.git"]):
        subprocess.run(["git", *words], check=True, capture_output=True)
    world.manifest.write_text(world.manifest.read_text(encoding="utf-8") + '\n[automation.projects]\nLib = "Gone"\nGarden = "Gone"\n',
                              encoding="utf-8")
    plan = access_plan.plan_approve(world.vault)
    line = (f'{repo} is closed to every other account: [automation.projects] maps it to "Gone", '
            "whose project note can't be found, and no zone claims it.")
    assert plan.closed_by_map == (line,) and plan.lines == ()
    assert access_cli.run(["approve", "--vault", str(world.vault)]) == 0
    assert line in capsys.readouterr().out.splitlines() and set(denyrules.path_rules(repo)) <= _deny_of(world, "acme")
    world.write("01-Projects/Gone/Gone.md", "---\ntype: project\n---\n\n# Gone\n")
    assert access_plan.plan_approve(world.vault).closed_by_map == ()


def _before_the_yes(world: World, capsys) -> list[str]:
    """What `access approve` prints before its question is answered."""
    capsys.readouterr()
    assert access_cli.run(["approve", "--vault", str(world.vault), "--yes"]) == 0
    printed = capsys.readouterr().out.splitlines()
    return printed[:next(at for at, line in enumerate(printed) if line.startswith("Approved"))]


def test_the_repos_that_open_as_an_account_and_its_zone_go_are_named(world, capsys):
    """The way the README lets an account go. No zone claims its repos after
    that, and one that nobody claims stands open to the accounts that stay."""
    _a_repo_of(world, "Shop", "https://github.com/acme-corp/shop.git")
    world.approve()
    shop = set(denyrules.path_rules(world.home / "Code/Shop"))
    assert shop <= _deny_of(world, "zed")
    data = world.manifest.read_text(encoding="utf-8")
    for head in ("[accounts.acme]", '[zones."professional/acme"]'):
        begin = data.index(head)
        data = data[:begin] + data[data.index("\n[", begin) + 1:]
    world.manifest.write_text(data, encoding="utf-8")
    plan = access_plan.plan_approve(world.vault)
    assert plan.lines == (
        "- zone professional/acme", "- notes professional/acme 01-Projects/Acme", "- remotes professional/acme github.com/acme-corp",
        "- account acme", "- grant acme professional/acme read,write,log", "- claude_md acme System/Claude/CLAUDE.scope.md",
        "- config_dir acme ~/.claude-acme/.claude")
    assert plan.gains["zed"]["read"].repos == plan.gains["zed"]["write"].repos == ("Shop",)
    line = f"{world.home / 'Code/Shop'} opens to zed: no zone claims it any more."
    assert plan.opens == (line,)
    assert _before_the_yes(world, capsys)[-1] == line and not shop & _deny_of(world, "zed")
    assert access_plan.plan_approve(world.vault).opens == ()


def _shut(world: World, account: str, folder: Path) -> bool:
    """Whether a rule keeps the account from reading the folder, on it or on one around it."""
    deny = _deny_of(world, account)
    return any(denyrules.path_rules(place)[0] in deny for place in (folder, *folder.parents))


def _open_and_shut_by_approving(world: World, capsys, *folders: Path) -> tuple[dict[Path, list[str]], dict[Path, list[str]]]:
    """Which accounts the approval really opens each folder to, and shuts it
    to. What the plan says of it is checked on the way."""
    before = {(folder, account): _shut(world, account, folder) for folder in folders for account in ("acme", "zed")}
    plan = access_plan.plan_approve(world.vault)
    said = {Path(folder): accounts.split(": ")[0].split(", ") for folder, accounts in (line.split(" opens to ") for line in plan.opens)}
    if plan.opens:
        assert _before_the_yes(world, capsys)[-len(plan.opens):] == list(plan.opens)
    else:
        assert not [line for line in _before_the_yes(world, capsys) if " opens to " in line]
    opened: dict[Path, list[str]] = {}
    shut: dict[Path, list[str]] = {}
    for (folder, account), was in before.items():
        if was != (now := _shut(world, account, folder)):
            (shut if now else opened).setdefault(folder, []).append(account)
    assert said == opened
    for found, moves in ((opened, plan.gains), (shut, plan.losses)):
        for folder, accounts in found.items():
            assert all({folder.name, str(folder)} & {*moves[account]["read"].repos} for account in accounts), (folder, moves)
    return opened, shut


@pytest.mark.parametrize("to", ["~/Work", "~/Code/own", "~/Code/own/deep", "~"])
def test_a_projects_folder_that_moves_names_what_it_really_opens(world, capsys, to):
    """A repo is judged by the folder right in the projects folder that holds
    it. So a wider one shuts what it held, a narrower one opens what lies in
    it, and what it leaves opens whoever it is of."""
    code = world.home / "Code"
    _a_repo_of(world, "Shop", "https://github.com/acme-corp/shop.git")
    _a_repo_of(world, "own/Lib", "https://github.com/else/lib.git")
    (code / "own/deep").mkdir()
    new = world.home / to.replace("~", ".")
    new.mkdir(exist_ok=True)
    world.approve()
    world.swap('projects_root = "~/Code"', f'projects_root = "{to}"')
    folders = [*denyrules.repo_folders(code), *denyrules.repo_folders(new.resolve())]
    opened, shut = _open_and_shut_by_approving(world, capsys, *dict.fromkeys(folders))
    if to == "~":
        assert not opened and shut[code / "Shop"] == ["acme"]
    else:
        assert opened[code / "Shop"] == ["zed"] and opened[code / "Private"] == ["acme", "zed"]
        assert (opened.get(code / "own/Lib") == ["acme", "zed"]) == (to == "~/Code/own")
        assert opened[code / "own"] == ["acme", "zed"]


def test_the_projects_folder_itself_is_named_with_the_reason(world):
    """Files that lie loose in it have no rule any more."""
    (world.home / "Code/own").mkdir()
    world.approve()
    world.swap('projects_root = "~/Code"', 'projects_root = "~/Code/own"')
    assert (f"{world.home / 'Code/own'} opens to acme, zed: it is the projects folder now, and only what each repo in it is counts."
            in access_plan.plan_approve(world.vault).opens)


def test_no_repo_opens_while_the_new_projects_folder_isnt_there(world):
    """It is named all the same: a hook opens it once the folder is there."""
    world.approve()
    before = {account: _deny_of(world, account) for account in ("acme", "zed")}
    world.swap('projects_root = "~/Code"', 'projects_root = "~/Elsewhere"')
    plan = access_plan.plan_approve(world.vault)
    private = world.home / "Code/Private"
    assert f"{private} opens to acme, zed: it isn't in the projects folder any more." in plan.opens
    assert str(private) in plan.gains["zed"]["read"].repos
    outcome = access_plan.apply(plan, approve=True)
    assert {account: _deny_of(world, account) for account in ("acme", "zed")} == before
    why = f"{world.home / 'Elsewhere'} isn't there, so no rule was taken away"
    assert [line for line in outcome.failed if "acme" in line and why in line], outcome.failed


def test_a_machine_that_gives_up_its_projects_folder_is_done_with_the_approval(world, capsys):
    world.approve()
    world.swap('projects_root = "~/Code"', "")
    opened, _ = _open_and_shut_by_approving(world, capsys, *denyrules.repo_folders(world.home / "Code"))
    assert opened[world.home / "Code/Private"] == ["acme", "zed"]
    outcome = access_plan.apply(access_plan.plan_approve(world.vault), approve=True)
    assert outcome.failed == () and denyrules.refresh(world.vault) == [] and capsys.readouterr().err == ""


def test_a_machine_with_a_new_name_opens_nothing_before_it_has_a_folder_and_then_names_it(world, monkeypatch, capsys):
    """The approved table knows no folder for the new name; the accounts'
    records know the one their rules are of."""
    world.approve()
    repos = denyrules.repo_folders(world.home / "Code")
    monkeypatch.setenv("ERUDITION_HOST", "newbox")
    world.swap(ACME_OWN, ACME_OWN.replace('"write", ', ""))
    plan = access_plan.plan_approve(world.vault)
    private = world.home / "Code/Private"
    assert plan.lines and plan.opens == () and _shut(world, "acme", private)
    assert [line for line in access_plan.apply(plan, approve=True).failed
            if "the rules were made as testbox, and newbox has no projects_root, so no rule was taken away" in line]
    assert _shut(world, "acme", private)
    (world.home / "Work").mkdir()
    world.manifest.write_text(world.manifest.read_text(encoding="utf-8") + '\n[hosts.newbox]\nprojects_root = "~/Work"\n', encoding="utf-8")
    opened, _ = _open_and_shut_by_approving(world, capsys, *repos)
    assert opened[private] == ["acme", "zed"]


class _Cut(BaseException):
    """The end of the process, as far as its files go."""


def _garden_goes_to_zed(world: World) -> Plan:
    """One approval that takes the repo from acme and opens it to zed."""
    _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"]))
    return access_plan.plan_grants(world.vault, {
        ("acme", "shared/garden"): [], ("zed", "shared/garden"): ["read", "write"]})


def _gardeners(world: World) -> tuple[set[str], set[str]]:
    """The accounts whose settings leave the repo open, and those that the
    lock on the disk lets in."""
    garden, lock = set(denyrules.path_rules(world.home / "Code/Garden")), access.load_lock(world.vault)
    assert isinstance(lock, access.AccessTable)
    return ({account for account in ("acme", "zed") if not garden <= _deny_of(world, account)},
            {account for account in ("acme", "zed") if lock.accounts[account].has_grant_on("shared/garden")})


def test_no_repo_is_open_to_an_account_while_the_lock_on_the_disk_closes_it(world, monkeypatch):
    """Looked at after every write: what is taken away is closed before the
    lock says so, what is given opens after it."""
    plan, replace, seen = _garden_goes_to_zed(world), os.replace, []

    def noted(source, target):
        replace(source, target)
        seen.append(_gardeners(world))

    monkeypatch.setattr(os, "replace", noted)
    assert _both(plan).failed == ()
    assert [(sorted(is_open), sorted(let_in)) for is_open, let_in in seen if not is_open <= let_in] == []
    assert (set(), {"acme"}) in seen and seen[-1] == ({"zed"}, {"zed"})


@pytest.mark.parametrize("at", range(1, 10))
def test_an_approval_killed_at_any_write_opens_nothing_and_a_hook_brings_the_rules_in_line(world, monkeypatch, at):
    plan, replace, count = _garden_goes_to_zed(world), os.replace, itertools.count(1)

    def last(source, target):
        if next(count) == at:
            raise _Cut
        replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", last)
        with contextlib.suppress(_Cut):
            assert _both(plan) and at == 9
    is_open, let_in = _gardeners(world)
    assert is_open <= let_in
    denyrules.refresh(world.vault)
    assert _gardeners(world) == (let_in, let_in)


def _acme_moves(world: World, folder: str) -> None:
    """acme's config folder, as the manifest says it."""
    text = world.manifest.read_text(encoding="utf-8")
    was = next(line for line in text.splitlines() if line.startswith('config_dir = "~/.claude-acme'))
    (world.home / folder).mkdir(parents=True, exist_ok=True)
    world.swap(was, f'config_dir = "~/{folder}"')


def _approval_ends(world: World, monkeypatch, end: BaseException, *, after: bool = False) -> None:
    """It gets as far as the lock, and that isn't written; or `after` it was."""
    write_lock = access.write_lock

    def ends(*args):
        if after:
            write_lock(*args)
        raise end

    with monkeypatch.context() as patch:
        patch.setattr(access, "write_lock", ends)
        with pytest.raises(type(end)):
            _both(access_plan.plan_approve(world.vault))


OLD, NEW = ".claude-acme/.claude", ".claude-acme-new/.claude"
MOVES = {
    "the lock can't be written": (OSError(28, "No space left on device"), [NEW]),
    "killed before the lock": (_Cut(), [NEW]),
    "the folder is changed back after it": (_Cut(), [OLD]),
    "approved there and back": (None, [NEW, OLD]),
}


@pytest.mark.parametrize("hook", [True, False], ids=["a session starts", "no session"])
@pytest.mark.parametrize("move", MOVES)
def test_a_grant_opens_the_repo_after_an_accounts_config_folder_changed(world, monkeypatch, move, hook):
    """Whatever became of the change's first approval: the rules are still
    known as Erudition's, in the folder the lock says."""
    ended, then = MOVES[move]
    if ended:
        _acme_moves(world, NEW)
        _approval_ends(world, monkeypatch, ended)
    for folder in then:
        if hook:
            denyrules.refresh(world.vault)
        _acme_moves(world, folder)
        assert _both(access_plan.plan_approve(world.vault)).failed == ()
    settings, garden = world.home / folder / "settings.json", set(denyrules.path_rules(world.home / "Code/Garden"))

    def closed() -> bool:
        return garden <= set(json.loads(settings.read_text(encoding="utf-8"))["permissions"]["deny"])

    assert closed()
    outcome = _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"]))
    assert outcome.failed == () and not closed()
    _both(access_plan.plan_revoke(world.vault, "acme", "shared/garden"))
    assert closed() and denyrules.refresh(world.vault) == []


def _personal(world: World) -> dict[str, bytes]:
    """The person's own two files, as they are."""
    folder = world.home / ".claude"
    folder.mkdir(exist_ok=True)
    for name, text in (("CLAUDE.md", "# Mine\n"), ("settings.json", '{"model": "opus"}\n')):
        if not (folder / name).exists():
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
    return {name: (folder / name).read_bytes() for name in ("CLAUDE.md", "settings.json")}


no_links = pytest.mark.skipif(sys.platform == "win32", reason="a link to a file needs a privilege there")


@pytest.mark.parametrize("linked", [pytest.param("CLAUDE.md", marks=no_links), pytest.param("settings.json", marks=no_links),
                                    "the folder"])
def test_what_is_written_for_an_account_never_lands_in_another_ones_config_folder(world, linked):
    """The account can make such a link itself. The others are brought up to
    date, and a hook changes nothing there either."""
    mine = _personal(world)
    if linked == "the folder":
        shutil.rmtree(world.acme)
        ui_world.link(world.acme, world.home / ".claude")
    else:
        (world.acme / linked).unlink(missing_ok=True)
        (world.acme / linked).symlink_to(world.home / ".claude" / linked)
    world.swap("# Work setup", "# Set up", "System/Claude/CLAUDE.scope.md")
    outcome = _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read"]))
    names = ["CLAUDE.md", "settings.json"] if linked == "the folder" else [linked]
    assert len(outcome.failed) == len(names)
    for name in names:
        assert [line for line in outcome.failed if line.startswith(("Deny rules: acme", "CLAUDE.md: acme"))
                and line.endswith(f"{world.acme / name} leads into the config folder of personal")]
    denyrules.refresh(world.vault)
    with contextlib.suppress(OSError):
        bootstrap.refresh_scope_claude_md(world.vault, load_manifest(world.vault), "acme")
    assert _personal(world) == mine
    assert access.load_lock(world.vault).accounts["acme"].has_grant_on("shared/garden")


@no_links
@pytest.mark.parametrize("folder", ["dotfiles", ".claude/work/acme"], ids=["a folder of its own", "in the person's, its own"])
def test_a_link_to_where_no_account_is_stays_and_is_written_through(world, folder):
    """As dotfile managers do it. An account's folder may lie in the person's."""
    mine, kept = _personal(world), world.home / folder
    kept.mkdir(parents=True)
    if folder != "dotfiles":
        shutil.rmtree(world.acme)
        world.acme.symlink_to(kept, target_is_directory=True)
        world.swap("~/.claude-acme/.claude", f"~/{folder}")
        world.approve()
    else:
        for name in ("CLAUDE.md", "settings.json"):
            (kept / name).write_text("{}", encoding="utf-8")
            (world.acme / name).unlink(missing_ok=True)
            (world.acme / name).symlink_to(kept / name)
    world.swap("# Work setup", "# Set up", "System/Claude/CLAUDE.scope.md")
    assert _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read"])).failed == ()
    assert "Set up" in (kept / "CLAUDE.md").read_text(encoding="utf-8") and _personal(world) == mine
    assert not set(denyrules.path_rules(world.home / "Code/Garden")) <= _denied_in(kept)
    assert folder != "dotfiles" or (world.acme / "settings.json").is_symlink()


def _acme_goes(world: World) -> None:
    """Out of the manifest, with all it was granted."""
    text = world.manifest.read_text(encoding="utf-8")
    world.manifest.write_text(text[:text.index("[accounts.acme]")] + text[text.index("[accounts.zed]"):], encoding="utf-8")


def _acme_moves_to_no_folder(world: World) -> None:
    _acme_moves(world, NEW)
    (world.home / NEW).rmdir()


def _garden_taken_from_acme(world: World, how: Callable[[World], None]) -> None:
    """In the manifest, together with `how` its config folder changes."""
    _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"]))
    access_plan.apply(access_plan.plan_revoke(world.vault, "acme", "shared/garden"), approve=False)
    how(world)


def _denied_in(folder: Path) -> set[str]:
    return set(json.loads((folder / "settings.json").read_text(encoding="utf-8"))["permissions"]["deny"])


LEAVES: dict[str, Callable[[World], None]] = {
    "moved": lambda world: _acme_moves(world, NEW), "moved to where nothing is yet": _acme_moves_to_no_folder, "gone": _acme_goes}


@pytest.mark.parametrize("record", ["whole", "of 0.21.0", "gone"])
@pytest.mark.parametrize("how", LEAVES)
def test_an_account_that_leaves_its_config_folder_has_what_it_lost_closed_there(world, how, record):
    """A session can still be started on the folder, which holds its saved
    conversations too."""
    _garden_taken_from_acme(world, LEAVES[how])
    garden, saved = denyrules.path_rules(world.home / "Code/Garden"), denyrules.path_rules(world.acme, "projects/**")
    assert not set(garden) & _denied_in(world.acme)
    for path in (denyrules.record_path(world.vault, account) for account in ("acme", "zed")):
        if record == "of 0.21.0":
            path.write_text(json.dumps({key: value for key, value in json.loads(path.read_text(encoding="utf-8")).items()
                                        if key != "config_dirs"}), encoding="utf-8")
        elif record == "gone":
            path.unlink()
    assert _both(access_plan.plan_approve(world.vault)).failed == ()
    for _ in range(2):
        assert set(garden) <= _denied_in(world.acme) and set(saved) <= _deny_of(world, "zed")
        assert not set(saved) & _denied_in(world.acme)
        files = {path: of for path, of in _state(world).items() if of[1] is not None}
        assert denyrules.refresh(world.vault) == []
        assert {path: of for path, of in _state(world).items() if of[1] is not None} == files


@pytest.mark.parametrize("how", LEAVES)
def test_a_lock_approved_on_another_machine_closes_the_folder_an_account_left(world, how):
    _garden_taken_from_acme(world, LEAVES[how])
    access.write_lock(world.vault, load_manifest(world.vault).access, now=NOW)
    denyrules.refresh(world.vault)
    assert set(denyrules.path_rules(world.home / "Code/Garden")) <= _denied_in(world.acme)
    assert set(denyrules.path_rules(world.acme, "projects/**")) <= _deny_of(world, "zed")


@pytest.mark.parametrize("known", [True, False], ids=["with a record", "no record"])
@pytest.mark.parametrize("how", LEAVES)
def test_a_folder_that_was_left_and_cant_be_closed_is_named(world, capsys, how, known):
    _garden_taken_from_acme(world, LEAVES[how])
    settings = world.acme / "settings.json"
    kept = settings.read_bytes()
    settings.write_bytes(b"{ not json")
    if not known:
        denyrules.record_path(world.vault, "acme").unlink()
    for _ in range(2):
        assert access_cli.run(["approve", "--yes", "--vault", str(world.vault)]) == 1
        said = capsys.readouterr().out
        assert "  Deny rules: acme not updated: in its earlier config folder, can't read " in said and str(settings) in said
    settings.write_bytes(kept)
    denyrules.refresh(world.vault)
    assert set(denyrules.path_rules(world.home / "Code/Garden")) <= _denied_in(world.acme)


def test_a_folder_that_another_account_has_now_follows_that_account(world):
    """acme moves on, zed moves in and is granted what acme lost."""
    _garden_taken_from_acme(world, LEAVES["moved"])
    world.swap('config_dir = "~/.claude-zed/.claude"', f'config_dir = "~/{OLD}"')
    grants = 'grants = [{ zone = "professional/zed", allow = ["read", "write", "log"] }]'
    world.swap(grants, grants.replace("[{", '[{ zone = "shared/garden", allow = ["read", "write"] }, {'))
    assert _both(access_plan.plan_approve(world.vault)).failed == ()
    garden, saved = (set(denyrules.path_rules(world.home / "Code/Garden")), set(denyrules.path_rules(world.acme, "projects/**")))
    assert not (garden | saved) & _denied_in(world.acme) and garden | saved <= _denied_in(world.home / NEW)
    assert not garden & _deny_of(world, "zed"), "the folder zed left is still zed's"


@pytest.mark.parametrize("how", LEAVES)
def test_a_folder_that_was_left_and_is_gone_is_not_made_again(world, how):
    _garden_taken_from_acme(world, LEAVES[how])
    shutil.rmtree(world.acme.parent)
    assert _both(access_plan.plan_approve(world.vault)).failed == () and not world.acme.parent.exists()
    assert not set(denyrules.path_rules(world.acme, "projects/**")) & _deny_of(world, "zed")


def test_the_persons_own_earlier_config_folder_stays_closed_to_the_accounts(world):
    (world.home / ".claude/projects").mkdir(parents=True)
    world.swap('github = ["someone"]', 'github = ["someone"]\nconfig_dir = "~/.claude-mine"')
    assert _both(access_plan.plan_approve(world.vault)).failed == ()
    denyrules.refresh(world.vault)
    for folder in (".claude", ".claude-mine"):
        assert set(denyrules.path_rules(world.home / folder, "projects/**")) <= _deny_of(world, "zed") & _deny_of(world, "acme")


@pytest.mark.parametrize("written", ["Code/../.claude-acme/.claude", ".CLAUDE-Acme/.claude", "alias/.claude"])
def test_a_config_folder_written_another_way_is_no_other_folder(world, written):
    """What a grant opens there is still known as Erudition's rule."""
    if written.startswith("alias"):
        ui_world.link(world.home / "alias", world.acme.parent)
    elif not (world.home / written).exists():
        pytest.skip("letter case counts in folder names here")
    _acme_moves(world, written)
    assert _both(access_plan.plan_approve(world.vault)).failed == ()
    garden = set(denyrules.path_rules(world.home / "Code/Garden"))
    assert garden <= _denied_in(world.acme)
    assert _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"])).failed == ()
    assert not garden & _denied_in(world.acme)


@needs_modes
@pytest.mark.parametrize("which", ["settings", "record", "projects folder"])
def test_what_stays_open_is_named_when_the_approval_ends_right_after_the_lock(world, monkeypatch, capsys, which):
    """Nobody else says it then."""
    _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"]))
    revoked = access_plan.plan_revoke(world.vault, "acme", "shared/garden")
    access_plan.apply(revoked, approve=False)
    capsys.readouterr()
    path = {"settings": world.acme / "settings.json", "record": denyrules.record_path(world.vault, "acme"),
            "projects folder": world.home / "Code"}[which]
    with shut(path):
        _approval_ends(world, monkeypatch, _Cut(), after=True)
    assert _gardeners(world) == ({"acme"}, set())
    assert "erudition: deny rules for acme not updated: " in capsys.readouterr().err


@pytest.mark.parametrize("held", ["settings", "lock", "manifest"])
def test_what_is_taken_away_is_closed_though_a_file_is_held_once_the_lock_is_written(world, monkeypatch, held):
    """An hour long: whatever comes after the lock doesn't get to it."""
    plan = _garden_goes_to_zed(world)
    path = {"settings": world.acme / "settings.json", "lock": world.lock, "manifest": world.manifest}[held]
    with monkeypatch.context() as patch:
        _once_approved(patch, lambda: refused(patch, path, 100_000))
        assert _both(plan).failed
    assert _gardeners(world)[0] <= {"zed"}


OLDER = {
    "a hook": lambda world: denyrules.refresh(world.vault),
    "an approval": lambda world: _both(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])),
}


@pytest.mark.parametrize("older", OLDER)
def test_a_run_with_the_older_table_never_opens_what_a_revoke_closed(world, monkeypatch, older):
    """It was paused after its read of the lock, and the revoke is through."""
    _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"]))
    garden = set(denyrules.path_rules(world.home / "Code/Garden"))
    assert not garden & _deny_of(world, "acme")
    closed = _garden_closed_in_each(world, monkeypatch)
    _once(monkeypatch, denyrules, "regenerate", before=True,
          does=lambda: _both(access_plan.plan_revoke(world.vault, "acme", "shared/garden")))
    OLDER[older](world)
    assert garden <= _deny_of(world, "acme") and False not in closed[closed.index(True):]
    settings = (world.acme / "settings.json").read_bytes()
    assert denyrules.refresh(world.vault) == [] and (world.acme / "settings.json").read_bytes() == settings


@pytest.mark.parametrize("older", OLDER)
def test_a_run_with_the_older_table_leaves_open_what_a_grant_opened(world, monkeypatch, older):
    """It writes the rules of its own table, and then those of the lock."""
    garden = set(denyrules.path_rules(world.home / "Code/Garden"))
    assert garden <= _deny_of(world, "acme")
    _once(monkeypatch, denyrules, "regenerate", before=True,
          does=lambda: _both(access_plan.plan_grant(world.vault, "acme", "shared/garden", ["read", "write"])))
    OLDER[older](world)
    assert not garden & _deny_of(world, "acme")


def test_an_account_skipped_for_the_approval_that_landed_meanwhile_is_named(world, monkeypatch):
    """The first round went well for it; the one that counts is the last."""
    rounds = [denyrules.Rewritten([], {"zed": "first"}), denyrules.Rewritten([], {"acme": "last"})]

    def meanwhile(*_args):
        if len(rounds) == 2:
            world.swap(ACME_OWN, ACME_OWN + ALPHA)
            access.write_lock(world.vault, load_manifest(world.vault).access)
        return rounds.pop(0)

    plan = access_plan.plan_grant(world.vault, "zed", "shared/beta", ["log"])
    monkeypatch.setattr(denyrules, "regenerate", meanwhile)
    assert _both(plan).failed == ("Deny rules: acme not updated: last",) and rounds == []


# Who may


def _as_acme(world: World, monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(world.acme))


def test_a_work_account_gets_no_plan_and_applies_none(world, monkeypatch):
    plan = access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"])
    before = _state(world)
    _as_acme(world, monkeypatch)
    for ask in (*(lambda make=make: make(world) for make in PLANS.values()),
                lambda: access_plan.with_offers(plan, plan.offers.offers()),
                lambda: access_plan.write_manifest(world.vault, plan.text, plan.before.manifest),
                lambda: access_plan.apply(plan, approve=True), lambda: access_plan.apply(plan, approve=False)):
        with pytest.raises(AccessCliError, match=r"^Refused: only the personal account can (approve|change) access \(this is acme\)\.$"):
            ask()
    assert _state(world) == before


def test_from_a_work_accounts_own_process_every_call_is_refused(world):
    """`python` in a work account's shell, where the guard isn't asked."""
    script = world.home / "try.py"
    script.write_text(textwrap.dedent("""\
        import os, sys
        from pathlib import Path
        from erudition import access_plan as p
        assert Path.home() == Path(sys.argv[3])
        vault, acme = Path(sys.argv[1]), sys.argv[2]
        plan = p.plan_grant(vault, "acme", "shared/alpha", ["read"])
        os.environ["CLAUDE_CONFIG_DIR"] = acme
        for call in (lambda: p.plan_approve(vault), lambda: p.plan_grant(vault, "acme", "shared/alpha", ["read"]),
                     lambda: p.plan_revoke(vault, "acme", "professional/acme", None), lambda: p.plan_suggest(vault, "shared/alpha"),
                     lambda: p.plan_grants(vault, {("acme", "shared/alpha"): "read"}),
                     lambda: p.write_manifest(vault, plan.text, plan.before.manifest),
                     lambda: p.with_offers(plan, []), lambda: p.apply(plan, approve=True), lambda: p.apply(plan, approve=False)):
            try:
                call()
                print("went through")
            except p.AccessCliError as exc:
                print(str(exc).partition(" can ")[0])
        """), encoding="utf-8")
    before = world.tree()
    done = subprocess.run([sys.executable, str(script), str(world.vault), str(world.acme), str(world.home)], capture_output=True,
                          text=True, encoding="utf-8", timeout=120)
    assert done.stdout.splitlines() == ["Refused: only the personal account"] * 9, done.stderr
    assert world.tree() == before


def test_a_plan_shows_no_path_where_it_is_printed_or_raised(world):
    LINKED_HIT(world)
    plan = _seen(access_plan.plan_grant(world.vault, "acme", "shared/alpha", ["read"]))
    said = [repr(plan), str(plan), repr(plan.gains), repr(plan.hits_in(plan.offers.personal_offers[0]))]
    world.manifest.write_bytes(world.manifest.read_bytes() + b"\n")
    try:
        access_plan.apply(plan, approve=True)
    except Changed:
        said.append(traceback.format_exc())
    said += [repr(access_plan.Outcome(("CLAUDE.md: Notes/Linked.md",), plan.before))]
    assert len(said) == 6
    for text in said:
        assert "Linked" not in text and "Rowing" not in text and "Shared/Alpha" not in text, text


# Gains and losses against `access.decide`


def _random_manifest(world: World, rng: random.Random) -> None:
    folders = ["Work", "Work/Deep", "Team", "Team/Plans", "Other"]
    rng.shuffle(folders)
    zones: dict[str, list[str]] = {}
    for number, folder in enumerate(folders):
        if rng.random() < 0.75 and not any(folder.startswith(f"{e}/") or e.startswith(f"{folder}/")
                                           for entries in zones.values() for e in entries):
            zones.setdefault(f"{rng.choice(['shared', 'professional'])}/z{number % 3}", []).append(folder)
    text = "[access]\nschema = 2\n"
    for account in rng.sample(["acme", "zed", "yew"], rng.randint(1, 3)):
        grants = ", ".join(f'{{ zone = "{zone}", allow = {json.dumps(sorted(rng.sample(ACTIONS, rng.randint(1, 3))))} }}'
                           for zone in zones if rng.random() < 0.8)
        deny = rng.sample(["Work/Deep", "Work/a.md", "Team", "Team/Plans/b.md", "Other/c.md", "Work/link.md"], rng.randint(0, 3))
        text += f"\n[accounts.{account}]\ngrants = [{grants}]\ndeny = {json.dumps(deny)}\n"
    for zone, notes in zones.items():
        text += f'\n[zones."{zone}"]\nnotes = {json.dumps(notes)}\n'
    world.write("System/machines.toml", text)


NOTES = [f"{folder}/{name}.md" for folder in ("Work", "Work/Deep", "Team", "Team/Plans", "Other", "Mine")
         for name in ("a", "b", "c")]


@pytest.fixture
def linked_world(tmp_path, monkeypatch) -> World:
    world = build(tmp_path, monkeypatch)
    for rel in NOTES:
        world.write(rel, "x\n")
    try:
        (world.vault / "Work/link.md").symlink_to(world.vault / "Team/a.md")
        (world.vault / "Other/link.md").symlink_to(world.vault / "Mine/a.md")
    except OSError:
        assert sys.platform == "win32"
    return world


@pytest.mark.parametrize("seed", range(50))
def test_gains_and_losses_are_what_decide_says_of_every_note(linked_world, seed):
    """The expected answer asks `access.decide` note by note, account by
    account, before and after, and shares nothing with the plan."""
    world, rng = linked_world, random.Random(seed)
    _random_manifest(world, rng)
    if seed % 10:
        access.write_lock(world.vault, load_manifest(world.vault).access)
    old = access.load_lock(world.vault)
    _random_manifest(world, rng)
    new = load_manifest(world.vault).access
    notes = sorted(p.relative_to(world.vault).as_posix() for p in world.vault.rglob("*.md"))
    gains: dict[str, dict[str, Reach]] = {}
    losses: dict[str, dict[str, Reach]] = {}
    for account in ("acme", "zed", "yew"):
        for action in ACTIONS:
            had = [n for n in notes if isinstance(old, access.AccessTable)
                   and access.decide(old, account, n, action, world.vault).allowed]
            has = [n for n in notes if access.decide(new, account, n, action, world.vault).allowed]
            for found, these in ((gains, [n for n in has if n not in had]), (losses, [n for n in had if n not in has])):
                if these:
                    found.setdefault(account, {})[action] = Reach(len(these), tuple(these[:200]))
    plan = access_plan.plan_approve(world.vault)
    assert plan.gains == gains and plan.losses == losses


def test_the_random_tables_use_every_rule(linked_world):
    """That the fifty above are worth something: they grant, deny, take away,
    and meet a link."""
    rules = set()
    for seed in range(50):
        rng = random.Random(seed)
        _random_manifest(linked_world, rng)
        table = load_manifest(linked_world.vault).access
        rules |= {access.decide(table, account, note, "read", linked_world.vault).rule.split()[0]
                  for account in table.accounts for note in [*NOTES, "Work/link.md"] if account != "personal"}
        rules |= {"link" for account in table.accounts if "through a link" in access.decide(
            table, account, "Work/link.md", "read", linked_world.vault).rule}
    assert {"grant", "deny", "no"} <= rules and ("link" in rules or not os.path.islink(linked_world.vault / "Work/link.md"))


def test_the_kinds_of_a_grant_are_merged_and_beta_stays(world):
    world.swap(ACME_OWN, ACME_OWN + BETA)
    plan = access_plan.plan_grant(world.vault, "acme", "shared/beta", "write")
    assert plan.allow == ("write",) and "~ grant" not in plan.lines[0]
    assert plan.lines == ("+ grant acme shared/beta read,write,log",) and plan.waiting == ("+ grant acme shared/beta read,log",)


def test_the_paths_of_a_plan_are_of_this_vault(world):
    assert access_plan.plan_approve(world.vault).vault == Path(world.vault)
