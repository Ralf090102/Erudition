"""A project's declared inputs against what its sessions read
(erudition/inputsread.py), on `page_world`: the Bakery's repo is
`code/Shop-Site`. The transcripts are made up in the shape
tests/test_sessions_loads.py holds against real ones."""

from __future__ import annotations

import datetime as dt
import os
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, changes, inputs, inputsread, lint, project, reader, roadmap, sessionrepo, sessions, ui
from erudition.access import AccountView
from erudition.inputsread import Comparison, Reading
from erudition.manifest import DEFAULT_MANIFEST_PATH
from test_changes import GRANT, approved, opened, replaced

BAKERY = "01-Projects/Bakery/Bakery.md"


def note_text(*items: str) -> str:
    return "---\ntype: project\nrepo: Shop-Site\n---\n\n# Bakery\n\n## Links\n### Inputs\n" + "".join(f"- {item}\n" for item in items)


def declared(*items: str) -> list[inputs.Input]:
    text = note_text(*items)
    return inputs.declared(lint.parse_note(BAKERY, text, len(text)))


def reading(words: str, *paths: str) -> Reading:
    """A session that read these repo files."""
    return Reading(set(words.split()), frozenset(("repo", path) for path in paths))


# --- the numbers ----------------------------------------------------------------------------


def test_an_input_is_counted_over_the_sessions_that_called_for_it():
    sessions = [reading("plan the menu", "specs/board.md"), reading("version two", "README.md"), reading("fix it", "specs/board.md")]
    counts = inputsread.compare(declared("when plan, version: `specs/board.md`, `WHY.md`", "always: `README.md`", "when !: `WHY.md`"), sessions)
    assert counts.inputs == [(2, [1, 0]), (3, [1]), (0, [0])]


def test_a_version_folder_counts_for_any_where_vn_is_declared():
    sessions = [reading("", "specs/v18/plan.md", "specs/v19/plan.md"), reading("", "specs/v7/tickets/01-form/prd.md"), reading("", "notes/v18.md")]
    counts = inputsread.compare(declared("always: `specs/vN/plan.md`, `specs/v3/plan.md`, `specs/V19/plan.md`, `notes/v7.md`"), sessions)
    assert counts.inputs == [(3, [1, 0, 1, 0])]


def test_a_declared_version_leaves_the_others_undeclared():
    sessions = [reading("", "specs/v18/plan.md", "specs/v19/plan.md")] * 3
    assert inputsread.compare(declared("always: `specs/v18/plan.md`"), sessions).often == [(("repo", "specs/vN/plan.md"), 3)]
    for whole in ("always: `specs/v18/plan.md`, `specs/v19/plan.md`", "always: `specs/vN/plan.md`"):
        assert inputsread.compare(declared(whole), sessions).often == []


def test_a_file_is_one_however_its_name_is_spelled():
    """Case, and an accent in one character or two."""
    sessions = [reading("", "Specs/Board.md", "docs/Caf\u00e9.md"), reading("", "specs/board.md", "docs/Cafe\u0301.md")]
    counts = inputsread.compare(declared("always: `specs/BOARD.md`, `docs/caf\u00e9.md`"), sessions)
    assert counts.inputs == [(2, [2, 2])]


def test_what_three_sessions_read_undeclared_is_listed_the_most_read_first():
    often = ["specs/v18/plan.md", "README.md", "src/app.py", "CLAUDE.md", "src/AGENTS.md", "WHY.md"]
    sessions = [reading("", *often, "DESIGN.md"), reading("", *often, "DESIGN.md"), reading("", "specs/v19/plan.md", *often[1:]),
                reading("", "README.md")]
    counts = inputsread.compare(declared("always: `WHY.md`"), sessions)
    assert counts.often == [(("repo", "README.md"), 4), (("repo", "specs/vN/plan.md"), 3)]


# --- the whole answer -----------------------------------------------------------------------


def written_a_while_ago(world: Path) -> None:
    """A look takes nothing here for a file that is still being written."""
    at = time.time() - 60
    for path in [*(world / "my-vault").rglob("*"), *(world / "code").rglob("*")]:
        if path.is_file() and ".git" not in path.parts:
            os.utime(path, (at, at))


@pytest.fixture
def world(tmp_path, monkeypatch) -> Path:
    """`page_world` without its two sessions, the repo's files of a known size."""
    page_world.build(tmp_path, monkeypatch)
    for transcript in (tmp_path / "home").rglob("*.jsonl"):
        transcript.unlink()
    for rel, chars in {"README.md": 2000, "specs/v18/plan.md": 800, "specs/v19/plan.md": 1200, "specs/board.md": 400}.items():
        ui_world.write(tmp_path / "code/Shop-Site", rel, "é" * chars)
    (tmp_path / "code/Other").mkdir()
    ui_world.write(tmp_path / "my-vault", "01-Projects/Bakery/Oven.md", "x" * 440)
    written_a_while_ago(tmp_path)
    return tmp_path


@pytest.fixture
def comparison(world) -> Iterator[Comparison]:
    made = Comparison(ui_world.config())
    yield made
    made.stop()


def declare(world: Path, *items: str) -> None:
    ui_world.write(world / "my-vault", BAKERY, note_text(*items))


class Session(page_world.Transcript):
    """A session in `folder` of `world`, which a person asked `prompt`."""

    def __init__(self, world: Path, folder: str, prompt: str = "Go on"):
        super().__init__(str(uuid.uuid4()), world / folder)
        self.world = world
        self.prompt(prompt)

    def goes_to(self, folder: str) -> None:
        self.base["cwd"] = str(self.world / folder)

    def runs(self, command: str) -> None:
        self.tool("Bash", {"command": command}, "text", 1000)

    def reads(self, *rels: str) -> None:
        for rel in rels:
            self.tool("Read", {"file_path": str(Path(self.base["cwd"], rel))}, "text", 1000)

    def reads_notes(self, *rels: str) -> None:
        for rel in rels:
            self.tool("mcp__my-notes__read_note", {"path": rel}, "text", 1000)

    def ends(self, account: str = "", days_ago: float = 0) -> Path:
        """A second ago at the latest: a look takes a file written right
        before it for one that could be written once more unseen."""
        path = self.save(self.world / f"home/.claude{f'-{account}' if account else ''}")
        at = time.time() - 1 - days_ago * 86400
        os.utime(path, (at, at))
        return path


def answer(comparison: Comparison, view: AccountView | None = None, rel: str = BAKERY) -> dict | None:
    """What the page has once it has asked until the answer is ready."""
    until = time.monotonic() + 60
    while time.monotonic() < until:
        said = comparison.document(rel, view)
        if said is None or said["state"] == "ready":
            return said
        time.sleep(0.005)
    raise AssertionError("never ready")


def eight_sessions(world: Path) -> None:
    """Five are the Bakery's of the last 30 days."""
    planning = Session(world, "code/Shop-Site", "Plan the next one")
    planning.reads("specs/v18/plan.md")
    planning.reads_notes("01-Projects/Bakery/Oven.md")
    planning.ends()
    away = Session(world, "home/.t3/worktrees/Shop-Site/menu-1f2e", "Which version is it?")
    away.runs("cat specs/v19/plan.md")
    away.ends()
    moved = Session(world, "home/old/Shop-Site/menu/specs", "Is this version done?")
    moved.runs("cat board.md")
    moved.goes_to("home/old/Shop-Site/menu")
    moved.runs("cat README.md")
    moved.ends("acme")
    searching = Session(world, "code/Shop-Site", "Fix the form as planned")
    searching.runs("grep -n price README.md")
    searching.ends(days_ago=29)
    elsewhere = Session(world, "code/Shop-Site", "Fix the prices")
    elsewhere.goes_to("code/Other")
    elsewhere.runs("cat README.md")
    elsewhere.ends()
    other = Session(world, "code/Other", "Plan the version")
    other.runs("cat README.md specs/board.md")
    other.ends()
    unasked = Session(world, "code/Shop-Site")
    unasked.lines.clear()
    unasked.base["entrypoint"] = "sdk-cli"
    unasked.prompt("Plan the version")
    unasked.reads("README.md")
    unasked.ends()
    old = Session(world, "code/Shop-Site", "Plan the version")
    old.reads("README.md", "specs/board.md")
    old.ends(days_ago=31)


def test_each_input_is_counted_over_the_projects_sessions(world, comparison):
    declare(world, "always: `README.md`, [[Oven|the oven]], how it bakes", "when plan, version: `specs/vN/plan.md`, `specs/board.md`",
            "when frost: `WHY.md`, [[Nowhere]]", "when form: just words")
    eight_sessions(world)
    assert answer(comparison) == {
        "state": "ready", "done": 5, "of": 5, "days": 30, "sessions": 5, "repo": "here",
        "inputs": [
            {"label": "always", "why": "how it bakes", "matched": 5, "targets": [
                {"said": "`README.md`", "kind": "repo", "read": 2, "tokens": 500},
                {"said": "[[Oven|the oven]]", "kind": "note", "path": "01-Projects/Bakery/Oven.md", "read": 1, "tokens": 110}]},
            {"label": "when plan, version", "why": "", "matched": 3, "targets": [
                {"said": "`specs/vN/plan.md`", "kind": "repo", "read": 2, "tokens": 300},
                {"said": "`specs/board.md`", "kind": "repo", "read": 1, "tokens": 100}]},
            {"label": "when frost", "why": "", "matched": 0, "targets": [
                {"said": "`WHY.md`", "kind": "repo", "read": 0, "missing": True},
                {"said": "[[Nowhere]]", "kind": "note", "read": 0, "missing": True}]},
            {"label": "when form", "why": "just words", "matched": 1, "targets": []}],
        "undeclared": [], "more": 0}


def test_what_is_read_often_undeclared_is_listed_without_what_is_there_anyway(world, comparison):
    """The project's own note, what the program loads, a Daily note, an
    archived one, one that is gone and code are read in five sessions."""
    vault = world / "my-vault"
    interface = (vault / "System/note-interface.toml").read_text(encoding="utf-8")
    ui_world.write(vault, "System/note-interface.toml", interface.replace("[folders]\n", '[folders]\narchive = "04-Archive"\n'))
    ui_world.write(vault, "04-Archive/Old.md", "# Old\n")
    names = [f"docs/page-{n}.md" for n in range(7)]
    for n in range(5):
        session = Session(world, "code/Shop-Site")
        session.reads("CLAUDE.md", "docs/AGENTS.md", "src/app.py", *(names if n < 3 else []), *(["docs/twice.md"] if n < 2 else []))
        session.reads_notes(BAKERY, "Daily/2026-03-10.md", "04-Archive/Old.md", "01-Projects/Bakery/Gone.md")
        if n < 4:
            session.reads(str(vault / "01-Projects/Bakery/Oven.md"))
            session.reads("README.md")
        session.ends()
    said = answer(comparison)
    assert said is not None
    assert (said["inputs"], said["sessions"], said["more"]) == ([], 5, 1)
    assert said["undeclared"] == [
        {"name": "Oven", "path": "01-Projects/Bakery/Oven.md", "sessions": 4, "tokens": 110}, {"name": "README.md", "sessions": 4, "tokens": 500},
        *({"name": name, "sessions": 3} for name in names[:6])]


def test_nothing_declared_and_nothing_read_often_is_no_section(world, comparison):
    session = Session(world, "code/Shop-Site")
    session.reads("README.md")
    session.ends()
    assert answer(comparison) is None


@pytest.mark.parametrize("repo, state", [("Shop-Gone", {"repo": "away"}), ("../code/Shop-Site", {}), (None, {})])
def test_nothing_is_said_of_the_files_of_a_repo_that_isnt_here(world, comparison, repo, state):
    declare(world, "always: `README.md`, `WHY.md`, [[Oven]]")
    note = world / "my-vault" / BAKERY
    note.write_text(note.read_text(encoding="utf-8").replace("repo: Shop-Site", f"repo: {repo}" if repo else "status: active"), encoding="utf-8")
    said = answer(comparison)
    assert said is not None and {key: said[key] for key in ("repo",) if key in said} == state
    assert said["inputs"][0]["targets"] == [
        {"said": "`README.md`", "kind": "repo", "read": 0}, {"said": "`WHY.md`", "kind": "repo", "read": 0},
        {"said": "[[Oven]]", "kind": "note", "path": "01-Projects/Bakery/Oven.md", "read": 0, "tokens": 110}]


# --- what an account gets -------------------------------------------------------------------


def acme(world: Path) -> AccountView:
    lock = access.load_lock(world / "my-vault")
    assert isinstance(lock, access.AccessTable)
    return AccountView("acme", lock, world / "my-vault")


def read_by_both(world: Path, *rels: str) -> None:
    """Three of the personal account's sessions and three of acme's, each
    asked for a version, read these notes and the repo's board."""
    for account in ("", "acme") * 3:
        session = Session(world, "code/Shop-Site", "Which version is it?")
        session.reads_notes(*rels)
        session.reads("specs/board.md")
        session.ends(account)


def test_an_account_gets_its_own_sessions_and_no_trace_of_a_note_it_may_not_read(world, comparison):
    declare(world, "when version: [[Garden]], [[Oven]], [[Nowhere]], [[01-Projects/Bakery/Later]]", "always: [[Beds]], where they lie")
    read_by_both(world, "01-Projects/Garden/Garden.md", "01-Projects/Garden/Beds.md", "Memory/style.md", "01-Projects/Bakery/Oven.md")
    said = answer(comparison, acme(world))
    assert said == {
        "state": "ready", "done": 3, "of": 3, "days": 30, "sessions": 3, "repo": "here", "inputs": [
            {"label": "when version", "why": "", "matched": 3, "targets": [
                {"said": "[[Oven]]", "kind": "note", "path": "01-Projects/Bakery/Oven.md", "read": 3, "tokens": 110},
                {"said": "[[01-Projects/Bakery/Later]]", "kind": "note", "read": 0, "missing": True}]}],
        "undeclared": [{"name": "specs/board.md", "sessions": 3, "tokens": 100}], "more": 0}
    whole = answer(comparison)
    assert whole is not None and whole["sessions"] == 6
    assert [target["read"] for one in whole["inputs"] for target in one["targets"]] == [6, 6, 0, 0, 6]
    assert [one["name"] for one in whole["undeclared"]] == ["style", "specs/board.md"]


def test_a_link_in_an_accounts_folder_shows_it_no_other_accounts_session(world, comparison):
    declare(world, "always: `specs/board.md`")
    path = read_the_board(world)
    link = world / "home/.claude-acme/projects/-code/11111111-2222-4333-8444-555555555555.jsonl"
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(path)
    except OSError as exc:
        pytest.skip(f"can't create a link here: {exc}")
    said, whole = answer(comparison, acme(world)), answer(comparison)
    assert said is not None and whole is not None and (said["of"], whole["of"]) == (0, 1)


def test_an_account_may_not_ask_about_a_project_it_cant_read(world, comparison):
    for rel in ("01-Projects/Garden/Garden.md", "01-Projects/Nope/Nope.md"):
        with pytest.raises(reader.NoNote):
            comparison.document(rel, acme(world))
    with pytest.raises(project.NotAProject):
        comparison.document("01-Projects/Bakery/Oven.md", acme(world))


def test_an_account_learns_nothing_of_a_repo_it_may_not_read(world):
    """The Bakery's note names a repo of another zone, in which acme has
    worked: there with the file, there without it, and not there."""
    declare(world, "always: `specs/board.md`, `WHY.md`")
    note = world / "my-vault" / BAKERY
    note.write_text(note.read_text(encoding="utf-8").replace("repo: Shop-Site", "repo: Garden"), encoding="utf-8")
    ui_world.write(world / "code/Garden", "specs/board.md", "x" * 40)
    for _ in range(3):
        session = Session(world, "code/Garden")
        session.reads("specs/board.md", "docs/plan.md")
        session.ends("acme")
    said = []
    for change in (lambda: None, (world / "code/Garden/specs/board.md").unlink, lambda: (world / "code/Garden").rename(world / "gone")):
        change()
        made = Comparison(ui_world.config())
        said.append(answer(made, acme(world)))
        made.stop()
    assert said == [{
        "state": "ready", "done": 3, "of": 3, "days": 30, "sessions": 3, "inputs": [{"label": "always", "why": "", "matched": 3, "targets": [
            {"said": "`specs/board.md`", "kind": "repo", "read": 3}, {"said": "`WHY.md`", "kind": "repo", "read": 0}]}],
        "undeclared": [], "more": 0}] * 3


def test_a_second_repo_the_account_may_not_read_gives_no_file_names(world, comparison, monkeypatch):
    """The machine's settings map Garden to the Bakery too."""
    manifest = world / "my-vault" / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8") + '\n[automation.projects]\nGarden = "Bakery"\nShop-Site = "Bakery"\n', encoding="utf-8")
    for folder in ("code/Garden", "code/Shop-Site") * 3:
        session = Session(world, folder)
        session.reads(f"{folder[5:]}.md")
        session.ends("acme")
    said = answer(comparison, acme(world))
    assert said is not None and said["sessions"] == 6
    assert [one["name"] for one in said["undeclared"]] == ["Shop-Site.md"]
    whole = answer(comparison)
    assert whole is not None and [one["name"] for one in whole["undeclared"]] == ["Garden.md", "Shop-Site.md"]
    judged: list[str] = []
    real = roadmap._may_read
    monkeypatch.setattr(roadmap, "_may_read", lambda repo, *more: (judged.append(repo.name), real(repo, *more))[1])
    comparison.document(BAKERY, acme(world))
    assert sorted(judged) == ["Garden", "Shop-Site"], "judging one runs git"


def test_a_projects_folder_told_from_the_home_folder_counts_its_sessions(world, comparison):
    (world / "code").rename(world / "home/code")
    manifest = world / "my-vault" / DEFAULT_MANIFEST_PATH
    text = manifest.read_text(encoding="utf-8")
    told = f'projects_root = "{(world / "code").as_posix()}"'
    assert told in text
    manifest.write_text(text.replace(told, 'projects_root = "~/code"'), encoding="utf-8")
    declare(world, "always: `specs/board.md`")
    session = Session(world, "home/code/Shop-Site")
    session.reads("specs/board.md")
    session.ends()
    said = answer(comparison)
    assert said is not None and (said["of"], reads_of(said)) == (1, [1])


# --- the work -------------------------------------------------------------------------------


class Watched(sessions.ClaudeCode):
    """Claude Code's provider that keeps which transcripts were read, whole or
    on from where the last reading ended (`begun` once one is), and which of
    them from their start. It holds each back until `may_read` is set."""

    def __init__(self) -> None:
        super().__init__()
        self.read: list[Path] = []
        self.from_the_start: list[Path] = []
        self.begun = threading.Event()
        self.may_read = threading.Event()
        self.may_read.set()

    def open(self, transcript: Path) -> sessions.ClaudeReader:
        self.from_the_start.append(transcript)
        reader = super().open(transcript)
        real = reader.read

        def read() -> sessions.Record:
            self.read.append(transcript)
            self.begun.set()
            assert self.may_read.wait(60)
            return real()

        reader.read = read  # type: ignore[method-assign]
        return reader


@pytest.fixture
def provider(monkeypatch) -> Iterator[Watched]:
    made = Watched()
    monkeypatch.setitem(sessions.PROVIDERS, "claude", made)
    yield made
    made.may_read.set()


def read_the_board(world: Path, account: str = "", days_ago: float = 0) -> Path:
    session = Session(world, "code/Shop-Site")
    session.reads("specs/board.md")
    return session.ends(account, days_ago)


def grow(path: Path, world: Path, *rels: str) -> None:
    more = Session(world, "code/Shop-Site")
    more.reads(*rels)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write("".join(line + "\n" for line in more.lines[1:]))


def reads_of(said: dict | None) -> list[int]:
    assert said is not None
    return [target["read"] for one in said["inputs"] for target in one["targets"]]


def test_a_transcript_is_read_whole_once_and_again_when_it_grew(world, comparison, provider):
    declare(world, "always: `specs/board.md`, `README.md`")
    paths = [read_the_board(world, days_ago=days) for days in range(3)]
    assert reads_of(answer(comparison)) == [3, 0] and provider.read == paths, "not the newest first, each once"
    assert reads_of(answer(comparison)) == [3, 0] and provider.read == paths
    declare(world, "always: `README.md`")
    assert reads_of(answer(comparison)) == [0] and provider.read == paths, "a changed note is only counted again"
    grow(paths[1], world, "README.md")
    assert reads_of(answer(comparison)) == [1] and provider.read == [*paths, paths[1]]
    assert provider.from_the_start == paths, "a session that goes on is read on from where it was"
    was = paths[2].stat()
    grow(paths[2], world, "README.md")
    os.utime(paths[2], ns=(was.st_atime_ns, was.st_mtime_ns))
    assert reads_of(answer(comparison)) == [2], "its time is the one it had"


def test_while_it_reads_it_says_how_far_it_is(world, comparison, provider, monkeypatch):
    monkeypatch.setattr(inputsread, "WAIT", 0.01)
    declare(world, "always: `specs/board.md`")
    read_the_board(world)
    read_the_board(world, days_ago=1)
    provider.may_read.clear()
    for _ in range(6000):
        said = comparison.document(BAKERY, None)
        assert said is not None and (said["state"], said["done"], said["sessions"]) == ("reading", 0, 0)
        if said["of"] == 2 and provider.read:
            break
    assert [target["said"] for target in said["inputs"][0]["targets"]] == ["`specs/board.md`"]
    provider.may_read.set()
    said = answer(comparison)
    assert said is not None and (said["done"], said["of"]) == (2, 2)


def test_every_session_is_placed_before_any_is_read_whole(world, comparison, provider, monkeypatch):
    """The page asks again between two quick looks. Were the first session
    read whole then, the page would count too few until that ends."""
    monkeypatch.setattr(inputsread, "WAIT", 0.0)
    declare(world, "always: `specs/board.md`")
    paths = [read_the_board(world, days_ago=days) for days in range(3)]
    is_at_second, may_go_on, read_before, glance = threading.Event(), threading.Event(), [], provider.glance

    def held(path):
        read_before.append(list(provider.read))
        if path == paths[1]:
            is_at_second.set()
            assert may_go_on.wait(60)
        return glance(path)

    monkeypatch.setattr(provider, "glance", held)
    comparison.document(BAKERY, None)
    assert is_at_second.wait(60)
    comparison.document(BAKERY, None)
    may_go_on.set()
    with comparison.news:
        assert comparison.news.wait_for(lambda: not comparison.queue, 60)
    monkeypatch.setattr(inputsread, "WAIT", 60.0)
    assert reads_of(answer(comparison)) == [3]
    assert read_before == [[], [], []] and provider.read == paths


def test_a_note_that_declares_nothing_is_still_read_for(world, comparison, provider):
    """Without an answer the page would never ask again."""
    read_the_board(world)
    provider.may_read.clear()
    said = comparison.document(BAKERY, None)
    assert said is not None and (said["state"], said["inputs"]) == ("reading", [])


def test_a_session_that_goes_on_doesnt_keep_the_answer_from_being_ready(world, comparison, provider, monkeypatch):
    """It grows between any two of the page's questions, and not after the
    last."""
    monkeypatch.setattr(inputsread, "WAIT", 0.0)
    declare(world, "always: `specs/board.md`")
    path, asked = read_the_board(world), 0
    read_the_board(world)
    while True:
        said = comparison.document(BAKERY, None)
        assert said is not None
        if said["state"] == "ready":
            break
        grow(path, world, "README.md")
        asked += 1
        os.utime(path, (time.time() - 9000 + asked, time.time() - 9000 + asked))
        time.sleep(0.01)
        assert asked < 6000, "never ready"
    before = provider.read.count(path)
    assert reads_of(answer(comparison)) == [2] and provider.read.count(path) == before + 1, "the next question reads it again"


def test_a_question_left_unanswered_long_ago_is_a_new_one(world, comparison, provider, monkeypatch):
    """The page was left while it read; `ROUND` over stands in for the hours."""
    declare(world, "always: `README.md`")
    path, other = read_the_board(world), read_the_board(world, days_ago=1)
    provider.may_read.clear()
    comparison.document(BAKERY, None)
    provider.may_read.set()
    with comparison.news:
        assert comparison.news.wait_for(lambda: not comparison.queue, 60)
    grow(path, world, "README.md")
    monkeypatch.setattr(inputsread, "ROUND", -1.0)
    assert reads_of(answer(comparison)) == [1] and provider.read.count(path) == 2 and provider.read.count(other) == 1


def test_a_transcript_that_cant_be_read_is_left_out(world, comparison, monkeypatch, capsys):
    declare(world, "always: `specs/board.md`")
    garbage, broken = read_the_board(world), read_the_board(world)
    read_the_board(world)
    garbage.write_bytes(bytes(range(256)) * 40 + b'\n[1, 2]\n{"type": "user", "message": 3}\n')
    real = sessions.ClaudeCode.open

    def fails(self, transcript: Path) -> sessions.ClaudeReader:
        if transcript == broken:
            raise KeyError("a secret of the transcript")
        return real(self, transcript)

    monkeypatch.setattr(sessions.ClaudeCode, "open", fails)
    said = answer(comparison)
    assert said is not None and (said["of"], reads_of(said)) == (1, [1])
    told = capsys.readouterr().err
    assert "(KeyError)" in told and "secret" not in told


@pytest.mark.parametrize("opens", [0, 1], ids=["not even its start", "not whole"])
def test_a_transcript_that_cant_be_opened_for_now_is_read_the_next_time(world, comparison, monkeypatch, opens):
    """And until then isn't counted as a session that read nothing. The
    refusal stands in for a file Windows holds, or too many open ones."""
    declare(world, "always: `specs/board.md`")
    path = read_the_board(world)
    read_the_board(world, days_ago=1)
    real, left = Path.open, [opens]

    def refuses(self, *args, **kwargs):
        if self == path:
            left[0] -= 1
            if left[0] < 0:
                raise PermissionError(13, "Permission denied")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refuses)
    said = answer(comparison)
    assert said is not None and (said["of"], reads_of(said), left[0] < 0) == (1, [1], True)
    monkeypatch.setattr(Path, "open", real)
    said = answer(comparison)
    assert said is not None and (said["of"], reads_of(said)) == (2, [2])


@pytest.mark.parametrize("trouble", ["can't be parsed", "is gone", "can't be opened"])
def test_settings_that_cant_be_read_for_now_cost_no_session_its_reads(world, comparison, monkeypatch, trouble):
    """The machine's settings say where the repo lies. They are in the middle
    of a merge while the sessions are read, and whole again afterwards. One
    question waits for all of it: another would meet them half-way."""
    monkeypatch.setattr(inputsread, "WAIT", 60.0)
    declare(world, "always: `specs/board.md`")
    for days in range(3):
        read_the_board(world, days_ago=days)
    settings = world / "my-vault" / DEFAULT_MANIFEST_PATH
    whole, real = settings.read_bytes(), sessionrepo.roots

    def roots(config, repo: str, folders) -> tuple[str, ...]:
        if trouble == "can't be opened":
            raise OSError(24, "Too many open files")
        settings.write_bytes(b"<<<<<<< ours\n") if trouble == "can't be parsed" else settings.unlink(missing_ok=True)
        try:
            return real(config, repo, folders)
        finally:
            settings.write_bytes(whole)

    monkeypatch.setattr(sessionrepo, "roots", roots)
    said = answer(comparison)
    assert said is not None and (said["of"], reads_of(said)) == (0, [0])
    monkeypatch.setattr(sessionrepo, "roots", real)
    said = answer(comparison)
    assert said is not None and (said["of"], reads_of(said)) == (3, [3])


def test_an_error_that_cant_be_said_ends_nothing(world, comparison, monkeypatch):
    """The page's log is on a full disk."""
    declare(world, "always: `specs/board.md`")
    broken = read_the_board(world)
    read_the_board(world, days_ago=1)
    real = sessions.ClaudeCode.open

    def fails(self, transcript: Path) -> sessions.ClaudeReader:
        if transcript == broken:
            raise KeyError
        return real(self, transcript)

    class Full:
        def write(self, text: str) -> int:
            raise OSError(28, "No space left on device")

        flush = write

    monkeypatch.setattr(sessions.ClaudeCode, "open", fails)
    monkeypatch.setattr(inputsread.sys, "stderr", Full())
    assert reads_of(answer(comparison)) == [1]


def test_who_asks_last_is_read_for_first(world, comparison, provider, monkeypatch):
    """An account doesn't wait for all that the personal page has read. Every
    session is known, and has grown since."""
    declare(world, "always: `specs/board.md`")
    paths = [*(read_the_board(world, days_ago=days) for days in range(4)), read_the_board(world, "acme", days_ago=9)]
    assert reads_of(answer(comparison)) == [5]
    monkeypatch.setattr(inputsread, "WAIT", 0.0)
    for path in paths:
        status = path.stat()
        grow(path, world, "README.md")
        os.utime(path, ns=(status.st_atime_ns, status.st_mtime_ns))
    provider.read.clear()
    provider.begun.clear()
    provider.may_read.clear()
    comparison.document(BAKERY, None)
    assert provider.begun.wait(20)
    comparison.document(BAKERY, acme(world))
    provider.may_read.set()
    with comparison.news:
        assert comparison.news.wait_for(lambda: not comparison.queue, 60)
    assert provider.read == [paths[0], paths[4], *paths[1:4]]


def test_the_newest_two_hundred_of_the_project_count(world, comparison):
    declare(world, "always: `specs/board.md`")
    for n in range(200):
        Session(world, "code/Shop-Site").ends(days_ago=n / 100)
    Session(world, "code/Other").ends(days_ago=1)
    read_the_board(world, days_ago=3)
    said = answer(comparison)
    assert said is not None and (said["of"], reads_of(said)) == (200, [0])
    read_the_board(world)
    said = answer(comparison)
    assert said is not None and (said["of"], reads_of(said)) == (200, [1])


def test_the_server_ends_while_a_transcript_is_read(world, provider):
    """The read never ends by itself here."""
    declare(world, "always: `specs/board.md`")
    read_the_board(world)
    read_the_board(world, days_ago=1)
    provider.may_read.clear()
    server = ui.Server(ui_world.config(), ui.Limits(), ("true",))
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    asked = []
    while not provider.begun.is_set():
        asked.append(server.declared_inputs({"path": BAKERY}, None)["inputs"]["state"])
        assert len(asked) < 200, "never read"
    ending = threading.Thread(target=server.finish, daemon=True)
    ending.start()
    ending.join(2)
    assert not ending.is_alive() and set(asked) == {"reading"}
    provider.may_read.set()
    worker = server.inputs.worker
    assert worker is not None
    worker.join(20)
    assert not worker.is_alive() and len(provider.read) == 1
    assert server.declared_inputs({"path": BAKERY}, None)["inputs"]["state"] == "reading" and len(provider.read) == 1


def test_a_folder_is_placed_once_until_a_project_changes_its_repo(world, comparison, monkeypatch):
    """Placing one reads the projects' notes."""
    declare(world, "always: `specs/board.md`")
    for folder in ("code/Shop-Site", "code/Shop-Site", "code/Other", "home/old/Shop-Site/menu"):
        Session(world, folder).ends("acme")
    asked: list[tuple[str, str]] = []
    real = sessionrepo.of

    def of(config, folder: str, view: AccountView | None) -> sessionrepo.SessionRepo | None:
        asked.append((view.account if view else "personal", Path(folder).name))
        return real(config, folder, view)

    monkeypatch.setattr(sessionrepo, "of", of)
    folders = ["Other", "Shop-Site", "menu"]
    for viewer, name in ((None, "personal"), (acme(world), "acme")):
        for _ in range(2):
            said = answer(comparison, viewer)
            assert said is not None and said["of"] == 3
        assert sorted(asked) == [(name, folder) for folder in folders]
        asked.clear()
    ui_world.write(world / "my-vault", "01-Projects/Bakery/Oven.md", "Changed.\n")
    declare(world, "always: `README.md`")
    assert reads_of(answer(comparison)) == [0] and asked == [], "no project's repo changed"
    note = world / "my-vault" / BAKERY
    note.write_text(note.read_text(encoding="utf-8").replace("repo: Shop-Site", "repo: Other"), encoding="utf-8")
    said = answer(comparison)
    assert said is not None and said["of"] == 1 and len(asked) == 3


# --- asked again (v21/03) ---------------------------------------------------------------------


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_asked_again_with_nothing_changed_it_reads_nothing(world, comparison, provider, account):
    """But what says whether an account may be told of the repo: that is
    judged at every question."""
    declare(world, "always: `specs/board.md`, [[Oven]]")
    for owner in ("", "acme"):
        read_the_board(world, owner, days_ago=1)
    written_a_while_ago(world)
    view = acme(world) if account == "acme" else None
    first, again = answer(comparison, view), []
    read = [*provider.read]
    files = opened(lambda: again.append(comparison.document(BAKERY, view)), world)
    judged_by = {settings(world), world / "my-vault/System/note-interface.toml"} if view else set()
    assert {path for how, path in files if how == "read" and ".git" not in path.parts} == judged_by
    assert (again, provider.read) == ([first], read) and reads_of(first) == [2 if account == "personal" else 1, 0]
    assert (comparison.documents.built, comparison.documents.vault.files_read) == (1, len(list((world / "my-vault").rglob("*.md"))))


def settings(world: Path) -> Path:
    return world / "my-vault" / DEFAULT_MANIFEST_PATH


def add(path: Path, text: str) -> None:
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8", newline="\n")


ANOTHER_ANSWER: dict[str, tuple[str, Callable[[Path], object]]] = {
    "a line of the note": ("both", lambda w: replaced(w / "my-vault" / BAKERY, "how it bakes", "how it is baked")),
    "the note's repo": ("both", lambda w: replaced(w / "my-vault" / BAKERY, "repo: Shop-Site", "repo: Other")),
    "the manifest, by the projects folder": ("both", lambda w: replaced(settings(w), (w / "code").as_posix(), (w / "home/old").as_posix())),
    "the manifest, by the project of a repo": ("personal", lambda w: add(settings(w), '\n[automation.projects]\nShop-Site = "Garden"\n')),
    "the note interface": ("both", lambda w: replaced(w / "my-vault/System/note-interface.toml", "[folders]\n",
                                                      '[folders]\narchive = "01-Projects/Bakery"\n')),
    "a declared note": ("both", lambda w: add(w / "my-vault/01-Projects/Bakery/Oven.md", "x" * 400)),
    "a declared note that is gone": ("both", lambda w: (w / "my-vault/01-Projects/Bakery/Oven.md").unlink()),
    "a file of the repo": ("both", lambda w: add(w / "code/Shop-Site/README.md", "x" * 400)),
    "a file of the repo that is gone": ("both", lambda w: (w / "code/Shop-Site/README.md").unlink()),
    "a newer version in the repo": ("both", lambda w: ui_world.write(w / "code/Shop-Site", "specs/v20/plan.md", "x" * 40)),
    "a repo that is gone": ("both", lambda w: (w / "code/Shop-Site").rename(w / "away")),
    "a new session": ("both", lambda w: [read_the_board(w, account) for account in ("", "acme")]),
    "a session that is gone": ("both", lambda w: [path.unlink() for path in newest(w).values()]),
    "a session that went on": ("both", lambda w: [grow(path, w, "README.md") for path in newest(w).values()]),
}


def newest(world: Path) -> dict[str, Path]:
    return {folder: max((world / "home" / folder).rglob("*.jsonl"), key=lambda path: path.stat().st_mtime) for folder in (".claude", ".claude-acme")}


def told(comparison: Comparison, view: AccountView | None) -> object:
    try:
        return answer(comparison, view)
    except reader.NoNote:
        return "no note"


def told_anew(world: Path, view: AccountView | None) -> object:
    """What a server that was just started says."""
    made = Comparison(ui_world.config())
    try:
        return told(made, view)
    finally:
        made.stop()


def oven_readers(world: Path) -> None:
    declare(world, "always: `README.md`, `specs/vN/plan.md`, [[Oven]], how it bakes")
    add(world / "my-vault" / BAKERY, "\n[[Beds]]\n")
    ui_world.write(world / "my-vault", "01-Projects/Bakery/Prices.md", "Prices.\n")
    for account in ("", "acme"):
        for days in range(1, 4):
            session = Session(world, "code/Shop-Site")
            session.reads("specs/v19/plan.md")
            session.reads_notes("01-Projects/Bakery/Oven.md", "01-Projects/Bakery/Prices.md")
            session.ends(account, days)
    written_a_while_ago(world)


@pytest.mark.parametrize("change", list(ANOTHER_ANSWER))
def test_what_changed_changes_the_kept_answer(world, comparison, change):
    """Each thing an answer is made of, for who is told of it: the answer is
    then the one a new server gives."""
    oven_readers(world)
    who, happens = ANOTHER_ANSWER[change]
    views: dict[str, Callable[[], AccountView | None]] = {"personal": lambda: None, "acme": lambda: acme(world)}
    before = {name: told(comparison, view()) for name, view in views.items()}
    happens(world)
    after = {name: told(comparison, view()) for name, view in views.items()}
    assert after == {name: told_anew(world, view()) for name, view in views.items()}
    assert [name for name in views if before[name] != after[name]] == (list(views) if who == "both" else [who])


@pytest.mark.parametrize("was, is_now, who", [
    (f'[accounts.acme]\nconfig_dir = "~/.claude-acme"\n{GRANT}\n', "", ["personal", "acme"]),
    (GRANT, 'grants = [{ zone = "shared/recipes", allow = ["read"] }]', ["acme"])], ids=["an account", "a grant"])
def test_what_the_lock_takes_away_is_gone_from_the_kept_answer(world, comparison, was, is_now, who):
    """The change waits in the manifest until it is approved, and then the
    lock alone changes. Without the account acme's sessions are nobody's."""
    oven_readers(world)
    replaced(settings(world), was, is_now)
    written_a_while_ago(world)
    before = {"personal": told(comparison, None), "acme": told(comparison, acme(world))}
    approved(world / "my-vault")
    after = {"personal": told(comparison, None), "acme": told(comparison, acme(world))}
    assert after == {"personal": told_anew(world, None), "acme": told_anew(world, acme(world))}
    assert [name for name in before if before[name] != after[name]] == who


def test_a_repo_whose_folder_leads_elsewhere_is_another(world, comparison):
    """Nothing under either folder changes."""
    declare(world, "always: `README.md`")
    site = world / "code/Shop-Site"
    site.rename(world / "code/first")
    ui_world.write(world / "code/second", "README.md", "x" * 40)
    ui_world.link(site, world / "code/first")
    written_a_while_ago(world)

    def size() -> int:
        said = answer(comparison)
        assert said is not None
        return said["inputs"][0]["targets"][0].get("tokens", 0)

    assert size() == 500
    unlink(site)
    ui_world.link(site, world / "code/second")
    assert size() == 10


def unlink(path: Path) -> None:
    os.rmdir(path) if os.name == "nt" else path.unlink()


def test_an_account_whose_folder_leads_to_the_personal_one_loses_its_sessions(world, comparison):
    declare(world, "always: `specs/board.md`")
    for account in ("", "acme"):
        read_the_board(world, account, days_ago=1)
    said = answer(comparison, acme(world))
    assert said is not None and said["of"] == 1
    (world / "home/.claude-acme").rename(world / "away")
    ui_world.link(world / "home/.claude-acme", world / "home/.claude")
    said = answer(comparison, acme(world))
    assert said is not None and said["of"] == 0


def refusing(monkeypatch, path: Path) -> None:
    """The refusal stands in for a file Windows holds, or too many open ones."""
    real = Path.open

    def opens(self, *args, **kwargs):
        if self == path:
            raise PermissionError(13, "Permission denied")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", opens)


def test_a_session_that_went_on_and_cant_be_opened_for_now_is_read_the_next_time(world, comparison, monkeypatch):
    declare(world, "always: `README.md`")
    path = read_the_board(world, days_ago=1)
    assert reads_of(answer(comparison)) == [0]
    grow(path, world, "README.md")
    os.utime(path, (time.time() - 60, time.time() - 60))
    with monkeypatch.context() as while_held:
        refusing(while_held, path)
        assert answer(comparison)["of"] == 0  # type: ignore[index]
    assert reads_of(answer(comparison)) == [1]


def test_a_file_of_the_repo_that_cant_be_opened_for_now_has_its_size_the_next_time(world, comparison, monkeypatch):
    declare(world, "always: `README.md`")
    written_a_while_ago(world)
    with monkeypatch.context() as while_held:
        refusing(while_held, world / "code/Shop-Site/README.md")
        said = answer(comparison)
        assert said is not None and said["inputs"][0]["targets"] == [{"said": "`README.md`", "kind": "repo", "read": 0}]
    said = answer(comparison)
    assert said is not None and said["inputs"][0]["targets"][0]["tokens"] == 500


def test_a_project_note_that_is_written_anew_while_its_sessions_are_placed_keeps_them(world, comparison, monkeypatch):
    """A pull takes a file away and puts it back."""
    declare(world, "always: `specs/board.md`")
    read_the_board(world, days_ago=1)
    note, real = world / "my-vault" / BAKERY, sessionrepo.of

    def of(*asked) -> sessionrepo.SessionRepo | None:
        text = note.read_bytes()
        note.unlink()
        try:
            return real(*asked)
        finally:
            note.write_bytes(text)

    with monkeypatch.context() as during_the_pull:
        during_the_pull.setattr(sessionrepo, "of", of)
        said = answer(comparison)
        assert said is not None and said["of"] == 0
    assert reads_of(answer(comparison)) == [1]


def test_a_folder_that_becomes_a_worktree_of_the_repo_is_placed_again(world, comparison):
    """No file of the vault changes."""
    declare(world, "always: `specs/board.md`")
    session = Session(world, "home/trees/menu")
    session.reads("specs/board.md")
    session.ends(days_ago=1)
    said = answer(comparison)
    assert said is not None and said["of"] == 0
    page_world.git(world / "code/Shop-Site", "-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                   "commit", "-q", "--allow-empty", "-m", "first")
    page_world.git(world / "code/Shop-Site", "worktree", "add", "-q", str(world / "home/trees/menu"))
    said = answer(comparison)
    assert said is not None and said["of"] == 1


def test_a_session_leaves_the_count_when_it_is_thirty_days_old(world, comparison, monkeypatch):
    """By the clock alone, in the course of one day."""
    now = dt.datetime.now().astimezone().replace(hour=12, minute=0)
    monkeypatch.setattr(changes, "_now", lambda: now)
    declare(world, "always: `specs/board.md`")
    for hours in (0, 24):
        path = read_the_board(world)
        at = (now - dt.timedelta(days=30, hours=-2 - hours)).timestamp()
        os.utime(path, (at, at))
    counts = []
    for later in (0, 1, 3):
        monkeypatch.setattr(changes, "_now", lambda later=later: now + dt.timedelta(hours=later))
        said = answer(comparison)
        assert said is not None
        counts.append(said["of"])
    assert counts == [2, 2, 1]


def test_only_the_last_written_are_read_on(world, comparison, provider, monkeypatch):
    """What a reader holds of a long session is not small."""
    monkeypatch.setattr(inputsread, "READ_ON", 1)
    declare(world, "always: `README.md`")
    paths = [read_the_board(world, days_ago=days) for days in range(3)]
    assert reads_of(answer(comparison)) == [0] and provider.from_the_start == paths
    for path, seconds_ago, from_the_start in ((paths[0], 4, paths), (paths[1], 2, [*paths, paths[1]])):
        grow(path, world, "README.md")
        os.utime(path, (time.time() - seconds_ago, time.time() - seconds_ago))
        said = answer(comparison)
        assert reads_of(said) == [1 + (path == paths[1])] and provider.from_the_start == from_the_start


def test_a_session_written_anew_is_read_from_its_start(world, comparison):
    """Its reader was at a place the new file doesn't have, or has as another."""
    declare(world, "always: `README.md`, `specs/board.md`")
    path = read_the_board(world, days_ago=1)
    assert reads_of(answer(comparison)) == [0, 1]
    other = Session(world, "code/Shop-Site", "Mend the form, all of it, and then the prices of the holiday menu")
    other.reads("README.md")
    written = other.ends()
    os.replace(written, path)
    assert reads_of(answer(comparison)) == [1, 0]
