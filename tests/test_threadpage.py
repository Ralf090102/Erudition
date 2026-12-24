"""A thread's binding, its project, and this machine's settings and counts
(erudition/threadpage.py), on `page_world`. What the routes answer is in
tests/test_ui_routes.py."""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import sys
import os
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, changes, refusals, sessions, threadpage
from erudition.access import AccountView
from page_world import BAKERY, GARDEN

NOW = dt.datetime.now().astimezone()
TODAY = dt.date(2026, 3, 10)


@pytest.fixture
def vault(tmp_path, monkeypatch):
    return page_world.build(tmp_path, monkeypatch)


@pytest.fixture
def acme(vault):
    lock = access.load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    return AccountView("acme", lock, vault)


def binding(vault: Path, thread: str) -> Path:
    return threadpage._file(vault, thread, ".json")


def page(vault: Path, thread: str, view: AccountView | None = None) -> dict:
    return threadpage.Threads(ui_world.config()).document(thread, view, ui_world.NOW)


def test_the_account_is_the_one_whose_folder_holds_the_transcript(vault, acme):
    found = threadpage.lookup(vault, "thread-bakery")
    assert found is not None and (found.account, found.provider, found.transcript.stem) == ("acme", "claude", BAKERY)
    assert set(json.loads(binding(vault, "thread-bakery").read_text(encoding="utf-8"))) == {"thread", "transcript", "provider", "at"}
    own = threadpage.lookup(vault, "thread-garden")
    assert own is not None and own.account == "personal"
    assert threadpage.lookup(vault, "thread-bakery", acme) == found and threadpage.lookup(vault, "thread-garden", acme) is None


@pytest.mark.parametrize("thread, changes", [
    ("thread-garden", {"account": "acme"}),
    ("thread-bakery", {"thread": "another"}),
    ("thread-bakery", {"transcript": "{home}/.claude-acme/projects/-code/notes.jsonl"}),
    ("thread-bakery", {"transcript": "{home}/.claude-acme/projects/../../.claude/projects/-code/" + GARDEN + ".jsonl"}),
    ("thread-bakery", {"transcript": "{home}/elsewhere/" + BAKERY + ".jsonl"}),
    ("thread-bakery", {"transcript": "a\x00b"}),
    ("thread-bakery", {"transcript": 3}),
    ("thread-bakery", {"at": None}),
])
def test_a_forged_file_shows_an_account_nothing_of_another(vault, acme, tmp_path, thread, changes):
    """The account it claims counts for nothing, and a path that leaves the
    account's folder is where it really leads."""
    path = binding(vault, thread)
    changes = {key: value.replace("{home}", str(tmp_path / "home")) if isinstance(value, str) else value
               for key, value in changes.items()}
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **changes}), encoding="utf-8")
    assert threadpage.lookup(vault, thread, acme) is None
    document = page(vault, thread, acme)
    assert (document["state"], document["title"], document["account"]) == ("unknown", None, None)


@pytest.mark.skipif(os.name == "nt", reason="a link needs a right Windows doesn't give by default")
def test_a_link_out_of_the_accounts_folder_is_followed(vault, acme, tmp_path):
    link = tmp_path / "home/.claude-acme/projects/-code" / f"{GARDEN}.jsonl"
    link.symlink_to(tmp_path / "home/.claude/projects/-code" / f"{GARDEN}.jsonl")
    threadpage.bind(vault, "thread-linked", str(link))
    assert threadpage.lookup(vault, "thread-linked", acme) is None
    assert [row["thread"] for row in active_rows(vault, acme)] == ["thread-bakery"]
    own = tmp_path / "home/.claude-acme/projects"
    own.rename(own.with_name("moved"))
    own.symlink_to(tmp_path / "home/.claude/projects", target_is_directory=True)
    assert threadpage.config_dirs(vault, acme) == {} and active_rows(vault, acme) == []


def active_rows(vault: Path, view: AccountView) -> list[dict]:
    """`/api/active`'s rows for `view`, a minute after the newest session's
    last write; T3 Code answers nothing."""
    threads = threadpage.Threads(ui_world.config())
    writes = [sessions._timestamp(threads._record(bound).updated)
              for bound in map(lambda thread: threadpage.lookup(vault, thread), ("thread-garden", "thread-bakery"))
              if bound is not None]
    now = max(stamp for stamp in writes if stamp is not None) + dt.timedelta(minutes=1)
    return threads.active(view, dict(threadpage.DEFAULTS), now, lambda thread: None)


def test_a_folder_two_accounts_share_is_shown_to_the_personal_one_only(vault, acme):
    shared = dataclasses.replace(acme.table.accounts["acme"], config_dir="~/.claude")
    view = AccountView("acme", dataclasses.replace(acme.table, accounts={**acme.table.accounts, "acme": shared}), vault)
    assert threadpage.config_dirs(vault, view) == {}
    assert threadpage.lookup(vault, "thread-garden", view) is None


def test_a_thread_belongs_to_the_session_that_started_in_it_last(vault, acme, tmp_path):
    threadpage.bind(vault, "thread-bakery", str(tmp_path / "home/.claude/projects/-code" / f"{GARDEN}.jsonl"))
    assert threadpage.lookup(vault, "thread-bakery", acme) is None
    assert page(vault, "thread-bakery")["title"] == "Plan the beds"


def test_old_threads_are_forgotten_with_their_marks(vault):
    for thread in ("thread-garden", "thread-bakery", "never-bound"):
        threadpage.mark_opened(vault, thread)
    long_ago = NOW.timestamp() - 61 * 86400
    opened = {thread: binding(vault, thread).with_suffix(".opened") for thread in ("thread-garden", "thread-bakery", "never-bound")}
    for path in (binding(vault, "thread-garden"), *opened.values()):
        os.utime(path, (long_ago, long_ago))
    threadpage.bind(vault, "new", "x")
    left = {path.name for path in (vault / ".erudition/threads").iterdir()}
    assert left == {binding(vault, "new").name, binding(vault, "thread-bakery").name, opened["thread-bakery"].name}


def test_a_transcript_that_is_not_written_yet_or_is_gone(vault, tmp_path):
    missing = tmp_path / "home/.claude/projects/-code/33333333-2222-4333-8444-555555555555.jsonl"
    threadpage.bind(vault, "new", str(missing))
    assert page(vault, "new")["state"] == "waiting"
    path = binding(vault, "new")
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "at": "2026-01-01T00:00:00+00:00"}), encoding="utf-8")
    document = page(vault, "new")
    assert document["state"] == "unreadable" and document["provider"] == "claude" and len(document["drafts"]) == 2


def test_a_session_of_a_program_without_an_adapter_is_unknown_with_the_rest_shown(vault):
    path = binding(vault, "thread-garden")
    path.write_text(path.read_text(encoding="utf-8").replace('"claude"', '"codex"'), encoding="utf-8")
    document = page(vault, "thread-garden")
    assert (document["state"], document["provider"], len(document["drafts"])) == ("unknown", "codex", 2)


def test_the_story_is_the_newest_300(vault, tmp_path):
    log = page_world.Transcript(GARDEN, tmp_path / "code/Garden")
    for n in range(301):
        for kind, block in (("assistant", {"type": "tool_use", "id": f"t{n}", "name": "Read", "input": {"file_path": str(vault / f"{n}.md")}}),
                            ("user", {"type": "tool_result", "tool_use_id": f"t{n}", "content": "ok"})):
            log.lines.append(json.dumps({**log.base, "type": kind, "timestamp": "2026-03-10T07:00:00Z", "message": {"content": [block]}}))
    log.save(tmp_path / "home/.claude")
    story = page(vault, "thread-garden")["story"]
    assert len(story["events"]) == 300 and story["more"] is True
    assert (story["events"][0]["path"], story["events"][-1]["path"]) == ("300.md", "1.md")


def test_commands_are_told_apart_from_the_story(vault, tmp_path):
    """250 commands take no place of an event, and the newest 200 are kept."""
    log = page_world.garden_session(vault, tmp_path / "code")
    log.save(tmp_path / "home/.claude")
    before = page(vault, "thread-garden")["story"]
    for n in range(250):
        call = {"type": "tool_use", "id": f"c{n}", "name": "Bash", "input": {"command": f"make planted-{n}"}}
        log.lines.append(json.dumps({**log.base, "type": "assistant", "timestamp": f"2026-03-10T08:{n // 60:02}:{n % 60:02}Z", "message": {"content": [call]}}))
    log.save(tmp_path / "home/.claude")
    story = page(vault, "thread-garden")["story"]
    assert (story["events"], story["more"]) == (before["events"], before["more"])
    assert (len(story["commands"]), story["commands_more"]) == (200, len(before["commands"]) + 50)
    assert story["commands"][0] == {"kind": "command", "at": "2026-03-10T08:04:09Z", "said": "make planted-249"}
    assert story["commands"][-1]["said"] == "make planted-50"
    kept = [path for path in (vault / ".erudition").rglob("*") if path.is_file()]
    assert kept and not [path for path in kept if b"planted-" in path.read_bytes()]


def ran(log: page_world.Transcript, n: int, command: str, folder: str | None = None, name: str = "Bash", key: str = "command") -> None:
    """A command that returned well, the `n`th second after nine, or what
    another tool was given."""
    base = {**log.base, **({"cwd": folder} if folder else {}), "timestamp": f"2026-03-10T09:{n // 60:02}:{n % 60:02}Z"}
    call = {"type": "tool_use", "id": f"ran{n}", "name": name, "input": {key: command}}
    done = {"type": "tool_result", "tool_use_id": f"ran{n}", "content": "ok"}
    log.lines += [json.dumps({**base, "type": "assistant", "message": {"content": [call]}}),
                  json.dumps({**base, "type": "user", "message": {"content": [done]}})]


def test_a_mark_loses_a_files_name_once_the_account_may_no_longer_know_of_it(vault, acme, tmp_path):
    """The ridge is kept as long as the transcript is as it was; who may see
    what it names is asked at each look."""
    (tmp_path / "elsewhere").mkdir(exist_ok=True)
    log = page_world.Transcript(BAKERY, tmp_path / "elsewhere")
    for n in range(1, 4):
        log.tool("Read", {"file_path": str(tmp_path / f"code/Shop-Site/plan-{n}.md")}, "x" * 4000, 20_000 * n)
    log.save(tmp_path / "home/.claude-acme")
    documents, threads = changes.Documents(vault), threadpage.Threads(ui_world.config())
    assert threads.split("thread-bakery", acme)

    def named() -> set[str]:
        def build(sources: changes.Sources) -> dict:
            view = dataclasses.replace(acme, scan=sources.scan)
            return {"rows": threads.active(view, threadpage.DEFAULTS, ui_world.NOW, {}.get, sources=sources)}

        rows = documents.ask("acme", "home", acme.table, build, documents.look()).content["rows"]
        return {mark["label"] for mark in rows[0]["ridge"]["marks"]}

    assert {"plan-1.md", "plan-2.md"} < named()
    page_world.git(tmp_path / "code/Shop-Site", "remote", "set-url", "origin", "https://github.com/me/shop.git")
    assert named() == {threadpage.HIDDEN_FILE, sessions.UNSEEN}


def test_routine_commands_are_counted_and_asked_for_apart(vault, acme, tmp_path):
    """They take no place of a command. The newest 200 are given when asked
    for, and a thread that isn't the viewer's has none."""
    log = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site")
    for n in range(500):
        ran(log, n, f"ls planted-{n}" if n % 2 else f"make planted-{n}")
    log.save(tmp_path / "home/.claude-acme")
    threads = threadpage.Threads(ui_world.config())
    story = page(vault, "thread-bakery")["story"]
    assert (len(story["commands"]), story["commands_more"], story["routine"]) == (200, 50, 250)
    assert {command["said"].split()[0] for command in story["commands"]} == {"make"}
    routine = threads.routine("thread-bakery", None)
    assert (len(routine["commands"]), routine["more"]) == (200, 50)
    assert routine["commands"][0] == {"kind": "command", "at": "2026-03-10T09:08:19Z", "said": "ls planted-499", "failed": False, "routine": True}
    assert routine["commands"][-1]["said"] == "ls planted-101"
    assert {command["said"] for command in threads.routine("thread-bakery", acme)["commands"]} == {"ls"}
    for thread, view in (("thread-garden", acme), ("thread-none", acme), ("thread-none", None)):
        assert threads.routine(thread, view) == {"commands": [], "more": 0}


def notes_read(story: dict) -> list[tuple]:
    return [(event["path"], event.get("folder"), event.get("searched", False)) for event in story["events"] if event["kind"] == "read"]


@pytest.mark.parametrize("tool", ["Bash", "Read"])
def test_an_account_is_told_of_the_notes_it_may_know_of_and_of_no_other(vault, acme, tmp_path, tool):
    """Its repo's, its config folder's, a vault note it may read. Of the rest
    it gets no trace: its page is the one of a session that never read them."""
    code, home = tmp_path / "code", tmp_path / "home"
    mine = [str(code / "Shop-Site/specs/v2/plan.md"), str(home / ".claude-acme/CLAUDE.md"), str(vault / "01-Projects/Bakery/Oven.md")]
    others = [str(code / "Garden/docs/beds.md"), str(home / "diary.md"), str(home / ".claude/CLAUDE.md"),
              str(vault / "01-Projects/Garden/Beds.md"), str(vault.parent / "elsewhere/plan.md")]

    def session(*notes: str) -> None:
        log = page_world.Transcript(BAKERY, code / "Shop-Site")
        said = ("Bash", "command", "cat '{}'") if tool == "Bash" else ("Read", "file_path", "{}")
        for n, note in enumerate([*mine, *notes, *["main.py"] * (len(others) - len(notes))]):
            ran(log, n, said[2].format(note), name=said[0], key=said[1])
        log.save(home / ".claude-acme")

    session(*others)
    seen, whole = page(vault, "thread-bakery", acme), page(vault, "thread-bakery")
    session()
    alone = page(vault, "thread-bakery", acme)
    assert notes_read(seen["story"]) == notes_read(alone["story"]) == [
        ("01-Projects/Bakery/Oven.md", None, False), (mine[1], "~/.claude-acme", False), (mine[0], "specs/v2", False)]
    assert {key: value for key, value in seen["story"].items() if key != "events"} == {key: value for key, value in alone["story"].items() if key != "events"}
    assert seen["story"]["routine"] == (8 if tool == "Bash" else 0)
    assert notes_read(whole["story"]) == [
        (others[4], str(vault.parent / "elsewhere") if len(str(vault.parent / "elsewhere")) <= 40 else f"…/{vault.parent.name}/elsewhere", False),
        ("01-Projects/Garden/Beds.md", None, False), (others[2], "~/.claude", False), (others[1], "~", False),
        (others[0], "docs", False), *notes_read(alone["story"])]


@pytest.mark.parametrize("tool, given, read", [
    ("Bash", "pushd ../Garden && cat x.md && popd", "code/Garden/x.md"), ("Bash", "pushd ~; cat x.md", "home/x.md"),
    ("Bash", "builtin cd ../Garden && cat x.md", "code/Garden/x.md"), ("Bash", "CDPATH= cd ../Garden && cat x.md", "code/Garden/x.md"),
    ("Bash", "env -C ../Garden cat x.md", "code/Garden/x.md"), ("Bash", "cat to-garden/x.md", "code/Shop-Site/to-garden/x.md"),
    ("Bash", "cd ../Garden && (cd ../Shop-Site && ls); cat x.md", "code/Garden/x.md"),
    ("Bash", "cat to-home/x.md", "code/Shop-Site/to-home/x.md"), ("Bash", "cd to-garden && cat ../x.md", None),
    ("Bash", "cd to-garden && git show HEAD:x.md", None),
    ("Read", "to-garden/x.md", "code/Shop-Site/to-garden/x.md"), ("Grep", "to-home/x.md", "code/Shop-Site/to-home/x.md"),
    ("Read", "~/x.md", "home/x.md"), ("Grep", "~/x.md", "home/x.md"),
    ("Bash", "cat gone/../x.md", "code/Shop-Site/x.md"), ("Bash", "cd gone && git show HEAD:x.md", "code/Shop-Site/x.md"), ("Read", "gone/x.md", "code/Shop-Site/gone/x.md"),
])
def test_no_way_to_a_hidden_note_tells_an_account_of_it(vault, acme, tmp_path, tool, given, read):
    """Not under its own name, and not under one of the account's own files:
    `Shop-Site/x.md` is there, and wasn't read. `gone` was a link too, which
    was removed since: nothing on the disk says where it led."""
    repo = tmp_path / "code/Shop-Site"
    ui_world.link(repo / "to-garden", tmp_path / "code/Garden")
    ui_world.link(repo / "to-home", tmp_path / "home")
    for folder in (repo, tmp_path / "code/Garden", tmp_path / "home"):
        ui_world.write(folder, "x.md", "x\n")
    log = page_world.Transcript(BAKERY, repo)
    ran(log, 1, given, name=tool, key={"Bash": "command", "Read": "file_path", "Grep": "path"}[tool])
    log.save(tmp_path / "home/.claude-acme")
    assert notes_read(page(vault, "thread-bakery", acme)["story"]) == []
    assert [Path(path) for path, _, _ in notes_read(page(vault, "thread-bakery")["story"])] == ([tmp_path / read] if read else [])


@pytest.mark.parametrize("tool, given", [
    ("Read", "x.md"), ("Grep", "docs/x.md"), ("Bash", "cat x.md"), ("Bash", "git show HEAD:x.md"), ("PowerShell", "gc x.md")])
def test_a_name_counts_from_the_folder_its_call_ran_in(vault, acme, tmp_path, tool, given):
    """The shell had gone to a repo the account may not read."""
    garden, key = tmp_path / "code/Garden", {"Read": "file_path", "Grep": "path"}.get(tool, "command")
    (garden / "docs").mkdir(exist_ok=True)
    log = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site")
    log.prompt("Look")
    ran(log, 1, given, name=tool, key=key, folder=str(garden))
    log.save(tmp_path / "home/.claude-acme")
    (told,) = notes_read(page(vault, "thread-bakery")["story"])
    assert (Path(told[0]), told[1]) == ((garden / "docs/x.md", "docs") if tool == "Grep" else (garden / "x.md", "Garden"))
    assert notes_read(page(vault, "thread-bakery", acme)["story"]) == []
    for item in context(vault, "thread-bakery", acme)["messages"]["items"]:
        assert item.get("target", "a file") == "a file"


@pytest.mark.parametrize("folder", [None, "", 5])
@pytest.mark.parametrize("tool, given", [
    ("Read", "x.md"), ("Grep", "docs/x.md"), ("Bash", "cat x.md"), ("Bash", "git show HEAD:x.md"), ("PowerShell", "gc x.md")])
def test_a_name_whose_folder_isnt_told_is_no_file_of_the_folder_before(vault, acme, tmp_path, tool, given, folder):
    """The shell can have gone to a repo the account may not read."""
    key = {"Read": "file_path", "Grep": "path"}.get(tool, "command")
    log = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site")
    log.prompt("Look")
    log.base["cwd"] = folder
    log.tool(tool, {key: given}, "ok", 1000)
    log.save(tmp_path / "home/.claude-acme")
    assert notes_read(page(vault, "thread-bakery", acme)["story"]) == []
    assert not [path for path, _, _ in notes_read(page(vault, "thread-bakery")["story"]) if "Shop-Site" in path]


@pytest.mark.parametrize("folder, command, told", [
    ("", "git show HEAD:README.md", "Shop-Site"), ("", "cd docs && git show HEAD:README.md", "Shop-Site"), ("docs", "git show HEAD:./README.md", "docs"),
    ("docs", "git show HEAD:README.md", ""), ("", "git -C docs show HEAD:README.md", ""), ("docs", "git show HEAD:docs/README.md | head -40", ""),
])
def test_a_path_from_a_repos_top_has_a_place_when_the_disk_says_where_that_is(vault, acme, tmp_path, folder, command, told):
    """`git show HEAD:README.md` below the top reads the top's. Else the
    personal account reads the name that was given, without a folder."""
    repo = tmp_path / "code/Shop-Site"
    (repo / "docs").mkdir(exist_ok=True)
    log = page_world.Transcript(BAKERY, repo)
    ran(log, 1, command, folder=str(repo / folder))
    log.save(tmp_path / "home/.claude-acme")
    path = str(repo / {"Shop-Site": "README.md", "docs": "docs/README.md"}[told]) if told else command.split(":")[1].split(" ")[0]
    assert notes_read(page(vault, "thread-bakery")["story"]) == [(path, told, False)]
    assert notes_read(page(vault, "thread-bakery", acme)["story"]) == ([(path, told, False)] if told else [])


def test_a_kept_story_asks_again_where_a_repos_top_is(vault, tmp_path):
    """Of a folder that only the command names, in which a repo of its own is made."""
    repo = tmp_path / "code/Shop-Site"
    (repo / "docs").mkdir(exist_ok=True)
    log = page_world.Transcript(BAKERY, repo)
    ran(log, 1, "cd docs && git show HEAD:README.md")
    for changed in (repo, log.save(tmp_path / "home/.claude-acme")):
        os.utime(changed, (ui_world.NOW.timestamp(),) * 2)
    documents, threads = changes.Documents(vault), threadpage.Threads(ui_world.config())

    def told() -> list[tuple]:
        return notes_read(documents.ask("personal", "thread:thread-bakery", None, lambda sources: threads.document(
            "thread-bakery", None, ui_world.NOW, sources=sources), documents.look()).content["story"])

    assert told() == told() == [(str(repo / "README.md"), "Shop-Site", False)] and documents.built == 1
    (repo / "docs/.git").mkdir()
    assert told() == [("README.md", "", False)]


@pytest.mark.parametrize("command", ["cat docs/link/../../plan.md", "cd docs/link && cat ../../plan.md", "cd docs/link && git show HEAD:plan.md"])
def test_a_kept_story_asks_again_where_a_link_before_a_step_back_leads(vault, tmp_path, command):
    """The file it says was read lies elsewhere once the link leads elsewhere."""
    repo = tmp_path / "code/Shop-Site"
    for folder in ("docs", "specs/v2", "../Garden/one/two"):
        (repo / folder).mkdir(parents=True, exist_ok=True)
    ui_world.link(repo / "docs/link", repo / "specs/v2")
    log = page_world.Transcript(BAKERY, repo)
    ran(log, 1, command)
    for changed in (repo, repo / "docs", log.save(tmp_path / "home/.claude-acme")):
        os.utime(changed, (ui_world.NOW.timestamp(),) * 2)
    documents, threads = changes.Documents(vault), threadpage.Threads(ui_world.config())

    def told(documents: changes.Documents) -> list[tuple]:
        return notes_read(documents.ask("personal", "thread:thread-bakery", None, lambda sources: threads.document(
            "thread-bakery", None, ui_world.NOW, sources=sources), documents.look()).content["story"])

    before = told(documents)
    assert told(documents) == before == [(str(repo / "plan.md"), "Shop-Site", False)] and documents.built == 1
    (repo / "docs/link").rmdir() if os.name == "nt" else (repo / "docs/link").unlink()
    ui_world.link(repo / "docs/link", tmp_path / "code/Garden/one/two")
    assert told(documents) == told(changes.Documents(vault)) != before


def test_a_vault_note_by_any_spelling_is_no_file_outside_it(vault, acme, tmp_path):
    """Through a link in the account's own repo, or with `..`: the account
    may not read it, so nothing tells of it. Nor is one with a prefix
    of Windows' a file outside, for anyone: only its name is told. Nor is
    one by the second path that macOS gives each folder."""
    repo = tmp_path / "code/Shop-Site"
    ui_world.link(repo / "docs", vault / "01-Projects/Garden")
    log = page_world.Transcript(BAKERY, repo)
    ran(log, 1, "cat docs/Beds.md")
    ran(log, 2, "cat ../../my-vault/01-Projects/Garden/Garden.md")
    ran(log, 3, device := f"//?/{vault}/01-Projects/Garden/Shed.md", name="Read", key="file_path")
    ran(log, 4, "~/../my-vault/01-Projects/Garden/Shed.md", name="Read", key="file_path")
    ran(log, 5, f"/System/Volumes/Data{vault.as_posix()}/01-Projects/Garden/Fence.md", name="Read", key="file_path")
    log.save(tmp_path / "home/.claude-acme")
    assert notes_read(page(vault, "thread-bakery", acme)["story"]) == []
    told = notes_read(page(vault, "thread-bakery")["story"])
    assert not [row for row in told if row[1]]
    assert [row for row in told if "Fence" not in row[0]] == [("01-Projects/Garden/Shed.md", None, False), (device, "", False), ("01-Projects/Garden/Garden.md", None, False), ("01-Projects/Garden/Beds.md", None, False)]


def test_a_kept_story_drops_a_note_once_the_account_may_not_know_of_it(vault, acme, tmp_path):
    """The next look finds that a link leads into the vault by now, and that
    the repo is another's; without a change nothing is built again."""
    repo = tmp_path / "code/Shop-Site"
    (repo / "specs").mkdir(exist_ok=True)
    ui_world.link(repo / "docs", repo / "specs")
    log = page_world.Transcript(BAKERY, tmp_path)
    for n, note in enumerate(("docs/Beds.md", "README.md")):
        ran(log, n, f"cat '{repo / note}'")
    long_ago = ui_world.NOW.timestamp()
    for path in (log.save(tmp_path / "home/.claude-acme"), repo, repo / "specs"):
        os.utime(path, (long_ago, long_ago))
    documents, threads = changes.Documents(vault), threadpage.Threads(ui_world.config())

    def told() -> list[str]:
        def build(sources: changes.Sources) -> dict:
            return threads.document("thread-bakery", dataclasses.replace(acme, scan=sources.scan), ui_world.NOW, sources=sources)

        story = documents.ask("acme", "thread:thread-bakery", acme.table, build, documents.look()).content["story"]
        return [Path(path).name for path, _, _ in notes_read(story)]

    assert told() == told() == ["README.md", "Beds.md"] and documents.built == 1
    (repo / "docs").rmdir() if os.name == "nt" else (repo / "docs").unlink()
    ui_world.link(repo / "docs", vault / "01-Projects/Garden")
    assert told() == ["README.md"]
    ui_world.write(tmp_path, "home/.gitconfig", '[url "https://github.com/me/"]\n\tinsteadOf = https://github.com/acme/\n')
    assert told() == []


def test_the_story_goes_by_time_and_leaves_out_what_has_none(vault, tmp_path):
    """Claude Code doesn't always write its lines in the order of their times."""
    log = page_world.Transcript(GARDEN, tmp_path / "code/Garden")
    for n, minute in enumerate((None, 5, 3, 4)):
        stamp = {} if minute is None else {"timestamp": f"2026-03-10T08:0{minute}:00Z"}
        calls = [{"type": "tool_use", "id": f"c{n}", "name": "Bash", "input": {"command": f"make {n}"}},
                 {"type": "tool_use", "id": f"r{n}", "name": "Read", "input": {"file_path": str(vault / f"{n}.md")}}]
        done = {"type": "tool_result", "tool_use_id": f"r{n}", "content": "ok"}
        log.lines += [json.dumps({**log.base, "type": "assistant", **stamp, "message": {"content": calls}}),
                      json.dumps({**log.base, "type": "user", **stamp, "message": {"content": [done]}})]
    log.save(tmp_path / "home/.claude")
    story = page(vault, "thread-garden")["story"]
    assert [command["said"] for command in story["commands"]] == ["make 1", "make 3", "make 2"]
    assert [event["path"] for event in story["events"] if event["kind"] == "read"] == ["1.md", "3.md", "2.md"]


def test_a_part_that_fails_is_named_and_the_rest_is_shown(vault, acme, monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("private words")

    monkeypatch.setattr(sessions, "story", fail)
    document = page(vault, "thread-bakery")
    assert document["problems"] == [{"part": "story", "message": "private words"}] and document["title"] == "Order form"
    threads = threadpage.Threads(ui_world.config())
    for _ in range(3):
        (problem,) = threads.document("thread-bakery", acme, ui_world.NOW)["problems"]
        assert problem == {"part": "story", "message": "The full error is in `erudition access show acme`, from the personal account."}
    assert json.dumps(refusals.read(vault)).count("private words") == 1


@pytest.mark.parametrize("folder, name", [
    ("code/Shop-Site", "Bakery"), ("code/Garden", None), ("code/Nowhere", None), ("my-vault", None),
    ("my-vault/01-Projects/Bakery", None), ("elsewhere", None)])
def test_the_project_is_the_one_whose_repo_the_session_runs_in(vault, tmp_path, folder, name):
    (tmp_path / folder).mkdir(parents=True, exist_ok=True)
    note = threadpage.project_of(ui_world.config(), str(tmp_path / folder), None)
    assert (Path(note.rel).stem if note else None) == name


def test_a_project_an_account_may_not_read_is_none(vault, acme, tmp_path):
    garden = vault / "01-Projects/Garden/Garden.md"
    garden.write_text(garden.read_text(encoding="utf-8").replace("status:", "repo: Garden\nstatus:"), encoding="utf-8")
    cwd = str(tmp_path / "code/Garden")
    note = threadpage.project_of(ui_world.config(), cwd, None)
    assert note is not None and note.rel == "01-Projects/Garden/Garden.md"
    assert threadpage.project_of(ui_world.config(), cwd, acme) is None


DEFAULT_SETTINGS = {"open_in_threads": True, "theme": "ridge", "appearance": "system", "accent": "", "idle_hours": 2,
                    "today_lines": 12, "near_limit": 80, "motion": "system", "breakdown_open": "largest"}


def test_settings_are_kept_per_account_and_default_to_on(vault):
    assert threadpage.settings(vault, "acme") == DEFAULT_SETTINGS
    assert threadpage.save_settings(vault, "acme", {"open_in_threads": False}) == {**DEFAULT_SETTINGS, "open_in_threads": False}
    assert threadpage.settings(vault, "personal") == DEFAULT_SETTINGS
    (vault / ".erudition/ui-settings.json").write_text(
        '{"acme": {"open_in_threads": "yes", "appearance": "sepia", "accent": "blue", "theme": 3}, "personal": 3}', encoding="utf-8")
    assert threadpage.settings(vault, "acme") == threadpage.settings(vault, "personal") == DEFAULT_SETTINGS


def test_a_look_is_kept_per_account_and_saving_twice_is_saving_once(vault):
    look = {"theme": "vault/Mine", "appearance": "dark", "accent": "#13837a"}
    once = threadpage.save_settings(vault, "acme", look)
    assert once == {**DEFAULT_SETTINGS, **look}
    assert threadpage.save_settings(vault, "acme", look) == once
    assert threadpage.settings(vault, "tundra") == DEFAULT_SETTINGS


def test_counts_are_of_the_last_week_and_kept_for_sixty_days(vault):
    for back in (61, 59, 7, 6, 0, 0):
        threadpage.count(vault, "personal", "open", TODAY - dt.timedelta(days=back))
    threadpage.count(vault, "personal", "search", TODAY)
    assert threadpage.counts(vault, "personal", TODAY) == {"open": 3, "search": 1, "obsidian": 0}
    kept = json.loads((vault / ".erudition/ui-counts.json").read_text(encoding="utf-8"))
    assert (TODAY - dt.timedelta(days=59)).isoformat() in kept and (TODAY - dt.timedelta(days=61)).isoformat() not in kept


def context(vault: Path, thread: str, view: AccountView | None = None) -> dict:
    """The thread's context once its program has said what fills it."""
    threads = threadpage.Threads(ui_world.config())
    assert threads.split(thread, view) is not None
    found = threads.document(thread, view, ui_world.NOW)["context"]
    assert found is not None
    return found


def named(items: list[dict]) -> list[tuple]:
    return [(item["name"], item.get("target")) for item in items]


def test_the_context_names_what_fills_it_item_by_item(vault):
    """`page_world`'s `claude` stands in for the real one."""
    found = context(vault, "thread-bakery")
    parts = {part["name"]: part for part in found["split"]["parts"]}
    assert named(parts["Memory files"]["items"]) == [
        (f"{vault.parent / 'code'}/Shop-Site/CLAUDE.md", None), ("01-Projects/Garden/CLAUDE.md", None)]
    assert [(server["name"], [tool["name"] for tool in server["items"]]) for server in parts["MCP tools"]["items"]] == [
        ("my-notes", ["read_note", "write_note"]), ("weather", ["forecast"]), ("my__tracker", ["list_tasks"])]
    items = found["messages"]["items"]
    assert ("Grep", "Garden plans") in named(items) and ("Read", "01-Projects/Garden/Garden.md") in named(items)
    assert ("read_note", "01-Projects/Bakery/Oven.md", 9) in [(i["name"], i.get("target"), i["times"]) for i in found["notes"]["items"]]
    assert named(found["repeats"]["items"]) == [("read_note", "01-Projects/Bakery/Oven.md")]
    assert [(item["name"], item["kind"]) for item in found["never_used"]["items"]] == [
        ("my__tracker", "server"), ("weather", "server"), ("plan-trip", "skill"), ("tidy", "skill")]
    top = found["top"]
    assert len(top) == 10 and [item["tokens"] for item in top] == sorted((item["tokens"] for item in top), reverse=True)
    assert {item["group"] for item in top} >= {"Messages", "Memory files"}
    assert all("source" in item for item in [*top, *items, *found["notes"]["items"], *found["never_used"]["items"]])


def test_an_account_reads_in_what_fills_it_only_the_names_of_files_it_may_know_of(vault, acme, tmp_path):
    """A file outside its repos is "a file", as in "How it got here"."""
    code, home = tmp_path / "code", tmp_path / "home"
    ui_world.link(code / "Shop-Site/to-garden", code / "Garden")
    mine = [str(code / "Shop-Site/menu.py"), str(home / ".claude-acme/CLAUDE.md")]
    others = [str(code / "Garden/plan.py"), str(home / "notes.txt"), str(code / "Shop-Site/to-garden/plan.py"), str(home / ".claude/CLAUDE.md"),
              str(code / "Shop-Site/../Garden/shed.py"), str(code / "Shop-Site/gone/menu.py")]
    log = page_world.Transcript(BAKERY, code / "Shop-Site")
    log.prompt("Look")
    for n, path in enumerate(("main.py", *mine, *others, others[0], "main.py")):
        log.tool("Read", {"file_path": str(code / "Shop-Site" / path)}, "text", 10_000 + 1000 * n)
    log.save(home / ".claude-acme")

    def files(view: AccountView | None) -> tuple[list, list, list]:
        found = context(vault, "thread-bakery", view)["messages"]
        steps = [item["target"] for step in found["steps"] for item in step["items"] if item["kind"] == "file"]
        repeats = [item["target"] for item in context(vault, "thread-bakery", view)["repeats"]["items"]]
        return sorted((item["target"], item["times"]) for item in found["items"] if item["kind"] == "file" and "main" not in item["target"]), steps, repeats

    seen, whole = files(acme), files(None)
    assert seen[0] == sorted([*((path, 1) for path in mine), ("a file", 7)]) and seen[2] == ["a file"]
    assert {*mine, "a file"} <= set(seen[1]) and not set(others) & set(seen[1])
    assert whole[0] == sorted((path, 2 if path == others[0] else 1) for path in (*mine, *others)) and whole[2] == [others[0]]
    assert [threadpage.Shown(vault, view).path(mine[0]) for view in (acme, None)] == ["a file", mine[0]], "nobody said what the account may know of"


def test_a_server_whose_name_holds_a_double_underscore_is_marked_not_switchable(vault):
    """`mcp__my__tracker` reads as the tool `tracker` of server `my`, so no
    deny entry turns `my__tracker` off (v16 A1)."""
    found = context(vault, "thread-bakery")
    servers = next(part for part in found["split"]["parts"] if part["name"] == "MCP tools")["items"]
    assert {server["name"]: server.get("switchable", True) for server in servers} == {
        "my-notes": True, "weather": True, "my__tracker": False}
    assert {item["name"]: item.get("switchable", True) for item in found["never_used"]["items"]
            if item["kind"] == "server"} == {"weather": True, "my__tracker": False}


def test_an_account_sees_its_own_setup_and_no_note_it_may_not_read(vault, acme):
    found = context(vault, "thread-bakery", acme)
    text = json.dumps(found)
    assert "Garden" not in text and found["split"]["parts"] == threadpage.Threads(ui_world.config()).split("thread-bakery", acme)["parts"]
    parts = {part["name"]: part for part in found["split"]["parts"]}
    assert [(item["name"], item["tokens"]) for item in parts["Memory files"]["items"]] == [
        (f"{vault.parent / 'code'}/Shop-Site/CLAUDE.md", 1200), ("a vault note", 800)]
    items = found["messages"]["items"]
    assert ("Grep", None) in named(items) and ("Read", "a vault note") in named(items)
    assert all("target" not in item or item["target_kind"] == "path" for item in items)
    assert ("read_note", "01-Projects/Bakery/Oven.md") in named(found["notes"]["items"])
    assert ("read_note", "a vault note") in named(found["notes"]["items"])
    steps = found["messages"]["steps"]
    assert steps and all(len(step["items"]) <= 5 for step in steps)


SPELLINGS = [
    "{vault}\\01-Projects\\Garden\\CLAUDE.md",
    "{vault}/01-Projects/Bakery/../Garden/CLAUDE.md",
    "{parent}/elsewhere/../{name}/01-Projects/Garden/CLAUDE.md",
    "{upper}/01-PROJECTS/GARDEN/CLAUDE.MD",
    "{nfd}/01-Projects/Garden/CLAUDE.md",
    "{link}/01-Projects/Garden/CLAUDE.md",
    "/System/Volumes/Data{vault}/01-Projects/Garden/CLAUDE.md",
    "\\\\?\\{vault}\\01-Projects\\Garden\\CLAUDE.md",
    "//?/{vault}/01-Projects/Garden/CLAUDE.md",
    "01-Projects/Garden/CLAUDE.md",
]


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_a_vault_path_spelled_another_way_is_still_a_vault_note(tmp_path, monkeypatch, spelling):
    if spelling.startswith("/System/") and sys.platform == "win32":
        pytest.skip("a macOS firmlink")
    """In a vault whose folder name has an accent, written in the composed
    form; the memory file's path as `claude` might print it."""
    import unicodedata

    (tmp_path / "Wörter").mkdir()
    vault = page_world.build(tmp_path / "Wörter", monkeypatch)
    link = tmp_path / "linked"
    if "{link}" in spelling and not _symlinked(link, vault):
        pytest.skip("can't create a link here")
    path = spelling.format(vault=vault, parent=vault.parent, name=vault.name, upper=str(vault).upper(),
                           nfd=unicodedata.normalize("NFD", str(vault)), link=link)
    page_world.fake_claude(tmp_path / "bin", monkeypatch, vault, tmp_path / "code",
                           page_world.CONTEXT.replace("{vault}/01-Projects/Garden/CLAUDE.md", path.replace("{", "{{")))
    lock = access.load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    found = context(vault, "thread-bakery", AccountView("acme", lock, vault))
    memory = next(part for part in found["split"]["parts"] if part["name"] == "Memory files")
    assert [item["name"] for item in memory["items"]][1] == "a vault note"


def _symlinked(link: Path, target: Path) -> bool:
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        return False
    return True


def test_before_its_program_has_said_what_fills_it_the_messages_are_named(vault, acme):
    found = threadpage.Threads(ui_world.config()).document("thread-bakery", acme, ui_world.NOW)["context"]
    assert found["split"] is None and ("Read", "a vault note") in named(found["messages"]["items"])
    assert found["top"] and {item["group"] for item in found["top"]} <= {"Messages", "Vault notes"}
    assert "Garden" not in json.dumps(found)
