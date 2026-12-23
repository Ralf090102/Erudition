"""The page's question whether anything changed (v21/02: erudition/changes.py
and `/api/changes`), asked over HTTP of a server in this process, on
`page_world`'s vault with its two accounts. T3 Code and Claude are
`page_world`'s stand-ins, and no sync runs."""

from __future__ import annotations

import datetime as dt
import http.client
import json
import time
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import home, syncing, threadpage, ui
from erudition.access import personal_config_dir
from erudition.manifest import load_manifest
from test_page_data import Page

BAKERY, GARDEN = "01-Projects/Bakery/Bakery.md", "01-Projects/Garden/Garden.md"
THREAD = {"personal": "thread-garden", "acme": "thread-bakery"}
PROJECT = {"personal": GARDEN, "acme": BAKERY}
ACCOUNTS = ("personal", "acme")


@pytest.fixture
def vault(tmp_path, monkeypatch) -> Path:
    """`page_world`'s vault, whose Garden note names its repo, so that the
    personal thread works on that project as acme's works on the Bakery."""
    vault = page_world.build(tmp_path, monkeypatch)
    replaced(vault / GARDEN, "type: project\n", "type: project\nrepo: Garden\n")
    return vault


class Clock:
    """`datetime.now()` for the whole process: page_world's day, run on from
    there, and moved by a test."""

    def __init__(self, monkeypatch):
        real, self.ahead = dt.datetime, ui_world.NOW - dt.datetime.now(dt.timezone.utc)
        clock = self

        class Moved(real):
            @classmethod
            def now(cls, tz=None):
                return real.now(tz) + clock.ahead

        monkeypatch.setattr(dt, "datetime", Moved)

    def passes(self, **time: float) -> None:
        self.ahead += dt.timedelta(**time)


@pytest.fixture
def clock(monkeypatch) -> Clock:
    return Clock(monkeypatch)


class Tab(Page):
    """A tab of `account`. Its server looks at the files at each question,
    where a real one looks once a second."""

    def __init__(self, account: str = "personal", **limits: float):
        super().__init__(account, **{"look_every": 0, "t3_every": 3600, "split_after": 3600, **limits})
        self.account = account

    def get(self, path: str, body: object = None, key: str | None = None) -> tuple[int, str | None, dict]:
        """The status, the tag in the header, the document."""
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        headers = {"X-Erudition-Key": key or self.key, "Origin": self.server.origin, "Content-Type": "application/json"}
        connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        try:
            answer = connection.getresponse()
            return answer.status, answer.getheader("X-Erudition-Tag"), json.loads(answer.read())
        finally:
            connection.close()

    def tags(self, *topics: str, key: str | None = None) -> dict[str, str]:
        status, _, answer = self.get("/api/changes", {"page": "tab-1", "thread": None, "have": dict.fromkeys(topics, "")}, key)
        assert status == 200, answer
        return answer["tags"]

    def load(self, topic: str) -> tuple[int, str | None, dict]:
        """What the page loads for a topic whose tag changed."""
        kind, _, about = topic.partition(":")
        return {"home": lambda: self.get("/api/home?poll=1"), "active": lambda: self.get("/api/active", {}),
                "thread": lambda: self.get("/api/thread", {"thread": about}),
                "project": lambda: self.get("/api/project", {"path": about}),
                "settings": lambda: self.get(f"/api/context-settings?thread={about}")}[kind]()

    def topics(self) -> list[str]:
        """One of each kind, with something in it for the tab's account."""
        thread = THREAD[self.account]
        return ["home", "active", f"thread:{thread}", f"project:{PROJECT[self.account]}", f"settings:{thread}"]


@pytest.fixture
def tab(vault):
    opened: list[Tab] = []

    def _tab(account: str = "personal", **limits: float) -> Tab:
        opened.append(Tab(account, **limits))
        return opened[-1]

    yield _tab
    for one in opened:
        one.close()


@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_question_gives_the_tag_the_loaded_document_came_with(tab, clock, account):
    page = tab(account)
    loaded = {topic: page.load(topic) for topic in page.topics()}
    assert {status for status, _, _ in loaded.values()} == {200}
    tags = page.tags(*page.topics())
    assert tags == {topic: tag for topic, (_, tag, _) in loaded.items()}
    assert len(set(tags.values())) == 5 and all(len(tag) == 32 and int(tag, 16) for tag in tags.values())


def test_a_question_names_topics_there_are_and_at_most_eight(tab):
    page = tab()
    for have in ({"nonsense": ""}, {"home:": ""}, {"thread:": ""}, {"thread": ""}, dict.fromkeys(map(str, range(9)), ""),
                 {f"thread:{n}": "" for n in range(9)}, {"home": None}, ["home"], None):
        assert page.get("/api/changes", {"page": "tab-1", "have": have})[0] == 400, have
    assert page.get("/api/changes", {"have": {"home": ""}})[0] == 400
    assert page.tags() == {} and len(page.tags(*(f"thread:{n}" for n in range(8)))) == 8


def test_a_question_keeps_the_tab_known(tab):
    """It is the page's ping: the thread's tab counts as open after it."""
    page = tab()
    assert not page.server.session.is_open(ui.Login("personal", "thread-garden"))
    page.get("/api/changes", {"page": "tab-1", "thread": "thread-garden", "have": {}})
    assert page.server.session.is_open(ui.Login("personal", "thread-garden"))


# --- what moves which tag -----------------------------------------------------------------------


def replaced(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, (path, old)
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def today(vault: Path, heading: str, line: str) -> None:
    replaced(vault / "Daily/2026-03-10.md", f"\n## {heading}\n", f"\n## {heading}\n{line}\n")


def grown(vault: Path, thread: str) -> None:
    """The session writes on, now."""
    bound = threadpage.lookup(vault, thread)
    assert bound is not None
    said = {"type": "user", "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(), "promptSource": "sdk",
            "message": {"role": "user", "content": "Go on"}}
    with bound.transcript.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(said) + "\n")


def bound_anew(vault: Path) -> None:
    log = page_world.Transcript("44444444-2222-4333-8444-555555555555", vault.parent / "code/Garden")
    log.prompt("Paint the fence")
    log.tool("Read", {"file_path": "README.md"}, "z" * 200, 9_000)
    threadpage.bind(vault, "thread-fence", str(log.save(personal_config_dir())))


def synced(vault: Path) -> None:
    syncing._keep(vault, syncing.SyncResult(state="synced", at="2026-03-10T08:00:00Z", lines=[], files=[], version=""))


def approved(vault: Path) -> None:
    """The change that waits: acme may read the Garden's notes."""
    ui_world.write_lock(vault, load_manifest(vault).access)


def off_in_a_terminal(folder: str) -> None:
    path = Path.home() / folder / "settings.json"
    settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    path.write_text(json.dumps({**settings, "permissions": {"deny": ["mcp__weather"]}}), encoding="utf-8")


def recipe(folder: str) -> None:
    ui_world.write(Path.home() / folder, "memory/recipe.md", "---\nname: Recipe\ndescription: A cake.\n---\n\nFlour.\n")


def result(vault: Path, account: str) -> None:
    ui_world.doctor_result(vault, [ui_world.check("skills", "ok", "linked")], hours_ago=0, account=account)


def marked(vault: Path) -> None:
    now = dt.datetime.now().astimezone()
    home.MarkStore(vault).mark(now, now, now.date())


MOVES = {
    "a Log line of the Bakery": (lambda v: today(v, "Log", "- [[Bakery]] Sold out (manual)"), "home", "home project"),
    "a Log line of the Garden": (lambda v: today(v, "Log", "- [[Garden]] Watered (manual)"), "home project", ""),
    "a draft of the Bakery": (lambda v: today(v, "Log (pending)", "- [[Bakery]] Took a call (auto:session) ^n1"),
                              "home thread", "home thread project"),
    "a draft of the Garden": (lambda v: today(v, "Log (pending)", "- [[Garden]] Took a call (auto:session) ^n1"),
                              "home thread project", ""),
    "an objective ticked": (lambda v: replaced(v / GARDEN, "- [ ] Order seeds", "- [x] Order seeds ✅ 2026-03-10"),
                            "home thread project", ""),
    "the State of a project note": (lambda v: replaced(v / BAKERY, "Prices come next.", "Prices are in."), "", "thread project"),
    "a note no page shows": (lambda v: ui_world.write(v, "02-Areas/Taxes.md", "# Taxes\n"), "", ""),
    "acme's transcript grew": (lambda v: grown(v, "thread-bakery"), "home active", "home active thread project"),
    "the personal transcript grew": (lambda v: grown(v, "thread-garden"), "home active thread project", ""),
    "a thread bound": (bound_anew, "home active project", ""),
    "acme's setting saved": (lambda v: threadpage.save_settings(v, "acme", {"today_lines": 20}), "", "home"),
    "a sync that ended": (synced, "home thread", "home thread"),
    "doctor's result": (lambda v: result(v, "personal"), "home", ""),
    "doctor's result for acme": (lambda v: result(v, "acme"), "home", "home"),
    "the lock": (approved, "home", "home thread project"),
    "a memory of the personal account": (lambda v: recipe(".claude/projects/-code-garden"), "home", ""),
    "a first memory in a folder of acme's": (lambda v: recipe(".claude-acme/projects/-code-new"), "home", "home"),
    "a project's board": (lambda v: replaced(v.parent / "code/Shop-Site/specs/board.md", "| building |", "| done: PR 9 |"),
                          "home", ""),
    "a server switched off in a terminal": (lambda v: off_in_a_terminal(".claude"), "settings", ""),
    "a server of acme's switched off in a terminal": (lambda v: off_in_a_terminal(".claude-acme"), "", "settings"),
    "what is new marked as seen": (marked, "home", ""),
}
"""Each change, and by hand which of a tab's topics it moves: of the personal
tab, which shows the Garden's thread and project, and of acme's, which shows
the Bakery's and may not read the Garden."""


@pytest.mark.parametrize("change", list(MOVES))
def test_a_change_moves_the_tags_of_what_shows_it_and_no_other(vault, tab, clock, change):
    make, *moved = MOVES[change]
    tabs = [tab(account) for account in ACCOUNTS]
    before = [page.tags(*page.topics()) for page in tabs]
    make(vault)
    after = [page.tags(*page.topics()) for page in tabs]
    told = [{topic.partition(":")[0] for topic in was if was[topic] != now[topic]} for was, now in zip(before, after, strict=True)]
    assert told == [set(kinds.split()) for kinds in moved]


def settled(page: Tab) -> dict[str, str]:
    """The tags once no file is as young as a tick of its file system: until
    then each question looks into it again."""
    page.tags(*page.topics())
    time.sleep(0.1)
    return page.tags(*page.topics())


@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_question_without_a_change_reads_and_builds_nothing(vault, tab, clock, account):
    page = tab(account)
    page.tags(*page.topics())
    recipe(".claude-acme/projects/-code-new")
    ui_world.write(vault, "01-Projects/Bakery/Prices.md", "# Prices\n")
    tags, documents = settled(page), page.server.documents
    counted = documents.vault.files_read, documents.built
    assert page.tags(*page.topics()) == tags
    assert (documents.vault.files_read, documents.built) == counted
