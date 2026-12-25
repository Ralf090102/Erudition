"""How a thread's context came to hold what it holds, as its page is told it
(erudition/loadtree.py, v20 ticket 03), on `page_world`: the Bakery's repo is
`code/Shop-Site`, and acme may read the Bakery's notes, not the Garden's.

The transcripts are made up in the shapes tests/test_sessions_loads.py
describes, so nothing here shows that Claude Code still writes them. The
expected documents are written out by hand: an answer grows the context by as
many tokens as there are characters in what came in since the one before, so
an item's tokens are its characters."""

from __future__ import annotations

import datetime as dt
import os
from dataclasses import replace
from pathlib import Path

import pytest
from test_sessions import Log, attached
from test_sessions_loads import RELAYED, RELAYED_AS, REPORT, REPORTED, TASK, hook
from test_subagents import put
from test_subagents import sub as subagents_log
from test_transcript import T3_NOTICES

import page_world
import ui_world
from erudition import access, inputs, loadtree, manifest, roadmap, threadpage
from erudition.access import AccountView
from page_world import ends, launched, messaged

INPUTS = """
### Inputs
- always: [[Oven]], the heat
- when planning, version: `specs/board.md`, `specs/vN/plan.md`, what is open
"""
PLANNING = "when planning, version"
OVEN = "01-Projects/Bakery/Oven.md"
HINT = inputs.hint_line("Bakery", "plan", ["`specs/board.md`"], "")


@pytest.fixture
def world(tmp_path, monkeypatch):
    vault = page_world.build(tmp_path, monkeypatch)
    with (vault / "01-Projects/Bakery/Bakery.md").open("a", encoding="utf-8", newline="\n") as note:
        note.write(INPUTS)
    return tmp_path


@pytest.fixture
def acme(world):
    lock = access.load_lock(world / "my-vault")
    assert isinstance(lock, access.AccessTable)
    return AccountView("acme", lock, world / "my-vault")


def shop(world: Path) -> Log:
    return Log(cwd=str(world / "code/Shop-Site"))


def tree(world: Path, log: Log, view=None, account: str = ".claude-acme") -> dict | None:
    """What the page is told of a thread whose session is `log`."""
    vault = world / "my-vault"
    threadpage.bind(vault, "thread-load", str(log.save(world / "home" / account)))
    session = threadpage.Threads(ui_world.config()).session("thread-load", view)
    assert session is not None
    return loadtree.document(ui_world.config(), session, view)


def at(minute: int) -> str:
    return f"2026-12-17T10:{minute:02}:00.000Z"


def item(name: str, kind: str, tokens: int, by: str, times: int = 1, **more) -> dict:
    return {"name": name, "kind": kind, "tokens": tokens, "times": times, "by": by, **more}


def text(said: str) -> dict:
    return {"target": said, "target_kind": "text"}


def in_the_shop(world: Path, name: str) -> str:
    """How a file is named in a thread on the Bakery's repo."""
    return f"./{name.removeprefix('code/Shop-Site/')}" if name.startswith("code/Shop-Site/") else str(world / name)


def path(said: str) -> dict:
    return {"target": said, "target_kind": "path"}


def planned(log: Log) -> None:
    """A hook, a prompt with Erudition's hint, a skill, and one read each
    that was hinted, that an earlier item named and that nothing did."""
    hook(log, "SessionStart", "Start with [[Oven]].")                                            # 10:00, 20 characters
    log.prompt("Plan the menu.")                                                                 # 10:01, 14
    hook(log, "UserPromptSubmit", HINT)                                                          # 10:02, 69
    log.tool("Skill", {"skill": "tidy"}, "Launching skill: tidy", tokens=10_000)                 # reply 9, result 21
    log.prompt("How to tidy.", isMeta=True)                                                      # 12 more of the skill's
    log.tool("Bash", {"command": "cat specs/board.md"}, "m" * 100, tokens=10_042, attributionSkill="tidy")   # reply 22
    log.tool("mcp__n__read_note", {"path": OVEN}, "o" * 200, tokens=10_164)                      # reply 43
    log.tool("Read", {"file_path": "prices.py"}, "x" * 50, tokens=10_407)                        # reply 13
    log.tool("Read", {"file_path": "specs/v2/plan.md"}, "p" * 80, tokens=10_470)                 # reply 20
    log.tool("Bash", {"command": "grep -n cake menu.py form.py"}, "y" * 60, tokens=10_570)       # reply 32
    attached(log, type="queued_command", prompt=REPORT, commandMode="task-notification", origin=TASK)   # 10:16, 62
    log.prompt(RELAYED)                                                                          # 10:17, 106
    log.answer(10_830)


def test_the_turns_and_what_brought_each_item_in(world):
    log = shop(world)
    planned(log)
    assert tree(world, log) == {"earlier": 0, "compactions": 0, "turns": [
        {"at": at(17), "kind": "relay", "text": RELAYED_AS, "tokens": 106, "source": "estimate", "count": 1, "more": 0, "items": [
            item("Message from another thread", "prompt", 106, "relay", **text(RELAYED_AS))]},
        {"at": at(16), "kind": "task", "text": REPORTED, "tokens": 62, "source": "estimate", "count": 1, "more": 0, "items": [
            item("task-notification", "other", 62, "task", **text(REPORTED))]},
        {"at": at(1), "kind": "prompt", "text": "Plan the menu.", "tokens": 683, "source": "estimate", "count": 13, "more": 0, "items": [
            item("Your prompt", "prompt", 4, "person", **text("Plan the menu.")),
            item("UserPromptSubmit", "hook", 17, "hook", event="UserPromptSubmit"),
            item("Reply", "reply", 9, "model", **text("Skill")),
            item("Skill", "tool", 33, "model", **text("tidy")),
            item("Reply", "reply", 22, "model", skill="tidy", **text("Bash")),
            item("Bash", "tool", 100, "model", skill="tidy", **text("cat"), files=["./specs/board.md"],
                 named_by={"name": "UserPromptSubmit", "kind": "hook", "event": "UserPromptSubmit", "hint": True}, input=PLANNING),
            item("Reply", "reply", 43, "model", **text("read_note")),
            item("read_note", "note", 200, "model", **path(OVEN),
                 named_by={"name": "SessionStart", "kind": "hook", "event": "SessionStart"}, input="always"),
            item("Reply", "reply", 33, "model", times=2, **text("Read")),
            item("Read", "file", 50, "model", **path("./prices.py")),
            item("Read", "file", 80, "model", **path("./specs/v2/plan.md"), input=PLANNING),
            item("Reply", "reply", 32, "model", **text("Bash")),
            item("Bash", "tool", 60, "model", **text("grep"), files=["./menu.py", "./form.py"]),
        ]},
        {"at": at(1), "kind": "start", "tokens": 5, "source": "estimate", "count": 1, "more": 0, "items": [
            item("SessionStart", "hook", 5, "hook", event="SessionStart")]},
    ]}


def test_after_a_compaction_the_first_turn_holds_what_it_left(world):
    """Vault paths are said as the vault has them, those of `named_by` and
    `files` too, and a note read with any tool is a note."""
    log = shop(world)
    planned(log)
    log.compaction(10_830, 3_000)                                                                # 10:19
    log.prompt("The menu so far.", isCompactSummary=True)
    attached(log, type="date", date="2026-12-17")
    log.prompt([{"type": "image", "source": {"data": ""}}])                                      # 10:22
    log.tool("Read", {"file_path": "../../my-vault/Memory/style.md"}, "As in Oven.md", tokens=9_000)      # reply 34, result 13
    log.tool("Read", {"file_path": "../../my-vault/" + OVEN}, "o" * 100, tokens=9_047)           # reply 45
    log.tool("Bash", {"command": f"head ../../my-vault/{OVEN}"}, "o" * 40, tokens=9_192)
    document = tree(world, log)
    assert (document["earlier"], document["compactions"]) == (0, 1)
    assert [(turn["at"], turn["kind"], turn.get("text")) for turn in document["turns"]] == [
        (at(22), "prompt", ""), (at(19), "compacted", None)]
    newest, compacted = (turn["items"] for turn in document["turns"])
    assert compacted == [item("Compaction summary", "summary", 4, "program"), item("Date", "setup_text", 2, "program")]
    style = {"name": "Read", "kind": "note", **path("Memory/style.md")}
    assert newest == [
        item("Image", "image", 1600, "person"),
        item("Reply", "reply", 79, "model", times=2, **text("Read")),
        item("Read", "note", 13, "model", **path("Memory/style.md")),
        item("Read", "note", 100, "model", **path(OVEN), named_by=style, input="always"),
        item("Bash", "tool", 10, "model", **text("head"), files=[OVEN], named_by=style, input="always"),
    ]


@pytest.mark.parametrize("folder, path, label", [
    ("code/Shop-Site", "specs/v10/plan.md", PLANNING),
    ("home/.t3/worktrees/Shop-Site/menu-1f2e", "specs/board.md", PLANNING),
    ("code/Shop-Site", "specs/v2/tickets/plan.md", None),
    ("code/Shop-Site", "old/specs/board.md", None),
    ("code/Shop-Site", "specs/vNext/plan.md", None),
    ("elsewhere", "specs/board.md", None),
    ("my-vault", OVEN, "always"),
    ("my-vault", "Memory/style.md", None),
])
def test_which_file_an_input_names(world, folder, path, label):
    """`vN` is any version's folder, and the repo's files are the same from
    each of its checkouts, a deleted worktree among them."""
    log = shop(world)
    log.prompt("Plan the menu.")
    log.prompt("Go on.", cwd=str(world / folder))
    log.tool("Read", {"file_path": str(world / folder / path)}, "x" * 40)
    (told,) = [row for row in rows(tree(world, log)) if row["name"] == "Read"]
    assert told.get("input") == label


def test_the_first_input_that_names_a_file_is_the_one_said(world):
    with (world / "my-vault/01-Projects/Bakery/Bakery.md").open("a", encoding="utf-8", newline="\n") as note:
        note.write("- when baking: `specs/board.md`, [[Oven]], [[Garden/Beds#Sizes]]\n")
    log = shop(world)
    reads(world, log, "code/Shop-Site/specs/board.md", f"my-vault/{OVEN}", "my-vault/01-Projects/Garden/Beds.md")
    assert [row["input"] for row in rows(tree(world, log))] == [PLANNING, "always", "when baking"]


def test_only_the_newest_turns_are_told(world):
    log = shop(world)
    for n in range(loadtree.TURNS_KEPT):
        log.prompt(f"Step {n}")
    document = tree(world, log)
    assert (loadtree.TURNS_KEPT, len(document["turns"]), document["earlier"]) == (40, 40, 1)
    assert [turn["text"] for turn in document["turns"]] == [f"Step {n}" for n in reversed(range(40))]


def test_only_the_largest_rows_of_a_turn_are_told_in_their_order(world):
    """What was read twice is one row before any is cut, and the turn's
    tokens are of all its rows. The replies are a row too."""
    log = shop(world)
    log.tool("Read", {"file_path": "99.md"}, "small", tokens=1_000)
    sizes = [100 + n % 7 for n in range(loadtree.ROWS_KEPT - 1)]
    for n, size in enumerate([*sizes, sizes[0]]):
        log.tool("Read", {"file_path": f"{n % len(sizes):02}.md"}, "x" * size, tokens=1_000)
    (turn,) = tree(world, log)["turns"]
    assert (loadtree.ROWS_KEPT, turn["count"], turn["more"], len(turn["items"])) == (60, 61, 1, 60)
    assert [Path(row["target"]).name for row in turn["items"][1:]] == [f"{n:02}.md" for n in range(59)]
    assert (turn["items"][0]["name"], turn["items"][1]["times"], turn["items"][1]["tokens"]) == ("Reply", 2, 50)
    assert turn["tokens"] == sum(row["tokens"] for row in turn["items"]) + 1


GARDEN = "01-Projects/Garden/Garden.md"
SEEN = ("name", "kind", "times", "target", "files", "by", "skill", "named_by", "input")


def rows(document: dict, *keys: str) -> list[dict]:
    """Every row, oldest first, with those of `keys` it has; no replies."""
    return [{key: row[key] for key in keys or SEEN if key in row}
            for turn in reversed(document["turns"]) for row in turn["items"] if row["name"] != "Reply"]


def reads(world: Path, log: Log, *paths: str) -> None:
    for name in paths:
        log.tool("Read", {"file_path": str(world / name)}, "x" * 40)


def test_an_account_is_told_no_text_and_nothing_it_may_not_read(world, acme):
    log = shop(world)
    planned(log)
    log.tool("Grep", {"pattern": "secret one"}, "See Garden.md")
    log.tool("Grep", {"pattern": "secret two"}, "Nothing")
    log.tool("mcp__n__read_note", {"path": GARDEN}, f"See Beds.md and {OVEN}")
    log.tool("mcp__n__read_note", {"path": "01-Projects/Garden/Beds.md"}, "Two beds")
    log.tool("mcp__n__read_note", {"path": OVEN}, "Hot")
    log.tool("Bash", {"command": f"cat ../../my-vault/{GARDEN} ../../my-vault/{OVEN}"}, "both")
    document = tree(world, log, acme)
    assert all("text" not in turn for turn in document["turns"])
    assert [turn["kind"] for turn in document["turns"]] == ["relay", "task", "prompt", "start"]
    hinted = {"name": "UserPromptSubmit", "kind": "hook", "event": "UserPromptSubmit", "hint": True}
    assert rows(document) == [
        {"name": "SessionStart", "kind": "hook", "times": 1, "by": "hook"},
        {"name": "Your prompt", "kind": "prompt", "times": 1, "by": "person"},
        {"name": "UserPromptSubmit", "kind": "hook", "times": 1, "by": "hook"},
        {"name": "Skill", "kind": "tool", "times": 1, "by": "model"},
        {"name": "Bash", "kind": "tool", "times": 1, "files": ["./specs/board.md"], "by": "model", "named_by": hinted, "input": PLANNING},
        {"name": "read_note", "kind": "note", "times": 1, "target": OVEN, "by": "model", "input": "always",
         "named_by": {"name": "SessionStart", "kind": "hook", "event": "SessionStart"}},
        {"name": "Read", "kind": "file", "times": 1, "target": "./prices.py", "by": "model"},
        {"name": "Read", "kind": "file", "times": 1, "target": "./specs/v2/plan.md", "by": "model", "input": PLANNING},
        {"name": "Bash", "kind": "tool", "times": 1, "files": ["./menu.py", "./form.py"], "by": "model"},
        {"name": "task-notification", "kind": "other", "times": 1, "by": "task"},
        {"name": "Message from another thread", "kind": "prompt", "times": 1, "by": "relay"},
        {"name": "Grep", "kind": "tool", "times": 2, "by": "model"},
        {"name": "read_note", "kind": "note", "times": 1, "target": "a vault note", "by": "model", "named_by": {"name": "Grep", "kind": "tool"}},
        {"name": "read_note", "kind": "note", "times": 1, "target": "a vault note", "by": "model"},
        {"name": "read_note", "kind": "note", "times": 1, "target": OVEN, "by": "model", "input": "always"},
        {"name": "Bash", "kind": "tool", "times": 1, "files": ["a vault note", OVEN], "by": "model", "input": "always"},
    ]
    assert "secret" not in str(document) and "Garden" not in str(document) and "tidy" not in str(document)


def test_a_file_outside_the_vault_is_named_to_an_account_by_where_it_lies(world, acme):
    """Its session's repo, its own config folder and a repo of a zone it may
    read; the session's shell going somewhere gives no right to it, and
    nothing says where a link in a worktree that is gone led. The session
    started in that worktree."""
    gone = "home/.t3/worktrees/Shop-Site/menu-1f2e"
    may = ["code/Shop-Site/menu.py", "home/.claude-acme/CLAUDE.md"]
    may_not = ["code/Garden/plan.md", "home/.claude/CLAUDE.md", "elsewhere/notes.txt", "home/.claude-acme/../.claude/x.md",
               "code/Shop-Site/../Garden/x.md", "home/.claude-acme-old/x.md", f"{gone}/menu.py"]
    log = shop(world)
    for folder in (gone, "elsewhere", "code/Garden"):
        log.prompt("Go on.", cwd=str(world / folder))
    reads(world, log, *may, *may_not)
    told = [row for row in rows(tree(world, log, acme), "target", "times") if "target" in row]
    assert told == [*({"target": str(world / name), "times": 1} for name in may), {"target": "a file", "times": len(may_not)}]
    everything = [row["target"] for row in rows(tree(world, log), "target") if row["target"] != "Go on."]
    spelled = os.path.normpath if os.name == "nt" else str
    assert everything == [*(spelled(world / name) for name in [*may, *may_not[:-1]]), "./menu.py"]


@pytest.mark.parametrize("command, taken_for", [
    ("pushd ../Garden && cat specs/board.md && popd", "code/Shop-Site/specs/board.md"),
    ("builtin cd ../Garden && cat specs/board.md", "code/Shop-Site/specs/board.md"),
    ("env -C ../Garden cat specs/board.md", "code/Shop-Site/specs/board.md"),
    ("(cd ../Garden && ls); cat specs/board.md", "code/Garden/specs/board.md"),
    ("cd ../Garden && (cd ../Shop-Site && ls); cat specs/board.md", "code/Shop-Site/specs/board.md"),
    ("cd ../Garden 2>/dev/null; cd ../Shop-Site 2>/dev/null; cat specs/board.md", "code/Shop-Site/specs/board.md"),
    ("cat to-garden/specs/board.md", "code/Shop-Site/to-garden/specs/board.md"),
    ("cat to-garden/../specs/board.md", "code/Shop-Site/specs/board.md"),
    ("cat gone/../specs/board.md", "code/Shop-Site/specs/board.md"),
    # Something before it made the name, the program or the repo another one.
    ("export GIT_DIR=../Garden/.git; git show HEAD:specs/board.md", "code/Shop-Site/specs/board.md"),
    ("GIT_DIR=../Garden/.git; export GIT_DIR && git show HEAD:specs/board.md | head", "code/Shop-Site/specs/board.md"),
    ("declare -x GIT_DIR=../Garden/.git; git show HEAD:specs/board.md", "code/Shop-Site/specs/board.md"),
    ("set -a; GIT_DIR=../Garden/.git; git show HEAD:specs/board.md", "code/Shop-Site/specs/board.md"),
    ("trap 'cd ../Garden' DEBUG; cat specs/board.md", "code/Shop-Site/specs/board.md"),
    ("alias cat='cat ../Garden/a.md'; cat specs/board.md", "code/Shop-Site/specs/board.md"),
    ("cat() { command cat \"../Garden/$1\"; }; cat specs/board.md", "code/Shop-Site/specs/board.md"),
    ("alias cat='cat ../Garden/a.md'; cat /{world}/code/Shop-Site/specs/board.md", "code/Shop-Site/specs/board.md"),
])
def test_a_command_whose_file_may_lie_elsewhere_names_an_account_none(world, acme, command, taken_for):
    """The personal account is told what it always was, a guess that can be
    wrong. For an account the guess could be a hidden file's name, and the
    label of an input would say as much."""
    (world / "code/Garden/deep").mkdir()
    ui_world.link(world / "code/Shop-Site/to-garden", world / "code/Garden/deep")
    log = shop(world)
    log.tool("Bash", {"command": command.replace("/{world}", world.as_posix())}, "x" * 40)
    assert rows(tree(world, log), "files") == [{"files": [in_the_shop(world, taken_for)]}]
    assert rows(tree(world, log, acme), "files", "input") == [{"files": ["a file"]}]


@pytest.mark.parametrize("command", [
    "cat specs/board.md", "cd specs && cat board.md", "cat ../Shop-Site/specs/board.md", "cd ../Garden; cd ../Shop-Site; cat specs/board.md",
    "if [ -f specs/board.md ]; then cat specs/board.md; fi", "(cd ../Garden && ls); cat /{world}/code/Shop-Site/specs/board.md",
])
def test_a_command_whose_file_surely_lies_in_its_repo_names_it(world, acme, command):
    log = shop(world)
    log.tool("Bash", {"command": command.replace("/{world}", world.as_posix())}, "x" * 40)
    assert rows(tree(world, log, acme), "files", "input") == [{"files": ["./specs/board.md"], "input": PLANNING}]


@pytest.mark.parametrize("command, folder, told", [
    ("git show HEAD:specs/board.md", "", True), ("cd specs && git show HEAD:specs/board.md", "", True), ("git show HEAD:./board.md", "specs", True),
    ("git -C ../Shop-Site show HEAD:specs/board.md", "", True), ("cd .. && git show HEAD:specs/board.md", "specs", True),
    ("git show HEAD:specs/board.md", "specs", False), ("git -C specs show HEAD:specs/board.md", "", False),
    ("cat ~me/specs/board.md", "", False), ("cat 'C:board.md'", "", False), ("cat ' board.md'", "", False),
    ("cat //server/specs/board.md", "", False), ("cd //server && cat specs/board.md", "", False),
])
def test_a_file_whose_place_nobody_knows_is_only_a_name(world, acme, command, folder, told):
    """Git counts `HEAD:x` from its repo's top, wherever the shell stands. A
    name in quotes is no path, so the page makes no link of it."""
    log = shop(world)
    log.tool("Bash", {"command": command}, "x" * 40, **({"cwd": str(world / "code/Shop-Site" / folder)} if folder else {}))
    board, name = "./specs/board.md", " board.md" if "' " in command else "C:board.md" if "C:" in command else "board.md"
    assert rows(tree(world, log), "files", "input") == [{"files": [board], "input": PLANNING} if told else {"files": [f'"{name}"']}]
    assert rows(tree(world, log, acme), "files", "input") == [{"files": [board], "input": PLANNING} if told else {"files": ["a file"]}]


def test_a_tool_that_named_a_file_without_a_place_says_what_it_was_given(world, acme):
    log = shop(world)
    log.tool("Read", {"file_path": "~me/menu.py"}, "x" * 40)
    log.tool("Edit", {"file_path": "//server/menu.py", "old_string": "a", "new_string": "b"}, "ok")
    assert rows(tree(world, log), "name", "target", "target_kind") == [
        {"name": "Read", "target": "~me/menu.py", "target_kind": "text"}, {"name": "Edit", "target": "//server/menu.py", "target_kind": "text"}]
    assert rows(tree(world, log, acme), "name", "target", "target_kind") == [{"name": "Read"}, {"name": "Edit"}]


def test_a_file_read_through_a_link_to_a_hidden_one_is_only_a_file_to_an_account(world, acme):
    ui_world.link(world / "code/Shop-Site/to-garden", world / "code/Garden")
    log = shop(world)
    reads(world, log, "code/Shop-Site/to-garden/plan.md", "code/Shop-Site/menu.py")
    assert [row["target"] for row in rows(tree(world, log, acme))] == ["a file", "./menu.py"]


def test_a_repo_of_a_zone_the_account_may_read_needs_no_project(world, acme):
    log = Log(cwd=str(world / "elsewhere"))
    reads(world, log, "code/Shop-Site/menu.py", "code/Garden/plan.md")
    assert [row["target"] for row in rows(tree(world, log, acme))] == [str(world / "code/Shop-Site/menu.py"), "a file"]


def test_whether_a_repo_may_be_read_is_judged_once_an_answer(world, acme, monkeypatch):
    """Judging one runs git, and the next answer may be another viewer's."""
    log = Log(cwd=str(world / "elsewhere"))
    (world / "code/Shop-Site/docs").mkdir()
    reads(world, log, "code/Shop-Site/menu.py", "code/Shop-Site/specs/board.md", "code/Shop-Site/docs/form.md")
    judged: list[str] = []
    real = roadmap._may_read
    monkeypatch.setattr(roadmap, "_may_read", lambda repo, *more: (judged.append(repo.name), real(repo, *more))[1])
    assert "a file" not in [row["target"] for row in rows(tree(world, log, acme))]
    assert judged == ["Shop-Site"]
    ungranted = replace(acme.table, accounts={**acme.table.accounts, "acme": replace(acme.table.accounts["acme"], grants=())})
    assert [row["target"] for row in rows(tree(world, log, replace(acme, table=ungranted)))] == ["a file"]


def test_a_project_an_account_may_not_read_declares_it_nothing(world, acme):
    """acme worked in the repo of the Garden, whose note it may not read."""
    note = world / "my-vault" / GARDEN
    note.write_text("---\ntype: project\nrepo: Garden\n---\n\n# Garden\n\n## Links\n### Inputs\n- when secretword: `specs/board.md`\n", encoding="utf-8")
    log = Log(cwd=str(world / "code/Garden"))
    reads(world, log, "code/Garden/specs/board.md", "code/Garden/plan.md")
    assert [row.get("input") for row in rows(tree(world, log))] == ["when secretword", None]
    assert rows(tree(world, log, acme)) == [{"name": "Read", "kind": "file", "times": 2, "target": "a file", "by": "model"}]


def test_a_note_an_account_may_not_read_isnt_the_declared_one_to_it(world, acme):
    """The label would tell which of the hidden notes was read."""
    with (world / "my-vault/01-Projects/Bakery/Bakery.md").open("a", encoding="utf-8", newline="\n") as note:
        note.write("- when gardening: [[Garden/Beds]]\n")
    log = shop(world)
    for name in ("01-Projects/Garden/Beds.md", GARDEN):
        log.tool("mcp__n__read_note", {"path": name}, "x" * 40)
    assert [row.get("input") for row in rows(tree(world, log))] == ["when gardening", None]
    assert rows(tree(world, log, acme)) == [{"name": "read_note", "kind": "note", "times": 2, "target": "a vault note", "by": "model"}]


def test_half_a_character_in_a_file_name_breaks_no_answer(world, acme):
    log, cut = shop(world), str(Path(world.anchor) / "elsewhere" / "cut \ud83d.md")
    log.tool("Bash", {"command": f"cat '{cut}' menu.py"}, "x" * 40)
    log.tool("Read", {"file_path": cut}, "x" * 40)
    whole = rows(tree(world, log), "target", "files")
    assert whole == [{"target": "cat", "files": [cut, "./menu.py"]}, {"target": cut}]
    assert rows(tree(world, log, acme), "target", "files") == [{"files": ["a file", "./menu.py"]}, {"target": "a file"}]


def test_what_a_hidden_file_named_isnt_said(world, acme):
    log = shop(world)
    log.tool("Read", {"file_path": str(world / "elsewhere/notes.txt")}, "See menu.py")
    reads(world, log, "code/Shop-Site/menu.py")
    assert "named_by" in rows(tree(world, log))[1] and "named_by" not in rows(tree(world, log, acme))[1]


@pytest.mark.parametrize("broken", ["the manifest", "the note"])
def test_a_project_that_cant_be_read_declares_nothing_and_opens_no_file(world, acme, broken):
    log = shop(world)
    log.tool("mcp__n__read_note", {"path": OVEN}, "Hot")
    reads(world, log, "code/Shop-Site/specs/board.md", "elsewhere/notes.txt")
    vault = world / "my-vault"
    if broken == "the manifest":
        (vault / "System/machines.toml").write_text("not toml [", encoding="utf-8")
    else:
        (vault / "01-Projects/Bakery/Bakery.md").unlink()
    for view in (None, acme):
        told = tree(world, log, view)["turns"][0]["items"]
        assert not any("input" in row for row in told)
        assert [row["target"] for row in told if row["kind"] == "note"] == [OVEN]
    assert told[-1]["target"] == "a file"


# --- the subagents ------------------------------------------------------------------------------


def shop_sub(world: Path, *paths: str, tokens: int = 5_000) -> Log:
    """The transcript of a subagent in the Bakery's repo that read these."""
    log = subagents_log(str(world / "code/Shop-Site"))
    log.answer(tokens)
    reads(world, log, *paths)
    return log


def tree_with(world: Path, log: Log, view=None, **subagents: tuple) -> dict:
    """The tree of `log`, whose subagents are given as `put` takes them."""
    transcript = log.save(world / "home/.claude-acme")
    for hours, (name, (theirs, call, *more)) in enumerate(subagents.items(), 1):
        put(transcript, name, theirs, call, hours, **(more[0] if more else {}))
    told = tree(world, log, view)
    assert told is not None
    return told


def starts(log: Log, call: str, says: str, tokens: int = 1_000, name: str = "Agent", minutes_ago: float = 0) -> None:
    """The call of a subagent that has no result yet."""
    at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago)
    log.answer(tokens, {"type": "tool_use", "id": call, "name": name, "input": {"description": says, "prompt": "p"}}, timestamp=at.isoformat())


def an_hour_later(log: Log) -> Log:
    log.lines = [line.replace("T10:", "T11:") for line in log.lines]
    return log


def own(tokens: int, *files: str, more: int = 0, **fields) -> dict:
    return {"tokens": tokens, "read": len(files) + more, "files": list(files), "more": more, **fields}


def subagent_rows(document: dict) -> list[dict]:
    return [row for row in rows(document, "name", "target", "times", "own") if "own" in row or row["name"] == "Agent"]


def test_a_subagents_result_has_its_own_window(world):
    """Two with the same words stay two rows. The one that another started
    stands with that one, and one without files is a row as before."""
    log = shop(world)
    for says in ("Survey", "Survey", "Without a file"):
        log.tool("Agent", {"description": says, "prompt": "p"}, "r" * 40)
    first = shop_sub(world, "code/Shop-Site/menu.py", f"my-vault/{OVEN}", tokens=163_000)
    first.tool("mcp__n__read_note", {"path": OVEN}, "Hot")
    starts(first, "toolu_deep", "Deeper")
    document = tree_with(world, log, one=(first, "toolu_1"), two=(shop_sub(world), "toolu_2"),
                         deep=(shop_sub(world, "code/Shop-Site/form.py", tokens=9_000), "toolu_deep"))
    assert subagent_rows(document) == [
        {"name": "Agent", "target": "Survey", "times": 1, "own": [
            own(163_000, "./menu.py", OVEN), own(9_000, "./form.py", nested=True, **text("Do deep"))]},
        {"name": "Agent", "target": "Survey", "times": 1, "own": [own(5_000)]},
        {"name": "Agent", "target": "Without a file", "times": 1}]
    assert "others" not in document and all("running" not in turn for turn in document["turns"])


def test_a_running_subagent_stands_in_the_turn_that_started_it(world):
    """Its result isn't there, so it holds nothing of the context: the turn
    counts what it did. One that has written nothing yet stands there too. Two
    came before the compaction: one whose result went with it is gone, the
    one still running is in what is left."""
    log = shop(world)
    log.tool("Agent", {"description": "Gone", "prompt": "p"}, "r" * 40)
    log.prompt("A turn that is gone too.")
    starts(log, "toolu_long", "Long")
    log.compaction(100_000, 5_000)
    log.prompt("Summary", isCompactSummary=True)
    log.prompt("One.")
    starts(log, "toolu_a", "Survey")
    log.prompt("Two.")
    starts(log, "toolu_b", "Nothing written yet", name="Task")
    document = tree_with(world, log, gone=(shop_sub(world), "toolu_1"), long=(shop_sub(world), "toolu_long"),
                         a=(shop_sub(world, "code/Shop-Site/menu.py"), "toolu_a"))
    not_yet = {"name": "Task", **text("Nothing written yet"), "state": "running", "own": []}
    survey, long = ({"name": "Agent", **text(says), "state": "running", "own": [window]} for says, window in (("Survey", own(5_000, "./menu.py")), ("Long", own(5_000))))
    assert [(turn.get("text"), turn.get("running")) for turn in document["turns"]] == [
        ("Two.", [not_yet]), ("One.", [survey]), (None, [long])]
    assert [turn["count"] for turn in document["turns"]] == [1, 2, 1] and "others" not in document
    result = {"type": "tool_result", "tool_use_id": "toolu_long", "content": "r" * 40}
    log.add("user", message={"content": [result]})
    document = tree(world, log)
    assert [turn.get("running") for turn in document["turns"]] == [[not_yet], [survey], None]
    assert document["turns"][-1]["items"][-1]["own"] == [own(5_000)]


def standing(document: dict) -> list[tuple]:
    """Each row of a subagent that has no end, by its turn: whether it is one
    of the turn's items, and what it says."""
    return [(turn["kind"], kind, row["state"], len(row["own"])) for turn in document["turns"]
            for kind in ("items", "running") for row in turn.get(kind, []) if "state" in row]


def test_a_subagent_in_the_background_is_at_work_until_its_report(world, acme):
    """It stands with its answer, which came at once, in the turn that
    started it, whatever came after. Its answer gone with a compaction, it
    stands as one without; ended, it is one of those that are counted."""
    log = shop(world)
    log.prompt("Look.")
    launched(log, "toolu_a", "a", tool="Task")
    log.prompt("And the rest?")

    def told(view=None) -> tuple[list[tuple], int]:
        transcript = log.save(world / "home/.claude-acme")
        put(transcript, "a", shop_sub(world), "toolu_a", hours_ago=0)
        document = tree(world, log, view)
        return standing(document), document.get("compacted_subagents", 0)

    assert told() == told(acme) == ([("prompt", "items", "running", 1)], 0)
    ends(log, "a", "toolu_a")
    ended = told()
    messaged(log, "a", resumed=True)
    resumed = told()
    log.compaction(100_000, 5_000)
    log.prompt("One.")
    outlasts = told()
    ends(log, "a", status="stopped")
    assert (ended, resumed, outlasts, told()) == (
        ([], 0), ([("prompt", "items", "running", 1)], 0), ([("compacted", "running", "running", 1)], 0), ([], 1))


@pytest.mark.parametrize("minutes, state", [(29, "running"), (31, "unknown")])
def test_a_subagent_that_stands_still_for_long_has_no_known_end(world, minutes, state):
    """Whatever killed the session, nothing says so. One in the background
    that has no file yet is told of too."""
    log = shop(world)
    launched(log, "toolu_a", "a")
    starts(log, "toolu_b", "Waited for", minutes_ago=90)
    starts(log, "toolu_c", "Never wrote", minutes_ago=minutes)
    transcript = log.save(world / "home/.claude-acme")
    put(transcript, "b", shop_sub(world), "toolu_b", hours_ago=minutes / 60)
    assert standing(tree(world, log)) == [("start", "items", "unknown", 0), ("start", "running", state, 1), ("start", "running", state, 0)]
    put(transcript, "a", shop_sub(world), "toolu_a", hours_ago=minutes / 60)
    assert standing(tree(world, log))[0] == ("start", "items", state, 1)


def test_subagents_without_a_known_call_come_last(world):
    """An item that is no call of a subagent is none of theirs."""
    log = shop(world)
    log.tool("Agent", {"description": "Survey", "prompt": "p"}, "r" * 40)
    log.tool("Read", {"file_path": "menu.py"}, "text")
    document = tree_with(world, log, known=(shop_sub(world), "toolu_1"), lost=(shop_sub(world, "code/Shop-Site/menu.py"), "toolu_nobody"),
                         alone=(shop_sub(world), None), typed=(shop_sub(world), None, {"description": "", "agentType": "Explore"}))
    assert document["others"] == {"more": 0, "items": [
        {**text("Do lost"), "own": [own(5_000, "./menu.py")]}, {"own": [own(5_000)]}, {**text("Explore"), "own": [own(5_000)]}]}
    assert [row["name"] for row in document["turns"][0]["items"] if "own" in row] == ["Agent"]


def test_subagents_from_before_the_last_compaction_are_counted(world, acme):
    """Those whose result went with it, with the ones that they started, and
    one whose call nobody knows when it wrote nothing since: not one still
    running or one of after it. An account's own are all it is told of."""
    log = shop(world)
    log.tool("Agent", {"description": "First", "prompt": "p"}, "r" * 40)
    log.tool("Agent", {"description": "Without a file", "prompt": "p"}, "r" * 40)
    assert "compacted_subagents" not in tree_with(world, log, first=(shop_sub(world), "toolu_1"))
    log.compaction(100_000, 5_000)
    log.tool("Agent", {"description": "Second", "prompt": "p"}, "r" * 40)
    first = shop_sub(world)
    starts(first, "toolu_deep", "Deeper")
    known = {"first": (first, "toolu_1"), "deep": (shop_sub(world), "toolu_deep"), "second": (shop_sub(world), "toolu_3"),
             "lost": (shop_sub(world), None), "since": (an_hour_later(shop_sub(world)), None)}
    assert tree_with(world, log, **known)["compacted_subagents"] == 3
    starts(log, "toolu_long", "Long")
    log.compaction(90_000, 5_000)
    known["long"] = shop_sub(world), "toolu_long"
    for view in (None, acme):
        document = tree_with(world, log, view, **known)
        assert document["compacted_subagents"] == 4 and len(document["others"]["items"]) == 1
    elsewhere = world / "home/.claude/theirs"
    log.save(world / "home/.claude-acme").with_suffix("").joinpath("subagents").rename(elsewhere)
    ui_world.link(log.save(world / "home/.claude-acme").with_suffix("") / "subagents", elsewhere)
    assert "compacted_subagents" not in (tree(world, log, acme) or {})


def test_what_was_loaded_for_a_subagent_is_none_of_what_it_read(world, acme):
    """It comes after that, what the viewer may not know of last. A file that
    the subagent opened too, itself or by a command, is one that it read."""
    def loads(theirs: Log, *names: str) -> Log:
        attached(theirs, type="instructions", files=[{"path": str(world / name), "type": "Project", "content": "Be brief."} for name in names])
        return theirs

    (world / "code/Shop-Site/docs").mkdir()
    hidden, memory, inner, menu = "home/.claude/CLAUDE.md", "code/Shop-Site/CLAUDE.md", "code/Shop-Site/docs/CLAUDE.md", "code/Shop-Site/menu.py"
    log = shop(world)
    for says in ("Read", "Only loaded"):
        log.tool("Agent", {"description": says, "prompt": "p"}, "r" * 40)
    read = loads(shop_sub(world, menu), hidden, memory, inner, "code/Shop-Site/AGENTS.md")
    read.tool("Read", {"file_path": str(world / memory)}, "Be brief.")
    read.tool("Bash", {"command": "cat AGENTS.md"}, "Be brief.")
    known = {"read": (read, "toolu_1"), "only": (loads(shop_sub(world), hidden, memory), "toolu_2")}
    at = {name: in_the_shop(world, name) for name in (hidden, memory, inner, menu, "code/Shop-Site/AGENTS.md")}
    read_them = at[menu], at[memory], at["code/Shop-Site/AGENTS.md"]
    for view, first, second in ((None, [at[hidden], at[inner]], [at[hidden], at[memory]]), (acme, [at[inner], "a file"], [at[memory], "a file"])):
        rows_of = [row["own"] for row in subagent_rows(tree_with(world, log, view, **known))]
        assert rows_of == [[own(5_000, *read_them, loaded=first)], [own(5_000, loaded=second)]]


def test_a_note_that_was_loaded_and_opened_by_another_path_is_one_that_it_read(world):
    log, theirs = shop(world), shop_sub(world)
    log.tool("Agent", {"description": "Survey", "prompt": "p"}, "r" * 40)
    attached(theirs, type="instructions", files=[{"path": str(world / "my-vault" / OVEN), "type": "Project", "content": "Hot"}])
    theirs.tool("mcp__my-notes__read_note", {"path": OVEN}, "Hot")
    assert subagent_rows(tree_with(world, log, one=(theirs, "toolu_1")))[0]["own"] == [own(5_000, OVEN)]


def test_a_file_of_windows_is_one_however_it_was_written(world, acme, monkeypatch):
    """The read tool's path is kept as it was given, a shell's isn't. Two
    files of one name are two, and so are those of two drives."""
    def as_windows_compares(path: str) -> str:
        with monkeypatch.context() as there:
            there.setattr(manifest.sys, "platform", "win32")
            return manifest.same_path_key(path)

    monkeypatch.setattr(loadtree, "same_path_key", as_windows_compares)
    log = shop(world)
    for says in ("One", "Three"):
        log.tool("Agent", {"description": says, "prompt": "p"}, "r" * 40)
    one, three = (subagents_log("C:\\code\\Shop") for _ in range(2))
    for theirs, paths in ((one, ["C:\\code\\Shop\\Menu.md", "C:/code/Shop/Menu.md", "c:/code/Shop/Menu.md", "C:\\code\\Shop\\.\\MENU.md"]),
                          (three, ["C:\\code\\Shop\\Menu.md", "C:/code/Shop/old/Menu.md", "D:/code/Shop/Menu.md"])):
        theirs.answer(5_000)
        for path in paths:
            theirs.tool("Read", {"file_path": path}, "text")
    one.tool("Bash", {"command": "cat /c/code/Shop/Menu.md"}, "text")
    one.tool("PowerShell", {"command": "gc C:\\code\\Shop\\Menu.md"}, "text")
    for view in (None, acme):
        rows_of = subagent_rows(tree_with(world, log, view, one=(one, "toolu_1"), three=(three, "toolu_2")))
        assert [row["own"][0]["read"] for row in rows_of] == [1, 3]


@pytest.mark.skipif(os.name == "nt", reason="Windows drops the name before a `..` without a look")
def test_a_file_behind_a_link_and_back_is_another(world):
    """What `..` leads to is asked of the disk: by its text it is the same."""
    repo, away = world / "code/Shop-Site", world / "away/deep"
    away.mkdir(parents=True)
    (away.parent / "menu.md").write_text("theirs", encoding="utf-8")
    (repo / "menu.md").write_text("ours", encoding="utf-8")
    ui_world.link(repo / "docs", away)
    log, theirs = shop(world), shop_sub(world)
    log.tool("Agent", {"description": "Survey", "prompt": "p"}, "r" * 40)
    for path in (f"{repo}/menu.md", f"{repo}/docs/../menu.md"):
        theirs.tool("Read", {"file_path": path}, "text")
    assert subagent_rows(tree_with(world, log, one=(theirs, "toolu_1")))[0]["own"][0]["read"] == 2


def test_only_so_many_files_and_other_subagents_are_named(world, monkeypatch):
    log = shop(world)
    log.tool("Agent", {"description": "Survey", "prompt": "p"}, "r" * 40)
    names = [f"code/Shop-Site/f{n:02}.py" for n in range(63)]
    document = tree_with(world, log, one=(shop_sub(world, *names), "toolu_1"))
    assert subagent_rows(document)[0]["own"] == [own(5_000, *(f"./f{n:02}.py" for n in range(60)), more=3)]
    theirs = shop_sub(world, *names[:2])
    attached(theirs, type="instructions", files=[{"path": str(world / name), "content": "x"} for name in names[2:6]])
    for kept, loaded, more in ((3, 1, 3), (2, 0, 4)):
        monkeypatch.setattr(loadtree, "FILES_KEPT", kept)
        said = subagent_rows(tree_with(world, log, one=(theirs, "toolu_1")))[0]["own"][0]
        assert (said["read"], len(said["files"]), len(said.get("loaded", [])), said["more"]) == (2, 2, loaded, more)
    monkeypatch.setattr(loadtree, "ROWS_KEPT", 2)
    document = tree_with(world, log, a=(shop_sub(world), None), b=(shop_sub(world), None), c=(shop_sub(world), None))
    assert (len(document["others"]["items"]), document["others"]["more"]) == (2, 1)


def test_a_subagents_row_is_never_among_those_not_listed(world, monkeypatch):
    """A small result can stand for a large window."""
    monkeypatch.setattr(loadtree, "ROWS_KEPT", 3)
    log = shop(world)
    log.tool("Agent", {"description": "Survey", "prompt": "p"}, "r")
    for n in range(5):
        log.tool("Read", {"file_path": f"{n}.md"}, "x" * 400)
    assert [row["name"] for row in tree_with(world, log, one=(shop_sub(world), "toolu_1"))["turns"][0]["items"]] == ["Agent", "Read", "Read"]


def test_an_account_is_told_of_its_subagents_what_it_may_see(world, acme):
    """No text, and of a file or note that it may not know of only that there
    was one: those come after what it may see, so that they take the place
    of none in a long list."""
    may_not = ["code/Garden/plan.md", "elsewhere/notes.txt", "home/.claude/CLAUDE.md", f"my-vault/{GARDEN}"]
    log = shop(world)
    log.tool("Agent", {"description": "secret one", "prompt": "p"}, "r" * 40)
    starts(log, "toolu_run", "secret two")
    theirs = shop_sub(world, *may_not, "code/Shop-Site/menu.py", f"my-vault/{OVEN}")
    starts(theirs, "toolu_deep", "secret three")
    secret = {"description": "secret", "agentType": "secret-agent"}
    document = tree_with(world, log, acme, one=(theirs, "toolu_1", secret), run=(shop_sub(world), "toolu_run", secret),
                         deep=(shop_sub(world), "toolu_deep", secret), lost=(shop_sub(world), "toolu_nobody", secret))
    assert subagent_rows(document) == [{"name": "Agent", "times": 1, "own": [
        own(5_000, "./menu.py", OVEN, "a file", "a file", "a file", "a vault note"), own(5_000, nested=True)]}]
    assert document["turns"][0]["running"] == [{"name": "Agent", "state": "running", "own": [own(5_000)]}] and document["others"] == {"more": 0, "items": [{"own": [own(5_000)]}]}
    assert "secret" not in str(document) and "Garden" not in str(document)


@pytest.mark.parametrize("command, taken_for, is_sure", [
    ("cat specs/board.md", "code/Shop-Site/specs/board.md", True),
    ("pushd ../Garden && cat specs/board.md && popd", "code/Shop-Site/specs/board.md", False),
    ("cat to-garden/../specs/board.md", "code/Shop-Site/specs/board.md", False),
    ("git show HEAD:specs/board.md", "code/Shop-Site/specs/board.md", True),
])
def test_a_file_a_subagents_shell_named_is_told_as_the_sessions_own(world, acme, command, taken_for, is_sure):
    (world / "code/Garden/deep").mkdir()
    ui_world.link(world / "code/Shop-Site/to-garden", world / "code/Garden/deep")
    log = shop(world)
    log.tool("Agent", {"description": "Survey", "prompt": "p"}, "r" * 40)
    theirs = shop_sub(world)
    theirs.tool("Bash", {"command": command}, "x" * 40)
    log.tool("Bash", {"command": command}, "x" * 40)
    for view, told in ((None, True), (acme, is_sure)):
        document = tree_with(world, log, view, one=(theirs, "toolu_1"))
        (files,) = [row["files"] for row in rows(document, "files") if row]
        assert subagent_rows(document)[0]["own"][0]["files"] == files == [in_the_shop(world, taken_for) if told else "a file"]


@pytest.mark.parametrize("is_personal", [True, False])
def test_a_notice_of_t3_code_is_a_turn_of_its_own_kind(world, acme, is_personal):
    """An account is told that there was one and not what it says, as of any turn."""
    log = shop(world)
    log.prompt(T3_NOTICES["a pull request that was merged"])
    log.answer(1_000)
    told = tree(world, log, None if is_personal else acme)["turns"][0]
    says = "Pull request #4 (https://example.com/pull/4) was merged int…"
    assert (told["kind"], told.get("text")) == ("notice", says if is_personal else None)
    assert told["items"] == [item("Message from T3 Code", "other", told["tokens"], "notice", **(text(says) if is_personal else {}))]


FORKED = {"success": True, "status": "forked", "agentId": "a", "commandName": "tidy", "result": "r"}
"""What Claude Code notes beside the result of a skill that ran as a subagent
(counted 2026-12-25: 21 of 211 results of a skill). That one's own files name
no call and no words, and it began 0.1 seconds after the call at most."""
OF_A_SKILL = {"description": ""}


def test_a_skills_subagent_stands_with_the_skill(world, acme):
    """And the one that it started. A skill that only brought its text in has
    none, nor is one of theirs that began after both had their results."""
    log = shop(world)
    log.tool("Skill", {"skill": "tidy"}, "r" * 40, toolUseResult=FORKED)                         # 10:00 to 10:01
    log.tool("Skill", {"skill": "plan"}, "Launching skill: plan", toolUseResult={"success": True, "commandName": "plan"})
    theirs = shop_sub(world, "code/Shop-Site/menu.py")                                           # from 10:00
    starts(theirs, "toolu_deep", "Deeper")
    known = {"one": (theirs, None, OF_A_SKILL), "deep": (shop_sub(world), "toolu_deep"), "later": (an_hour_later(shop_sub(world)), None, OF_A_SKILL)}
    document = tree_with(world, log, **known)
    windows = [own(5_000, "./menu.py"), own(5_000, nested=True, **text("Do deep"))]
    assert rows(document, "name", "target", "own") == [{"name": "Skill", "target": "tidy", "own": windows}, {"name": "Skill", "target": "plan"}]
    assert document["others"] == {"more": 0, "items": [{**text("general-purpose"), "own": [own(5_000)]}]}
    windows[1] = own(5_000, nested=True)
    assert rows(tree_with(world, log, acme, **known), "name", "target", "own") == [{"name": "Skill", "own": windows}, {"name": "Skill"}]
    log.compaction(90_000, 5_000)
    document = tree_with(world, log, **known)
    assert document["compacted_subagents"] == 2 and len(document["others"]["items"]) == 1


def test_a_subagent_of_one_of_two_skills_at_once_is_given_to_neither(world):
    log = shop(world)
    log.answer(1_000, *({"type": "tool_use", "id": f"toolu_{name}", "name": "Skill", "input": {"skill": name}} for name in ("tidy", "plan")))
    for name in ("tidy", "plan"):
        log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": f"toolu_{name}", "content": "r" * 40}]}, toolUseResult=FORKED)
    document = tree_with(world, log, one=(shop_sub(world), None, OF_A_SKILL))
    assert not any("own" in row for row in rows(document, "own")) and len(document["others"]["items"]) == 1


WORKTREE = "home/.t3/worktrees/Shop-Site/menu-1f2e"


@pytest.mark.parametrize("folder, file, told", [
    ("code/Shop-Site", "code/Shop-Site/specs/v2/plan.md", "./specs/v2/plan.md"),
    ("code/Shop-Site/specs", "code/Shop-Site/menu.py", "./menu.py"),
    ("code/Shed", "code/Shed/plan.md", "./plan.md"),
    (WORKTREE, f"{WORKTREE}/specs/board.md", "./specs/board.md"),
    # Any other place, another checkout of the same repo too, is said whole.
    (WORKTREE, "code/Shop-Site/specs/board.md", None),
    ("code/Shop-Site", "code/Shop-Site-old/menu.py", None),
    ("code/Shop-Site", "code/Garden/plan.md", None),
    ("elsewhere", "elsewhere/notes.txt", None),
    ("my-vault", "my-vault/Memory/style.md", "Memory/style.md"),
])
def test_a_file_of_the_threads_own_checkout_is_named_by_its_path_there(world, folder, file, told):
    """`./` tells it from a note, which has its path in the vault. The
    worktree is gone, and no note is the Shed's."""
    (world / "code/Shed").mkdir()
    log = Log(cwd=str(world / folder))
    reads(world, log, file)
    log.tool("Bash", {"command": f"cat '{(world / file).as_posix()}'"}, "x" * 40)
    log.tool("Agent", {"description": "Survey", "prompt": "p"}, "r" * 40)
    document = tree_with(world, log, one=(shop_sub(world, file), "toolu_3"))
    read, shell, agent = rows(document, "target", "files", "own")
    assert [read["target"], *shell["files"], *agent["own"][0]["files"]] == [told or str(world / file)] * 3
