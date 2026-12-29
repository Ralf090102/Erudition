"""A project's declared inputs against what its sessions read
(erudition/inputsread.py), on `page_world`: the Bakery's repo is
`code/Shop-Site`. The transcripts are made up in the shape
tests/test_sessions_loads.py holds against real ones."""

from __future__ import annotations

import datetime as dt
import gc
import os
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, changes, inputs, inputsread, lint, project, reader, roadmap, sessions, subagents, ui, vaultscan
from erudition.access import AccountView
from erudition.inputsread import Comparison, Reading
from erudition.manifest import DEFAULT_MANIFEST_PATH
from test_changes import GRANT, approved, opened, replaced
from test_subagents import put
from test_subagents import sub as subagents_log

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


def test_what_only_a_subagent_read_is_counted_apart():
    """In sessions that called for the input, and never beside the session's
    own read of the same file, whatever its version's folder."""
    def session(words: str, own: list[str], theirs: list[str]) -> Reading:
        return Reading(set(words.split()), reading("", *own).files, reading("", *theirs).files)

    board, old, new = "specs/board.md", "specs/v18/plan.md", "specs/v19/plan.md"
    sessions = [session("plan", [board], []), session("plan", [], [board, new]), session("plan", [old], [new, board]), session("plan", [], []),
                session("fix", [], [board, old])]
    counts = inputsread.compare(declared("when plan: `specs/BOARD.md`, `specs/vN/plan.md`", "always: `specs/v19/plan.md`"), sessions)
    assert (counts.inputs, counts.alone) == ([(4, [1, 1]), (5, [0])], [[2, 1], [2]])
    assert counts.often == [], "what a subagent read is no undeclared file"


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
                {"said": "`README.md`", "kind": "repo", "read": 2, "by_subagent": 0, "tokens": 500},
                {"said": "[[Oven|the oven]]", "kind": "note", "path": "01-Projects/Bakery/Oven.md", "read": 1, "by_subagent": 0, "tokens": 110}]},
            {"label": "when plan, version", "why": "", "matched": 3, "targets": [
                {"said": "`specs/vN/plan.md`", "kind": "repo", "read": 2, "by_subagent": 0, "tokens": 300},
                {"said": "`specs/board.md`", "kind": "repo", "read": 1, "by_subagent": 0, "tokens": 100}]},
            {"label": "when frost", "why": "", "matched": 0, "targets": [
                {"said": "`WHY.md`", "kind": "repo", "read": 0, "by_subagent": 0, "missing": True},
                {"said": "[[Nowhere]]", "kind": "note", "read": 0, "by_subagent": 0, "missing": True}]},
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
        {"said": "`README.md`", "kind": "repo", "read": 0, "by_subagent": 0}, {"said": "`WHY.md`", "kind": "repo", "read": 0, "by_subagent": 0},
        {"said": "[[Oven]]", "kind": "note", "path": "01-Projects/Bakery/Oven.md", "read": 0, "by_subagent": 0, "tokens": 110}]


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
                {"said": "[[Oven]]", "kind": "note", "path": "01-Projects/Bakery/Oven.md", "read": 3, "by_subagent": 0, "tokens": 110},
                {"said": "[[01-Projects/Bakery/Later]]", "kind": "note", "read": 0, "by_subagent": 0, "missing": True}]}],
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
            {"said": "`specs/board.md`", "kind": "repo", "read": 3, "by_subagent": 0}, {"said": "`WHY.md`", "kind": "repo", "read": 0, "by_subagent": 0}]}],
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
    ui_world.until(lambda: comparison.document(BAKERY, None) and provider.begun.is_set())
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
    read, built = [*provider.read], comparison.documents.built
    files = opened(lambda: again.append(comparison.document(BAKERY, view)), world)
    judged_by = {settings(world), world / "my-vault/System/note-interface.toml"} if view else set()
    assert {path for how, path in files if how == "read" and ".git" not in path.parts} == judged_by
    assert (again, provider.read) == ([first], read) and reads_of(first) == [2 if account == "personal" else 1, 0]
    assert (comparison.documents.built, comparison.documents.vault.files_read) == (built, len(list((world / "my-vault").rglob("*.md"))))


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_after_a_notes_change_no_other_note_is_read_to_place_the_sessions(world, comparison, account):
    """Each of their folders was once looked up in every project's note."""
    declare(world, "always: `specs/board.md`")
    for folder in ("code/Shop-Site", "code/Other", "home/old/Shop-Site/menu"):
        Session(world, folder).ends("acme")
    written_a_while_ago(world)
    view, again = acme(world) if account == "acme" else None, []
    assert answer(comparison, view)["of"] == 2  # type: ignore[index]
    oven = ui_world.write(world / "my-vault", "01-Projects/Bakery/Oven.md", "Changed.\n")
    files = opened(lambda: again.append(comparison.document(BAKERY, view)), world)
    assert {path for how, path in files if how == "read" and path.suffix == ".md"} == {oven} and again[0]["of"] == 2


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


ACCOUNT_FOLDER = {"personal": ".claude", "acme": ".claude-acme"}


def newest(world: Path) -> dict[str, Path]:
    return {folder: max((world / "home" / folder).rglob("*.jsonl"), key=lambda path: path.stat().st_mtime) for folder in ACCOUNT_FOLDER.values()}


def told(comparison: Comparison, view: AccountView | None, rel: str = BAKERY) -> object:
    """The answer, or in what way there is none."""
    try:
        return answer(comparison, view, rel)
    except (reader.NoNote, project.NotAProject, changes.NotBuilt) as exc:
        return type(exc).__name__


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


@pytest.mark.parametrize("held", ["all along", "from its reading on", "until it was read"])
def test_a_session_that_went_on_and_cant_be_opened_for_now_is_read_the_next_time(world, comparison, monkeypatch, held):
    """Its reader then says what it knew before."""
    declare(world, "always: `README.md`")
    path = read_the_board(world, days_ago=1)
    assert reads_of(answer(comparison)) == [0]
    grow(path, world, "README.md")
    os.utime(path, (time.time() - 60, time.time() - 60))
    opens, reads, is_held = Path.open, sessions.ClaudeReader.read, [held != "from its reading on"]

    def refused(self, *args, **kwargs):
        if self == path and is_held[0]:
            raise PermissionError(13, "Permission denied")
        return opens(self, *args, **kwargs)

    def read(self) -> sessions.Record:
        is_held[0] = True
        said = reads(self)
        is_held[0] = held != "until it was read"
        return said

    with monkeypatch.context() as meanwhile:
        meanwhile.setattr(Path, "open", refused)
        meanwhile.setattr(sessions.ClaudeReader, "read", read)
        assert answer(comparison)["of"] == 0  # type: ignore[index]
    assert reads_of(answer(comparison)) == [1]


def test_a_file_of_the_repo_that_cant_be_opened_for_now_has_its_size_the_next_time(world, comparison, monkeypatch):
    declare(world, "always: `README.md`")
    written_a_while_ago(world)
    with monkeypatch.context() as while_held:
        refusing(while_held, world / "code/Shop-Site/README.md")
        said = answer(comparison)
        assert said is not None and said["inputs"][0]["targets"] == [{"said": "`README.md`", "kind": "repo", "read": 0, "by_subagent": 0}]
    said = answer(comparison)
    assert said is not None and said["inputs"][0]["targets"][0]["tokens"] == 500


class Trouble:
    """What another program does to a file or folder for a while. Then it is
    as it was, its time too."""

    def __init__(self, path: Path, kind: str):
        self.path, self.kind, self.is_on = path, kind, False
        self.away = Path.home() / "taken-away"

    def begins(self) -> None:
        assert not self.is_on
        self.is_on, self.was = True, self.path.stat()
        if self.kind == "can't be opened":
            self.path.chmod(0)
        elif self.kind == "is gone":
            self.path.rename(self.away)
        else:
            self.whole = self.path.read_bytes()
            self.holds(self.whole[:len(self.whole) // 2])

    def ends(self) -> None:
        if not self.is_on:
            return
        self.is_on = False
        if self.kind == "can't be opened":
            self.path.chmod(self.was.st_mode)
        elif self.kind == "is gone":
            self.away.rename(self.path)
        else:
            self.holds(self.whole)
        os.utime(self.path, ns=(self.was.st_atime_ns, self.was.st_mtime_ns))

    def holds(self, content: bytes) -> None:
        """Written in place: git hides a worktree's `.git` on Windows, which
        opens no hidden file with "wb"."""
        with self.path.open("r+b") as file:
            file.write(content)
            file.truncate()


def ask_while(trouble: Trouble, when: str, comparison: Comparison, view: AccountView | None, monkeypatch) -> object:
    """Ask during the trouble. One "after the look" begins once the vault was
    looked at, and is over whenever that is looked at again."""
    if when == "all the time":
        trouble.begins()
        said = told(comparison, view)
        trouble.ends()
        return said
    real = vaultscan.Kept.scan

    def scan(self, max_age: float = 0) -> vaultscan.Scan:
        trouble.ends()
        found = real(self, max_age)
        trouble.begins()
        return found

    with monkeypatch.context() as meanwhile:
        meanwhile.setattr(vaultscan.Kept, "scan", scan)
        said = told(comparison, view)
    trouble.ends()
    return said


@pytest.mark.skipif(os.name == "nt", reason="Windows has no file mode that keeps its owner out")
@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("when", ["all the time", "after the look"])
def test_a_folder_that_a_session_only_passed_through_is_asked_again(world, comparison, monkeypatch, when, account):
    """No session started in that worktree, so nothing else looks at it."""
    declare(world, "always: `specs/board.md`")
    page_world.git(world / "code/Shop-Site", "-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                   "commit", "-q", "--allow-empty", "-m", "first")
    page_world.git(world / "code/Shop-Site", "worktree", "add", "-q", str(world / "home/trees/menu"))
    went = Session(world, "code/Shop-Site")
    went.goes_to("home/trees/menu")
    went.reads("specs/board.md")
    went.ends("acme", days_ago=1)
    written_a_while_ago(world)
    view = acme(world) if account == "acme" else None
    ask_while(Trouble(world / "home/trees/menu/.git", "can't be opened"), when, comparison, view, monkeypatch)
    assert reads_of(answer(comparison, view)) == [1]


PLACED_BY = {
    "the project's note": "my-vault/01-Projects/Bakery/Bakery.md", "the project's folder/": "my-vault/01-Projects/Bakery",
    "the manifest": f"my-vault/{DEFAULT_MANIFEST_PATH}", "the note interface": "my-vault/System/note-interface.toml",
    "the worktree's .git": "home/trees/menu/.git", "the worktree/": "home/trees/menu",
    "what git keeps of the worktree": "code/Shop-Site/.git/worktrees/menu/commondir",
    "the repo's .git/": "code/Shop-Site/.git", "the repo/": "code/Shop-Site", "the projects folder/": "code"}
"""What says whose a session's folder is, and where the files it named lie: a
`/` ends the name of a folder."""


def sessions_everywhere(world: Path) -> None:
    """Of each account one in the repo, one in a worktree, one in a worktree
    that is gone, and one that went from the first to the second."""
    declare(world, "always: `specs/board.md`")
    page_world.git(world / "code/Shop-Site", "-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                   "commit", "-q", "--allow-empty", "-m", "first")
    page_world.git(world / "code/Shop-Site", "worktree", "add", "-q", str(world / "home/trees/menu"))
    for account in ("", "acme"):
        for folder in ("code/Shop-Site", "home/trees/menu", "home/.t3/worktrees/Shop-Site/menu-1f2e"):
            session = Session(world, folder)
            session.reads("specs/board.md")
            session.ends(account, days_ago=1)
        went = Session(world, "code/Shop-Site")
        went.goes_to("home/trees/menu")
        went.reads("specs/board.md")
        went.ends(account, days_ago=2)
    written_a_while_ago(world)


@pytest.mark.parametrize("read, kind", [(read, kind) for read in PLACED_BY for kind in ("can't be opened", "is gone", "is half written")
                                        if not (read.endswith("/") and kind == "is half written")])
def test_no_trouble_while_a_session_is_placed_outlives_it(world, monkeypatch, read, kind):
    """Afterwards each answer is the one a new server gives, whatever else
    changed since: nothing of what was found meanwhile is left."""
    if kind == "can't be opened" and os.name == "nt":
        pytest.skip("Windows has no file mode that keeps its owner out")
    sessions_everywhere(world)
    wrong = []
    for account, view in (("personal", None), ("acme", acme(world))):
        for when in ("all the time", "after the look"):
            asked, trouble = Comparison(ui_world.config()), Trouble(world / PLACED_BY[read], kind)
            try:
                ask_while(trouble, when, asked, view, monkeypatch)
                for what, happens in (("right after", lambda: None),
                                      ("after another note changed", lambda: add(world / "my-vault/01-Projects/Garden/Garden.md", "More.\n")),
                                      ("after a session went on", lambda account=account: grow(newest(world)[ACCOUNT_FOLDER[account]], world, "README.md"))):
                    happens()
                    said, right = told(asked, view), told_anew(world, view)
                    assert isinstance(right, dict) and right["of"] == (8 if view is None else 4)
                    if said != right:
                        wrong.append((account, when, what, said))
            finally:
                trouble.ends()
                asked.stop()
    assert not wrong


@pytest.mark.parametrize("name", ["Bakery", "Oven", "Prices"])
def test_an_accounts_right_that_couldnt_be_judged_for_a_moment_is_judged_again(world, monkeypatch, name):
    """The project's note, a declared one, and one that is read often. A right
    is judged by where the note's path leads, and is refused when that can't
    be told. The refusal stands in for a folder that can't be entered: Python
    3.12 and older raise for it. It comes at each of the judgements in turn."""
    oven_readers(world)
    written_a_while_ago(world)
    view, note, real = acme(world), (world / f"my-vault/01-Projects/Bakery/{name}.md").resolve(), Path.is_symlink
    right, wrong, was_reached, turn = told_anew(world, view), [], True, 0
    assert isinstance(right, dict) and right["of"] and "Oven" in str(right["inputs"]) and "Prices" in str(right["undeclared"])
    while was_reached:
        left, asked = [turn], Comparison(ui_world.config())

        def refuses(self, left=left):
            if self == note:
                left[0] -= 1
                if left[0] == -1:
                    raise PermissionError(13, "Permission denied")
            return real(self)

        with monkeypatch.context() as meanwhile:
            meanwhile.setattr(Path, "is_symlink", refuses)
            told(asked, view)
        was_reached = left[0] < 0
        if (said := told(asked, view)) != right:
            wrong.append((turn, said))
        asked.stop()
        turn += 1
    assert turn > 1 and not wrong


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


def test_a_folder_that_comes_to_lead_into_the_vault_is_the_repos_no_more(world, comparison):
    """By its path it is in the repo all the while."""
    declare(world, "always: `specs/board.md`")
    drafts = world / "code/Shop-Site/drafts"
    drafts.mkdir()
    session = Session(world, "code/Shop-Site/drafts")
    session.reads(str(world / "code/Shop-Site/specs/board.md"))
    session.ends(days_ago=1)
    written_a_while_ago(world)
    said = [told(comparison, None)]
    drafts.rmdir()
    ui_world.link(drafts, world / "my-vault/01-Projects/Garden")
    said.append(told(comparison, None))
    assert [isinstance(one, dict) and one["of"] for one in said] == [1, 0] and said[1] == told_anew(world, None)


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


IN_PLACE = {
    "of the same size": ("first-one.md", "other-one.md"),
    "that is shorter": ("first-one.md", "o.md"),
    "with another folder": ("Shop-Site", "Shop-Gone"),
}


@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("went_on", [False, True])
@pytest.mark.parametrize("edit", list(IN_PLACE))
def test_a_transcript_edited_in_place_is_read_whole_again(world, comparison, edit, went_on, account):
    """Its end is as it was, far from what was changed; or lines were added
    to it as well."""
    was, is_now = IN_PLACE[edit]
    declare(world, "always: `docs/first-one.md`, `docs/other-one.md`, `docs/o.md`")
    view = acme(world) if account == "acme" else None
    session = Session(world, "code/Shop-Site")
    session.reads("docs/first-one.md", *(f"docs/page-{n}.md" for n in range(20)))
    path = session.ends("acme", days_ago=1)
    assert reads_of(answer(comparison, view)) == [1, 0, 0]
    text = path.read_text(encoding="utf-8")
    assert was in text[:-2000]
    path.write_text(text.replace(was, is_now), encoding="utf-8", newline="\n")
    if went_on:
        grow(path, world, "README.md")
    os.utime(path, (time.time() - 60, time.time() - 60))
    said = answer(comparison, view)
    assert said == told_anew(world, view) and reads_of(said) != [1, 0, 0]


def test_a_transcript_that_grew_as_it_was_read_and_was_then_edited_is_read_again(world, comparison, monkeypatch):
    """What was edited came while it was read, so no look had seen it."""
    declare(world, "always: `docs/first-one.md`, `docs/other-one.md`")
    session = Session(world, "code/Shop-Site")
    session.reads("README.md")
    path, real, opened_once = session.ends(days_ago=1), sessions.ClaudeCode.open, []

    def opens(self, transcript):
        if not opened_once:
            opened_once.append(True)
            grow(path, world, "docs/first-one.md", *(f"docs/page-{n}.md" for n in range(20)))
            os.utime(path, (time.time() - 120, time.time() - 120))
        return real(self, transcript)

    monkeypatch.setattr(sessions.ClaudeCode, "open", opens)
    assert reads_of(answer(comparison)) == [1, 0] and opened_once
    path.write_text(path.read_text(encoding="utf-8").replace("first-one", "other-one"), encoding="utf-8", newline="\n")
    os.utime(path, (time.time() - 60, time.time() - 60))
    assert reads_of(answer(comparison)) == [0, 1]


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_session_written_to_as_it_is_read_is_read_on(world, comparison, provider, monkeypatch, when):
    """A long one that runs is written to in most of its readings. Read from
    its start each time, one of 50 MB took seconds at every question."""
    declare(world, "always: `README.md`")
    path, real = read_the_board(world, days_ago=1), sessions.ClaudeReader.read

    def reads(self):
        if when == "after":
            record = real(self)
        grow(path, world, "README.md")
        return real(self) if when == "before" else record

    monkeypatch.setattr(sessions.ClaudeReader, "read", reads)
    for turn in range(4):
        os.utime(path, (time.time() - 60 + turn, time.time() - 60 + turn))
        assert reads_of(answer(comparison)) == [int(when == "before" or turn > 0)]
    assert provider.from_the_start == [path]


def test_a_transcript_edited_as_it_is_read_is_read_again(world, comparison, monkeypatch):
    """Right after its last line was read, so this answer still has it as it was."""
    declare(world, "always: `docs/first-one.md`, `docs/other-one.md`")
    session = Session(world, "code/Shop-Site")
    session.reads("docs/first-one.md", *(f"docs/page-{n}.md" for n in range(20)))
    path, real, edited = session.ends(days_ago=1), sessions.ClaudeReader.read, []

    def reads(self):
        record = real(self)
        if not edited:
            edited.append(True)
            path.write_text(path.read_text(encoding="utf-8").replace("first-one", "other-one"), encoding="utf-8", newline="\n")
        return record

    monkeypatch.setattr(sessions.ClaudeReader, "read", reads)
    assert reads_of(answer(comparison)) == [1, 0] and edited
    os.utime(path, (time.time() - 60, time.time() - 60))
    assert reads_of(answer(comparison)) == [0, 1]


def not_the_projects(world: Path) -> dict[str, Path]:
    """A session of another repo, one in no repo, and one that a program ran,
    which is none that counts."""
    ran = Session(world, "code/Shop-Site")
    ran.lines.clear()
    ran.base["entrypoint"] = "sdk-cli"
    ran.prompt("Plan the version")
    return {name: session.ends(days_ago=1) for name, session in {
        "another repo's": Session(world, "code/Other"), "no repo's": Session(world, "home/notes"), "a program's": ran}.items()}


def test_a_session_of_no_concern_that_grew_leaves_the_answer_kept(world, comparison):
    declare(world, "always: `specs/board.md`")
    read_the_board(world, days_ago=1)
    paths = not_the_projects(world)
    written_a_while_ago(world)
    first, built_again = answer(comparison), []
    for name in ("nobody's", *paths):
        if name in paths:
            grow(paths[name], world, "README.md")
            os.utime(paths[name], (time.time() - 60, time.time() - 60))
            assert answer(comparison) == first
        built = comparison.documents.built
        assert [comparison.document(BAKERY, None) for _ in range(3)] == [first] * 3
        if comparison.documents.built != built:
            built_again.append(name)
    assert not built_again


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_kept_answers_hold_one_state_of_the_vault_alive(world, comparison, account):
    """Each project is asked about after another change of the vault, and so
    are a note that is no project and one that isn't there."""
    view, vault = acme(world) if account == "acme" else None, world / "my-vault"
    read_the_board(world, "acme", days_ago=1)
    asked = [BAKERY, "01-Projects/Bakery/Oven.md", "01-Projects/Nope/Nope.md", *(f"01-Projects/Stand-{n}/Stand-{n}.md" for n in range(8))]
    declare(world, "always: `specs/board.md`")
    if view is None:
        for rel in asked[3:]:
            ui_world.write(vault, rel, note_text("always: `specs/board.md`, [[Oven]]"))
    written_a_while_ago(world)
    said = []
    for n, rel in enumerate(asked):
        ui_world.write(vault, "01-Projects/Bakery/Oven.md", f"Changed {n} times.\n")
        said.append(told(comparison, view, rel))
    gc.collect()
    alive = [one for one in gc.get_objects() if isinstance(one, vaultscan.Scan) and one.vault == vault]
    assert len(alive) == 1 and said[1:3] == ["NotAProject", "NoNote"]
    assert [isinstance(one, dict) for one in said].count(True) == (1 if view else 9)


@pytest.mark.parametrize("what", ["the file", "its folder"])
def test_a_session_that_comes_to_lead_to_another_accounts_counts_no_more(world, comparison, what):
    """acme's own file, or the folder it is in, becomes a link to the
    personal account's: acme gets none of it."""
    declare(world, "always: `specs/board.md`, `README.md`")
    own, personal = read_the_board(world, "acme", days_ago=1), Session(world, "code/Shop-Site")
    personal.reads("README.md")
    target = personal.ends(days_ago=1)
    assert reads_of(answer(comparison, acme(world))) == [1, 0]
    if what == "the file":
        own.unlink()
        try:
            own.symlink_to(target)
        except OSError as exc:
            pytest.skip(f"can't create a link here: {exc}")
    else:
        own.parent.rename(world / "away")
        ui_world.link(own.parent, target.parent)
    said = answer(comparison, acme(world))
    assert said is not None and (said["of"], reads_of(said)) == (0, [0, 0]) and said == told_anew(world, acme(world))


def test_a_session_counts_no_more_when_its_accounts_folder_comes_to_lead_past_it(world, comparison):
    """The session's file stays where it was, and acme's folder leads
    there no longer: only a link in it does."""
    declare(world, "always: `specs/board.md`")
    folder, store = read_the_board(world, "acme", days_ago=1).parents[2], world / "store"
    folder.rename(store)
    ui_world.link(folder, store)
    said = [told(comparison, acme(world))]
    folder.rmdir() if os.name == "nt" else folder.unlink()
    folder.mkdir()
    ui_world.link(folder / "projects", store / "projects")
    said.append(told(comparison, acme(world)))
    assert [isinstance(one, dict) and one["of"] for one in said] == [1, 0] and said[1] == told_anew(world, acme(world))


def test_the_repo_is_said_to_be_here_or_away_when_nothing_else_tells(world, comparison):
    """No file of it is declared, and no session was in it."""
    declare(world, "always: [[Oven]]")
    written_a_while_ago(world)
    said, site = [], world / "code/Shop-Site"
    for happens in (lambda: None, lambda: site.rename(world / "away"), lambda: (world / "away").rename(site)):
        happens()
        said.append(answer(comparison))
    assert [one and one["repo"] for one in said] == ["here", "away", "here"]


# --- the subagents (v21/14) -----------------------------------------------------------------


def subagent_of(session: Path, name: str, cwd: Path, *paths: str, ago: float = 1) -> Path:
    """A subagent of the session that ran in `cwd` and read these there."""
    log = subagents_log(str(cwd))
    for path in paths:
        log.tool("Read", {"file_path": str(cwd / path)}, "text")
    return put(session, name, log, f"toolu_{name}", ago)


def alone_of(said: dict | None) -> list[int]:
    assert said is not None and said["state"] == "ready"
    return [target["by_subagent"] for one in said["inputs"] for target in one["targets"]]


def test_each_input_says_how_often_a_subagent_alone_read_it(world, comparison):
    """Six sessions: one read the board itself, two left it to a subagent,
    one did both, one neither, and one that didn't call for the plan left
    that to a subagent. The first number and the undeclared files are the
    same as without the subagents."""
    repo = world / "code/Shop-Site"
    declare(world, "always: `specs/board.md`, [[Oven]]", "when plan: `specs/vN/plan.md`")

    def session(prompt: str, *own: str) -> Path:
        log = Session(world, "code/Shop-Site", prompt)
        log.reads("README.md", *own)
        return log.ends()

    paths = [session("Plan it", "specs/board.md"), session("Plan it"), session("Plan it"), session("Plan it", "specs/board.md"),
             session("Plan it"), session("Fix it")]
    before = answer(comparison)
    assert (reads_of(before), alone_of(before)) == ([2, 0, 0], [0, 0, 0])
    for n, path in enumerate(paths[1:4]):
        subagent_of(path, "a", repo, "specs/board.md", "docs/far.md", ago=n)
        subagent_of(path, "b", repo, "specs/v19/plan.md", str(world / "my-vault/01-Projects/Bakery/Oven.md"), ago=n)
    subagent_of(paths[5], "c", repo, "specs/v18/plan.md")
    said = answer(comparison)
    assert (reads_of(said), alone_of(said)) == ([2, 0, 0], [2, 3, 3])
    assert said is not None and before is not None and said["undeclared"] == before["undeclared"] == [{"name": "README.md", "sessions": 6, "tokens": 500}]
    assert [one["matched"] for one in said["inputs"]] == [6, 5]


def test_a_subagent_in_a_worktree_of_its_own_read_the_repos_file(world, comparison):
    declare(world, "always: `specs/board.md`")
    path = Session(world, "code/Shop-Site").ends()
    subagent_of(path, "a", world / "code/Shop-Site/.claude/worktrees/agent-a", "specs/board.md")
    assert alone_of(answer(comparison)) == [1]


def test_every_folder_a_subagent_was_in_places_its_files(world, comparison):
    declare(world, "always: `specs/board.md`")
    path, inner = Session(world, "code/Shop-Site").ends(), world / "code/Shop-Site/.claude/worktrees/agent-a"
    log = subagents_log(str(world / "code/Other"))
    log.base = {**log.base, "cwd": str(inner)}
    log.tool("Read", {"file_path": str(inner / "specs/board.md")}, "text")
    put(path, "a", log, "toolu_1")
    assert alone_of(answer(comparison)) == [1]


def test_a_subagents_worktree_places_none_of_the_sessions_own_files(world, comparison):
    """The first number stays what it was: the session was never in it."""
    declare(world, "always: `specs/board.md`")
    log, inner = Session(world, "code/Shop-Site"), "code/Shop-Site/.claude/worktrees/agent-a"
    log.reads(str(world / inner / "specs/board.md"))
    path = log.ends()
    before = reads_of(answer(comparison))
    subagent_of(path, "a", world / inner, "README.md")
    said = answer(comparison)
    assert before == reads_of(said) == alone_of(said) == [0]


def test_a_subagent_that_comes_or_goes_on_later_is_noticed(world, comparison, provider):
    """The session's own transcript is as it was, and isn't read again."""
    repo = world / "code/Shop-Site"
    declare(world, "always: `specs/board.md`, `README.md`")
    path = read_nothing(world)
    ui_world.let_the_clock_tick()
    assert alone_of(answer(comparison)) == [0, 0] and provider.read == [path]
    subagent_of(path, "a", repo, "specs/board.md")
    assert alone_of(answer(comparison)) == [1, 0]
    subagent_of(path, "a", repo, "specs/board.md", "README.md")
    assert alone_of(answer(comparison)) == [1, 1]
    subagent_of(path, "b", repo, "specs/board.md")
    for file in path.with_suffix("").rglob("agent-a*"):
        file.unlink()
    assert alone_of(answer(comparison)) == [1, 0] and provider.read == [path]


def read_nothing(world: Path) -> Path:
    return Session(world, "code/Shop-Site").ends()


def test_a_kept_answer_opens_no_subagents_file(world, comparison):
    declare(world, "always: `specs/board.md`")
    path = read_nothing(world)
    subagent_of(path, "a", world / "code/Shop-Site", "specs/board.md")
    ui_world.let_the_clock_tick()
    kept = answer(comparison)
    assert {how for how, _ in opened(lambda: comparison.document(BAKERY, None), path.parent)} <= {"listed"}
    assert comparison.document(BAKERY, None) is kept


def test_a_subagents_file_that_cant_be_opened_for_now_is_read_the_next_time(world, comparison, monkeypatch):
    """The refusal stands in for a file that Windows holds."""
    declare(world, "always: `specs/board.md`")
    held = subagent_of(read_nothing(world), "a", world / "code/Shop-Site", "specs/board.md")
    real = Path.open

    def refuses(self, *args, **kwargs):
        if self == held:
            raise PermissionError(13, "Permission denied")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refuses)
    assert alone_of(answer(comparison)) == [0]
    monkeypatch.setattr(Path, "open", real)
    assert alone_of(answer(comparison)) == [1]


def test_a_subagents_folder_that_cant_be_listed_for_now_is_listed_the_next_time(world, comparison, monkeypatch):
    """The refusal stands in for a folder that Windows holds from the moment
    on when its files are to be read."""
    declare(world, "always: `specs/board.md`")
    held, scandir, look = subagent_of(read_nothing(world), "a", world / "code/Shop-Site", "specs/board.md").parent, os.scandir, subagents.look

    def refuses(path=".", *args):
        if Path(os.fspath(path)) == held:
            raise PermissionError(13, "Permission denied")
        return scandir(path, *args)

    def looks_while_held(*args) -> subagents.Found:
        with monkeypatch.context() as holding:
            holding.setattr(os, "scandir", refuses)
            return look(*args)

    ui_world.let_the_clock_tick()
    monkeypatch.setattr(subagents, "look", looks_while_held)
    assert alone_of(answer(comparison)) == [0]
    monkeypatch.setattr(subagents, "look", look)
    assert alone_of(answer(comparison)) == [1]


def test_an_account_is_told_of_its_own_subagents_and_of_no_hidden_note(world, comparison):
    """Its session's subagent read a note it may not see, which is neither
    declared to it nor counted; the personal account's subagents are none of
    its own, also when a link of its own leads to them: that folder isn't
    even listed."""
    declare(world, "always: `specs/board.md`, [[Garden]], [[Oven]]")
    vault, repo = world / "my-vault", world / "code/Shop-Site"
    mine = Session(world, "code/Shop-Site").ends()
    subagent_of(mine, "a", repo, "specs/board.md", str(vault / "01-Projects/Bakery/Oven.md"))
    theirs, linked = (Session(world, "code/Shop-Site").ends("acme") for _ in range(2))
    subagent_of(theirs, "a", repo, str(vault / "01-Projects/Garden/Garden.md"), str(vault / "01-Projects/Bakery/Oven.md"))
    linked.with_suffix("").mkdir()
    ui_world.link(linked.with_suffix("") / "subagents", mine.with_suffix("") / "subagents")
    said: list = []
    looked_at = opened(lambda: said.append(answer(comparison, acme(world))), world)
    assert not [path for _, path in looked_at if path.is_relative_to(mine.with_suffix("")) or path.is_relative_to(linked.with_suffix("") / "subagents")]
    assert [(target["said"], target["by_subagent"]) for one in said[0]["inputs"] for target in one["targets"]] == [("`specs/board.md`", 0), ("[[Oven]]", 1)]
    assert alone_of(answer(comparison)) == [1, 1, 2]
