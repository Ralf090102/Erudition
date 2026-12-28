"""A thread's binding, its project, and this machine's settings and counts
(erudition/threadpage.py), on `page_world`. What the routes answer is in
tests/test_ui_routes.py."""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import random
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest

import page_world
import ui_world
from erudition import access, changes, filesight, projectnote, refusals, sessions, threadpage
from erudition.access import AccountView
from erudition.threadpage import T3Said
from page_world import BAKERY, GARDEN
from test_filesight import short_name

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


def ran(log: page_world.Transcript, n: int, command: str, folder: str | None = None, name: str = "Bash", key: str = "command", text: str = "ok") -> None:
    """A command that returned `text`, the `n`th second after nine, or what
    another tool was given."""
    base = {**log.base, **({"cwd": folder} if folder else {}), "timestamp": f"2026-03-10T09:{n // 60:02}:{n % 60:02}Z"}
    call = {"type": "tool_use", "id": f"ran{n}", "name": name, "input": {key: command}}
    done = {"type": "tool_result", "tool_use_id": f"ran{n}", "content": text}
    log.lines += [json.dumps({**base, "type": "assistant", "message": {"content": [call]}}),
                  json.dumps({**base, "type": "user", "uuid": f"r{n}", "message": {"content": [done]}})]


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


COMPACTED = "2026-03-10T09:59:00Z"


def compacts(log: page_world.Transcript, summary: str, *kept: str) -> None:
    """A compaction at `COMPACTED`, a second before its summary, that `kept`
    the records of these ids."""
    log.lines += [json.dumps({**log.base, "type": "system", "subtype": "compact_boundary", "timestamp": COMPACTED, "compactMetadata": {
        "trigger": "auto", "preTokens": 150_000, "postTokens": 9_000, "preservedMessages": {"uuids": kept}}}),
                  json.dumps({**log.base, "type": "user", "isCompactSummary": True, "timestamp": "2026-03-10T09:59:01Z", "message": {"content": summary}})]


def unnamed_count(story: dict) -> int | None:
    return next(event.get("unnamed") for event in story["events"] if event["kind"] == "compacted")


@pytest.mark.parametrize("tool", ["Bash", "Read"])
def test_an_account_is_told_what_a_summary_does_not_name_of_what_it_may_know_of(vault, acme, tmp_path, tool):
    """The rest is in neither the list nor the count, also where it shares
    its name with one of the account's: its page is the one of a session that
    never read it. The personal page has all of them."""
    code, home = tmp_path / "code", tmp_path / "home"
    mine = [str(code / "Shop-Site/specs/v2/plan.md"), str(code / "Shop-Site/menu.py"), str(home / ".claude-acme/notes.md"), str(vault / "01-Projects/Bakery/Oven.md")]
    others = [str(code / "Garden/docs/beds.md"), str(code / "Garden/spade.py"), str(home / "diary.md"), str(home / ".claude/notes.md"),
              str(vault / "01-Projects/Garden/Beds.md"), str(vault.parent / "elsewhere/plan.md")]
    others += [str(code / "Shop-Site/../Garden/up.md")] if tool == "Read" else []

    def session(*notes: str) -> None:
        log = page_world.Transcript(BAKERY, code / "Shop-Site")
        said = ("Bash", "command", "cat '{}'") if tool == "Bash" else ("Read", "file_path", "{}")
        for n, note in enumerate([*mine, *notes]):
            ran(log, n, said[2].format(note), name=said[0], key=said[1])
        compacts(log, "The plan.md stands.")
        log.save(home / ".claude-acme")

    def asked(view: AccountView | None) -> tuple[int | None, list[tuple]]:
        answer = threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, view)
        assert answer["more"] == 0 and all((one["tokens"], one["times"], one["again"]) == (1, 1, False) for one in answer["items"])
        return unnamed_count(page(vault, "thread-bakery", view)["story"]), [(one["path"], one.get("folder")) for one in answer["items"]]

    session(*others)
    seen, whole = asked(acme), asked(None)
    session()
    assert seen == asked(acme) == (3, sorted([(mine[1], "Shop-Site"), (mine[2], "~/.claude-acme"), ("01-Projects/Bakery/Oven.md", None)]))
    assert whole[0] == len(whole[1]) == len(mine) + len(others)
    assert {path for path, _ in whole[1]} == {*mine[:3], "01-Projects/Bakery/Oven.md", "01-Projects/Garden/Beds.md",
                                              *(os.path.normpath(path) for path in others if "Beds.md" not in path)}


def test_a_link_beside_an_accounts_own_files_is_judged_by_where_it_leads(vault, acme, tmp_path):
    """One file answers for its folder only where both lead to the same one.
    A hidden link to its own file doesn't tell that it was read again."""
    code = tmp_path / "code"
    for name in ("Shop-Site/menu.py", "Garden/spade.py"):
        ui_world.write(code, name, "x")
    ui_world.link(code / "Shop-Site/far.py", code / "Garden/spade.py")
    ui_world.link(code / "Garden/near.py", code / "Shop-Site/menu.py")
    log = page_world.Transcript(BAKERY, code / "Shop-Site")
    for n, name in enumerate(("app.py", "far.py", "menu.py", "top.py")):
        ran(log, n, str(code / "Shop-Site" / name), name="Read", key="file_path")
    compacts(log, "Nothing is named.")
    for n, path in enumerate((code / "Garden/near.py", f"{code}/Shop-Site/specs/../app.py", f"{code.drive}/../{(code / 'Shop-Site/top.py').relative_to(code.anchor)}")):
        ran(log, 9 + n, str(path), name="Read", key="file_path")
    log.save(tmp_path / "home/.claude-acme")
    told, whole = (threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, view)["items"] for view in (acme, None))
    app, far, menu, top = (str(code / "Shop-Site" / name) for name in ("app.py", "far.py", "menu.py", "top.py"))
    assert [(one["path"], one["again"]) for one in told] == [(app, True), (menu, False), (top, True)]
    assert [(one["path"], one["again"]) for one in whole] == [(app, True), (far, False), (menu, True), (top, True)]


def shop_worktree(code: Path, tree: Path) -> None:
    """`tree` is a linked worktree of Shop-Site, as git writes one."""
    ui_world.write(tree, ".git", f"gitdir: {(code / 'Shop-Site/.git/worktrees/one').as_posix()}\n")
    ui_world.write(code, "Shop-Site/.git/worktrees/one/commondir", "../..\n")


@pytest.mark.skipif(sys.platform == "win32", reason="needs links to files")
def test_a_hidden_link_on_the_way_is_as_no_reading_at_all(vault, acme, tmp_path):
    """Most of the ways end at a file that the account may know of, and one
    link on them lies where it may not. Whatever the summary names, that
    link's name among it, the page is that of a session that never went that
    way. What a vault's link has outside the vault is no account's to read."""
    code, home = tmp_path / "code", tmp_path / "home"
    shop, garden, oven, beds = code / "Shop-Site", code / "Garden", vault / "01-Projects/Bakery/Oven.md", vault / "01-Projects/Garden"
    for folder in (shop, garden):
        for name in ("menu.py", "v2/plan.md", "docs/plan.md"):
            ui_world.write(folder, name, "x")
    shop_worktree(code, tmp_path / "trees/one")
    (garden / "v9").mkdir()
    for link, target in {
        garden / "v9/plan.md": oven, garden / "near.py": shop / "menu.py", garden / "to-shop": shop, garden / "to-v2": shop / "v2", garden / "own-v2": garden / "v2",
        garden / "tree": tmp_path / "trees/one", shop / "to-garden": garden, shop / "far.py": garden / "near.py", shop / "to-notes": vault,
        beds / "near.md": oven, oven.parent / "to-beds": beds, home / "notes": vault, oven.parent / "to-shop": shop,
    }.items():
        ui_world.link(link, target)
    ways = {
        "a link to a note": garden / "v9/plan.md", "a link to a file": garden / "near.py", "a folder's link": garden / "to-shop/menu.py",
        "a link to a worktree": garden / "tree/menu.py", "behind an own link": shop / "to-garden/near.py", "a folder's behind an own link": shop / "to-garden/to-shop/menu.py",
        "between two own ends": shop / "far.py", "before the dots": f"{garden}/to-v2/../menu.py", "in the vault": oven.parent / "to-beds/near.md",
        "in the vault, as a note": "01-Projects/Bakery/to-beds/near.md", "into the vault": shop / "to-notes/01-Projects/Garden/near.md",
        "from a hidden folder into the vault": home / "notes/01-Projects/Bakery/Oven.md", "by a shell": f"cd '{garden}/own-v2' && cat ../../Shop-Site/menu.py",
        "out of the vault": oven.parent / "to-shop/menu.py", "to a hidden note": shop / "to-notes/01-Projects/Garden/Garden.md", "loaded by the program": garden / "v9/plan.md",
    }
    own = [shop / "menu.py", shop / "v2/plan.md", shop / "docs/plan.md", oven]

    def told(case: str, summary: str) -> dict:
        log = page_world.Transcript(BAKERY, shop)
        for n, path in enumerate(own):
            ran(log, n, str(path), name="Read", key="file_path")
        for n in (50, 3599) if case else ():
            if case == "loaded by the program":
                log.add("attachment", attachment={"type": "instructions", "files": [{"path": str(ways[case]), "content": "x"}]})
            elif case == "in the vault, as a note":
                ran(log, n, str(ways[case]), name="mcp__my-notes__read_note", key="path", text=json.dumps({"result": "ok"}))
            else:
                ran(log, n, str(ways[case]), **({} if case == "by a shell" else {"name": "Read", "key": "file_path"}))
            if n == 50:
                compacts(log, summary)
        if not case:
            compacts(log, summary)
        log.save(home / ".claude-acme")
        counted = {"counted": unnamed_count(page(vault, "thread-bakery", acme)["story"])} if summary == "Nothing is named." else {}
        return {**counted, **threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, acme)}

    summaries = ("Nothing is named.", "plan.md", "v2/plan.md", "near.py, near.md, far.py and `v9/plan.md`", "menu.py")
    alone = {summary: told("", summary) for summary in summaries}
    assert [len(answer["items"]) for answer in alone.values()] == [4, 4, 3, 4, 3] and alone[summaries[0]]["counted"] == 4
    assert [(case, summary) for case in ways for summary in summaries if told(case, summary) != alone[summary]] == []


class Maze:
    """Folders that acme may know of and others that it may not. Their notes,
    files and folders share their names, and links lead from one to another.
    Where a way through them leads is known from what was laid out here,
    never from the disk. On Windows only folders have links."""

    def __init__(self, world: Path, n: int, seed: random.Random) -> None:
        self.seed, notes, code = seed, world / "my-vault/01-Projects", world / "code"
        own = [code / f"Shop-Site/{n}", code / f"Shop-Site/{n}/v2", notes / f"Bakery/{n}", notes / f"Bakery/{n}/v2"]
        self.hidden = [code / f"Garden/{n}", code / f"Garden/{n}/v2", notes / f"Garden/{n}", world / f"home/{n}"]
        self.there: dict[Path, dict[str, Path | None]] = {folder: dict.fromkeys(("plan.md", "Oven.md", "menu.py")) for folder in (*own, *self.hidden)}
        for folder, names in self.there.items():
            for name in names:
                ui_world.write(folder, name, "x")
        for name in ("v9", "v2", "ways", "up") * 4 + (() if sys.platform == "win32" else ("near.md", "Oven-2.md", "far.py") * 5):
            folder = seed.choice(list(self.there))
            within = [place for place in self.there if notes in place.parents or notes not in folder.parents]
            files = [place / file for place in within for file in self.there[place] if file.endswith(name[-3:])]
            if not (folder / name).exists():
                self.there[folder][name] = target = seed.choice(files if "." in name else within)
                if sys.platform != "win32" and seed.randrange(2):
                    (folder / name).symlink_to(os.path.relpath(target, folder))
                else:
                    ui_world.link(folder / name, target)

    def as_windows_takes(self, way: str) -> tuple[str, Path, bool]:
        """The same way for a tool of Windows' own, which drops the name
        before a `..`, a link's too. It can end in a folder that isn't there,
        and only of one in the vault an account is told all the same."""
        way = Path(os.path.normpath(way)).as_posix()
        *_, here = (folder for folder in Path(way).parents if folder in self.there)
        passed, (*steps, name) = [here], Path(way).relative_to(here).parts
        for step in steps:
            here = self.there.get(here, {}).get(step) or here / step
            passed.append(here)
        return way, here / name, any(
            folder in self.hidden or folder not in self.there and "my-vault" not in folder.parts for folder in passed)

    def way(self) -> tuple[str, Path, bool]:
        """A way, the file it leads to, and whether something on it is hidden."""
        here = self.seed.choice(list(self.there))
        way, passed = here.as_posix(), [here]
        for _ in range(self.seed.randrange(4)):
            steps = {name: target for name, target in self.there[here].items() if target and "." not in name}
            steps |= {step: folder for step, folder in (("v2", here / "v2"), ("..", here.parent)) if folder in self.there}
            if steps:
                step = self.seed.choice(sorted(steps))
                way, here = f"{way}/{step}", steps[step]
                passed.append(here)
        file = here / self.seed.choice(sorted(name for name in self.there[here] if "." in name))
        way = f"{way}/{file.name}"
        while target := self.there[file.parent][file.name]:
            file = target
            passed.append(file.parent)
        return way, file, any(folder in self.hidden for folder in passed)


def maze_list(vault: Path, view: AccountView, reads: list[tuple[int, str, str]], summary: str, kept: list[str]) -> dict:
    """The list of a session with these `reads`, each its number, its way and
    what read it. The tenth is loaded by the program, the later ones are
    after the compaction."""
    log = page_world.Transcript(BAKERY, vault.parent / "code/Shop-Site")
    for at, way, tool in [*reads, (99, "", "")]:
        text = "x" * 4 * (at + 1)
        if at > 10 and not any(COMPACTED in line for line in log.lines):
            compacts(log, summary, *kept)
        if at == 10:
            log.add("attachment", attachment={"type": "instructions", "files": [{"path": way, "content": "x"}]})
        elif tool == "read_note":
            ran(log, at if at < 10 else 3580 + at, way.removeprefix(f"{vault.as_posix()}/"), name="mcp__my-notes__read_note", key="path", text=json.dumps({"result": text}))
        elif tool:
            ran(log, at if at < 10 else 3580 + at, f"cat '{way}'" if tool == "Bash" else way, name=tool, key="command" if tool == "Bash" else "file_path", text=text)
    log.save(vault.parent / "home/.claude-acme")
    return threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, view)


@pytest.mark.parametrize("seed", range(4))
def test_no_way_through_a_maze_tells_an_account_that_a_part_of_it_was_hidden(vault, acme, tmp_path, seed):
    """Whatever a session's random ways are, and whatever its summary names
    of them, its list is the one without the hidden ways. Where nothing was
    named or kept, each file at the end of the others is there, once."""
    chance = random.Random(seed)
    for n in range(8):
        maze, names_some = Maze(tmp_path, n, chance), n % 2 == 0
        ways = [maze.way() for _ in range(15)]
        said = ["/".join(way.split("/")[-parts:]) for way, _, _ in ways for parts in (1, 2)]
        summary, kept = (" and ".join(chance.sample(said, 3)), [f"r{chance.randrange(10)}"]) if names_some else ("Nothing is named.", [])
        tools = [chance.choice(["Read", *(["Bash"] if names_some else []), *(["read_note"] if way.startswith(vault.as_posix()) and ".." not in way else [])])
                 for way, _, _ in ways]
        if sys.platform == "win32":
            ways = [way if tool == "Bash" and at != 10 else maze.as_windows_takes(way[0]) for at, (way, tool) in enumerate(zip(ways, tools, strict=True))]
        reads = [(at, way, tool) for at, ((way, _, _), tool) in enumerate(zip(ways, tools, strict=True))]
        told = maze_list(vault, acme, reads, summary, kept)
        assert told == maze_list(vault, acme, [read for read in reads if not ways[read[0]][2]], summary, kept), (n, summary, kept, reads)
        if not names_some:
            sizes: dict[Path, int] = {}
            for at, (_, file, is_hidden) in enumerate(ways[:10]):
                if not is_hidden and (ways[10][2] or file != ways[10][1]):
                    sizes[file] = sizes.get(file, 0) + at + 1
            again = {file for _, file, is_hidden in ways[11:] if not is_hidden}
            assert sorted((one["tokens"], one["again"]) for one in told["items"]) == sorted((size, file in again) for file, size in sizes.items()), (n, reads)


@pytest.mark.skipif(not os.path.islink("/tmp"), reason="only macOS' `/tmp` is a link")
@pytest.mark.parametrize("cwd", ["code/Shop-Site", "its real path", "as it is written"])
def test_a_worktree_in_the_systems_folder_for_temporary_files_is_the_accounts(vault, acme, tmp_path, cwd):
    """Agents make theirs there."""
    with tempfile.TemporaryDirectory(dir="/tmp") as made:
        tree = Path(made) / "wt"
        shop_worktree(tmp_path / "code", tree)
        (tree / "specs/v1").mkdir(parents=True)
        folder = {"its real path": tree.resolve(), "as it is written": tree}.get(cwd, tmp_path / cwd)
        log = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site")
        read = [tree / "menu.py", tree / "specs/v1/plan.md", tmp_path / "code/Shop-Site/menu.py"]
        for n, path in enumerate(read):
            ran(log, n, str(path), folder=str(folder), name="Read", key="file_path", text="x" * 40 * (9 - n))
        compacts(log, "Nothing is named.")
        log.save(tmp_path / "home/.claude-acme")
        items = threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, acme)["items"]
        assert [one["path"] for one in items] == list(map(str, read))


def test_a_link_above_all_that_an_account_has_hides_nothing(vault, acme, tmp_path):
    """Its code, its config folder, a worktree its session was in and the
    vault lie on another disk, and a link leads to each. Nor does a link of
    its own repo's hide anything."""
    shop, tree, config_dir = tmp_path / "code/Shop-Site", tmp_path / "trees/one", tmp_path / "home/.claude-acme"
    shop_worktree(tmp_path / "code", tree)
    for folder in (tree / "docs", shop / "specs/v1"):
        folder.mkdir(parents=True, exist_ok=True)
    for place in (tmp_path / "code", tmp_path / "trees", config_dir, vault):
        moved = tmp_path / "disk" / place.name
        moved.parent.mkdir(exist_ok=True)
        place.rename(moved)
        ui_world.link(place, moved)
    ui_world.link(shop / "to-specs", shop / "specs")
    ui_world.link(shop / "to-notes", tmp_path / "disk" / vault.name)
    log = page_world.Transcript(BAKERY, shop)
    read = [shop / "menu.py", shop / "to-specs/v1/plan.md", tree / "docs/menu.py", config_dir / "notes.md", shop / "to-notes/01-Projects/Bakery/Bakery.md"]
    for n, path in enumerate(read):
        ran(log, n, str(path), folder=str(tree), name="Read", key="file_path", text="x" * 40 * (9 - n))
    ran(log, 9, "01-Projects/Bakery/Oven.md", name="mcp__my-notes__read_note", key="path", text=json.dumps({"result": "text"}))
    compacts(log, "Nothing is named.")
    log.save(config_dir)
    items = threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, acme)["items"]
    assert [(one["path"], one.get("folder")) for one in items] == [
        (str(read[0]), "Shop-Site"), (str(read[1]), "to-specs/v1"), (str(read[2]), "docs"), (str(read[3]), "~/.claude-acme"),
        ("01-Projects/Bakery/Bakery.md", None), ("01-Projects/Bakery/Oven.md", None)]
    log = page_world.Transcript(BAKERY, tmp_path)
    ran(log, 1, str(shop / "menu.py"), name="Read", key="file_path")
    compacts(log, "Nothing is named.")
    log.save(config_dir)
    items = threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, acme)["items"]
    assert [one["path"] for one in items] == [str(shop / "menu.py")], "a session that isn't in the repo"


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows gives a folder a second name, `A-LONG~1`")
@pytest.mark.parametrize("is_short", [False, True])
def test_a_file_is_one_by_the_short_name_of_its_folder_too(vault, acme, tmp_path, is_short):
    """The folder for temporary files, where agents make worktrees, is often
    written with it. The one at the top is known by either."""
    tree = tmp_path / "temporary-files-of-a-user/worktree-of-the-shop"
    shop_worktree(tmp_path / "code", tree)
    short = tmp_path / short_name(tree.parent) / short_name(tree)
    for name in ("plan.md", "specs/plan.md"):
        ui_world.write(tree, name, "x")

    def told(summary: str, view: AccountView | None) -> list[tuple]:
        log = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site")
        for n, path in enumerate((tree / "plan.md", short / "plan.md", tree / "specs/plan.md", short / "specs/plan.md")):
            ran(log, n, str(path), folder=str(short if is_short else tree), name="Read", key="file_path")
        compacts(log, summary)
        log.save(tmp_path / "home/.claude-acme")
        return [(one["path"], one["times"]) for one in threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, view)["items"]]

    for view in (None, acme):
        assert told("Nothing is named.", view) == [(str(tree / "plan.md"), 2), (str(tree / "specs/plan.md"), 2)]
        assert told("See plan.md.", view) == [(str(tree / "specs/plan.md"), 2)]


@pytest.mark.skipif(sys.platform == "linux", reason="there a name in other letters is another one")
def test_a_link_above_all_that_an_account_has_hides_nothing_in_other_letters(vault, acme, tmp_path):
    (tmp_path / "disk").mkdir()
    (tmp_path / "code").rename(tmp_path / "disk/code")
    ui_world.link(tmp_path / "code", tmp_path / "disk/code")
    log = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site")
    for n, folder in enumerate(("code/Shop-Site/specs/v1", "CODE/SHOP-SITE/SPECS/V1")):
        ran(log, n, str(tmp_path / folder / f"{n}.md"), name="Read", key="file_path")
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude-acme")
    items = threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, acme)["items"]
    assert [os.path.basename(one["path"]) for one in items] == ["1.md", "0.md"]


def test_the_largest_40_that_a_summary_does_not_name_are_listed(vault, acme, tmp_path):
    """And how many more there are. A thread that isn't the viewer's, a
    moment without a compaction and a summary that hasn't come give none."""
    log = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site")
    for n in range(50):
        ran(log, n, str(tmp_path / f"code/Shop-Site/page-{n}.py"), name="Read", key="file_path", text="x" * 4 * (n + 1))
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude-acme")
    threads = threadpage.Threads(ui_world.config())
    answer = threads.unnamed("thread-bakery", COMPACTED, acme)
    assert ([one["tokens"] for one in answer["items"]], answer["more"]) == (list(range(50, 10, -1)), 10)
    assert answer["items"][0] == {"path": str(tmp_path / "code/Shop-Site/page-49.py"), "folder": "Shop-Site", "tokens": 50, "times": 1, "again": False}
    assert unnamed_count(page(vault, "thread-bakery", acme)["story"]) == 50
    for thread, at, view in (("thread-garden", COMPACTED, acme), ("thread-none", COMPACTED, None), ("thread-bakery", "2026-03-10T08:00:00Z", acme), ("thread-bakery", "", None)):
        assert threads.unnamed(thread, at, view) == {"items": [], "more": 0}
    log.lines.pop()
    log.save(tmp_path / "home/.claude-acme")
    assert threads.unnamed("thread-bakery", COMPACTED, acme) == {"items": [], "more": 0}
    assert unnamed_count(page(vault, "thread-bakery", acme)["story"]) is None


def test_a_file_of_the_vault_that_is_no_note_has_a_folder(vault, tmp_path):
    """The page opens notes only, and links what has none."""
    log = page_world.Transcript(GARDEN, tmp_path / "code/Garden")
    for n, name in enumerate(("Oven.md", "oven.png.txt", "../../top.json")):
        ran(log, n, str(vault / "01-Projects/Bakery" / name), name="Read", key="file_path")
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude")
    items = threadpage.Threads(ui_world.config()).unnamed("thread-garden", COMPACTED, None)["items"]
    assert [(one["path"], one.get("folder")) for one in items] == [
        ("01-Projects/Bakery/Oven.md", None), ("01-Projects/Bakery/oven.png.txt", "01-Projects/Bakery"), ("top.json", vault.name)]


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
    os.utime(log.save(tmp_path / "home/.claude-acme"), (ui_world.NOW.timestamp(),) * 2)
    ui_world.let_the_clock_tick()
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
    os.utime(log.save(tmp_path / "home/.claude-acme"), (ui_world.NOW.timestamp(),) * 2)
    ui_world.let_the_clock_tick()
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
    os.utime(log.save(tmp_path / "home/.claude-acme"), (ui_world.NOW.timestamp(),) * 2)
    ui_world.let_the_clock_tick()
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


@pytest.mark.parametrize("steps", [False, True])
def test_a_kept_count_follows_what_the_account_may_know_of(vault, acme, tmp_path, monkeypatch, steps):
    """Also when the session goes on meanwhile, and its page is built again
    from what was found out before: without a change no file is judged twice."""
    repo = tmp_path / "code/Shop-Site"
    (repo / "specs").mkdir(exist_ok=True)
    ui_world.link(repo / "docs", repo / "specs")
    log = page_world.Transcript(BAKERY, tmp_path)
    for n, name in enumerate(("docs/beds.py", "docs/roses.py", "menu.py")):
        ran(log, n, str(repo / name), name="Read", key="file_path")
    compacts(log, "Nothing is named.")
    long_ago = ui_world.NOW.timestamp()
    for path in (log.save(tmp_path / "home/.claude-acme"), repo, repo / "specs"):
        os.utime(path, (long_ago, long_ago))
    ui_world.let_the_clock_tick()
    documents, threads, judged = changes.Documents(vault), threadpage.Threads(ui_world.config()), []
    may_see, repo_of = filesight.FileSight.may_see, projectnote.repo_of
    monkeypatch.setattr(filesight.FileSight, "may_see", lambda self, path: judged.append(path) or may_see(self, path))

    def told() -> int | None:
        def build(sources: changes.Sources) -> dict:
            return threads.document("thread-bakery", dataclasses.replace(acme, scan=sources.scan), ui_world.NOW, sources=sources)

        if steps:
            ran(log, 10 + len(log.lines), "make")
            log.save(tmp_path / "home/.claude-acme")
        return unnamed_count(documents.ask("acme", "thread:thread-bakery", acme.table, build, documents.look()).content["story"])

    def fails(*args: object) -> tuple:
        raise FileNotFoundError

    if steps:
        monkeypatch.setattr(projectnote, "repo_of", fails)
        assert told() == 0
        monkeypatch.setattr(projectnote, "repo_of", repo_of)
    assert told() == 3
    del judged[:]
    assert told() == 3 and judged == [] and documents.built == (3 if steps else 1)
    (repo / "docs").rmdir() if os.name == "nt" else (repo / "docs").unlink()
    ui_world.link(repo / "docs", tmp_path / "code/Garden")
    os.utime(repo, (long_ago, long_ago))
    assert told() == 1
    ui_world.write(tmp_path, "home/.gitconfig", '[url "https://github.com/me/"]\n\tinsteadOf = https://github.com/acme/\n')
    assert told() == 0


def kept_told(vault: Path, view: AccountView | None) -> Callable[[], tuple[int | None, int]]:
    """Asks a running server's documents for the page's count, and a request
    of its own for how many the list has: they have to be the same."""
    documents, threads = changes.Documents(vault), threadpage.Threads(ui_world.config())

    def told() -> tuple[int | None, int]:
        def build(sources: changes.Sources) -> dict:
            return threads.document("thread-bakery", dataclasses.replace(view, scan=sources.scan) if view else None, ui_world.NOW, sources=sources)

        story = documents.ask("viewer", "thread:thread-bakery", view.table if view else None, build, documents.look()).content["story"]
        return unnamed_count(story), len(threads.unnamed("thread-bakery", COMPACTED, view)["items"])

    return told


@pytest.mark.parametrize("tool, given, moved", [
    pytest.param("Read", "ways/on/to-far/../../a.py", (1, 1), marks=pytest.mark.skipif(os.name == "nt", reason="there it is ways/a.py, by no link")),
    ("Read", "to-back/a.py", (1, 1)), ("Bash", "cd ways/to-near && cat ../b.py", (0, 0))])
def test_a_kept_count_follows_each_link_on_a_way(vault, acme, tmp_path, tool, given, moved):
    """Once the links lead into a hidden repo the first way ends there, and
    the second goes through it to the file it went to before. The shell's was
    to a file beside the link and is to another one then: what was found out
    of its command isn't kept either."""
    repo, garden = tmp_path / "code/Shop-Site", tmp_path / "code/Garden"
    links = {repo / "ways/on/to-far": repo / "far/off/deep", repo / "ways/to-near": repo / "ways/near", repo / "ways/back": repo / "specs"}
    moves = {repo / "ways/on/to-far": garden / "off/deep", repo / "ways/to-near": garden / "off/deep", repo / "ways/back": garden / "back"}
    for folder in (repo / "ways/on", *links.values(), garden / "off/deep"):
        folder.mkdir(parents=True, exist_ok=True)
    for link, target in {**links, repo / "to-back": repo / "ways/back", garden / "back": repo / "specs"}.items():
        ui_world.link(link, target)
    long_ago = ui_world.NOW.timestamp()
    for folder in (repo, repo / "ways", repo / "ways/on", repo / "ways/near", repo / "far", repo / "specs"):
        os.utime(folder, (long_ago, long_ago))
    log = page_world.Transcript(BAKERY, repo)
    ran(log, 1, given if tool == "Bash" else f"{repo}/{given}", name=tool, key="command" if tool == "Bash" else "file_path")
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude-acme")
    told, whole = kept_told(vault, acme), kept_told(vault, None)
    assert told() == whole() == (1, 1)
    for link, target in moves.items():
        link.rmdir() if os.name == "nt" else link.unlink()
        ui_world.link(link, target)
    assert (told(), whole()) == ((0, 0), moved)


def test_a_kept_count_follows_where_the_projects_lie(vault, acme, tmp_path):
    """With another projects folder in the manifest the session's repo is
    none, and acme may know of nothing in it."""
    log = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site")
    for n, path in enumerate((tmp_path / "code/Shop-Site/menu.py", tmp_path / "home/.claude-acme/notes.md")):
        ran(log, n, str(path), name="Read", key="file_path")
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude-acme")
    told, manifest = kept_told(vault, acme), vault / "System/machines.toml"
    assert told() == (2, 2)
    text = manifest.read_text(encoding="utf-8")
    ui_world.write(vault, "System/machines.toml", text.replace((tmp_path / "code").as_posix(), (tmp_path / "elsewhere").as_posix()))
    assert told() == (1, 1)


@pytest.mark.parametrize("command, path", [
    ("git show HEAD:menu.py", "menu.py"), ("cd docs && git show HEAD:docs/menu.py", "docs/menu.py"), ("cd docs && git show HEAD:./menu.py", "docs/menu.py"),
    ("cd nested && git show HEAD:menu.py", None), ("cat docs/../menu.py", "menu.py")])
def test_what_git_shows_counts_when_the_disk_says_where_it_lies(vault, acme, tmp_path, command, path):
    """`git show` counts from the top of the repo it ran in, and `nested` is one of its own."""
    shop = tmp_path / "code/Shop-Site"
    for folder in ("docs", "nested/.git"):
        (shop / folder).mkdir(parents=True, exist_ok=True)
    log = page_world.Transcript(BAKERY, shop)
    ran(log, 1, command)
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude-acme")
    for view in (None, acme):
        items = threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, view)["items"]
        assert [one["path"] for one in items] == ([str(shop / path)] if path else [])


@pytest.mark.parametrize("tool, given, told", [
    ("Bash", "cat gone/../menu.py", False), ("Read", "gone/../menu.py", os.name == "nt"), ("Bash", "cd gone/.. && cat menu.py", True)])
def test_a_step_back_from_a_folder_that_is_gone_tells_an_account_nothing(vault, acme, tmp_path, tool, given, told):
    """`gone` can have been a link to a folder the account may not know of. A
    shell's `cd` steps back in the path as it is written, wherever a link led,
    and so does a tool on Windows."""
    log = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site")
    ran(log, 1, given, name=tool, key={"Bash": "command", "Read": "file_path"}[tool])
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude-acme")
    for view, is_told in ((acme, told), (None, True)):
        items = threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, view)["items"]
        assert [one["path"] for one in items] == [str(tmp_path / "code/Shop-Site/menu.py")] * is_told


@pytest.mark.parametrize("tool", ["Read", "Bash"])
@pytest.mark.parametrize("way", ["docs/./..", "docs//..", "docs/v2/.././/.."])
def test_a_step_back_takes_a_folder_and_not_the_dot_or_slash_before_it(vault, acme, tmp_path, tool, way):
    """Of each file one lies in a folder of the same name where the way would
    lead by a step too few, and the hidden repo's there is the account's own."""
    shop = tmp_path / "code/Shop-Site"
    for name in ("menu.md", "docs/menu.md", "docs/v2/menu.md", "Garden/plan.md", "docs/Garden/plan.md", "../Garden/plan.md"):
        ui_world.write(shop, name, "x")
    log = page_world.Transcript(BAKERY, shop)
    for n, name in enumerate(("menu.md", "../Garden/plan.md")):
        ran(log, n, f"cat '{shop}/{way}/{name}'" if tool == "Bash" else f"{shop}/{way}/{name}", name=tool, key="command" if tool == "Bash" else "file_path")
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude-acme")
    for view, paths in ((None, [tmp_path / "code/Garden/plan.md", shop / "menu.md"]), (acme, [shop / "menu.md"])):
        items = threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, view)["items"]
        assert [one["path"] for one in items] == list(map(str, paths))


@pytest.mark.parametrize("tool, given, path", [
    ("Read", "to-deep/../menu.md", "Shop-Site/menu.md" if os.name == "nt" else "Shop-Site/deep/menu.md"),
    ("Read", "to-deep/../../Garden/docs/plan.md", "Garden/docs/plan.md" if os.name == "nt" else "Shop-Site/Garden/docs/plan.md"),
    ("PowerShell", "to-deep/../menu.md", "Shop-Site/menu.md" if os.name == "nt" else None),
    ("PowerShell", "to-deep/../../Garden/docs/plan.md", "Garden/docs/plan.md" if os.name == "nt" else None),
    ("Bash", "to-deep/../menu.md", None)])
def test_a_step_back_leads_where_the_tool_itself_goes(vault, acme, tmp_path, tool, given, path):
    """Tried on Windows on 2026-12-24: Node's `readFileSync` and PowerShell's
    `gc` drop the name before a `..`, wherever a link of that name leads. Git
    Bash's `cat` follows the link first, as every program does elsewhere, but
    drops the name in a whole Windows path, as here, and in one with `\\`.
    Erudition doesn't tell the two apart and tells neither."""
    code = tmp_path / "code"
    for name in ("menu.md", "docs/menu.md", "deep/menu.md", "deep/v2/menu.md", "Garden/docs/plan.md", "../Garden/docs/plan.md"):
        ui_world.write(code / "Shop-Site", name, "x")
    ui_world.link(code / "Shop-Site/to-deep", code / "Shop-Site/deep/v2")
    log = page_world.Transcript(BAKERY, code / "Shop-Site")
    said, key = {"Read": ("{}", "file_path"), "Bash": ("cat '{}'", "command"), "PowerShell": ("gc '{}'", "command")}[tool]
    ran(log, 1, said.format(f"{code / 'Shop-Site'}/{given}"), name=tool, key=key)
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude-acme")
    for view, may_know in ((None, True), (acme, path and path.startswith("Shop-Site"))):
        items = threadpage.Threads(ui_world.config()).unnamed("thread-bakery", COMPACTED, view)["items"]
        assert [one["path"] for one in items] == ([str(code / path)] if path and may_know else [])


def test_a_kept_count_follows_where_the_session_went(vault, acme, tmp_path):
    """A worktree of its repo within a repo that is hidden from the account is
    named once the session itself was there."""
    log, tree = page_world.Transcript(BAKERY, tmp_path / "code/Shop-Site"), tmp_path / "code/Garden/trees/one"
    page_world.git(tmp_path / "code/Shop-Site", "commit", "-q", "--allow-empty", "-m", "start")
    page_world.git(tmp_path / "code/Shop-Site", "worktree", "add", "-q", "--detach", str(tree))
    for folder in (tmp_path / "code/Garden", tree.parent, tree):
        os.utime(folder, (ui_world.NOW.timestamp(),) * 2)
    ran(log, 1, str(tree / "menu.py"), name="Read", key="file_path")
    compacts(log, "Nothing is named.")
    log.save(tmp_path / "home/.claude-acme")
    told = kept_told(vault, acme)
    assert told() == (0, 0)
    ran(log, 3590, "ls", folder=str(tree))
    log.save(tmp_path / "home/.claude-acme")
    assert told() == (1, 1)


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
    note = projectnote.project_of(ui_world.config(), str(tmp_path / folder), None)
    assert (Path(note.rel).stem if note else None) == name


def test_a_project_an_account_may_not_read_is_none(vault, acme, tmp_path):
    garden = vault / "01-Projects/Garden/Garden.md"
    garden.write_text(garden.read_text(encoding="utf-8").replace("status:", "repo: Garden\nstatus:"), encoding="utf-8")
    cwd = str(tmp_path / "code/Garden")
    note = projectnote.project_of(ui_world.config(), cwd, None)
    assert note is not None and note.rel == "01-Projects/Garden/Garden.md"
    assert projectnote.project_of(ui_world.config(), cwd, acme) is None


DEFAULT_SETTINGS = {"open_in_threads": True, "theme": "ridge", "appearance": "system", "accent": "", "idle_hours": 2,
                    "today_lines": 12, "near_limit": 80, "motion": "system", "breakdown_open": "largest", "new_versions": "daily"}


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
    spelled = os.path.normpath if os.name == "nt" else str
    assert whole[0] == sorted((spelled(path), 2 if path == others[0] else 1) for path in (*mine, *others)) and whole[2] == [others[0]]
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



# --- a subagent at work (v21/14) ------------------------------------------------------------


def test_a_thread_says_how_far_its_subagents_have_got_only_while_one_has_no_end(vault, acme, tmp_path):
    """It is what "How it got here" is asked for again by: the session's own
    transcript stays as it is while one works. The clock makes the document
    old, soon as long as one of them moves, seldom once none did for half an
    hour."""
    log, home = page_world.bakery_session(vault, tmp_path / "code"), tmp_path / "home/.claude-acme"
    told = []

    def said(minutes_ago: float) -> str:
        return (ui_world.NOW - dt.timedelta(minutes=minutes_ago)).isoformat()

    def wrote(minutes_ago: float) -> None:
        at = (ui_world.NOW - dt.timedelta(minutes=minutes_ago)).timestamp()
        os.utime(path, (at, at))

    def answered() -> None:
        log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": "toolu_b", "content": "Done"}]}, toolUseResult={"agentId": "b"})

    waited_for = {"model": page_world.MODEL, "content": [{"type": "tool_use", "id": "toolu_b", "name": "Agent", "input": {}}], "usage": {"input_tokens": 50_000}}
    path = page_world.subagent(log.save(home), "a", tmp_path / "code/Shop-Site", ["menu.py"], "toolu_a")
    for step in (lambda: wrote(5), lambda: page_world.launched(log, "toolu_a", "a", timestamp=said(40)), lambda: wrote(31),
                 lambda: log.add("assistant", message=waited_for, timestamp=said(1)), answered, lambda: page_world.ends(log, "a", "toolu_a")):
        step()
        log.save(home)
        for view in (None, acme):
            sources = changes.Sources(now=ui_world.NOW)
            document = threadpage.Threads(ui_world.config()).document("thread-bakery", view, ui_world.NOW, T3Said("idle", 0, (), None, 0), None, sources)
            told.append((document.get("subagents"), sources.until and round((sources.until - ui_world.NOW).total_seconds())))
    files = {"files": 1, "bytes": path.stat().st_size + path.with_suffix(".meta.json").stat().st_size}
    ended, at_work, still, two, one_ended = (None, None), ({"open": 1, "moving": 1, **files}, 10), ({"open": 1, "moving": 0, **files}, 300), (
        {"open": 2, "moving": 1, **files}, 10), ({"open": 1, "moving": 0, **files}, 300)
    assert told == [one for one in (ended, at_work, still, two, one_ended, ended) for _ in range(2)]
