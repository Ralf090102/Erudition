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
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any

import pytest

import page_world
import ui_world
from erudition import threadgroups, threadpage, ui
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


def test_who_else_is_open_is_known_only_from_a_list_and_until_it_wasnt_given_for_ten_minutes():
    """A thread that no list names, a subagent's or an archived one, is never
    one of the others that are open."""
    groups = threadgroups.Groups(600)
    groups.hear("one", word(), at=0)
    groups.hear("two", word(), at=0)
    assert {(one.is_open, one.is_told) for one in groups.known(["one", "two"], now=1)} == {(False, False)}
    groups.hear_list("p-page", {"one": word()}, at=2)
    assert [(one.thread, one.is_open, one.is_told) for one in groups.known(["one", "two"], now=602)] == [("one", True, True), ("two", False, True)]
    for at in (700, 1200):
        groups.asked(at, "p-page")
        groups.hear("one", word(), at)
    assert [[(one.is_open, one.is_told) for one in groups.known(["one"], now)] for now in (1299, 1301)] == [[(True, True)], [(False, False)]]
    groups.hear_list("p-page", {"one": word()}, at=1310)
    assert groups.known(["one"], now=9999) == (Known("one", "bread", "Bread week", True, True),)


def test_what_t3_code_said_last_stands_for_ten_minutes_of_its_silence_and_not_longer():
    """While nobody asks it for anything it isn't silent."""
    groups = threadgroups.Groups(600)
    groups.hear("one", word(), at=0)
    groups.hear_list("p-page", {"one": word()}, at=10)
    groups.asked(5000, "p-page")
    groups.asked(5500, "p-page")
    assert groups.known(["one"], now=5000 + 9 * 60) and not groups.known(["one"], now=5000 + 11 * 60)


def test_the_first_word_after_a_long_silence_brings_nothing_old_back():
    groups = threadgroups.Groups(600)
    groups.hear_list("p-page", {"one": word(), "two": word()}, at=0)
    groups.asked(10, "p-page")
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
        self.rounds: list[int] = []
        """One for each round of T3 Code's threads that began and hasn't ended."""
        refresh = self.server.t3.refresh

        def counted() -> None:
            self.rounds.append(1)
            try:
                refresh()
            finally:
                self.rounds.pop()

        self.server.t3.refresh = counted  # type: ignore[method-assign]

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
        that is due. The tab goes on asking as one does that is looked at: once
        no page asked for anything in `t3_every` seconds, T3 Code is asked for
        no other list, and a slow machine needs longer than that for all."""
        every = self.server.t3.limits.t3_every / 5
        self.home()
        asked = time.perf_counter()

        def is_told() -> bool:
            nonlocal asked
            if time.perf_counter() - asked >= every:
                self.home()
                asked = time.perf_counter()
            return bool(self.server.t3.kept) and self.rests()

        until(is_told)

    def rests(self, wants_lists: bool = True) -> bool:
        """Nothing is asked of T3 Code now, no round is due or finds out whom
        to ask, and no list is due."""
        t3, now = self.server.t3, time.monotonic()
        is_due = t3.refreshed_at <= now - t3.limits.t3_every or wants_lists and t3.lists.next_at <= now
        return not (is_due or self.rounds or t3.asking)

    def stays_open(self, clock: Clock, seconds: int, step: int = 4) -> None:
        """Time goes by while the tab asks as one does that is looked at."""
        for _ in range(0, seconds, step):
            clock.passes(step)
            self.home()
            until(self.rests)


def until(holds: Callable[[], object], seconds: float = 60) -> None:
    end = time.perf_counter() + seconds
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
            written_at(path, 1)
            threadpage.bind(self.vault, name, str(path))
        self.says[name] = {"folder": str(cwd), "group": {"id": group, "name": NAMES.get(group, group)} if group else None, **says}
        self.tell()
        return name

    def tell(self) -> None:
        page_world.t3_says(self.root / "bin", self.says)

    def listed(self) -> list[str]:
        """What the lists were asked for by."""
        return [asked.read_text(encoding="utf-8") for asked in (self.root / "bin/t3-listed").glob("*")]


def written_at(transcript: Path, minutes_ago: float) -> None:
    """A file from this very moment is looked at again and again."""
    at = time.time() - minutes_ago * 60
    os.utime(transcript, (at, at))


NAMES: dict[str | None, str] = {"bread": "Bread week", "cakes": "Cakes"}


@pytest.fixture
def world(vault) -> World:
    return World(vault)


class T3Code:
    """T3 Code's answers to the page's server, from the world and without a
    program. `asked` is every program that would have been started and when,
    `works` the threads in a turn, `lost` the lists it doesn't give, and `gone`
    the threads it knows no more."""

    def __init__(self, world: World, page: Tab, works: Collection[str] = (), lost: Collection[str] = ()):
        self.world, self.works, self.lost, self.gone = world, works, lost, set[str]()
        self.asked: list[tuple[str, str, float]] = []
        page.server.t3.ask, page.server.t3.lists.ask = self.show, self.list

    def show(self, thread: str) -> threadpage.T3Said | None:
        self.asked.append(("show", thread, time.monotonic()))
        return None if thread in self.gone else said_of(self.world, thread, "running" if thread in self.works else "completed")

    def list(self, place: str) -> dict[str, Word] | None:
        self.asked.append(("list", place, time.monotonic()))
        words = {name: word_in(self.world, name) for name in self.world.says}
        projects = {word.project for name, word in words.items() if place in (word.project, self.world.says[name].get("folder"))} | {place} & {"p-page"}
        return None if place in self.lost or not projects else {name: word for name, word in words.items() if word.project in projects}

    def lists(self) -> list[str]:
        return [what for kind, what, _ in self.asked if kind == "list"]

    def shows(self) -> list[str]:
        return [what for kind, what, _ in self.asked if kind == "show"]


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


def test_a_groups_row_is_made_of_all_its_threads_also_of_those_that_are_quiet_or_elsewhere(world, tab):
    """Rules 2, 3, 4, 8 and 9 on one group: two threads that work for hours on
    Home, and three quiet ones which were written after them."""
    note = world.vault / "01-Projects/Garden/Garden.md"
    note.write_text(note.read_text(encoding="utf-8").replace("type: project\n", "type: project\nrepo: Garden\n"), encoding="utf-8")
    ages = {"full": 600, "small": 580, "first": 500, "last": 300, "second": 400}
    for name, ago in ages.items():
        world.thread(name, ago=ago, tokens=90_000 if name == "full" else 10_000, folder="Garden" if name == "last" else "Shop-Site")
        world.says[name]["group"] = {"id": "bread", "name": f"As {name} has it"}
    page = tab()
    T3Code(world, page, works=["full", "small"])
    page.told()
    since = {name: ui_world.NOW.astimezone(dt.timezone.utc) - dt.timedelta(minutes=ago) for name, ago in ages.items()}
    home, project = row_of(page.home()), row_of(page.project())
    assert home and project
    for row, more, elsewhere in ((home, ["last", "second", "first"], 0), (project, ["second", "first"], 1)):
        assert (row["name"], row["threads"], row["total"], [one["thread"] for one in row["more"]], row["elsewhere"]) == (
            "As last has it", ["full", "small"], 2 + len(more), more, elsewhere)
        assert (row["state"], row["working"], row["waiting"]) == ("working", 2, 0)
        assert dt.datetime.fromisoformat(row["since"].replace("Z", "+00:00")) == since["small"]
    assert [[one["letter"] for one in row["projects"]] for row in (home, project)] == [["B", "G"], ["B"]], "the Garden has a quiet one only"
    threadpage.lookup(world.vault, "second").transcript.unlink()
    row = row_of(page.home())
    assert row and (row["total"], [one["thread"] for one in row["more"]]) == (4, ["last", "first"])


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
    page.stays_open(clock, 9 * 60, step=12)
    assert row_of(page.home()) == before
    page.stays_open(clock, 2 * 60, step=12)
    document = page.home()
    assert document["grouped"] == [] and {"one", "two"} <= {row["thread"] for row in document["threads"]}


def test_a_tab_that_is_looked_at_again_has_its_groups_at_once_and_asks_for_the_lists(world, tab, clock):
    """Rules 10 and 11: a tab that only pings asks for no list, and that is no
    silence of T3 Code's, also when the turn of a thread has it asked again
    that it knows no more."""
    world.thread("one")
    gone = world.thread("gone", None)
    world.thread("quiet", ago=500, folder="Tools", projectId="p-tools")
    page = tab(t3_settles=0)
    t3_code = T3Code(world, page)
    page.told()
    t3_code.gone.add(gone)
    before = row_of(page.home())
    assert before and [one["thread"] for one in before["more"]] == ["quiet"]
    until(page.rests)
    clock.passes(16)
    t3_code.asked.clear()
    for minutes in (15, 15):
        os.utime(threadpage.lookup(world.vault, gone).transcript)
        for _ in range(minutes):
            clock.passes(60)
            assert page.ask("/api/ping", {"page": "p", "thread": None}) == (200, {"ok": True})
            until(lambda: page.rests(wants_lists=False))
        assert gone in t3_code.shows()
    assert t3_code.lists() == []
    assert row_of(page.home()) == before
    until(lambda: {"p-page", "p-tools"} <= set(t3_code.lists()), page.server.t3.limits.t3_every - 3)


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


def test_who_else_is_open_isnt_told_before_the_list_of_each_project_on_home_is_there(world, tab, clock):
    for name, ago, project in (("one", 5, "p-page"), ("quiet", 500, "p-page"), ("far", 6, "p-tools"), ("far-quiet", 500, "p-tools")):
        world.thread(name, ago=ago, projectId=project, folder="Tools" if project == "p-tools" else "Shop-Site")
    page = tab()
    t3_code = T3Code(world, page, lost=["p-tools", str(world.root / "code/Tools")])
    page.told()
    row = row_of(page.home())
    assert row and (sorted(row["threads"]), row["total"], row["more"]) == (["far", "one"], 2, None)
    t3_code.lost = ()
    page.stays_open(clock, 130, step=10)
    row = row_of(page.home())
    assert row and (row["total"], [one["thread"] for one in row["more"]]) == (4, ["quiet", "far-quiet"])


def test_a_word_is_as_new_as_its_question_however_late_the_answer_comes(world, tab, clock):
    """Of `show` and the list, each once held up while the other one, asked
    for later, has the news."""
    for name in ("one", "two"):
        world.thread(name)
    page = tab()
    T3Code(world, page, works=["one"])
    page.told()

    def is_in(group: str) -> bool:
        return "one" in (row_of(page.home(), group) or {"threads": []})["threads"]

    def goes_over_to(group: str, asker: ui.T3Watch | ui.T3Lists, held: str, after: float, other: float) -> None:
        """`after` so many seconds `asker` asks about `held`, and gets the
        answer once that of the `other`, asked for later, was heard."""
        ask, asked, let_go = asker.ask, threading.Event(), threading.Event()

        def answers(what: str) -> Any:
            found = ask(what)
            if what == held:
                asked.set()
                assert let_go.wait(60)
            return found

        asker.ask = answers
        clock.passes(after)
        page.home()
        assert asked.wait(30)
        world.says["one"]["group"] = {"id": group, "name": NAMES[group]}
        clock.passes(other)
        until(lambda: is_in(group))
        asker.ask = ask
        let_go.set()
        until(lambda: page.home() and page.rests())
        assert is_in(group), held

    goes_over_to("cakes", page.server.t3, "one", after=16, other=61)
    goes_over_to("bread", page.server.t3.lists, "p-page", after=61, other=16)


def test_a_quiet_thread_that_left_its_group_is_gone_by_the_lists_word_though_show_is_old(world, tab, clock):
    world.thread("one")
    world.thread("two")
    page = tab(t3_settles=0)
    page.told()
    clock.passes(61)
    page.told()
    assert (row_of(page.home()) or {})["total"] == 2
    shown = len(list((world.root / "bin/t3-shown").iterdir()))
    world.says["two"]["group"] = None
    world.tell()
    clock.passes(61)
    page.home()
    until(lambda: (row_of(page.home()) or {}).get("total") == 1)
    assert len(list((world.root / "bin/t3-shown").iterdir())) == shown, "both are quiet: only the list was asked for"


def test_a_thread_that_joins_leaves_or_renames_a_group_shows_so_in_a_page_that_is_open(world, tab, clock):
    """Rule 10, by the clock: within 20 s for one that works, by `show` alone,
    and within 70 s for a quiet one, also of another project."""
    works = world.thread("works", ago=3)
    world.thread("idle")
    world.thread("quiet", None, ago=600)
    world.thread("far", ago=500, folder="Tools", projectId="p-tools")
    page = tab(t3_settles=0)
    t3_code = T3Code(world, page, works=[works])
    page.told()

    def shown() -> tuple:
        row = row_of(page.home())
        assert row
        return row["name"], row["threads"], [one["thread"] for one in row["more"]]

    assert shown() == ("Bread week", ["works", "idle"], ["far"])
    page.stays_open(clock, 20)
    asked = t3_code.lists()
    for name in world.says:
        world.says[name]["group"] = {"id": "bread", "name": "Rye week"}
    page.stays_open(clock, 20)
    assert shown() == ("Rye week", ["works", "idle"], ["far"]) and t3_code.lists() == asked
    page.stays_open(clock, 48)
    assert shown() == ("Rye week", ["works", "idle"], ["far", "quiet"])
    world.says["far"]["settled"], world.says["idle"]["group"] = True, None
    page.stays_open(clock, 68)
    assert shown() == ("Rye week", ["works"], ["quiet"])


# --- how often T3 Code is asked for its lists --------------------------------------------------------------


def test_lists_are_asked_for_one_at_a_time_as_often_as_their_threads_matter_and_never_without_a_page(world, tab, clock):
    """Rule 10, for a page of acme's: once a minute for the project of a thread
    on its Home and for that of a quiet thread in a group there, every ten
    minutes for any other of the last two weeks, those of the owner's Home
    too, whose page was closed."""
    for name, account, project, group, ago in (
            ("home", "acme", "p-home", "bread", 5), ("beside", "acme", "p-beside", "bread", 500), ("quiet", "acme", "p-quiet", "cakes", 400),
            ("owners", "personal", "p-owners", "bread", 5), ("old", "acme", "p-old", None, 15 * 24 * 60)):
        world.thread(name, group, account=account, folder=f"Repo-{project}", projectId=project, ago=ago)
        if name == "old":
            written_at(threadpage.lookup(world.vault, name).transcript, ago)
    page = tab("acme")
    t3_code, at_once, closes = T3Code(world, page), [], []

    def one_at_a_time(place: str) -> object:
        at_once.append(1)
        assert sum(at_once) == 1
        for close in closes:
            close()
        try:
            return t3_code.list(place)
        finally:
            at_once.append(-1)

    page.server.t3.lists.ask = one_at_a_time
    page.beside("personal").home()
    page.told()
    page.stays_open(clock, 16)
    t3_code.asked.clear()
    page.stays_open(clock, 10 * 60)
    lists = t3_code.lists()
    assert {place: lists.count(place) for place in lists} == {"p-home": 10, "p-beside": 10, "p-quiet": 1, "p-owners": 1, "p-page": 10}
    t3_code.asked.clear()
    clock.passes(601)
    page.told()
    assert (set(t3_code.lists()[:3]), set(t3_code.lists()[3:])) == ({"p-home", "p-beside", "p-page"}, {"p-quiet", "p-owners"}), "what is on Home goes first"
    t3_code.asked.clear()
    clock.passes(601)
    closes.append(lambda: page.ask("/api/bye", {"page": "nobody's", "thread": None}))
    page.home()
    until(lambda: t3_code.lists() and not page.server.t3.asking)
    clock.passes(3600)
    page.server.t3.lists.wake.set()
    time.sleep(0.2)
    assert len(t3_code.lists()) == 1, "the page was closed while the first was asked for"


def test_what_ten_minutes_of_a_page_ask_of_t3_code(world, tab, clock, capsys):
    """Check 7: every program that is started for six projects, two of them
    with a thread on Home, of which one works; the others' threads are from
    three days ago. A tab that is looked at asks each four seconds here."""
    for n, name in enumerate(("thread-garden", "thread-bakery")):
        world.says[name] = {"folder": str(world.root / "code" / ("Garden", "Shop-Site")[n])}
    works = world.thread("works", None, projectId="p-works", folder="Repo-w")
    for transcript in personal_config_dir().parent.rglob("*.jsonl"):
        written_at(transcript, 1)
    for n in range(4):
        name = world.thread(f"far-{n}", None, projectId=f"p-{n}", folder=f"Repo-{n}", ago=3 * 24 * 60)
        written_at(threadpage.lookup(world.vault, name).transcript, 3 * 24 * 60)

    def started_by(tabs: int, path: str) -> tuple[int, int, int]:
        page = tab(t3_settles=0)
        t3_code = T3Code(world, page, works=[works])
        ends = time.monotonic() + 595
        while time.monotonic() < ends:
            for n in range(tabs):
                assert page.ask(path, {"page": f"p{n}", "thread": None, "have": {"active": "", "home": ""}})[0] == 200
            until(lambda: not tabs or page.rests(wants_lists=path == "/api/changes"))
            clock.passes(4)
        return len(t3_code.lists()), len(t3_code.shows()), t3_code.shows().count(works)

    started = {"an open page": started_by(1, "/api/changes"), "three tabs": started_by(3, "/api/changes"),
               "a page that only pings": started_by(1, "/api/ping"), "none": started_by(0, "")}
    with capsys.disabled():
        print("\nstarted in ten minutes (lists, shows, shows of the thread that works):", started)
    assert {what: lists for what, (lists, _, _) in started.items()} == {"an open page": 24, "three tabs": 24, "a page that only pings": 0, "none": 0}
    assert started["none"] == (0, 0, 0) and all(25 <= of_works <= shows <= 41 for shows, of_works in (counts[1:] for what, counts in started.items() if what != "none"))


def test_the_list_of_a_thread_that_works_on_home_is_asked_for_however_old_its_transcript_is(world, tab, clock):
    """It waits for something since fifteen days, as T3 Code says."""
    name = world.thread("works", projectId="p-w")
    (world.root / "bin/t3-status").write_text("running", encoding="utf-8")
    page = tab()
    page.told()
    written_at(threadpage.lookup(world.vault, name).transcript, 15 * 24 * 60)
    page.home()
    asked = page.server.t3.lists.asked["p-w"]
    clock.passes(61)
    assert name in [row["thread"] for row in page.home()["threads"]]
    until(lambda: page.server.t3.lists.asked["p-w"] > asked)


def test_a_list_that_isnt_given_is_asked_for_ever_less_often_and_never_more_often_than_one_that_is(world, tab, clock):
    """Two projects with a thread on Home and two without, one of each never
    given; and a folder that is gone isn't asked for at all."""
    for name, project, ago in (("near", "p-near", 5), ("near-lost", "p-near-lost", 6), ("far", "p-far", 48 * 60), ("far-lost", "p-far-lost", 48 * 60)):
        world.thread(name, None, projectId=project, folder=project, ago=ago)
    world.thread("gone", None, folder="Merged", ago=500, archived=True)
    (world.root / "code/Merged").rmdir()
    page = tab()
    t3_code = T3Code(world, page, lost=["p-near-lost", "p-far-lost", str(world.root / "code/p-near-lost"), str(world.root / "code/p-far-lost")])
    assert page.ask("/api/settings", {"idle_hours": 24})[0] == 200
    page.told()
    for _ in range(150):
        clock.passes(60)
        page.home()
        until(page.rests)
    at = {place: [when for kind, what, when in t3_code.asked if kind == "list" and what.endswith(place)] for place in ("p-near", "p-near-lost", "p-far", "p-far-lost")}
    gaps = {place: [round((after - before) / 60) for before, after in itertools.pairwise(when)] for place, when in at.items()}
    assert set(gaps["p-near"][1:]) == {1} and gaps["p-near-lost"][-6:] == [10] * 6 and gaps["p-near-lost"][:4] == sorted(gaps["p-near-lost"][:4])
    assert set(gaps["p-far"]) == {10} and gaps["p-far-lost"][-3:] == [20, 40, 80]
    assert not [place for place in t3_code.lists() if "Merged" in place]


def test_after_an_hour_without_t3_code_its_lists_are_asked_for_as_often_as_before(world, tab, clock):
    """Rule 10: what it didn't give while it gave nothing at all says nothing
    of a project."""
    for name, project, ago in (("near", "p-near", 5), ("beside", "p-beside", 6), ("far", "p-far", 48 * 60)):
        world.thread(name, None, projectId=project, folder=project, ago=ago)
    page = tab()
    t3_code = T3Code(world, page)
    assert page.ask("/api/settings", {"idle_hours": 24})[0] == 200
    page.told()
    answers = page.server.t3.ask, page.server.t3.lists.ask
    page.server.t3.ask, page.server.t3.lists.ask = lambda thread: None, lambda place: None
    page.stays_open(clock, 60 * 60, step=30)
    page.server.t3.ask, page.server.t3.lists.ask = answers
    t3_code.asked.clear()
    page.stays_open(clock, 2 * 60 + 30, step=10)
    assert {"p-near", "p-beside"} <= set(t3_code.lists())
    page.stays_open(clock, 8 * 60, step=10)
    assert "p-far" in t3_code.lists()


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
    assert work.ask("/api/fold-group", {"group": "bread", "open": True}) == (200, {"ok": True})
    assert [threadpage.open_groups(world.vault, account) for account in ACCOUNTS] == [[], ["bread"]], "each account's own"
    assert [(row_of(one.home()) or {})["is_open"] for one in (page, work)] == [False, True]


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
