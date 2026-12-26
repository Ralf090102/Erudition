"""T3 Code's groups on Home and on a project's page (v22/07): what T3 Code says
of a thread's group, which of its threads count, for whom, and how often the
lists are asked for.

T3 Code is a stand-in in every test here. What it answers has the shape of the
real one's two answers of 2026-12-26 (`page_world.T3_SHOWN` and `T3_LISTED`);
that the real one still answers so is nothing these tests can tell."""

from __future__ import annotations

import copy
import datetime as dt
import itertools
import json
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import threadgroups, threadpage
from erudition.access import personal_config_dir
from erudition.threadgroups import Known, Word
from test_page_data import Page

BREAD = "0b7f3c52-1111-4222-8333-444455556666"


# --- what T3 Code says of one thread ----------------------------------------------------------


@pytest.mark.parametrize("answer", [page_world.T3_SHOWN, page_world.T3_LISTED], ids=["thread show", "thread list"])
def test_both_answers_of_t3_code_say_the_group_the_project_and_that_a_thread_is_open(answer):
    assert threadgroups.word_of({**answer, "group": {"id": BREAD, "name": "Bread week"}}) == Word("p-page", BREAD, "Bread week", True)
    assert threadgroups.word_of({name: value for name, value in answer.items() if name != "group"}) == Word("p-page", None, "", True)


@pytest.mark.parametrize("over", ["settled", "snoozed", "archived"])
def test_a_thread_that_is_settled_snoozed_or_archived_isnt_open(over):
    said = threadgroups.word_of({**page_world.T3_SHOWN, "group": {"id": BREAD, "name": "Bread week"}, over: True})
    assert said == Word("p-page", BREAD, "Bread week", False)


def test_a_t3_code_that_is_too_old_to_say_whether_a_thread_is_settled_says_nothing_of_groups():
    old = {name: page_world.T3_SHOWN[name] for name in ("threadId", "projectId", "status", "pendingRequestCount", "link")}
    assert threadgroups.word_of(old) is None


@pytest.mark.parametrize("group", [None, "Bread", {"name": "Bread"}, {"id": 7, "name": "Bread"}, {"id": "", "name": "Bread"},
                                   {"id": "x" * 200, "name": "Bread"}, {"id": "a b", "name": "Bread"}])
def test_a_group_without_a_usable_id_is_none(group):
    assert threadgroups.word_of({**page_world.T3_SHOWN, "group": group}) == Word("p-page", None, "", True)


@pytest.mark.parametrize("name, kept", [("  Bread week ", "Bread week"), ("", ""), (" \n ", ""), (None, ""), ("🍞🥐", "🍞🥐"), ("b" * 200, "b" * 200)])
def test_a_groups_name_is_kept_whole_without_the_space_around_it(name, kept):
    said = threadgroups.word_of({**page_world.T3_SHOWN, "group": {"id": BREAD, "name": name}})
    assert said is not None and (said.group, said.name) == (BREAD, kept)


# --- what is kept of it ------------------------------------------------------------------------


def word(group: str | None = "bread", name: str = "Bread week", is_open: bool = True, project: str = "p-page") -> Word:
    return Word(project, group, name if group else "", is_open)


def test_of_show_and_the_list_the_word_that_was_asked_for_later_counts():
    groups = threadgroups.Groups(600)
    groups.hear_list("p-page", {"one": word("bread"), "two": word(None)}, at=100)
    groups.hear("one", word("cakes", "Cakes"), at=90)
    groups.hear("two", word("cakes", "Cakes"), at=110)
    assert groups.known(["one", "two"], now=120) == (Known("one", "bread", "Bread week", True, True), Known("two", "cakes", "Cakes", True, True))
    groups.hear_list("p-page", {"one": word("bread"), "two": word(None)}, at=115)
    assert [one.thread for one in groups.known(["one", "two"], now=120)] == ["one"]


def test_who_else_is_open_is_known_only_from_a_list_of_the_last_ten_minutes():
    """A thread that no list names, a subagent's or an archived one, is never
    one of the others that are open."""
    groups = threadgroups.Groups(600)
    groups.hear("one", word(), at=0)
    groups.hear("two", word(), at=0)
    assert {(one.is_open, one.is_told) for one in groups.known(["one", "two"], now=1)} == {(False, False)}
    groups.hear_list("p-page", {"one": word()}, at=2)
    assert [(one.thread, one.is_open, one.is_told) for one in groups.known(["one", "two"], now=602)] == [("one", True, True), ("two", False, True)]
    groups.hear("one", word(), at=600)
    assert [(one.thread, one.is_open, one.is_told) for one in groups.known(["one"], now=603)] == [("one", False, False)]


def test_what_t3_code_said_last_stands_for_ten_minutes_of_its_silence_and_not_longer():
    groups = threadgroups.Groups(600)
    groups.hear("one", word(), at=0)
    groups.hear_list("p-page", {"one": word()}, at=10)
    assert groups.known(["one"], now=10 + 9 * 60) and not groups.known(["one"], now=10 + 11 * 60)


def test_the_first_word_after_a_long_silence_brings_nothing_old_back():
    groups = threadgroups.Groups(600)
    groups.hear_list("p-page", {"one": word(), "two": word()}, at=0)
    groups.hear("one", word(), at=700)
    assert [(one.thread, one.is_told) for one in groups.known(["one", "two"], now=701)] == [("one", False)]
    assert groups.project_of("two") == "p-page", "whose list to ask for is known for good"


def test_nobody_is_told_of_a_thread_that_they_didnt_name():
    groups = threadgroups.Groups(600)
    groups.hear_list("p-page", {"mine": word(), "hidden": word(name="A name of their own")}, at=0)
    assert groups.known(["mine"], now=1) == (Known("mine", "bread", "Bread week", True, True),)


# --- on Home and on a project's page ------------------------------------------------------------

BAKERY = "01-Projects/Bakery/Bakery.md"
ACCOUNTS = ("personal", "acme")


@pytest.fixture
def vault(tmp_path, monkeypatch) -> Path:
    return page_world.build(tmp_path, monkeypatch)


class Clock:
    """`datetime.now()` and `time.monotonic()` for the whole process: the
    page_world's day, running on from there, and moved by a test."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch):
        real, monotonic, self.ahead, self.jumped = dt.datetime, time.monotonic, ui_world.NOW - dt.datetime.now(dt.timezone.utc), 0.0
        clock = self

        class Moved(real):
            @classmethod
            def now(cls, tz=None):
                return real.now(tz) + clock.ahead

        monkeypatch.setattr(dt, "datetime", Moved)
        monkeypatch.setattr(time, "monotonic", lambda: monotonic() + clock.jumped)

    def passes(self, seconds: float) -> None:
        self.ahead += dt.timedelta(seconds=seconds)
        self.jumped += seconds


@pytest.fixture
def clock(monkeypatch) -> Clock:
    return Clock(monkeypatch)


class Tab(Page):
    """A tab of `account`. Its server asks T3 Code's stand-in as the real one
    would, once a minute of the test's own clock, unless a test says otherwise."""

    def __init__(self, account: str = "personal", **limits: float):
        super().__init__(account, **{"look_every": 0, "lively": 0, "split_after": 3600, **limits})

    def beside(self, account: str) -> Tab:
        other = copy.copy(self)
        other.key, _ = self.server.session.log_in(self.server.session.new_token(account))
        return other

    def home(self) -> dict:
        status, document = self.ask("/api/active", {})
        assert status == 200, document
        return document

    def project(self, path: str = BAKERY) -> dict:
        status, document = self.ask("/api/project", {"path": path})
        assert status == 200, document
        return document

    def told(self) -> None:
        """Wait until T3 Code was asked about every thread and for every list
        that is due."""
        t3, now = self.server.t3, time.monotonic()
        self.home()
        until(lambda: t3.refreshed_at > now - t3.limits.t3_every and t3.lists.next_at > time.monotonic() and not t3.asking and t3.kept)


def until(holds: Callable[[], object]) -> None:
    end = time.perf_counter() + 60
    while not holds():
        assert time.perf_counter() < end, "it never came"
        time.sleep(0.01)


@pytest.fixture
def tab(vault, clock):
    opened: list[Tab] = []

    def _tab(account: str = "personal", **limits: float) -> Tab:
        opened.append(Tab(account, **limits))
        return opened[-1]

    yield _tab
    for one in opened:
        one.close()


class Session(page_world.Transcript):
    """A session that wrote its last record `ago` minutes before the test's now."""

    def __init__(self, number: int, cwd: Path, title: str, ago: float, tokens: int = 20_000):
        super().__init__(f"55555555-2222-4333-8444-{number:012}", cwd)
        self.at = ui_world.NOW.astimezone(dt.timezone.utc) - dt.timedelta(minutes=ago)
        self.prompt(title)
        self.title(title)
        self.tool("Read", {"file_path": "README.md"}, "z" * 200, tokens)

    def add(self, kind: str, **fields: object) -> None:
        super().add(kind, **fields)
        self.lines[-1] = json.dumps({**json.loads(self.lines[-1]), "timestamp": self.at.isoformat(timespec="milliseconds").replace("+00:00", "Z")})


class World:
    """Threads of both accounts, each with its session, and what T3 Code's
    stand-in says of them."""

    def __init__(self, vault: Path):
        self.vault, self.root = vault, vault.parent
        self.says: dict[str, dict] = {}
        self.numbers = itertools.count(1)

    def thread(self, name: str, group: str | None = "bread", *, account: str = "personal", folder: str = "Shop-Site", ago: float = 5, tokens: int = 20_000,
               title: str = "", is_bound: bool = True, **says: object) -> str:
        """`says`: what else T3 Code says of it. `ago`: 5 minutes are on Home,
        and 500 aren't."""
        cwd = self.root / "code" / folder
        cwd.mkdir(parents=True, exist_ok=True)
        if is_bound:
            log = Session(next(self.numbers), cwd, title or f"About {name}", ago, tokens)
            path = log.save(personal_config_dir().parent / (".claude" if account == "personal" else f".claude-{account}"))
            threadpage.bind(self.vault, name, str(path))
        self.says[name] = {"folder": str(cwd), "group": {"id": group, "name": NAMES.get(group, group)} if group else None, **says}
        self.tell()
        return name

    def tell(self) -> None:
        page_world.t3_says(self.root / "bin", self.says)

    def listed(self) -> list[str]:
        """What the lists were asked for by."""
        return [asked.read_text(encoding="utf-8") for asked in (self.root / "bin/t3-listed").glob("*")]


NAMES: dict[str | None, str] = {"bread": "Bread week", "cakes": "Cakes"}


@pytest.fixture
def world(vault) -> World:
    return World(vault)


def row_of(document: dict, group: str = "bread") -> dict | None:
    return next((one for one in document["grouped"] if one["id"] == group), None)


CASES = [(is_bound, is_seen, is_on_home, over, is_here) for is_bound in (True, False) for is_seen in (True, False) for is_on_home in (True, False)
         for over in ("settled", "snoozed", "archived", None) for is_here in (True, False)]


def miscounted(world: World, page: Tab) -> list[dict]:
    """Rule 4 as a table: each case is a group of its own, of a thread of the
    Bakery that is on Home and the one that the case is about. Gives those
    that Home or the Bakery's page shows in another way."""
    for n, (is_bound, is_seen, is_on_home, over, is_here) in enumerate(CASES):
        world.thread(f"first-{n}", f"g{n}", account="acme")
        world.thread(f"other-{n}", f"g{n}", account="acme" if is_seen else "personal", folder="Shop-Site" if is_here else "Tools",
                     ago=6 if is_on_home else 500, is_bound=is_bound, **({over: True} if over else {}))
    page.told()
    home, project, wrong = page.home(), page.project(), []
    for n, (is_bound, is_seen, is_on_home, over, is_here) in enumerate(CASES):
        first, other = f"first-{n}", f"other-{n}"
        counts = is_bound and is_seen and (is_on_home or over is None)
        for document, own, elsewhere in ((home, counts, 0), (project, counts and is_here, counts and not is_here)):
            row = row_of(document, f"g{n}")
            shown = row and (row["total"], sorted(row["threads"]), [one["thread"] for one in row["more"]], row["elsewhere"], row["is_lone"])
            if shown != (1 + own, sorted([first, other] if own and is_on_home else [first]), [other] if own and not is_on_home else [], elsewhere, not counts):
                wrong.append({**dict(zip(("bound", "seen", "on Home", "over", "here"), CASES[n], strict=True)), "shown": shown})
    return wrong


def test_a_thread_counts_that_is_bound_here_may_be_seen_and_is_on_home_or_open(world, tab):
    assert miscounted(world, tab("acme")) == []


def test_a_page_that_counts_as_t3_code_does_is_caught(world, tab, monkeypatch):
    """T3 Code's own number is of every thread that is open there, bound and
    seen or not, and of none on Home that is settled."""
    real = threadgroups.shown

    def as_t3_code_counts(*args, **kwargs):
        return [{**row, "total": sum((says["group"] or {}).get("id") == row["id"] and not {"settled", "snoozed", "archived"} & says.keys()
                                     for says in world.says.values())} for row in real(*args, **kwargs)]

    monkeypatch.setattr(threadgroups, "shown", as_t3_code_counts)
    wrong = miscounted(world, tab("acme"))
    assert [case for case in wrong if not case["bound"]] and [case for case in wrong if not case["seen"]]
    assert [case for case in wrong if case["bound"] and case["seen"] and case["on Home"] and case["over"]]


def test_a_group_stands_where_its_fullest_thread_does_and_says_the_most_urgent_state(world, tab):
    fullest = world.thread("full", tokens=90_000)
    world.thread("alone", None, tokens=80_000)
    small, quiet = world.thread("small", tokens=10_000, folder="Garden"), world.thread("quiet", ago=500)
    page = tab()
    page.server.t3.ask = lambda thread: said_of(world, thread, "running" if thread in (fullest, small) else "completed", 1 if thread == small else 0)
    page.told()
    document = page.home()
    assert [row["thread"] for row in document["threads"]][:3] == ["full", "alone", "thread-garden"]
    assert [(row["id"], row["name"], row["threads"], row["total"], row["working"], row["waiting"], row["state"]) for row in document["grouped"]] == [
        ("bread", "Bread week", [fullest, small], 3, 1, 1, "waiting")]
    row = row_of(document)
    assert row and row["more"] == [{"thread": quiet, "title": "About quiet", "project": row["projects"][0], "since": row["more"][0]["since"]}]
    assert [project["letter"] for project in row["projects"]] == ["B"], "the Garden's note names no repo here"


def said_of(world: World, thread: str, status: str = "completed", pending: int = 0) -> threadpage.T3Said:
    """`t3 thread show`'s word on a thread of the world without a program."""
    says = {**page_world.T3_SHOWN, **world.says.get(thread, {})}
    return threadpage.T3Said(status, pending, (), None, time.monotonic(), *(threadgroups.word_of(says) or ()))


def test_a_group_with_two_names_has_the_one_of_the_thread_written_last(world, tab):
    world.thread("new", group="g", ago=5)
    world.thread("old", group="g", ago=9)
    world.says["new"]["group"], world.says["old"]["group"] = {"id": "g", "name": "Its new name"}, {"id": "g", "name": "Its old name"}
    world.thread("twin", group="h")
    world.thread("other-twin", group="h")
    world.says["twin"]["group"] = world.says["other-twin"]["group"] = {"id": "h", "name": "Its new name"}
    world.tell()
    page = tab()
    page.told()
    assert sorted((row["id"], row["name"], row["total"]) for row in page.home()["grouped"]) == [("g", "Its new name", 2), ("h", "Its new name", 2)]


def test_an_accounts_page_knows_a_group_by_its_own_threads_only(world, tab):
    """Check 3: a group of three personal threads and one of the account."""
    world.thread("ours", account="acme", title="Bake the rye")
    for n, folder in enumerate(("Garden", "Secret-Repo", "Shop-Site")):
        world.thread(f"hidden-{n}", folder=folder, title=f"HIDDEN-title-{n}", ago=(4, 5, 500)[n])
        world.says[f"hidden-{n}"]["group"] = {"id": "bread", "name": f"HIDDEN-name-{n}"}
    world.tell()
    page = tab()
    work = page.beside("acme")
    page.told()
    whole = row_of(page.home())
    assert whole and (whole["total"], whole["name"]) == (4, "HIDDEN-name-0"), "the owner sees all of it"
    for document in (work.home(), work.project()):
        row = row_of(document)
        assert row and row == {**row, "name": "Bread week", "threads": ["ours"], "total": 1, "more": [], "elsewhere": 0, "is_lone": True,
                               "projects": [{"letter": "B", "name": "Bakery", "path": BAKERY}]}
        assert "HIDDEN" not in json.dumps(document) and "hidden-" not in json.dumps(document)
    tags = work.ask("/api/changes", {"page": "p", "thread": None, "have": {"active": "", f"project:{BAKERY}": ""}})[1]
    world.says["hidden-0"]["group"] = {"id": "cakes", "name": "HIDDEN-other"}
    page.server.t3.groups.hear_list("p-page", {name: word_in(world, name) for name in world.says}, time.monotonic())
    assert work.ask("/api/changes", {"page": "p", "thread": None, "have": {"active": "", f"project:{BAKERY}": ""}})[1] == tags, "it can't even tell that it changed"


def word_in(world: World, thread: str) -> Word:
    found = threadgroups.word_of({**page_world.T3_SHOWN, **world.says[thread]})
    assert found
    return found


def test_an_account_that_loses_a_threads_place_loses_its_group_with_it(world, tab):
    """Whose a thread is turns on where its transcript lies, at each look."""
    world.thread("ours", account="acme")
    theirs = world.thread("theirs", account="acme", title="Soon not theirs")
    page = tab("acme")
    page.told()
    assert (row_of(page.home()) or {})["total"] == 2
    log = Session(99, world.root / "code/Shop-Site", "HIDDEN-now", 5)
    threadpage.bind(world.vault, theirs, str(log.save(personal_config_dir())))
    assert (row_of(page.home()) or {})["total"] == 1


# --- when T3 Code is silent, slow, or old -------------------------------------------------------------


def test_the_groups_known_last_stand_for_ten_minutes_of_silence_and_then_the_cards_stand_alone(world, tab, clock):
    """Check 6: T3 Code answers nothing for 9 minutes, and for 11."""
    world.thread("one", status="running")
    world.thread("two")
    world.thread("quiet", ago=500)
    page = tab()
    page.told()
    before = row_of(page.home())
    assert before and before["total"] == 3
    page.server.t3.ask, page.server.t3.lists.ask = lambda thread: None, lambda place: None
    clock.passes(9 * 60)
    assert row_of(page.home()) == before
    clock.passes(2 * 60)
    document = page.home()
    assert document["grouped"] == [] and {"one", "two"} <= {row["thread"] for row in document["threads"]}


def test_a_t3_code_too_old_to_know_of_groups_leaves_every_card_alone(world, tab):
    world.thread("one")
    world.thread("two")
    page = tab()
    page.server.t3.ask = lambda thread: threadpage.T3Said("completed", 0, (), None, time.monotonic())
    page.server.t3.lists.ask = lambda place: None
    page.told()
    assert page.home()["grouped"] == [] and page.project()["grouped"] == []


def test_a_slow_list_holds_up_no_answer_and_no_row_becomes_a_card(world, tab):
    """Check 6: until the list is there, the group with one thread on Home is
    a lone one; two threads on Home are a row at once and stay one."""
    world.thread("lone", "cakes")
    world.thread("its-other", "cakes", ago=500)
    world.thread("one")
    world.thread("two", settled=True)
    page, let_go, asked = tab(), threading.Event(), threading.Event()
    lists = page.server.t3.lists
    real = lists.ask
    lists.ask = lambda place: asked.set() or let_go.wait(60) and real(place)
    try:
        page.home()
        assert asked.wait(30)
        until(lambda: len(page.server.t3.kept) == 6)
        began = time.perf_counter()
        document = page.home()
        assert time.perf_counter() - began < 5, "the answer waited for the list"
        cakes, bread = row_of(document, "cakes"), row_of(document)
        assert cakes and (cakes["is_lone"], cakes["total"], cakes["more"]) == (True, 1, None)
        assert bread and (bread["is_lone"], bread["total"], bread["more"]) == (False, 2, None)
    finally:
        let_go.set()
    page.told()
    document = page.home()
    cakes, bread = row_of(document, "cakes"), row_of(document)
    assert cakes and (cakes["is_lone"], cakes["total"], [one["thread"] for one in cakes["more"]]) == (False, 2, ["its-other"])
    assert bread and (bread["is_lone"], bread["total"], bread["more"]) == (False, 2, [])


def test_a_quiet_thread_that_left_its_group_is_gone_by_the_lists_word_though_show_is_old(world, tab, clock):
    world.thread("one")
    world.thread("two")
    page = tab(t3_settles=0)
    page.told()
    clock.passes(16)
    page.told()
    assert (row_of(page.home()) or {})["total"] == 2
    shown = len(list((world.root / "bin/t3-shown").iterdir()))
    world.says["two"]["group"] = None
    world.tell()
    clock.passes(16)
    page.home()
    until(lambda: (row_of(page.home()) or {}).get("total") == 1)
    assert len(list((world.root / "bin/t3-shown").iterdir())) == shown, "both are quiet: only the list was asked for"


def test_a_thread_that_joins_leaves_or_renames_a_group_shows_so_in_a_page_that_is_open(world, tab, clock):
    """Rule 10, by the clock: within 20 s for one on Home, 60 s for the others."""
    world.thread("one")
    world.thread("two")
    world.thread("quiet", None, ago=500)
    world.thread("far", ago=500, folder="Tools", projectId="p-tools")
    page = tab()
    page.told()
    assert [one["thread"] for one in (row_of(page.home()) or {})["more"]] == ["far"]
    for name in ("one", "two", "far"):
        world.says[name]["group"] = {"id": "bread", "name": "Rye week"}
    world.says["quiet"]["group"] = {"id": "bread", "name": "Rye week"}
    world.tell()
    clock.passes(20)
    page.home()
    until(lambda: (row_of(page.home()) or {})["name"] == "Rye week")
    until(lambda: len((row_of(page.home()) or {})["more"]) == 2)
    world.says["far"]["settled"] = True
    world.tell()
    clock.passes(60)
    page.home()
    until(lambda: [one["thread"] for one in (row_of(page.home()) or {})["more"]] == ["quiet"])


# --- how often T3 Code is asked for its lists --------------------------------------------------------------


def test_lists_are_asked_for_one_at_a_time_as_often_as_their_threads_matter_and_never_without_a_page(world, tab, clock):
    """Check 7: two projects with a thread on Home, one without, one whose
    threads are older than two weeks. A minute goes by in steps of a second."""
    for n, (project, ago) in enumerate((("p-a", 5), ("p-a", 500), ("p-b", 6), ("p-c", 500), ("p-old", 15 * 24 * 60))):
        name = world.thread(f"t{n}", folder=f"Repo-{project}", projectId=project, ago=ago)
        if ago > 14 * 24 * 60:
            long_ago = time.time() - ago * 60
            bound = threadpage.lookup(world.vault, name)
            assert bound
            os.utime(bound.transcript, (long_ago, long_ago))
    page = tab()
    lists, asked, at_once = page.server.t3.lists, [], []
    real = lists.ask

    def ask(place: str) -> object:
        at_once.append(1)
        asked.append((place, sum(at_once)))
        try:
            return real(place)
        finally:
            at_once.append(-1)

    page.told()
    lists.ask = ask
    for _ in range(60):
        clock.passes(1)
        page.home()
        until(lambda: lists.next_at > time.monotonic() and not page.server.t3.asking)
    count = {place: sum(one == place for one, _ in asked) for place, _ in asked}
    assert count.keys() == {"p-a", "p-b", "p-c", "p-page"}, "the world's own two threads are p-page's"
    assert (count["p-a"], count["p-b"]) == (4, 4) and count["p-c"] in (1, 0) and {number for _, number in asked} == {1}
    asked.clear()
    assert page.ask("/api/bye", {"page": "nobody's", "thread": None})[0] == 200
    clock.passes(3600)
    lists.wake.set()
    time.sleep(0.3)
    assert not asked


def test_the_list_of_a_thread_that_works_on_home_is_asked_for_however_old_its_transcript_is(world, tab, clock):
    """It waits for something since fifteen days, as T3 Code says."""
    name = world.thread("works", projectId="p-w")
    (world.root / "bin/t3-status").write_text("running", encoding="utf-8")
    page = tab()
    page.told()
    bound = threadpage.lookup(world.vault, name)
    assert bound
    long_ago = time.time() - 15 * 24 * 3600
    os.utime(bound.transcript, (long_ago, long_ago))
    page.home()
    asked = page.server.t3.lists.asked["p-w"]
    clock.passes(16)
    assert name in [row["thread"] for row in page.home()["threads"]]
    until(lambda: page.server.t3.lists.asked["p-w"] > asked)


def test_a_folder_that_names_no_project_is_asked_for_ever_less_often(world, tab, clock):
    """And a folder that is gone isn't asked for at all."""
    world.thread("lost", None, folder="Nowhere", ago=500, archived=True)
    world.thread("gone", None, folder="Merged", ago=500, archived=True)
    (world.root / "code/Merged").rmdir()
    page = tab()
    asked = []
    page.server.t3.ask = lambda thread: None
    page.server.t3.lists.ask = lambda place: asked.append(Path(place).name) or (None if "Nowhere" in place else {})
    page.home()
    lists = page.server.t3.lists
    for _ in range(20):
        until(lambda: lists.next_at > time.monotonic() and not page.server.t3.asking)
        clock.passes(60)
        page.home()
    assert "Merged" not in asked and asked.count("Nowhere") <= 6 < asked.count("Shop-Site")


# --- folded and open ---------------------------------------------------------------------------------------


def test_an_open_group_is_remembered_for_the_account_and_over_a_new_server(world, tab):
    for name, account in (("one", "acme"), ("two", "acme"), ("three", "personal"), ("four", "personal")):
        world.thread(name, account=account)
    page = tab()
    work = page.beside("acme")
    page.told()
    assert page.ask("/api/fold-group", {"group": "bread", "open": True}) == (200, {"ok": True})
    assert [(row_of(one.home()) or {})["is_open"] for one in (page, work)] == [True, False]
    assert (row_of(page.project()) or {})["is_open"]
    assert page.ask("/api/settings", {"today_lines": 20})[0] == 200
    again = tab()
    again.told()
    assert (row_of(again.home()) or {})["is_open"], "a new server, and another setting saved since"
    assert again.ask("/api/fold-group", {"group": "bread", "open": False}) == (200, {"ok": True})
    assert not (row_of(again.home()) or {})["is_open"] and threadpage.settings(world.vault, "personal")["today_lines"] == 20


def test_fifty_open_groups_are_remembered_and_the_one_opened_first_goes(vault):
    for n in range(51):
        threadpage.fold_group(vault, "personal", f"g{n}", True)
    assert threadpage.open_groups(vault, "personal") == [f"g{n}" for n in range(1, 51)]
    threadpage.fold_group(vault, "personal", "g1", True)
    threadpage.fold_group(vault, "personal", "g51", True)
    kept = threadpage.open_groups(vault, "personal")
    assert len(kept) == 50 and kept[-2:] == ["g1", "g51"] and "g2" not in kept


@pytest.mark.parametrize("kept", ["bread", {"bread": True}, [1, None, "a b", ""], None])
def test_a_list_of_open_groups_that_isnt_one_is_as_none(vault, kept):
    (vault / ".erudition/ui-settings.json").write_text(json.dumps({"personal": {"open_groups": kept}}), encoding="utf-8")
    assert threadpage.open_groups(vault, "personal") == []
    threadpage.fold_group(vault, "personal", "bread", True)
    assert threadpage.open_groups(vault, "personal") == ["bread"]


# --- what is asked of the `t3` command -----------------------------------------------------------------------


def test_a_list_says_a_word_on_each_thread_of_the_project_and_an_empty_one_is_an_answer(world):
    world.thread("one")
    world.thread("two", None, settled=True)
    world.thread("sub", parentThreadId="one")
    world.thread("away", archived=True)
    world.thread("other", projectId="p-other", folder="Elsewhere")
    in_page = {"one": Word("p-page", "bread", "Bread week", True), "two": Word("p-page", None, "", False)}
    by_folder = threadpage.t3_list(str(world.root / "code/Shop-Site"))
    assert by_folder and {name: by_folder.get(name) for name in ("one", "two", "sub", "away", "other")} == {**in_page, "sub": None, "away": None, "other": None}
    assert (threadpage.t3_list("p-page") or {}).items() >= in_page.items()
    assert (threadpage.t3_list("p-other") or {}).keys() == {"other"}
    world.says = {"other": world.says["other"] | {"archived": True}}
    world.tell()
    assert threadpage.t3_list("p-other") == {}


@pytest.mark.parametrize("answer", ["", "null", "{}", '{"threads": []}', "[3]", '[{"threadId": "one", "title": "x"}]', '[{"threadId": 3, "settled": false}]'])
def test_a_list_of_another_shape_says_nothing(world, monkeypatch, answer):
    done = type("Done", (), {"returncode": 0, "stdout": answer})
    monkeypatch.setattr(threadpage.summarise, "run", lambda *args, **kwargs: done)
    assert threadpage.t3_list("p-page") is None


@pytest.mark.parametrize("project", ["", "-rf", "--json", "code/Shop-Site", "a b", "p-page\n"])
def test_what_could_be_an_option_or_names_no_place_is_never_given_to_t3(world, monkeypatch, project):
    monkeypatch.setattr(threadpage.summarise, "run", lambda *args, **kwargs: pytest.fail("it was asked"))
    assert threadpage.t3_list(project) is None


@pytest.mark.parametrize("sign", list('"%&|<>^!\n'))
def test_on_windows_a_folder_that_cmd_would_read_a_sign_of_is_never_given_to_t3(world, monkeypatch, sign):
    """T3 Code's command is a `.cmd` there."""
    monkeypatch.setattr(threadpage, "_t3_command", lambda: "C:\\npm\\t3.cmd")
    monkeypatch.setattr(threadpage.os, "name", "nt")
    monkeypatch.setattr(threadpage.shellfiles, "is_whole", lambda path: True)
    monkeypatch.setattr(threadpage.summarise, "run", lambda *args, **kwargs: pytest.fail("it was asked"))
    assert threadpage.t3_list(f"C:\\code\\Shop{sign}Site") is None


def test_a_page_whose_groups_cant_be_made_still_has_its_threads(world, tab, monkeypatch):
    world.thread("one")
    page = tab("acme")
    world.thread("ours", account="acme")
    page.told()
    monkeypatch.setattr(threadgroups, "shown", lambda *args: 1 / 0)
    for document in (page.home(), page.project()):
        assert document["grouped"] == []
    document = page.home()
    assert "ours" in {row["thread"] for row in document["threads"]}
    assert [problem["part"] for problem in document["problems"]] == ["groups"] and "division" not in json.dumps(document)
