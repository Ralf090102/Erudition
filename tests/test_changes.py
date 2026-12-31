"""The page's question whether anything changed (v21/02: erudition/changes.py
and `/api/changes`), asked over HTTP of a server in this process, on
`page_world`'s vault with its two accounts. T3 Code and Claude are
`page_world`'s stand-ins, and no sync runs."""

from __future__ import annotations

import builtins
import copy
import datetime as dt
import http.client
import itertools
import io
import json
import os
import re
import statistics
import sys
import threading
import time
import types
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest

import pace
import page_world
import ui_world
import update_world
from erudition import accesspage, changes, dailynote, door, home, lint, memories, memoryuse, syncing, themes, threadgroups, threadpage, ui, updates, versions
from erudition.access import personal_config_dir
from erudition.manifest import load_manifest
from test_page_data import ASKED, Page, append, plant_threads

BAKERY, GARDEN = "01-Projects/Bakery/Bakery.md", "01-Projects/Garden/Garden.md"
THREAD = {"personal": "thread-garden", "acme": "thread-bakery"}
PROJECT = {"personal": GARDEN, "acme": BAKERY}
ACCOUNTS = ("personal", "acme")


@pytest.fixture
def vault(tmp_path, monkeypatch) -> Path:
    """`page_world`'s vault, whose Garden note names its repo, so that the
    personal thread works on that project as acme's works on the Bakery. It is
    on a machine whose last install is done, with something left to do, and
    no page looks for a newer version."""
    vault = page_world.build(tmp_path, monkeypatch)
    replaced(vault / GARDEN, "type: project\n", "type: project\nrepo: Garden\n")
    machine = update_world.Machine(tmp_path, vault)
    monkeypatch.setattr(sys, "prefix", str(machine.prefix))
    monkeypatch.setattr(updates.DailyLook, "wanted", lambda self: None)
    machine.stepped(machine.says())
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
    where the questions of a second share one look at a real one, and those
    of `look_lively` while things change. `words` stands for what T3 Code
    says of a thread: nothing, unless a test puts it there. It gives none of
    its lists, which the server asks for beside the questions: an answer would
    end a group that a test told of, at any moment."""

    def __init__(self, account: str = "personal", **limits: float):
        super().__init__(account, **{"look_every": 0, "lively": 0, "t3_every": 3600, "split_after": 3600, **limits})
        self.account = account
        self.words: dict[str, threadpage.T3Said] = {}
        self.server.t3.ask, self.server.t3.lists.ask = self.words.get, lambda project: None
        self.server.started_as = "personal"

    def beside(self, account: str) -> Tab:
        """A tab of another account on the same server."""
        other = copy.copy(self)
        other.account = account
        other.key, _ = self.server.session.log_in(self.server.session.new_token(account))
        return other

    def get(self, path: str, body: object = None, key: str | None = None, follows: bool = False) -> tuple[int, str | None, dict]:
        """The status, the tag in the header, the document; {} for a picture."""
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=120)
        headers = {"X-Erudition-Key": key or self.key, "Origin": self.server.origin, "Content-Type": "application/json",
                   **({"X-Erudition-Follows": "1"} if follows else {})}
        connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
        try:
            answer = connection.getresponse()
            said, is_json = answer.read(), "json" in (answer.getheader("Content-Type") or "")
            return answer.status, answer.getheader("X-Erudition-Tag"), json.loads(said) if is_json else {}
        finally:
            connection.close()

    def tags(self, *topics: str, key: str | None = None) -> dict[str, str]:
        """In as many questions as it takes, eight topics at most in each."""
        told: dict[str, str] = {}
        for at in range(0, max(len(topics), 1), ui.TOPICS_A_QUESTION):
            asked = dict.fromkeys(topics[at:at + ui.TOPICS_A_QUESTION], "")
            status, _, answer = self.get("/api/changes", {"page": "tab-1", "thread": None, "have": asked}, key)
            assert status == 200, answer
            told |= answer["tags"]
        return told

    def load(self, topic: str, follows: bool = False) -> tuple[int, str | None, dict]:
        """What the page loads for a topic: because its tag changed when it
        `follows`, else because a person asked for it."""
        kind, _, about = topic.partition(":")
        path, body = {"home": ("/api/home?poll=1", None), "active": ("/api/active", {}), "thread": ("/api/thread", {"thread": about}),
                      "project": ("/api/project", {"path": about}), "settings": (f"/api/context-settings?thread={about}", None),
                      "note": ("/api/note", {"path": about}), "objectives": ("/api/objectives", {}), "memories": ("/api/memories", {}),
                      "memory-tidy": ("/api/memory-tidy", {}), "look": ("/api/look", {}), "install": ("/api/install", None)}[kind]
        return self.get(path, body, follows=follows)

    def topics(self) -> list[str]:
        """One of each kind, with something in it for the tab's account."""
        thread, project = THREAD[self.account], PROJECT[self.account]
        return ["home", "active", f"thread:{thread}", f"project:{project}", f"settings:{thread}", f"note:{project}", "objectives",
                "memories", "memory-tidy", "look", "install"]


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
    assert len(set(tags.values())) == len(TOPICS) and all(len(tag) == 32 and int(tag, 16) for tag in tags.values())


def test_a_question_names_topics_there_are_and_at_most_eight(tab):
    page = tab()
    for have in ({"nonsense": ""}, {"home:": ""}, {"thread:": ""}, {"thread": ""}, {"note": ""}, {"note:": ""}, {"look:x": ""}, dict.fromkeys(map(str, range(9)), ""),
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


def installed(vault: Path, done: list[dict] | None = None, by: str | None = None) -> update_world.Machine:
    """The machine that the vault is on, once its last install has these
    steps `done` and that version's doctor has looked at the personal account."""
    machine = update_world.Machine(vault.parent, vault)
    if done:
        state = machine.versions.state()
        assert state is not None
        machine.stepped(state, done)
    if by:
        ui_world.doctor_result(vault, [ui_world.check("notes", "fail", "missing Projects")], account="personal", by=by)
    return machine


def failed(vault: Path) -> None:
    machine = installed(vault)
    machine.pins(update_world.NEXT)
    machine.stepped(machine.says(result="failed", was=update_world.NOW, to=update_world.NEXT, check="server"), done=3)


def deleted(vault: Path, title: str = "Deploying the shop") -> None:
    """A memory: this one is acme's, which the personal account sees as well."""
    found = memories.Memories(ui_world.config(), threadpage.config_dirs(vault))
    [gone] = [one for one in found.listing() if one["title"] == title]
    found.delete(gone["id"], gone["version"])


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
                            "home thread project note objectives", ""),
    "the State of a project note": (lambda v: replaced(v / BAKERY, "Prices come next.", "Prices are in."), "", "thread project note"),
    "a note no page shows": (lambda v: ui_world.write(v, "02-Areas/Taxes.md", "# Taxes\n"), "", ""),
    "acme's transcript grew": (lambda v: grown(v, "thread-bakery"), "home active", "home active thread project"),
    "the personal transcript grew": (lambda v: grown(v, "thread-garden"), "home active thread project", ""),
    "a thread bound": (bound_anew, "home active project", ""),
    "acme's setting saved": (lambda v: threadpage.save_settings(v, "acme", {"today_lines": 20}), "", "home look"),
    "a sync that ended": (synced, "home thread", "home thread"),
    "doctor's result": (lambda v: result(v, "personal"), "home", ""),
    "doctor's result for acme": (lambda v: result(v, "acme"), "home", "home"),
    "the lock": (approved, "home", "home thread project note objectives"),
    "a memory of the personal account": (lambda v: recipe(".claude/projects/-code-garden"), "home memories", ""),
    "a first memory in a folder of acme's": (lambda v: recipe(".claude-acme/projects/-code-new"), "home memories", "home memories"),
    "a project's board": (lambda v: replaced(v.parent / "code/Shop-Site/specs/board.md", "| building |", "| done: PR 9 |"),
                          "home", ""),
    "a server switched off in a terminal": (lambda v: off_in_a_terminal(".claude"), "settings", ""),
    "a server switched off on the thread's page":
        (lambda v: threadpage.Threads(ui_world.config()).change_setting("thread-garden", "server", "weather", "off", None),
         "thread settings", ""),
    "a server of acme's switched off in a terminal": (lambda v: off_in_a_terminal(".claude-acme"), "", "settings"),
    "a memory deleted": (deleted, "home memories", "home memories"),
    "a memory written twice": (lambda v: [recipe(f".claude/projects/-code-{n}") for n in ("garden", "shed")], "home memories memory-tidy", ""),
    "a theme of the vault": (lambda v: ui_world.write(v, f"{themes.FOLDER}/Oven.json", '{"accent": "#b34700"}'), "look", ""),
    "a page that moves less": (lambda v: threadpage.save_settings(v, "personal", {"motion": "reduced"}), "home look", ""),
    "what is new marked as seen": (marked, "home memories", ""),
    "a step of an install": (lambda v: installed(v, done=[{"key": "published", "seconds": 1}]), "install", "install"),
    "an install that failed": (failed, "home install", "home install"),
    "a newer version pinned": (lambda v: installed(v).pins(update_world.NEXT), "home", "home"),
    "doctor's result by the version in use": (lambda v: installed(v, by=update_world.NOW), "home install", "home"),
}
"""Each change, and by hand which of a tab's topics it moves: of the personal
tab, which shows the Garden's thread, project and note, and of acme's, which
shows the Bakery's and may not read the Garden. The Bakery's note links to the
Garden's, which acme can follow once the lock lets it read there."""


def moved_by(personal: Tab, clock: Clock, change: Callable[[], object]) -> list[set[str]]:
    """Which kinds of topics the change moved for the personal account and
    for acme, who ask one server in turn. The files are older than a tick
    and time goes by: until the change, no question builds anything."""
    tabs, documents = [personal, personal.beside("acme")], personal.server.documents
    for page in tabs:
        settled(page)
    before, built = [page.tags(*page.topics()) for page in tabs], (documents.built, documents.vault.files_read)
    clock.passes(seconds=3)
    assert [page.tags(*page.topics()) for page in tabs] == before and (documents.built, documents.vault.files_read) == built
    change()
    clock.passes(seconds=3)
    return [moved(page, was) for page, was in zip(tabs, before, strict=True)]


@pytest.mark.parametrize("change", list(MOVES))
def test_a_change_moves_the_tags_of_what_shows_it_and_no_other(vault, tab, clock, change):
    """Both accounts ask one server, one after the other."""
    make, *moves = MOVES[change]
    assert moved_by(tab("personal"), clock, lambda: make(vault)) == [set(kinds.split()) for kinds in moves]


def test_a_setting_change_whose_record_goes_moves_its_thread_and_the_settings(vault, tab, clock):
    """As an old record is tidied away: nothing else changes."""
    assert "change" in threadpage.Threads(ui_world.config()).change_setting("thread-garden", "server", "weather", "off", None)
    record, = (vault / ".erudition/sessions/changes/personal").glob("*.json")
    assert moved_by(tab("personal"), clock, record.unlink) == [{"thread", "settings"}, set()]


def test_a_commit_of_the_state_moves_its_project(vault, tab, clock):
    """The State's day is the note's own until its lines are committed, and
    then the commit's."""
    replaced(vault / BAKERY, "Prices come next.", "Prices are in.")
    written = dt.datetime(2026, 3, 12, 12).timestamp()
    os.utime(vault / BAKERY, (written, written))

    def committed() -> None:
        page_world.git(vault, "add", BAKERY)
        page_world.git(vault, "commit", "-qm", "Prices", at=dt.datetime(2026, 3, 14, 12).timestamp())

    page = tab("personal")
    assert page.beside("acme").load(f"project:{BAKERY}")[2]["state"]["changed"] == "2026-03-12"
    assert moved_by(page, clock, committed) == [set(), {"project"}]
    assert page.beside("acme").load(f"project:{BAKERY}")[2]["state"]["changed"] == "2026-03-14"


def settled(page: Tab) -> dict[str, str]:
    """The tags once no file is as young as a tick of its file system: until
    then each question looks into it again."""
    page.tags(*page.topics())
    ui_world.let_the_clock_tick()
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


def inputs_ready(page: Tab) -> tuple[int, str | None, dict]:
    """The answer once every session was read: where that takes longer than
    half a second, the first one says "reading"."""
    said = []

    def is_ready() -> bool:
        said.append(page.get("/api/inputs", {"path": BAKERY}))
        return said[-1][2]["inputs"]["state"] == "ready"

    ui_world.until(is_ready)
    return said[-1]


@pytest.mark.parametrize("is_turned", [False, True], ids=["in their order", "the other way round"])
@pytest.mark.parametrize("account", ACCOUNTS)
def test_documents_of_one_look_are_what_each_is_alone(vault, tab, clock, monkeypatch, account, is_turned):
    """Questions of the same moment share a look and what was named on it, so
    a name stands for one thing in every builder."""
    page_world.declare_inputs(vault)
    alone, together = tab(account), tab(account)
    asked: dict[str, Callable[[Tab], tuple]] = {topic: lambda page, topic=topic: page.load(topic) for topic in alone.topics()}
    asked["inputs"] = inputs_ready
    each = [(name, asked[name]) for name in ([*asked][::-1] if is_turned else asked)]

    def told(page: Tab) -> dict[str, tuple[int, dict]]:
        found = {name: load(page) for name, load in each}
        return {name: (status, {**document, "generated_at": None}) for name, (status, _, document) in found.items()}

    told(alone)
    said, look = told(alone), together.server.documents.look()
    assert said["inputs"][1]["inputs"]["state"] == "ready"
    monkeypatch.setattr(together.server.documents, "look", lambda max_age=0: look)
    assert told(together) == said


# --- what a document is built from --------------------------------------------------------------

_SEEN: list[tuple[str, str]] = []
_WATCHING = threading.local()


def _note_open(event: str, args: tuple) -> None:
    """An audit hook stays for the life of the process, so it does nothing
    but while `opened` watches in the same thread."""
    if not getattr(_WATCHING, "on", False):
        return
    if event == "open" and isinstance(args[0], str | bytes | os.PathLike):
        writes = isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)
        _SEEN.append(("wrote" if writes else "read", os.fsdecode(args[0])))
    elif event == "sqlite3.connect":
        _SEEN.append(("read", os.fsdecode(args[0])))
    elif event in ("os.listdir", "os.scandir") and args[0] is not None:
        _SEEN.append(("listed", os.fsdecode(args[0])))


sys.addaudithook(_note_open)


def opened(work: Callable[[], object], root: Path) -> set[tuple[str, Path]]:
    """What `work` read and listed under `root`; the interpreter's own files
    lie elsewhere."""
    _SEEN.clear()
    _WATCHING.on = True
    try:
        work()
    finally:
        _WATCHING.on = False
    return {(how, Path(path)) for how, path in _SEEN if how != "wrote" and Path(path).is_relative_to(root)}


def touched(path: Path, how: str) -> None:
    """The file or folder as another program changes it: a file is written
    anew or appears, a folder gets one more file, one of sessions a session.
    Of the lines a visit showed, what the file says counts and not its time.
    The new time lies back: when now comes near one ahead, its file counts as
    just written."""
    target = path / ("zz-new.jsonl" if path.parent.name == "projects" else "zz-new.md") if how == "listed" else path
    if target.name.startswith("ui-seen"):
        target.write_text(json.dumps({"schema": 1, "baseline": {}, "shown": {}, "visit": "2026-03-09", "previous_visit": "2026-03-08",
                                      "last_build": "2026-03-09T08:00:00+00:00"}), encoding="utf-8")
    elif target.exists():
        found = target.stat()
        os.utime(target, ns=(found.st_atime_ns, found.st_mtime_ns - 1_234_567_890))
    elif target.parent.is_dir():
        target.write_text("{}", encoding="utf-8")


def unnamed(page: Tab, topic: str, vault: Path) -> list[tuple[str, str]]:
    """What the first build of `topic` reads and lists, and may change
    without the next question building it again. The search index, which says
    what links to a note, goes through every note of the vault to bring
    itself up to date; one that lies in a dot folder is said to link nowhere.
    A version's folder is never changed: it is there as a whole or not."""
    server = page.server
    view = server.view_of(page.account)
    look = server.documents.look()
    found = opened(lambda: server.ask(topic, view, look), vault.parent)
    in_use = updates.this_install().home
    found = {(how, path) for how, path in found if in_use and not path.is_relative_to(versions.Versions(in_use).folder(update_world.NOW))}
    if topic.startswith("note:"):
        found = {(how, path) for how, path in found if how == "read" and path.suffix != ".md"
                 or not any(part.startswith(".") for part in path.relative_to(vault.parent).parts)}
    assert found and server.documents.built == 1

    def built_again() -> bool:
        built = server.documents.built
        server.ask(topic, view)
        return server.documents.built > built

    missed, began = [], time.monotonic()
    for how, path in sorted(found):
        while built_again():
            assert time.monotonic() - began < 60, "it never settles"
            time.sleep(0.06)
        touched(path, how)
        if (path.exists() or how == "read") and path.parent.is_dir() and not built_again():
            missed.append((how, path.relative_to(vault.parent).as_posix()))
    return missed


BUILDERS = {"home": "_home", "active": "_active", "thread": "_thread", "project": "_project", "settings": "_thread_settings", "note": "_note",
            "objectives": "_objectives", "memories": "_memories_listed", "memory-tidy": "_to_tidy", "look": "_look",
            "install": "_install"}
"""What builds each kind of topic, in the order of `Tab.topics`."""
TOPICS = {kind: at for at, kind in enumerate(BUILDERS)}


@pytest.mark.parametrize("account", ACCOUNTS)
@pytest.mark.parametrize("kind", list(TOPICS))
def test_every_file_a_document_is_built_from_makes_it_old(vault, tab, clock, account, kind):
    """Each file and folder the builder opens, changed one after the other."""
    page = tab(account)
    assert unnamed(page, page.topics()[TOPICS[kind]], vault) == []


@pytest.fixture
def hidden(vault, tmp_path, monkeypatch) -> Path:
    """`vault` with everything the config, the manifest and the note
    interface can place put into dot folders, which no walk goes into."""
    ui_world.write(tmp_path, "erudition.toml", 'manifest_path = ".setup/machines.toml"\nmemory_folder = ".memories"\n')
    monkeypatch.setenv("ERUDITION_CONFIG", str(tmp_path / "erudition.toml"))
    (vault / ".setup").mkdir()
    for folder, place in (("Daily", ".journal"), ("Memory", ".memories"), ("System/health", ".setup/health")):
        (vault / folder).rename(vault / place)
    ui_world.write(vault, ".setup/note-interface.toml", ui_world.INTERFACE.replace("Daily/", ".journal/"))
    manifest = (vault / "System/machines.toml").read_text(encoding="utf-8").replace("System/note-interface.toml", ".setup/note-interface.toml")
    for rel in ("System/machines.toml", ".setup/machines.toml"):
        ui_world.write(vault, rel, manifest + '\n[bootstrap]\nskills_dir = ".setup/skills"\nsettings_fragment = ".setup/claude/settings.json"\n')
    ui_world.write(vault, ".setup/skills/plan-trip/SKILL.md", "# Plan a trip\n")
    for name in ("settings.json", "settings.scope.json"):
        ui_world.write(vault, f".setup/claude/{name}", json.dumps({"permissions": {"deny": ["mcp__radio"]}}))
    ui_world.write(vault, "01-Projects/.Attic/.Attic.md", ui_world.project("building", "", "- [ ] Clear the attic\n"))
    return vault


@pytest.mark.parametrize("account", ACCOUNTS)
@pytest.mark.parametrize("kind", list(TOPICS))
def test_every_file_in_a_dot_folder_a_document_is_built_from_makes_it_old(hidden, tab, clock, account, kind):
    page = tab(account)
    assert unnamed(page, page.topics()[TOPICS[kind]], hidden) == []


def test_a_project_in_a_dot_folder_makes_its_document_old(hidden, tab, clock):
    page, topic, note = tab(), "project:01-Projects/.Attic/.Attic.md", hidden / "01-Projects/.Attic/.Attic.md"
    assert page.load(topic)[2]["counts"]["objectives_total"] == 1
    assert unnamed(tab(), topic, hidden) == []
    replaced(note, "- [ ] Clear the attic\n", "- [ ] Clear the attic\n- [ ] Mend the roof\n")
    assert page.load(topic)[2]["counts"]["objectives_total"] == 2


def in_setup(vault: Path, name: str, old: str, new: str) -> None:
    replaced(vault / ".setup" / name, old, new)


MOVES_HIDDEN = {
    "a Log line of the Bakery": (lambda v: replaced(v / ".journal/2026-03-10.md", "\n## Log\n", "\n## Log\n- [[Bakery]] Sold out (manual)\n"),
                                 "home", "home project"),
    "a draft of the Garden": (lambda v: replaced(v / ".journal/2026-03-10.md", "\n## Log (pending)\n",
                                                 "\n## Log (pending)\n- [[Garden]] Took a call (auto:session) ^n1\n"), "home thread project", ""),
    "a Daily note of a day Home doesn't list": (lambda v: ui_world.write(v, ".journal/2026-03-09.md", "## Log\n- [[Bakery]] Sold out (manual)\n"),
                                                "", "project"),
    "today's Daily note deleted": (lambda v: (v / ".journal/2026-03-10.md").unlink(), "home thread project", "home project"),
    "the version the manifest wants": (lambda v: in_setup(v, "machines.toml", "0.13.0", "0.14.0"), "home", "home"),
    "where the Daily notes are": (lambda v: in_setup(v, "note-interface.toml", ".journal/", ".diary/"), "home thread project", "home thread project"),
    "another machine's result": (lambda v: in_setup(v, "health/desk-pc.json", '["version"]', '["version", "host"]'), "home", ""),
    "a memory": (lambda v: ui_world.write(v, ".memories/tea.md", "# Tea\n"), "home memories", ""),
    "a skill": (lambda v: (v / ".setup/skills/read-map").mkdir(), "settings", ""),
    "the personal settings the vault gives": (lambda v: in_setup(v, "claude/settings.json", "mcp__radio", "mcp__clock"), "settings", ""),
    "the settings the vault gives accounts": (lambda v: in_setup(v, "claude/settings.scope.json", "mcp__radio", "mcp__clock"), "", "settings"),
}


@pytest.mark.parametrize("change", list(MOVES_HIDDEN))
def test_a_change_in_a_dot_folder_moves_the_tags_of_what_shows_it(hidden, tab, clock, change):
    make, *moves = MOVES_HIDDEN[change]
    assert moved_by(tab("personal"), clock, lambda: make(hidden)) == [set(kinds.split()) for kinds in moves]


@pytest.mark.parametrize("kind", list(TOPICS))
def test_a_file_read_without_being_named_is_found(vault, tab, clock, monkeypatch, kind):
    """The check above, with a read added to each builder on purpose."""
    page = tab()
    (vault / ".erudition/extra.json").write_text("{}", encoding="utf-8")
    name = BUILDERS[kind]
    real = getattr(ui.Server, name)

    def reads_more(self, *args):
        (vault / ".erudition/extra.json").read_text(encoding="utf-8")
        return real(self, *args)

    monkeypatch.setattr(ui.Server, name, reads_more)
    assert unnamed(page, page.topics()[TOPICS[kind]], vault) == [("read", "my-vault/.erudition/extra.json")]


def test_a_skill_the_vault_gained_moves_the_settings(vault, tab, clock):
    """A skill is a folder. An empty one is no file of the vault."""
    manifest = vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8") + '\n[bootstrap]\nskills_dir = "System/skills"\n', encoding="utf-8")
    (vault / "System/skills").mkdir()
    page = tab()
    before = settled(page)
    (vault / "System/skills/plan-trip").mkdir()
    assert moved(page, before) == {"settings"}
    assert "plan-trip" in json.dumps(page.load("settings:thread-garden")[2])


def test_a_worktree_that_became_another_repos_moves_its_thread(vault, tab, clock):
    """What repo a session's folder belongs to is said by a file outside the
    vault: a linked worktree's `.git`."""
    page, code, tree = tab(), vault.parent / "code", vault.parent / "trees/fence"
    for repo in ("Garden", "Shop-Site"):
        page_world.git(code / repo, "commit", "-q", "--allow-empty", "-m", "start")
    page_world.git(code / "Garden", "worktree", "add", "-q", "--detach", str(tree))
    log = page_world.Transcript("77777777-2222-4333-8444-555555555555", tree)
    log.prompt("Paint the fence")
    threadpage.bind(vault, "thread-fence", str(log.save(personal_config_dir())))
    settled(page)
    before = page.tags("active", "thread:thread-fence")
    assert page.load("thread:thread-fence")[2]["project"]["name"] == "Garden"
    page_world.git(code / "Garden", "worktree", "remove", str(tree))
    page_world.git(code / "Shop-Site", "worktree", "add", "-q", "--detach", str(tree))
    after = page.tags("active", "thread:thread-fence")
    assert all(after[topic] != tag for topic, tag in before.items())
    assert page.load("thread:thread-fence")[2]["project"]["name"] == "Bakery"


# --- by the clock -------------------------------------------------------------------------------


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def quiet(vault: Path, thread: str, **since: float) -> dt.datetime:
    """The session last wrote `since` ago; gives that time."""
    bound = threadpage.lookup(vault, thread)
    assert bound is not None
    records = [json.loads(line) for line in bound.transcript.read_text(encoding="utf-8").splitlines()]
    last = now() - dt.timedelta(**since)
    moved = last - max(dt.datetime.fromisoformat(record["timestamp"]) for record in records if "timestamp" in record)
    for record in records:
        if "timestamp" in record:
            record["timestamp"] = (dt.datetime.fromisoformat(record["timestamp"]) + moved).isoformat()
    bound.transcript.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8", newline="\n")
    os.utime(bound.transcript, (last.timestamp(), last.timestamp()))
    return last


def moved(page: Tab, before: dict[str, str]) -> set[str]:
    return {topic.partition(":")[0] for topic, tag in page.tags(*page.topics()).items() if tag != before[topic]}


@pytest.mark.parametrize("first", ["the last record", "the file"])
def test_a_thread_leaves_the_list_when_its_idle_hours_are_over(vault, tab, clock, first):
    """They end in real time, with the pace of a page's questions: no file
    changes. It is there until then, and whoever asks two seconds later or
    more hears that it isn't. A session's program can write a line without a
    time after the last record, and a copied file can be dated before it."""
    page, soon, later = tab(look_every=1), dt.timedelta(hours=2, minutes=-1), dt.timedelta(hours=1)
    record, file = (soon, later) if first == "the last record" else (later, soon)
    wrote = quiet(vault, "thread-garden", seconds=record.total_seconds())
    bound, dated = threadpage.lookup(vault, "thread-garden"), now() - file
    os.utime(bound.transcript, (dated.timestamp(), dated.timestamp()))
    over = (wrote if first == "the last record" else dated) + dt.timedelta(hours=2)

    def is_listed() -> bool:
        return "thread-garden" in [row["thread"] for row in page.load("active")[2]["threads"]]

    tag = settled(page)["active"]
    assert is_listed()
    clock.passes(seconds=(over - now()).total_seconds() - 0.2)
    asked_at = now()
    while page.tags("active")["active"] == tag or is_listed():
        assert asked_at < over + dt.timedelta(seconds=2), "it is still there"
        time.sleep(0.05)
        asked_at = now()
    assert now() >= over, "it left too early"


def test_a_thread_that_stopped_writing_turns_idle_on_its_page(vault, tab, clock):
    page = tab()
    quiet(vault, "thread-garden", seconds=100)
    before = settled(page)
    assert page.load("thread:thread-garden")[2]["thread_state"] == "working"
    clock.passes(seconds=30)
    assert moved(page, before) == {"home", "active", "thread", "project"}
    assert page.load("thread:thread-garden")[2]["thread_state"] == "idle"


def test_a_thread_that_wrote_nothing_is_unreadable_once_it_isnt_new(vault, tab, clock):
    page = tab()
    threadpage.bind(vault, "thread-new", str(personal_config_dir() / "projects/-code/55555555-2222-4333-8444-555555555555.jsonl"))
    topic = "thread:thread-new"
    time.sleep(0.1)
    waits = page.tags(topic)
    assert page.load(topic)[2]["state"] == "waiting"
    clock.passes(minutes=9)
    assert page.tags(topic) == waits
    clock.passes(minutes=2)
    assert page.tags(topic) != waits and page.load(topic)[2]["state"] == "unreadable"


def at_noon(clock: Clock) -> dt.datetime:
    """Noon of the next day, far from every midnight: what moves in the
    next minutes moves by its own moment."""
    now = dt.datetime.now().astimezone()
    noon = dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time(12), now.tzinfo)
    clock.passes(seconds=(noon - now).total_seconds())
    return noon


def test_a_machine_turns_silent_seven_days_after_its_last_result(vault, tab, clock):
    page, noon = tab(doctor_fresh=float("inf")), at_noon(clock)
    last = noon - dt.timedelta(days=7) + dt.timedelta(minutes=1)
    ui_world.machine(vault, "desk-pc", last.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), [], [])
    before = settled(page)

    def state() -> str:
        return next(one["state"] for one in page.load("home")[2]["rail"]["machines"] if one["name"] == "desk-pc")

    assert state() != "silent"
    clock.passes(minutes=2)
    assert moved(page, before) == {"home"} and state() == "silent"


def test_a_memory_is_no_longer_new_after_seven_days(vault, tab, clock):
    page, noon = tab(doctor_fresh=float("inf")), at_noon(clock)
    recipe(".claude/projects/-code-garden")
    written = (noon - dt.timedelta(days=7) + dt.timedelta(minutes=1)).timestamp()
    os.utime(Path.home() / ".claude/projects/-code-garden/memory/recipe.md", (written, written))
    before, new = settled(page), page.load("home")[2]["rail"]["counts"]["new"]
    clock.passes(minutes=2)
    assert moved(page, before) == {"home", "memories"}
    assert page.load("home")[2]["rail"]["counts"]["new"] == new - 1


def test_a_deleted_memory_leaves_the_trash_when_its_days_are_over(vault, tab, clock):
    page, noon = tab(doctor_fresh=float("inf")), at_noon(clock)
    deleted(vault)
    before, [gone] = settled(page), page.load("memories")[2]["trash"]
    left = dt.datetime.fromisoformat(gone["deleted"]) + memories.KEEP - noon
    clock.passes(seconds=left.total_seconds() - 60)
    early = page.tags("memories")
    assert page.load("memories")[2]["trash"] == [gone] and before.keys() >= early.keys()
    clock.passes(minutes=2)
    assert page.tags("memories") != early and page.load("memories")[2]["trash"] == []


def test_what_lies_beside_the_notes_moves_the_view_that_shows_it(vault, tab, clock):
    """A theme changed in its place, and a deleted memory that another
    program takes out of the trash: no note and no folder of notes changes."""
    page, theme = tab(), ui_world.write(vault, f"{themes.FOLDER}/Oven.json", '{"accent": "#b34700"}')
    deleted(vault)
    [gone] = page.server._memories(None).trash_dir.glob("*.md*")
    before = settled(page)
    theme.write_text('{"accent": "#b34701"}', encoding="utf-8")
    clock.passes(seconds=3)
    assert moved(page, before) == {"look"}
    before = settled(page)
    gone.unlink()
    clock.passes(seconds=3)
    assert moved(page, before) == {"memories"} and page.load("memories")[2]["trash"] == []


@pytest.mark.parametrize("by", ["a question", "a person's load"])
def test_a_session_that_opens_a_memory_nobody_opened_takes_it_off_what_there_is_to_tidy(vault, tab, clock, monkeypatch, by):
    """A tab only follows. With so many sessions that no question looks at
    them again for now, a person who loads Memories has it done."""
    page, folder = tab(), Path.home() / ".claude/projects/-code-garden"
    if by == "a person's load":
        monkeypatch.setattr(memoryuse, "A_SECOND", 1)
        page.server.tidying.shelves.clock = lambda: 0.0
    recipe(".claude/projects/-code-garden")
    old = (ui_world.NOW - dt.timedelta(days=70)).timestamp()
    os.utime(folder / "memory/recipe.md", (old, old))
    for name in (".claude", ".claude-acme"):
        first = page_world.Transcript("99999999-2222-4333-8444-555555555555", Path("/code/old"))
        first.prompt("Go on")
        os.utime(first.save(Path.home() / name), (old, old))

    def followed() -> dict:
        until = time.monotonic() + 30
        while (said := page.load("memory-tidy", follows=True)[2])["state"] != "ready":
            assert time.monotonic() < until
            time.sleep(0.02)
        return said

    page.load("memory-tidy")
    listed = {one["title"]: one["id"] for one in page.load("memories")[2]["memories"]}
    assert listed["Recipe"] in followed()["unopened"]
    before = page.tags("memory-tidy")
    log = page_world.Transcript("33333333-2222-4333-8444-555555555555", Path("/code/garden"))
    log.tool("Read", {"file_path": str(folder / "memory/recipe.md")}, "Stir.", 10)
    log.save(Path.home() / ".claude")
    clock.passes(seconds=3)
    assert (page.tags("memory-tidy") != before) == (by == "a question")
    if by == "a person's load":
        page.load("memory-tidy")
    assert listed["Recipe"] not in followed()["unopened"]


def test_a_word_of_t3_codes_that_ran_out_moves_its_thread(vault, tab, clock):
    """A word is dated: time that passes makes it an older one. The files
    are older than a tick, so the word alone can move anything."""
    page = tab(t3_stale=60)
    quiet(vault, "thread-garden", minutes=30)
    topic = "thread:thread-garden"

    def heard(seconds_ago: float) -> None:
        said = threadpage.T3Said("running", 1, (), None, time.monotonic() - seconds_ago)
        page.words["thread-garden"] = page.server.t3.kept["thread-garden"] = said

    heard(20)
    waits = {topic: settled(page)[topic]}
    assert page.load(topic)[2]["thread_state"] == "waiting"
    heard(0)
    assert page.tags(topic) == waits
    heard(61)
    assert page.tags(topic) != waits
    said = page.load(topic)[2]
    assert (said["thread_state"], said["waiting_known"]) == ("idle", False)


@pytest.mark.parametrize("account", ACCOUNTS)
def test_an_hour_moves_nothing_and_midnight_moves_home(vault, tab, clock, account):
    """The evening of the next day, wherever this runs: every thread has
    long been quiet, and no doctor runs."""
    page, now = tab(account, doctor_fresh=float("inf")), dt.datetime.now().astimezone()
    evening = dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time(20), now.tzinfo)
    clock.passes(seconds=(evening - now).total_seconds())
    ui_world.daily(vault, evening.date().isoformat(), "- [[Bakery]] Baked for the weekend (manual)\n")
    before, documents = settled(page), page.server.documents
    assert page.load("home")[2]["rail"]["counts"]["log_today"] == 1
    built = documents.built
    clock.passes(hours=1)
    assert moved(page, before) == set() and documents.built == built
    clock.passes(hours=3, seconds=1)
    assert "home" in moved(page, before) and documents.built == built + len(TOPICS)
    assert page.load("home")[2]["rail"]["counts"]["log_today"] == 0
    before = settled(page)
    clock.passes(days=1)
    assert "home" in moved(page, before), "the page says which day it is, also after one in which nothing happened"


@pytest.mark.parametrize("account", ACCOUNTS)
def test_midnight_brings_a_project_its_next_objective_and_an_empty_day(vault, tab, clock, account):
    """Ten in the evening of the next day, wherever this runs."""
    page, now, rel = tab(account, doctor_fresh=float("inf")), dt.datetime.now().astimezone(), PROJECT[account]
    evening = dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time(22)).astimezone()
    tonight, tomorrow = evening.date().isoformat(), (evening.date() + dt.timedelta(days=1)).isoformat()
    replaced(vault / rel, "## Objectives\n", f"## Objectives\n- [ ] Sweep the floor first\n- [ ] {tomorrow}: Count all of the stock\n")
    clock.passes(seconds=(evening - now).total_seconds())
    ui_world.daily(vault, tonight, f"- [[{Path(rel).stem}]] Swept half of the floor (manual)\n")

    def told() -> tuple[str, str, int]:
        document = page.load(f"project:{rel}")[2]
        goals = document["objectives"]
        return document["day"], goals["items"][goals["next"]]["text"], document["activity"]["days"][-1]

    before = settled(page)
    assert told() == (tonight, "Sweep the floor first", 1)
    clock.passes(hours=1)
    assert moved(page, before) == set()
    clock.passes(hours=1, seconds=1)
    assert "project" in moved(page, before)
    assert told() == (tomorrow, f"{tomorrow}: Count all of the stock", 0)


@pytest.mark.parametrize("account", ACCOUNTS)
def test_building_again_after_a_moment_reads_no_file_of_the_vault(vault, tab, clock, account):
    page = tab(account)
    settled(page)
    server = page.server
    clock.passes(days=1)
    view, look, built, read = server.view_of(account), server.documents.look(), server.documents.built, server.documents.vault.files_read
    found = opened(lambda: [server.ask(topic, view, look) for topic in page.topics()], vault)
    shown = vault / PROJECT[account]  # the reader opens the one note it shows
    assert server.documents.built == built + len(TOPICS) and server.documents.vault.files_read == read
    assert [path for how, path in found if how == "read" and not path.is_relative_to(vault / ".erudition") and path != shown] == []


# --- a visit ------------------------------------------------------------------------------------


def news(document: dict) -> set[str]:
    return {line["what"] for day in document["activity"]["days"] for project in day["projects"] for line in project["lines"] if line["new"]}


@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_visit_is_recorded_though_home_was_kept_and_comes_with_the_next_tag(vault, tab, clock, account):
    page = tab(account)
    store = vault / ".erudition" / ("ui-seen.json" if account == "personal" else "ui-seen-acme.json")

    def visit() -> tuple[str | None, set[str]]:
        status, tag, document = page.get("/api/home")
        assert status == 200 and tag == page.tags("home")["home"]
        return tag, news(document)

    assert visit()[1] == set()
    today(vault, "Log", "- [[Bakery]] Sold out (manual)")
    clock.passes(minutes=40)
    second, new = visit()
    assert new == {"Sold out"}
    settled(page)
    built, recorded = page.server.documents.built, store.read_text(encoding="utf-8")
    clock.passes(minutes=1)
    assert visit() == (second, new)
    assert page.server.documents.built == built and store.read_text(encoding="utf-8") != recorded
    clock.passes(minutes=40)
    assert page.load("home")[1] == second and news(page.load("home")[2]) == new
    third, new = visit()
    assert new == set() and third != second


# --- whose document it is -----------------------------------------------------------------------


def test_what_an_account_may_not_have_is_answered_as_what_isnt_there(vault, tab, clock):
    """A thread bound to nobody has a transcript in neither account's folder."""
    stray = page_world.Transcript("66666666-2222-4333-8444-555555555555", vault.parent / "code/Garden")
    stray.prompt("Whose is this?")
    threadpage.bind(vault, "thread-nobodys", str(stray.save(vault.parent / "elsewhere")))
    for account, anothers in (("acme", "thread-garden"), ("personal", None)):
        page = tab(account)
        threads = [name for name in (anothers, "thread-nobodys", "thread-none") if name]
        topics = [f"{kind}:{name}" for kind in ("thread", "settings") for name in threads]
        topics += ["project:01-Projects/Nowhere.md", "project:../outside.md", *([f"project:{GARDEN}"] if anothers else [])]
        assert set(page.tags(*topics[:8]).values()) | set(page.tags(*topics[8:]).values()) == {""}
        answers = [page.load(f"thread:{name}") for name in threads]
        assert {tag for _, tag, _ in answers} == {""}
        assert len({json.dumps({**document, "thread": None, "generated_at": None}, sort_keys=True) for _, _, document in answers}) == 1
    assert tab().tags("settings:thread-bakery") == {"settings:thread-bakery": ""}


def said_by(page: Tab, topic: str) -> str:
    """The document as the page gets it, without the moment it was sent."""
    status, tag, document = page.load(topic)
    return json.dumps([status, tag, {name: value for name, value in document.items() if name != "generated_at"}], sort_keys=True)


def test_two_accounts_that_ask_one_server_each_get_what_a_server_of_their_own_says(vault, tab, clock):
    """They share a look at the files, as open pages do (`look_every`): the
    accounts ask in turn, either one first, and at the same moment. Nothing
    changes, so no tag moves, and each document is what a server that starts
    now builds for that account alone."""
    first = tab("personal", look_every=1)
    tabs = [first, first.beside("acme")]
    alone = {page.account: {topic: said_by(tab(page.account), topic) for topic in page.topics()} for page in tabs}
    settled(first)
    tags = {page.account: page.tags(*page.topics()) for page in tabs}
    for order in (tabs, tabs[::-1], tabs, tabs[::-1]):
        time.sleep(1.01)
        assert {page.account: page.tags(*page.topics()) for page in order} == tags
    time.sleep(1.01)
    asked = together(lambda n: (tabs[n % 2].account, tabs[n % 2].tags(*tabs[n % 2].topics())), 8)
    assert [told for account, told in asked if told != tags[account]] == []

    def loads(n: int) -> list[str]:
        page = tabs[n % 2]
        return [f"{page.account}: {topic}" for topic in page.topics() * 4 if said_by(page, topic) != alone[page.account][topic]]

    assert together(loads, 8) == [[]] * 8


BREAD = "Flour, water, salt and a night of rest. The dough is folded three times in the first hour and baked in a closed pot at noon."
"""In more than one memory it is among those to tidy."""


@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_load_that_follows_a_question_finds_the_world_as_the_question_did(vault, tab, clock, account):
    """Every open tab loads what changed at the same moment, while threads go
    on writing: with a look at the disk for each load, each tab had the
    document built again. What a person asks for is from now."""
    home_folder = Path.home() / (".claude" if account == "personal" else ".claude-acme")
    for n, topic in enumerate(topic for topic in tab(account).topics() if not topic.startswith("settings:")):
        page = tab(account, look_every=3600, look_lively=3600)
        told, built = page.tags(topic)[topic], page.server.documents.built
        asked = json.loads(json.dumps(ASKED).replace("toolu_q1", f"toolu_{n}").replace("tomatoes", f"crop {n}"))
        append(vault, THREAD[account], asked, {"type": "custom-title", "customTitle": f"Crop {n}"})
        replaced(vault / PROJECT[account], "## Objectives\n", f"## Objectives\n- [ ] Written after question {n}\n")
        ui_world.write(home_folder, f"projects/-code-new/memory/after-{n}.md", f"# Bread {n}\n\n{BREAD}\n")
        threadpage.save_settings(vault, account, {"idle_hours": n + 1})
        installed(vault, done=[{"key": "published", "seconds": n}])
        assert (page.load(topic, follows=True)[1], page.server.documents.built) == (told, built), topic
        now = page.load(topic)[1]
        assert now != told and page.load(topic, follows=True)[1] == now, topic


@pytest.mark.parametrize("account", ACCOUNTS)
def test_what_a_question_built_after_home_is_compared_with_the_disk_once(vault, tab, clock, account):
    """Home takes a while, and by then the question's look is old: the first
    load of another document makes sure of it for those of the other tabs."""
    page, topic = tab(account, look_every=3600, look_lively=3600), f"thread:{THREAD[account]}"
    told = page.tags("home", topic)[topic]
    time.sleep(0.05)  # Windows' clock moves in steps of 15.6 ms (Python 3.11 and 3.12)
    assert page.load(topic, follows=True)[1] == told
    built = page.server.documents.built
    append(vault, THREAD[account], ASKED)
    assert (page.load(topic, follows=True)[1], page.server.documents.built) == (told, built)
    assert told != page.load(topic)[1]


@pytest.mark.parametrize("account", ACCOUNTS)
def test_what_a_visit_built_is_compared_with_the_disk_by_the_load_that_follows(vault, tab, clock, account):
    """A visit builds Home twice on one look, the second time with the visit in it."""
    page = tab(account, look_every=3600, look_lively=3600)
    visited = page.get("/api/home")[1]
    append(vault, THREAD[account], ASKED)
    assert page.load("home", follows=True)[1] not in (None, visited)


@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_load_that_follows_late_finds_the_world_of_its_own_moment(vault, tab, clock, account):
    page = tab(account, look_every=3600, look_lively=0.05)
    topic = f"thread:{THREAD[account]}"
    told = page.tags(topic)[topic]
    append(vault, THREAD[account], ASKED)
    time.sleep(0.12)
    assert page.load(topic, follows=True)[1] not in (None, told)


def test_a_file_a_question_couldnt_open_is_read_by_the_load_that_follows(vault, tab, clock, monkeypatch):
    held, page = Held(monkeypatch), tab(look_every=3600, look_lively=3600)
    held.paths = {threadpage._file(vault, "thread-bakery", ".json"): 0}
    page.tags("active")
    held.paths = {}
    assert {row["thread"] for row in page.load("active", follows=True)[2]["threads"]} == {"thread-garden", "thread-bakery"}


def test_a_document_that_couldnt_be_built_for_a_question_is_built_for_the_load_that_follows(vault, tab, clock, monkeypatch):
    page, real = tab(look_every=3600, look_lively=3600), threadpage.Threads.active
    with monkeypatch.context() as patched:
        patched.setattr(threadpage.Threads, "active", lambda *args, **kwargs: 1 / 0)
        assert page.tags("active")["active"]
    assert threadpage.Threads.active is real and page.load("active", follows=True)[0] == 200


def a_link_to_a_personal_session(vault: Path) -> Callable[[], None]:
    """What puts it where acme's transcript lies. The link is made here, as
    `link` skips the test where the account may not make one, and a skip in the
    server's thread is a crash."""
    session = page_world.Transcript(page_world.BAKERY, vault.parent / "code/Garden")
    session.prompt("Who comes?")
    session.title("The surprise party")
    private = session.save(personal_config_dir())
    own = Path.home() / ".claude-acme/projects/-code" / private.name
    ready = own.with_name("ready")
    ui_world.link(ready, private)

    def swap() -> None:
        own.rename(own.with_name("aside"))
        ready.rename(own)

    return swap


def test_a_transcript_that_moves_while_home_is_built_is_shown_from_where_it_lies(vault, tab, clock, monkeypatch):
    """The list of threads is built after Home, on the same look."""
    page, real = tab("acme", look_every=3600, look_lively=3600), home.build
    swap = a_link_to_a_personal_session(vault)
    page.tags("home", "active")
    append(vault, "thread-bakery", ASKED)
    with monkeypatch.context() as patched:
        def build(*args, **kwargs):
            built = real(*args, **kwargs)
            swap()
            return built

        patched.setattr(home, "build", build)
        page.server.documents._look = None
        page.tags("home", "active")
    said = page.load("active", follows=True)[2]
    assert "surprise" not in json.dumps(said) and said["threads"] == []


@pytest.mark.parametrize("fails", [False, True], ids=["a file can't be opened", "they can't be built"])
def test_two_documents_that_cant_be_read_dont_make_each_other_old(vault, tab, clock, monkeypatch, fails):
    """Each build takes a look of its own, and with every open tab that asked
    there were more of them. A question tries again after a second."""
    page = tab(look_every=3600)
    page.tags("home", "active")
    time.sleep(0.1)  # what the build wrote itself counts as new until then
    held = Held(monkeypatch)
    if fails:
        monkeypatch.setattr(threadpage.Threads, "active", lambda *args, **kwargs: 1 / 0)
        monkeypatch.setattr(home, "build", lambda *args, **kwargs: 1 / 0)
    binding = threadpage._file(vault, "thread-bakery", ".json")
    os.utime(binding, ns=(binding.stat().st_atime_ns, time.time_ns() - 60 * 10**9))
    held.paths = {binding: 0}
    page.server.documents.look()
    page.tags("home", "active")
    built, tried = page.server.documents.built, time.monotonic()
    with monkeypatch.context() as patched:
        patched.setattr(changes, "READ_AGAIN", 3600)  # a slow machine takes more than its second here
        for _ in range(10):
            page.tags("home", "active")
    assert page.server.documents.built == built
    held.paths = {}
    time.sleep(max(tried + 1.1 - time.monotonic(), 0))
    page.tags("home", "active")
    assert page.server.documents.built > built


@pytest.mark.parametrize("fails", [False, True], ids=["a file can't be opened", "it can't be built"])
def test_what_is_built_again_and_again_without_a_change_doesnt_make_the_server_look_more_often(vault, tab, clock, monkeypatch, fails):
    held, page = Held(monkeypatch), tab(look_every=3600, look_lively=0, lively=0.3)
    page.tags("home", "active")
    append(vault, "thread-bakery", ASKED)
    if fails:
        monkeypatch.setattr(threadpage.Threads, "active", lambda *args, **kwargs: 1 / 0)
    else:
        binding = threadpage._file(vault, "thread-bakery", ".json")
        os.utime(binding, ns=(binding.stat().st_atime_ns, binding.stat().st_mtime_ns + 1_500_000_000))
        held.paths = {binding: 0}
    until = time.monotonic() + 30
    page.tags("active")
    while time.monotonic() - page.server.documents.changed_at <= 0.3:
        assert time.monotonic() < until, "each time it is built it counts as changed"
        time.sleep(0.02)
        page.tags("active")
    built = page.server.documents.built
    page.tags("active")
    assert page.server.documents.built == built


@pytest.mark.parametrize("asks_again", [False, True], ids=["loaded at once", "asked about first"])
def test_a_transcript_is_shown_only_from_where_it_lies_at_that_moment(vault, tab, clock, asks_again):
    """acme's thread wrote, Home was asked about, and then its transcript
    becomes a link to a session of the personal account. The look that Home
    took goes on to serve what follows."""
    page = tab("acme", look_every=3600, look_lively=3600)
    swap = a_link_to_a_personal_session(vault)
    page.tags("home", "active")
    append(vault, "thread-bakery", ASKED)
    page.server.documents.look()
    page.tags("home")
    swap()
    if asks_again:
        page.tags("active")
    said = page.load("active", follows=True)[2]
    assert "surprise" not in json.dumps(said) and said["threads"] == []


@pytest.mark.parametrize("lively", [True, False], ids=["while things change", "when nothing does"])
def test_what_changed_is_told_to_every_tab_within_a_second_and_a_question(vault, tab, clock, lively):
    """With the limits of a real server: 0.3 s after a change while others
    are going on, so that a new thread's card isn't late, and a second after
    it on a quiet machine, where looking costs more than it brings."""
    limits = ui.Limits()
    page = tab(look_every=limits.look_every, look_lively=limits.look_lively, lively=limits.lively if lively else 0)
    topic = "thread:thread-garden"
    page.tags("home", "active")
    before = page.tags(topic)[topic]
    append(vault, "thread-garden", ASKED)
    time.sleep(0.4)
    assert (page.tags(topic)[topic] != before) is lively
    time.sleep(0.7)
    assert page.tags(topic)[topic] != before


def test_only_the_thread_that_started_is_looked_up_when_one_does(vault, tab, clock, tmp_path, monkeypatch):
    """Where a thread's transcript really lies takes the disk dozens of
    questions, and a vault has every thread of the last 60 days. The two
    watches over T3 Code look them up at their own pace, in threads of their own."""
    plant_threads(vault, tmp_path, 6)
    page, real, looked_up = tab(), threadpage._bound, list[str]()
    page.tags("home", "active")

    def bound(record, *rest):
        if not threading.current_thread().name.startswith("t3 "):
            looked_up.append(record["thread"])
        return real(record, *rest)

    monkeypatch.setattr(threadpage, "_bound", bound)
    started, = plant_threads(vault, tmp_path, 1, first=6)
    page.tags("home", "active")
    assert set(looked_up) == {started}
    assert started in [row["thread"] for row in page.load("active")[2]["threads"]]


class Held:
    """Files that another program has open for itself, so that nobody can
    open them, as on Windows: a `PermissionError` from `io.open`, which
    every reader of a whole file comes to. Their times don't change.
    `paths` says how often each can still be opened before that. Whoever
    waits for one (`dailynote._retrying`) has waited its whole time at once."""

    def __init__(self, monkeypatch):
        self.paths: dict[Path, int] = {}
        waited, real = [0.0], time.monotonic
        monkeypatch.setattr(dailynote, "time", types.SimpleNamespace(
            monotonic=lambda: real() + waited[0], sleep=lambda seconds: waited.append(waited.pop() + 60)))
        for module in (io, builtins):
            monkeypatch.setattr(module, "open", self._opener(module.open))

    def _opener(self, real: Callable[..., object]) -> Callable[..., object]:
        def opens(file, *args, **kwargs):
            if isinstance(file, str | os.PathLike) and Path(file) in self.paths:
                self.paths[Path(file)] -= 1
                if self.paths[Path(file)] < 0:
                    raise PermissionError(13, "in use", str(file))
            return real(file, *args, **kwargs)

        return opens


@pytest.fixture
def lived_in(vault) -> Path:
    """`vault` after some days of use: each file a page keeps holds something."""
    for account, folder in (("personal", ".claude"), ("acme", ".claude-acme")):
        threadpage.save_settings(vault, account, {"today_lines": 20, "near_limit": 60})
        threadpage.count(vault, account, "open", dt.datetime.now().date())
        home.MarkStore(vault, account).mark(dt.datetime.now().astimezone() - dt.timedelta(days=2), dt.datetime.now().astimezone())
        home.SeenStore(vault, account).visit({"an-old-line": "2026-03-01"}, dt.datetime.now().astimezone() - dt.timedelta(hours=5))
        home.SeenStore(vault, account).visit({"an-old-line": "2026-03-01"}, dt.datetime.now().astimezone())
        off_in_a_terminal(folder)
    threadpage.Threads(ui_world.config()).change_setting("thread-garden", "server", "my__tracker", "off", None)
    ui_world.write(vault, f"{themes.FOLDER}/Oven.json", '{"accent": "#b34700"}')
    recipe(".claude-acme/projects/-code-shop")
    deleted(vault, "Recipe")
    synced(vault)
    installed(vault, by=update_world.NOW).pins(update_world.NOW)
    for path in vault.parent.rglob("*"):
        if path.is_file() and ".git" not in path.parts and time.time() - path.stat().st_mtime < 60:
            os.utime(path, (time.time() - 60,) * 2)
    return vault


@pytest.mark.parametrize("account", ACCOUNTS)
@pytest.mark.parametrize("kind", list(TOPICS))
def test_a_file_nobody_could_open_during_a_build_is_read_at_the_next_question(lived_in, tab, clock, monkeypatch, account, kind):
    """Each file the builder opens, held by another program from the start of
    the first build or once it was opened, and later once more while it had
    changed: the question after it gets what a new server says."""
    held, page = Held(monkeypatch), tab(account)
    server, topic = page.server, page.topics()[TOPICS[kind]]
    view = server.view_of(account)

    def forgets() -> None:
        """As a server that was just started."""
        server.documents = changes.Documents(server.config.vault_path, server.config.manifest_path)
        server.threads = threadpage.Threads(server.config)

    def asked() -> dict[str, str]:
        return page.get("/api/changes", {"page": "tab-1", "thread": None, "have": {topic: ""}})[2].get("tags", {})

    read = {path for how, path in opened(lambda: server.ask(topic, view), lived_in.parent) if how == "read" and path.is_file()}
    assert len(read) > 3
    tag, wrong = page.tags(topic), []
    for path, opened_before in itertools.product(sorted(read), (1, 0)):
        forgets()
        held.paths = {path: opened_before}
        asked()
        held.paths = {}
        if asked() != tag:
            wrong.append(f"{path.relative_to(lived_in.parent).as_posix()}, opened {opened_before} times")
        if opened_before:
            continue
        os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 1_500_000_000))
        held.paths = {path: 0}
        asked()
        held.paths = {}
        said = asked()
        forgets()
        tag = page.tags(topic)
        if said != tag:
            wrong.append(f"{path.relative_to(lived_in.parent).as_posix()}, changed")
    assert wrong == []


def as_a_new_server(page: Tab, new: Callable[[str], Tab], *more: str) -> None:
    """What `page` is told now, by its tags and by its documents, is what a
    server that starts now says."""
    topics, other = [*page.topics(), *more], new(page.account)
    assert page.tags(*topics) == other.tags(*topics)
    assert [said_by(page, topic) for topic in topics] == [said_by(other, topic) for topic in topics]


@pytest.mark.parametrize("moved", ["the file", "its folder"])
@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_transcript_that_comes_to_lie_in_another_accounts_folder_is_that_accounts(vault, tab, clock, account, moved):
    """acme's transcript, or the folder it is in, becomes a link to a session
    of the personal account, which goes on; then it is put back."""
    page = tab(account)
    settled(page)
    session = page_world.Transcript(page_world.BAKERY, vault.parent / "code/Garden")
    session.prompt("Who comes?")
    session.title("The surprise party")
    session.tool("Read", {"file_path": "guests.md"}, "z" * 200, 61_000)
    private = session.save(personal_config_dir())
    own = Path.home() / ".claude-acme/projects/-code" / private.name
    place, target = (own, private) if moved == "the file" else (own.parent, private.parent)
    aside = place.rename(place.with_name("aside"))
    ui_world.link(place, target)
    as_a_new_server(page, tab)
    session.title("The surprise party, on Friday")
    session.save(personal_config_dir())
    as_a_new_server(page, tab)
    told = json.dumps([page.load(topic)[2] for topic in page.topics()])
    assert ("The surprise party" in told) is (account == "personal")
    place.unlink()
    aside.rename(place)
    as_a_new_server(page, tab)
    assert account == "personal" or "Order form" in json.dumps(page.load("active")[2])


def test_a_folder_that_was_moved_away_and_linked_back_is_judged_where_it_lies(vault, tab, clock):
    """Its files keep their stamps, and what is behind a link is no memory
    of the project."""
    page = tab()
    settled(page)
    for folder in (Path.home() / ".claude/projects/-code-garden/memory", vault.parent / "code/Shop-Site/specs"):
        folder.rename(vault.parent / f"moved-{folder.name}")
        ui_world.link(folder, vault.parent / f"moved-{folder.name}")
        as_a_new_server(page, tab)
    assert "Garden tools" not in json.dumps(page.get("/api/memories", {})[2])


def relinked(place: Path, target: Path) -> None:
    """`place`, a link or a folder, now leads to `target`; what was there is
    left beside it."""
    place.rename(next(aside for n in itertools.count(1) if not (aside := place.with_name(f"{place.name}-{n}")).exists()))
    ui_world.link(place, target)


def test_a_session_that_comes_to_lie_in_two_accounts_folders_is_nobodys_but_the_personal_ones(vault, tab, clock):
    """The personal account's folder of sessions becomes a link to acme's."""
    page = tab("acme")
    assert settled(page)[f"thread:{THREAD['acme']}"]
    relinked(personal_config_dir() / "projects", Path.home() / ".claude-acme/projects")
    as_a_new_server(page, tab)
    assert page.tags(*page.topics())[f"thread:{THREAD['acme']}"] == ""


def test_a_repo_behind_a_link_that_comes_to_lead_elsewhere_shows_the_other_ones_board(vault, tab, clock):
    repo = vault.parent / "code/Shop-Site"
    ui_world.write(vault.parent / "other", "specs/board.md", "# Board\n")
    relinked(repo, repo.with_name("Shop-Site-1"))
    page = tab()
    before = settled(page)
    relinked(repo, vault.parent / "other")
    as_a_new_server(page, tab)
    assert page.tags("home")["home"] != before["home"]


def test_a_note_behind_a_link_that_comes_to_lead_to_a_hidden_folder_is_named_no_more(vault, tab, clock):
    """A large step of acme's thread read it through a link in its own
    project."""
    link = vault / "01-Projects/Bakery/current"
    for folder in ("01-Projects/Bakery/old", "01-Projects/Cellar"):
        ui_world.write(vault, f"{folder}/Prices.md", "# Prices\n")
    ui_world.link(link, vault / "01-Projects/Bakery/old")
    log = page_world.Transcript(page_world.BAKERY, vault.parent / "code/Shop-Site")
    log.prompt("Look at the list")
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Bakery/current/Prices.md"}, "x" * 100_000, 10_000)
    log.tool("Bash", {"command": "ls"}, "ok", 60_000)
    log.save(Path.home() / ".claude-acme")
    page = tab("acme")
    settled(page)
    assert "Prices.md" in json.dumps(page.load("active")[2])
    relinked(link, vault / "01-Projects/Cellar")
    as_a_new_server(page, tab)
    assert "Prices.md" not in json.dumps([page.load(topic)[2] for topic in page.topics()])


def approve(vault: Path, old: str, new: str) -> None:
    replaced(vault / "System/machines.toml", old, new)
    ui_world.write_lock(vault, load_manifest(vault).access)


GRANT = 'grants = [{ zone = "professional/acme", allow = ["read", "write", "log"] }, { zone = "shared/recipes", allow = ["read"] }]'


def test_a_thread_is_its_accounts_by_the_name_the_account_has_now(vault, tab, clock, monkeypatch):
    """What the personal page keeps of a thread is kept by that name too."""
    page, real, names = tab(), threadpage.Threads._row, dict[str, str]()
    monkeypatch.setattr(threadpage.Threads, "_row", lambda self, bound, *rest: names.update({bound.thread: bound.account}) or real(self, bound, *rest))
    page.tags("active")
    assert names["thread-bakery"] == "acme"
    approve(vault, "[accounts.acme]", "[accounts.bakers]")
    page.tags("active")
    assert names["thread-bakery"] == "bakers"


def test_an_account_that_lost_its_access_is_told_no_at_its_next_question(vault, tab, clock):
    page = tab("acme")
    page.tags(*page.topics())
    approve(vault, f'[accounts.acme]\nconfig_dir = "~/.claude-acme"\n{GRANT}\n', "")
    status, tag, answer = page.get("/api/changes", {"page": "tab-1", "thread": None, "have": {"home": ""}})
    assert (status, tag, answer.get("reason")) == (403, None, "access"), answer


def test_a_grant_taken_away_is_gone_from_the_kept_documents(vault, tab, clock):
    """At the next question, however lately the server looked at the files."""
    page = tab("acme", look_every=3600)
    before = page.tags(*page.topics())
    assert "Holiday menu" in json.dumps(page.load("home")[2])
    approve(vault, GRANT, 'grants = [{ zone = "shared/recipes", allow = ["read"] }]')
    after = page.tags(*page.topics())
    assert after[f"project:{BAKERY}"] == "" and after["home"] != before["home"]
    assert "Holiday menu" not in json.dumps(page.load("home")[2])


def test_a_note_and_objectives_an_account_may_no_longer_read_are_gone_at_its_next_question(vault, tab, clock):
    """However lately the server looked. The personal tab keeps its own."""
    page = tab(look_every=3600)
    acmes, topics = page.beside("acme"), (f"note:{BAKERY}", "objectives")
    mine = page.tags(*topics)
    before = acmes.tags(*topics)
    assert "Holiday menu" in json.dumps([acmes.load(topic)[2] for topic in topics])
    approve(vault, GRANT, 'grants = [{ zone = "shared/recipes", allow = ["read"] }]')
    after = acmes.tags(*topics)
    assert after[f"note:{BAKERY}"] == "" and after["objectives"] not in ("", before["objectives"])
    status, tag, said = acmes.load(f"note:{BAKERY}")
    assert (status, tag) == (404, None) and "Holiday menu" not in json.dumps(said)
    assert [one["name"] for one in acmes.load("objectives")[2]["projects"]] == ["Garden"]
    assert page.tags(*topics) == mine


def test_an_account_hears_that_its_rights_changed_and_nothing_of_the_others(vault, tab, clock):
    """The page takes away what it shows when that word is another one. Of
    another server it is always: made of a guess, it can't be compared."""
    page, other = tab(), tab()
    page.server.salt, other.server.salt = page.own_salt, other.own_salt
    acmes = page.beside("acme")
    approved(vault)

    def said(whose: Tab) -> str | None:
        """The word that a tab which nobody uses gets each second is the same one."""
        pinged = whose.get("/api/ping", {"page": "tab-1", "thread": None})[2]
        word = whose.get("/api/changes", {"page": "tab-1", "thread": None, "have": {}})[2].get("rights")
        assert pinged == {"ok": True, **({"rights": word} if word else {})}
        return word

    zone = '[zones."professional/{0}"]\nnotes = ["{1}"]\n\n[zones."professional/acme"]'
    told = [said(acmes)]
    assert re.fullmatch("[0-9a-f]{32}", told[0] or "") and said(acmes) == told[0] and said(page) is None
    assert said(other.beside("acme")) != told[0]
    approve(vault, '[zones."professional/acme"]', zone.format("baker", "03-Areas/Garage"))
    approve(vault, "[accounts.acme]", '[accounts.baker]\nconfig_dir = "~/.claude-baker"\ngrants = [{ zone = "professional/baker", allow = ["read"] }]\n\n[accounts.acme]')
    approve(vault, "[hosts.attic]", '[hosts.attic]\naccount_config_dir.acme = "~/.claude-attic"')
    assert said(acmes) == told[0]
    for old, new in (('"write", "log"] }', '"write"] }'), (', { zone = "shared/recipes", allow = ["read"] }', ""),
                     ('"01-Projects/Bakery"]', '"01-Projects/Bakery", "01-Projects/Shop"]'), ("[accounts.acme]", '[accounts.acme]\ndeny = ["01-Projects/Bakery/Prices"]'),
                     ("[hosts.my-laptop]", '[hosts.my-laptop]\naccount_config_dir.acme = "~/.claude-baking"'), ("claude-acme", "claude-acme-2")):
        approve(vault, old, new)
        assert said(acmes) not in told, new
        told.append(said(acmes))


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_a_ping_looks_at_no_note_and_builds_nothing(vault, tab, clock, account):
    """Whatever changed meanwhile: a tab that nobody uses sends one each second."""
    page = tab(account)
    before = page.tags("home")
    counted = page.server.stats()
    for n in range(20):
        today(vault, "Log", f"- [[Bakery]] Loaf {n} (manual)")
        clock.passes(seconds=1)
        assert page.get("/api/ping", {"page": "tab-1", "thread": None})[0] == 200
    assert {name: number - counted[name] for name, number in page.server.stats().items() if number != counted[name] and name != "bytes sent"} == {"pings": 20}
    assert page.tags("home") != before


def test_the_list_of_all_objectives_offers_a_change_only_where_the_account_may_write(vault, tab, clock):
    page = tab()
    approved(vault)
    offered = {whose: {one["name"]: one["writable"] for one in who.load("objectives")[2]["projects"]}
               for whose, who in (("personal", page), ("acme", page.beside("acme")))}
    assert offered == {"personal": {"Bakery": True, "Garden": True}, "acme": {"Bakery": True, "Garden": False}}


def test_memories_of_a_folder_an_account_no_longer_has_are_gone_at_its_next_question(vault, tab, clock):
    recipe(".claude-acme/projects/-code-new")
    recipe(".claude-acme/projects/-code-shop-site")
    page = tab("acme", look_every=3600)
    until = time.monotonic() + 30
    while page.load("memory-tidy")[2]["state"] != "ready":
        assert time.monotonic() < until
        time.sleep(0.02)
    before, [group] = page.tags("memories", "memory-tidy"), page.load("memory-tidy")[2]["same"]
    assert set(group) <= {one["id"] for one in page.load("memories")[2]["memories"]}
    approve(vault, 'config_dir = "~/.claude-acme"', 'config_dir = "~/.claude-baker"')
    after = page.tags("memories", "memory-tidy")
    assert not {topic for topic in after if after[topic] in ("", before[topic])}
    listed = page.load("memories")[2]
    assert not set(group) & {one["id"] for one in [*listed["memories"], *listed["trash"]]}
    assert page.load("memory-tidy")[2]["same"] == []


def test_an_inbox_an_account_may_no_longer_write_is_gone_at_its_next_question(vault, tab, clock):
    """However lately the server looked: what a viewer may do is kept with
    the access it was judged by."""
    approve(vault, 'notes = ["01-Projects/Bakery"]', 'notes = ["01-Projects/Bakery", "00-Inbox/acme"]')
    page = tab("acme", look_every=3600)
    assert page.load("home")[2]["rail"]["capture"] is True
    page.tags("home")
    approve(vault, '"professional/acme", allow = ["read", "write", "log"]', '"professional/acme", allow = ["read", "log"]')
    told = page.tags("home")
    assert page.load("home")[2]["rail"]["capture"] is False
    assert told == page.tags("home") == tab("acme").tags("home")


def test_a_note_an_account_may_no_longer_read_is_gone_from_the_thread_it_keeps(vault, tab, clock):
    """Its thread's largest steps are named by the notes they read, and only
    the account's access changes."""
    approved(vault)
    log = page_world.Transcript(page_world.BAKERY, vault.parent / "code/Shop-Site")
    log.prompt("Look at the beds")
    log.tool("mcp__my-notes__read_note", {"path": GARDEN}, "x" * 100_000, 10_000)
    log.tool("Bash", {"command": "ls"}, "ok", 60_000)
    log.save(Path.home() / ".claude-acme")
    page = tab("acme")
    before = settled(page)["active"]
    assert "Garden.md" in json.dumps(page.load("active")[2])
    approve(vault, GRANT, 'grants = [{ zone = "professional/acme", allow = ["read", "write", "log"] }]')
    tag, said = page.load("active")[1:]
    assert tag != before and [row["thread"] for row in said["threads"]] == ["thread-bakery"]
    assert "Garden.md" not in json.dumps(said)


@pytest.mark.parametrize("place", ["a folder behind a link", "a dot folder"])
def test_a_project_of_the_same_name_in_another_zone_hides_both_wherever_it_lies(vault, tab, clock, place):
    """The Log names a project by its name alone, so with another Bakery the
    account may log to neither, and reads none of the lines: its project's
    activity is what the note itself says."""
    page = tab("acme")
    settled(page)
    assert "Fixed the order form" in json.dumps(page.load("home")[2]["activity"])
    folder = vault / "01-Projects/.old" if place == "a dot folder" else vault.parent / "old"
    ui_world.write(folder, "Bakery/Bakery.md", "---\ntype: project\n---\n\n# The other one\n")
    if place != "a dot folder":
        ui_world.link(vault / "01-Projects/old", folder)
    assert page.server.view_of("acme").projects() == []
    said = page.load("home")[2]
    assert said["activity"]["days"] == [] and "holiday menu" not in json.dumps(said["waiting"])
    activity = page.load(f"project:{BAKERY}")[2]["activity"]["items"]
    assert [item["kind"] for item in activity] == ["tick", "decision", "decision"]


# --- many askers --------------------------------------------------------------------------------


def together(ask: Callable[[int], object], times: int) -> list:
    """What `ask` gave each of `times` threads that asked at once, by number."""
    gate, answers = threading.Barrier(times), []

    def one(n: int) -> None:
        gate.wait()
        answers.append(ask(n))

    threads = [threading.Thread(target=one, args=(n,)) for n in range(times)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert len(answers) == times
    return answers


@pytest.mark.parametrize("account", ACCOUNTS)
def test_ten_tabs_share_one_build_while_a_note_changes(vault, tab, clock, account):
    """A build for each look at the vault, however many ask, and a look serves a second."""
    page, note = tab(account, look_every=1, look_lively=1), vault / BAKERY
    text, begun, stop = note.read_text(encoding="utf-8"), threading.Event(), threading.Event()

    def writes() -> None:
        for n in range(1_000_000):
            dailynote.write_atomic(vault, note, text.replace("Prices come next.", f"Round {n}."))
            begun.set()
            if stop.wait(0.001):
                return

    writer = threading.Thread(target=writes)
    writer.start()
    try:
        assert begun.wait(60)
        project = f"project:{BAKERY}"
        began = time.monotonic()
        asked = together(lambda n: page.tags(project)[project], 10)
        looks = 1 + int(time.monotonic() - began)
        assert 1 <= len(set(asked)) <= page.server.documents.built <= looks
        loaded = together(lambda n: page.load(project), 10)
        assert {status for status, _, _ in loaded} == {200}
        assert all("Round " in json.dumps(document["state"]) for _, _, document in loaded)
    finally:
        stop.set()
        writer.join(60)
    dailynote.write_atomic(vault, note, text.replace("Prices come next.", "The last round."))
    _, tag, document = page.load(project)
    assert "The last round." in json.dumps(document["state"]) and page.tags(project) == {project: tag}


# --- when something goes wrong ------------------------------------------------------------------


@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_document_that_cant_be_built_doesnt_stop_the_question(vault, tab, clock, monkeypatch, account):
    """An error's text can name what an account may not see: its tag is the
    same whatever went wrong."""
    page, why = tab(account), ["the garden's list is broken"]
    before = page.tags(*page.topics())

    def broken(self, *args, **kwargs):
        raise RuntimeError(why[-1])

    monkeypatch.setattr(threadpage.Threads, "active", broken)
    ui_world.write(vault, "01-Projects/Bakery/Prices.md", "# Prices\n")
    tags = page.tags(*page.topics())
    assert tags["active"] not in ("", before["active"]) and tags[f"thread:{THREAD[account]}"] == before[f"thread:{THREAD[account]}"]
    assert page.tags("active")["active"] == tags["active"]
    status, tag, answer = page.load("active")
    assert (status, tag) == (500, tags["active"]) and (account == "personal" or "garden" not in json.dumps(answer))
    why.append("the garden's list is broken in another way")
    assert (page.tags("active")["active"] == tags["active"]) is (account == "acme")


@pytest.mark.parametrize("account", ACCOUNTS)
@pytest.mark.parametrize("kind", list(TOPICS))
def test_a_load_that_fails_comes_with_the_tag_of_the_question(vault, tab, clock, monkeypatch, account, kind):
    """The page then knows it has what there is, and asks for it again only
    when the tag moves. A wait for another program's lock that took too long
    says so."""
    page, why = tab(account), [RuntimeError("the garden's list is broken"), TimeoutError("the garden's lock is held")]
    topic = page.topics()[TOPICS[kind]]
    whole = page.tags(topic)

    def broken(self, *args, **kwargs):
        raise why[0]

    with monkeypatch.context() as patched:
        patched.setattr(ui.Server, BUILDERS[kind], broken)
        for status, said in ((500, "wrong" if account == "acme" else "the garden's list is broken"), (503, "Another program is writing")):
            page.server.documents.look()
            clock.passes(days=1)
            tag = page.tags(topic)[topic]
            assert tag not in ("", whole[topic])
            loaded = page.load(topic)
            assert loaded[:2] == (status, tag) and said in loaded[2]["error"] and (account == "personal" or "garden" not in json.dumps(loaded[2]))
            why.pop(0)
    assert page.load(topic)[0] == 200


def test_those_who_wait_for_a_build_that_fails_get_its_failure(vault, tab, clock, monkeypatch):
    """Eight ask at once, then twice more: at the same look nothing is tried
    again, and at the next one it is (`READ_AGAIN` after it, which isn't the
    subject here)."""
    monkeypatch.setattr(changes, "READ_AGAIN", 0)
    page, tried, slow = tab(look_every=3600), [], 0.3

    def broken(self, *args, **kwargs):
        tried.append(1)
        time.sleep(slow)
        raise RuntimeError(f"broken, try {len(tried)}")

    monkeypatch.setattr(ui.Server, "_active", broken)
    page.server.documents.look()
    loaded = together(lambda n: page.tags("active")["active"] if n % 2 else page.load("active")[:2], 8)
    assert len(tried) <= 2 and len({told if isinstance(told, str) else told[1] for told in loaded}) <= 2
    tried.clear()
    page.server.documents.look()
    first = page.tags("active")
    assert page.tags("active") == first and len(tried) == 1
    page.server.documents.look()
    assert page.tags("active") != first and len(tried) == 2


def test_a_question_goes_by_now_though_the_clock_didnt_move_since_the_last_one(vault, monkeypatch):
    """Windows' clock moves in steps of 15.6 ms (Python 3.11 and 3.12). A
    build that failed is tried again, and a change since the last look seen."""
    monkeypatch.setattr(time, "monotonic", lambda: 5.0)
    documents, broken = changes.Documents(vault), [RuntimeError("the list is broken")]

    def text() -> str:
        def build(sources: changes.Sources) -> dict[str, object]:
            if broken:
                raise broken.pop()
            return {"text": sources.scan.text(BAKERY)}

        return documents.ask("personal", "home", None, build).content["text"]

    with pytest.raises(changes.NotBuilt):
        text()
    assert "price list" in text()
    replaced(vault / BAKERY, "price list", "oven")
    assert "price list" not in text()


def test_a_project_that_isnt_there_is_built_once(vault, tab, clock):
    """Nor is one the account may not read, or a note that is no project."""
    ui_world.write(vault, "01-Projects/Bakery/Prices.md", "---\ntype: note\n---\n\n# Prices\n")
    for account, unseen in (("personal", "01-Projects/Nowhere.md"), ("acme", GARDEN)):
        page = tab(account)
        topics = [f"project:{rel}" for rel in ("01-Projects/Gone/Gone.md", unseen, "01-Projects/Bakery/Prices.md")]
        page.tags(*topics)
        ui_world.let_the_clock_tick()
        assert set(page.tags(*topics).values()) == {""}
        built = page.server.documents.built
        for _ in range(3):
            assert set(page.tags(*topics).values()) == {""}
            assert [page.load(topic)[0] for topic in topics] == [404, 404, 400]
        assert page.server.documents.built == built
        ui_world.write(vault, "01-Projects/Gone/Gone.md", ui_world.project("building", "", "- [ ] Come back\n"))
        assert (page.load(topics[0])[0] == 200) is (account == "personal")
        (vault / "01-Projects/Gone/Gone.md").unlink()


# --- what is kept -------------------------------------------------------------------------------


def test_a_document_nobody_asked_for_is_dropped(vault, monkeypatch):
    """Sixty-four are kept, the longest unasked goes first; and none that
    nobody asked for in ten minutes."""
    documents, real, ahead = changes.Documents(vault), time.monotonic, [0.0]
    monkeypatch.setattr(changes.time, "monotonic", lambda: real() + ahead[0])
    look = documents.look()

    def built(viewer: str, *topics: str) -> int:
        before = documents.built
        for topic in topics:
            documents.ask(viewer, topic, None, lambda sources: {}, look)
        return documents.built - before

    names = [f"thread:{n}" for n in range(64)]
    assert built("personal", *names) == 64 and built("personal", *names) == 0
    assert built("acme", "thread:0") == 1
    assert built("personal", *names[1:]) == 0 and built("personal", names[0]) == 1
    ahead[0] = 599
    assert built("personal", names[0]) == 0
    ahead[0] = 1198
    assert built("personal", names[0], names[1]) == 1


# --- what it costs ------------------------------------------------------------------------------


@pytest.fixture
def a_thousand_notes(vault, tmp_path) -> Path:
    """`vault` with 1,000 more notes, forty of them projects, and eight more
    of the personal account's threads."""
    for n in range(960):
        links = " ".join(f"[[Note {(n * k + 7) % 960}]]" for k in range(1, 6))
        ui_world.write(vault, f"{f'01-Projects/P{n % 40}' if n % 5 == 0 else f'02-Areas/A{n % 60}'}/Note {n}.md",
                       f"---\ntype: note\n---\n\n# Note {n}\n\n{links}\n" + "Some text of the note, a line.\n" * 40)
    for n in range(40):
        ui_world.write(vault, f"01-Projects/P{n}/P{n}.md", ui_world.project("building", "", "### Now\n- [ ] One\n- [ ] Two\n"))
    plant_threads(vault, tmp_path, 8)
    return vault


def spent(work: Callable[[], object]) -> float:
    began = time.process_time()
    work()
    return time.process_time() - began


def usual(times: list[float]) -> float:
    """The mean without the fastest and the slowest fifth: one run can meet a
    collection of all of pytest's garbage, and Windows counts in steps of
    15.6 ms, of which a median is one."""
    aside = len(times) // 5
    return statistics.mean(sorted(times)[aside:-aside])


@pytest.mark.parametrize("account", ACCOUNTS)
def test_home_after_one_notes_change_costs_a_walk_and_little_else(a_thousand_notes, tab, clock, account):
    """It reads that note alone. The time is the next test's."""
    vault, page = a_thousand_notes, tab(account)
    text = (vault / BAKERY).read_text(encoding="utf-8")
    settled(page)
    read = page.server.documents.vault.files_read
    for n in range(10):
        ui_world.write(vault, BAKERY, text.replace("Waiting for the price list", f"Waiting, day {n}"))
        page.load("home")
        assert f"Waiting, day {n}" in json.dumps(page.load("home")[2])
    assert page.server.documents.vault.files_read <= read + 20


@pytest.mark.speed
@pytest.mark.parametrize("account", ACCOUNTS)
def test_home_after_one_notes_change_is_there_in_no_time(a_thousand_notes, tab, clock, within, account):
    """The `usual` one of ten, in processor time: v21's 50 ms, in the
    machine's own pace. On 2026-12-24 a Mac took 16 on a quiet core, where 33
    were allowed, and 43 of 75 on a busy one; CI's Linux took 38 of 50. With
    each file read anew it took 111, with nothing derived kept 140."""
    vault, page = a_thousand_notes, tab(account)
    text = (vault / BAKERY).read_text(encoding="utf-8")
    settled(page)
    walk, took = pace.seconds(lambda: lint.file_mtimes(vault)), []
    for n in range(10):
        ui_world.write(vault, BAKERY, text.replace("Waiting for the price list", f"Waiting, day {n}"))
        took.append(spent(lambda: page.load("home")))
        page.load("home")
    within(usual(took), 1.5 * walk + pace.a_pass() / 2)


FOLLOWED_IN = ["thread settings", "project", "note", "objectives", "memories memory-tidy"]
"""What five tabs with five views open ask for beside Home's document and the look."""


class FiveTabs:
    """Five tabs with five views open, whose documents all stand."""

    def __init__(self, page) -> None:
        settled(page)
        topics = {topic.partition(":")[0]: topic for topic in page.topics()}
        self.page, self.documents = page, page.server.documents
        self.tabs = [[topics[kind] for kind in ("home", "look", *view.split())] for view in FOLLOWED_IN]
        self.documents.look()
        page.tags(*topics.values())
        self.documents.look()
        self.tags = page.tags(*topics.values())
        self.questions: list[float] = []

    def _ask(self, followed: list[str]) -> None:
        began = time.perf_counter()
        assert self.page.tags(*followed) == {topic: self.tags[topic] for topic in followed}
        self.questions.append(time.perf_counter() - began)

    def second(self) -> None:
        self.documents.look()
        for followed in self.tabs:
            self._ask(followed)


@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_second_of_five_open_tabs_costs_a_walk_and_little_else(a_thousand_notes, tab, clock, account):
    """Nothing is read and nothing built. The time is the next test's."""
    five = FiveTabs(tab(account, look_every=3600))
    counted = (five.documents.vault.files_read, five.documents.built)
    for _ in range(20):
        five.second()
    assert (five.documents.vault.files_read, five.documents.built) == counted


@pytest.mark.speed
@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_second_of_five_open_tabs_takes_no_time(a_thousand_notes, tab, clock, within, account):
    """Twenty seconds of five tabs, back to back: at each, the server looks
    at the files once and answers five questions, the client's side counted
    in. D6's 3% of a core and 10 ms a question are 30 ms and 10 ms on a Mac
    whose bare walk of this vault takes 6 ms and whose pass takes 90."""
    five = FiveTabs(tab(account, look_every=3600))
    walk, a_pass = pace.seconds(lambda: lint.file_mtimes(a_thousand_notes)), pace.a_pass()
    seconds = [spent(five.second) for _ in range(20)]
    within(usual(seconds), 1.5 * walk + a_pass / 6, "a second of five tabs")
    within(statistics.median(five.questions), a_pass / 9, "a question")


@pytest.fixture
def many_sessions(vault):
    """Two thousand sessions of the last 60 days, in a hundred folders with a
    memory each: more than are looked at every second."""
    sessions_of, now = Path.home() / ".claude/projects", ui_world.NOW.timestamp()
    for n in range(100):
        ui_world.write(sessions_of, f"-code-p{n}/memory/one.md", f"# Lesson {n}\n\nWhat the {n}th project taught, in a line.\n")
        for day in range(20):
            log = ui_world.write(sessions_of, f"-code-p{n}/{n:08x}-2222-4333-8444-{day:012x}.jsonl",
                                 json.dumps({"type": "user", "cwd": f"/code/p{n}", "message": {"role": "user", "content": "Hello"}}) + "\n")
            os.utime(log, (now - 3 * day * 86400 - 60, now - 3 * day * 86400 - 60))
    return vault


def test_memories_beside_many_sessions_look_at_them_every_ten_seconds(many_sessions, tab, clock):
    """Of a minute's looks while nothing changes: Home needs no session of
    another project, and what an open Memories follows shares one look at all
    of them, the rarer the more there are (`memoryuse.A_SECOND`). A look each
    second made it cost seven times what Home does."""
    page, second = tab(look_every=3600), itertools.count()
    documents, page.server.tidying.shelves.clock = page.server.documents, lambda: at
    at = next(second)
    settled(page)

    def looks_in_a_minute(*topics: str) -> set[int]:
        def minute() -> None:
            nonlocal at
            for _ in range(60):
                at, look = next(second), documents.look()
                for topic in topics:
                    page.server.ask(topic, None, look)
        opened(minute, Path.home())
        listed = Counter(Path(path) for how, path in _SEEN if how == "listed")
        return {listed[folder] for folder in (Path.home() / ".claude/projects").glob("-code-p*")}

    looks_in_a_minute("home", "memories", "memory-tidy")
    built = documents.built
    assert (looks_in_a_minute("home"), looks_in_a_minute("home", "memories", "memory-tidy")) == ({0}, {6})
    assert documents.built == built


def looks_at_subagents(work: Callable[[], object], root: Path) -> int:
    """How often `work` listed or opened anything of a session's subagents."""
    opened(work, root)
    return sum("subagents" in Path(path).parts for _, path in _SEEN)


@pytest.mark.parametrize("account", ACCOUNTS)
def test_no_question_looks_at_a_sessions_subagents(vault, tab, clock, account):
    """However many there are, and however long the page is open: while none
    is at work, only "How it got here" and the Inputs ask for them, and
    neither is among what the page asks for every second."""
    bound = threadpage.lookup(vault, THREAD[account])
    assert bound is not None
    page_world.subagent(bound.transcript, "one", vault.parent / "code/Shop-Site", [vault / BAKERY])
    page = tab(account)
    server, view = page.server, page.server.view_of(account)

    def asks(topic: str) -> int:
        return looks_at_subagents(lambda: server.ask(topic, view, server.documents.look()), vault.parent)

    assert [asks(topic) for topic in page.topics() for _ in range(2)] == [0] * 2 * len(TOPICS)
    settled(page)
    built = server.documents.built
    clock.passes(minutes=5)
    assert asks(f"thread:{THREAD[account]}") == 0 and server.documents.built == built
    assert looks_at_subagents(lambda: server.load_tree({"thread": THREAD[account]}, view), vault.parent) > 0


@pytest.mark.parametrize("in_the_background", [False, True])
@pytest.mark.parametrize("account", ACCOUNTS)
def test_a_subagent_at_work_moves_its_threads_tag_by_the_clock(vault, tab, clock, account, in_the_background):
    """One look at its folder every ten seconds, and none at the questions
    between. The tag moves when a file grew or came, not when none did. Once
    all stood still for half an hour, it is one look in five minutes, and a
    file that moves again is found by that."""
    bound = threadpage.lookup(vault, THREAD[account])
    assert bound is not None
    code, topic = vault.parent / "code/Shop-Site", f"thread:{THREAD[account]}"
    log = page_world.Transcript(bound.transcript.stem, code)
    page_world.launched(log, "toolu_open", "one", tokens=60_000, timestamp="2026-03-10T07:59:00.000Z")
    with bound.transcript.open("a", encoding="utf-8", newline="\n") as file:
        file.write("".join(line + "\n" for line in log.lines[:1 + in_the_background]))
    page = tab(account)
    server, view = page.server, page.server.view_of(account)
    settled(page)
    clock.passes(seconds=10)

    def asked() -> tuple[int, str]:
        tags: list[str] = []
        return looks_at_subagents(lambda: tags.append(server.ask(topic, view, server.documents.look()).tag), vault.parent), tags[0]

    def writes(minutes_ago: float = 0) -> None:
        with path.open("a", encoding="utf-8", newline="\n") as file:
            file.write("{}\n")
        at = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago)).timestamp()
        os.utime(path, (at, at))

    looks, first = asked()
    path = page_world.subagent(bound.transcript, "one", code, ["menu.py"], "toolu_open")
    writes()
    seen = [asked() for _ in range(3)]
    clock.passes(seconds=10)
    came, still = asked(), asked()
    clock.passes(seconds=10)
    same = asked()
    writes()
    clock.passes(seconds=10)
    grew = asked()
    assert looks == 1 and seen == [(0, first)] * 3
    assert came[0] == 1 and came[1] != first and still == (0, came[1])
    assert same == (1, came[1]) and grew[0] == 1 and grew[1] not in (first, came[1])
    clock.passes(minutes=31)
    stands = asked()
    clock.passes(minutes=4)
    writes()
    between = asked()
    clock.passes(minutes=1)
    again = asked()
    clock.passes(seconds=10)
    soon = asked()
    assert stands[0] == 1 and stands[1] != grew[1] and between == (0, stands[1])
    assert again[0] == 1 and again[1] != stands[1] and soon == (1, again[1])


# --- the kept vault under its readers ------------------------------------------------------------


def every_route(page: Tab) -> list[tuple[str, object]]:
    """The recorded visit of the tab's account (tests/fixtures/page), and
    what it leaves out."""
    steps = json.loads((Path(__file__).parent / f"fixtures/page/{page.account}.json").read_text(encoding="utf-8"))
    asked = [(step["route"].partition(" ")[2], step.get("request")) for step in steps if step["route"] != "POST /api/login"]
    thread, project = {"thread": THREAD[page.account]}, {"path": PROJECT[page.account]}
    asked += [("/api/refresh", {}), ("/api/look", {}), ("/api/inputs", project), ("/api/compact", thread), ("/api/capture", {"id": "c1", "text": "Buy eggs"}),
              ("/api/drafts", {"approve": ["d1"], "expected": {"d1": "not its line"}}), ("/api/context-setting/undo", {**thread, "change": "none"}),
              ("/api/context-setting", {**thread, "kind": "server", "key": "weather", "state": "off"}),
              (f"/api/context-settings?thread={THREAD[page.account]}", None), ("/api/image?path=01-Projects/Bakery/oven.png", None),
              ("/api/memory-tidy", {}), ("/api/memory-keep", {"id": "none", "keep": True}), ("/api/fold-group", {"group": "bread", "open": True}),
              ("/api/unnamed", {**thread, "at": "2026-03-10T07:05:00.000Z"})]
    assert {path for path, _ in asked} >= {*ui._ROUTES, *accesspage.ROUTES}
    return asked


def test_no_reader_changes_what_is_kept(vault, tab, clock):
    """After every route was asked by both accounts, twice, each note as it
    was first read is what its bytes say, and every document is what a
    server that starts now would build."""
    first = tab("personal")
    tabs = [first, first.beside("acme")]
    scans = [first.server.documents.look().scan]
    for page in tabs * 2:
        for path, body in every_route(page):
            assert page.get(path, body)[0] in (200, 400, 403, 404, 409), (path, body)
        scans.append(first.server.documents.look().scan)
    for scan in scans:
        assert scan.notes == {rel: lint.parse_note(rel, data.decode(), len(data)) for rel, data in scan.data.items()}
    for page in tabs:
        assert page.tags(*page.topics()) == tab(page.account).tags(*page.topics())


# --- the machines whose page can be opened (v22/01) -------------------------------------


@pytest.mark.parametrize("account", ACCOUNTS)
def test_the_files_that_say_which_page_can_be_opened_are_named(vault, tab, clock, monkeypatch, account):
    monkeypatch.setattr(door, "RELEASED", True)
    ui_world.with_page(vault, "desk-pc", "https://desk-pc.tail0000.ts.net:21712")
    ui_world.paired(vault, "desk-pc")
    assert unnamed(tab(account), "home", vault) == []


def test_a_new_pairing_and_a_page_that_opens_show_at_the_next_question(vault, tab, clock, monkeypatch):
    monkeypatch.setattr(door, "RELEASED", True)
    page = tab(doctor_fresh=float("inf"))

    def row() -> tuple[bool, bool]:
        return next((one["has_page"], one["paired"]) for one in page.load("home")[2]["rail"]["machines"] if one["name"] == "desk-pc")

    assert row() == (False, False)
    before = settled(page)
    ui_world.paired(vault, "desk-pc")
    assert moved(page, before) == {"home"} and row() == (False, True)
    before = settled(page)
    ui_world.with_page(vault, "desk-pc", "https://desk-pc.tail0000.ts.net:21712")
    assert moved(page, before) == {"home"} and row() == (True, True)


@pytest.mark.parametrize("held_at", ["the page's file", "the pairings", "the read of the pairings alone"])
def test_one_of_them_that_nobody_could_open_is_read_at_the_next_question(vault, tab, clock, monkeypatch, held_at):
    """The document looks before and after whether each file opens; one that
    was held in between is what the part itself has to report."""
    monkeypatch.setattr(door, "RELEASED", True)
    pages, pairings = vault / "System/health/desk-pc.json", vault / ".erudition" / door.PAIRED
    held, page = Held(monkeypatch), tab(doctor_fresh=float("inf"))
    settled(page)
    ui_world.with_page(vault, "desk-pc", "https://desk-pc.tail0000.ts.net:21712")
    ui_world.paired(vault, "desk-pc")
    for path in (pages, pairings):
        os.utime(path, (time.time() - 60,) * 2)  # one as young as a tick is looked into again anyway

    def row() -> tuple[bool, bool]:
        return next((one["has_page"], one["paired"]) for one in page.load("home")[2]["rail"]["machines"] if one["name"] == "desk-pc")

    def cant(path: Path, *within: float) -> str:
        raise PermissionError(13, "in use", str(path))

    with monkeypatch.context() as patched:
        if held_at == "the read of the pairings alone":
            patched.setattr(door, "read_text", cant)
        else:
            held.paths = {pages if held_at == "the page's file" else pairings: 0}
        page.tags("home")
        assert row() == ((False, True) if held_at == "the page's file" else (True, False))
    held.paths = {}
    page.tags("home")
    assert row() == (True, True)


# --- the groups of T3 Code (v22/07) -----------------------------------------------------------------


@pytest.fixture
def grouped(vault, tab, clock) -> Tab:
    """The personal page, told by T3 Code that both of its threads and one
    that a session wrote in yesterday are a group."""
    quiet = page_world.Transcript("66666666-2222-4333-8444-555555555555", vault.parent / "code/Shop-Site")
    quiet.prompt("Order the flour")
    quiet.lines = [line.replace("2026-03-10", "2026-03-09") for line in quiet.lines]
    threadpage.bind(vault, "thread-quiet", str(quiet.save(personal_config_dir())))
    page = tab()
    page.server.t3.groups.hear_list("p-page", dict.fromkeys(("thread-garden", "thread-bakery", "thread-quiet"), BREAD), time.monotonic())
    return page


BREAD = threadgroups.Word("p-page", "bread", "Bread week", True)


@pytest.mark.parametrize("kind", ["active", "project"])
def test_every_file_a_group_is_made_of_makes_its_document_old(vault, grouped, kind):
    """The transcript of the thread that isn't on Home, and which groups the
    account has open."""
    topic = {"active": "active", "project": "project:01-Projects/Bakery/Bakery.md"}[kind]
    assert unnamed(grouped, topic, vault) == []
    [row] = grouped.load(topic)[2]["grouped"]
    assert [one["title"] for one in row["more"]] == ["Order the flour"]


def test_what_t3_code_says_of_a_group_moves_the_two_documents_that_show_it(vault, grouped):
    page, groups = grouped, grouped.server.t3.groups
    before = settled(page)
    groups.hear_list("p-page", dict.fromkeys(("thread-garden", "thread-bakery", "thread-quiet"), BREAD), time.monotonic())
    assert moved(page, before) == set(), "the same word heard again"
    groups.hear("thread-quiet", BREAD._replace(group=None, name=""), time.monotonic())
    assert moved(page, before) == {"active", "project"}, "the Garden's page says how many are elsewhere"
    before = settled(page)
    threadpage.fold_group(vault, "acme", "bread", True)
    assert page.load("active")[2]["grouped"][0]["is_open"] is False
    threadpage.fold_group(vault, "personal", "bread", True)
    assert {"active", "project"} <= moved(page, before) and page.load("active")[2]["grouped"][0]["is_open"] is True

