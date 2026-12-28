"""How a session's context came to hold what it holds (v20 ticket 01): the
turns, what brought each item in, what named a file before it was read, and
what the whole session read.

The transcripts are made up in the record shapes counted in real ones on
2026-12-22 (Claude Code 2.1.353); that Claude Code still writes them is not
shown here. The expected turns are written out by hand."""

from __future__ import annotations

import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
import pace
from test_sessions import CLAUDE, SESSION, SETUP, Log, StepsToy, Toy, at, attached, call, read, result, said
from test_transcript import T3_NOTICES, TYPED_LIKE_A_NOTICE
from within import in_short

from erudition import inputs, sessions
from erudition.sessions import loads, message_items

RELAYED = '[T3 Code: the agent in T3 thread "Plan the beds" sent this message, not the user.]\n\nBuild the second part.'
REPORT = "<task-notification>\n<task-id>a1</task-id>\n</task-notification>"
TASK = {"kind": "task-notification"}
MESSAGE = "Message from another thread"


def hook(log: Log, event: str, text: str) -> None:
    attached(log, type="hook_additional_context", hookName=event, hookEvent=event, content=[text])


def note(text: str) -> str:
    return json.dumps({"result": text})


def told(record: sessions.Record, *keys: str) -> list[tuple]:
    """Each turn as (at, kind, text, items), an item as its name, its cause
    without the turn's index (held to be the turn it is in), and `keys`."""
    turns = []
    for n, turn in enumerate(loads(CLAUDE, record, SETUP)):
        items = []
        for item in turn["items"]:
            cause = dict(item["cause"])
            assert cause.pop("turn") == n
            items.append((item["name"], cause, *(item.get(key) for key in keys)))
        turns.append((turn["at"], turn["kind"], turn["text"], items))
    return turns


def before_the_compaction() -> Log:
    log = Log()
    hook(log, "SessionStart", "Welcome.")                                                        # 10:00
    log.prompt("Plan the widget.")                                                               # 10:01
    attached(log, type="instructions", files=[{"path": "/code/widget/CLAUDE.md", "type": "Project", "content": "Be brief."}])
    attached(log, type="skill_listing", content="- tidy")
    hook(log, "UserPromptSubmit", "One more thing.")
    said(log, "a1", 8_100, {"type": "text", "text": "Reading."}, call("t1", "Read", file_path="/code/widget/a.py"))
    said(log, "a1", 8_100, call("t2", "Bash", command="cat b.md"), call("t3", "Bash", command="cd sub && grep -n x c.md d.md"))
    result(log, "t1", "pass")
    result(log, "t2", "beta")
    result(log, "t3", "c.md:1:x")
    said(log, "a2", 8_200, call("t4", "Skill", skill="tidy"))                                     # 10:10
    result(log, "t4", "Launching skill: tidy")
    log.prompt("How to tidy.", isMeta=True)
    said(log, "a3", 8_300, {"type": "text", "text": "Tidying."}, call("t5", "Bash", command="make"), attributionSkill="tidy")
    result(log, "t5", "ok")
    attached(log, type="queued_command", prompt=REPORT, commandMode="task-notification", origin=TASK)   # 10:15
    said(log, "a4", 8_400, call("t6", "Glob", pattern="*"))
    result(log, "t6", "a.py")
    attached(log, type="date", date="2026-12-22")
    log.prompt(RELAYED)                                                                          # 10:19
    said(log, "a5", 8_500, call("t7", "Bash", command="cat late.md"))
    return log


def whole() -> Log:
    log = before_the_compaction()
    log.compaction(8_500, 3_000)                                                                 # 10:21
    log.prompt("What happened so far.", isCompactSummary=True)
    attached(log, type="date", date="2026-12-22")
    result(log, "t7", "late")
    log.prompt("<command-message>tidy</command-message>\n<command-name>/tidy</command-name>")    # 10:25
    log.prompt("How to tidy.", isMeta=True)
    attached(log, type="instructions", files=[])
    attached(log, type="environment", text="env")
    said(log, "b1", 8_600, {"type": "text", "text": "Done."})                                    # 10:29
    attached(log, type="queued_command", prompt="Also the docs", commandMode="prompt")           # 10:30
    log.prompt([{"type": "text", "text": "See this."}, {"type": "image", "source": {"data": ""}}])
    return log


REPORTED = "<task-notification> <task-id>a1</task-id> </task-notificati…"
SUMMED_UP = "<task-notification>\n<task-id>a1</task-id>\n<status>completed</status>\n<summary>&quot;lint &amp;&amp; test&quot;\npassed</summary>\n</task-notification>"
RELAYED_AS = '[T3 Code: the agent in T3 thread "Plan the beds" sent this…'
MODEL, PROGRAM = {"by": "model"}, {"by": "program"}


def test_each_turn_holds_what_came_in_with_what_brought_it_in(tmp_path):
    assert told(read(before_the_compaction().data(), tmp_path), "files") == [
        (at(1), "start", "", [
            ("SessionStart", {"by": "hook", "event": "SessionStart"}, None),
            ("CLAUDE.md", PROGRAM, None),
            ("Skill list", PROGRAM, None),
        ]),
        (at(1), "prompt", "Plan the widget.", [
            ("Your prompt", {"by": "person"}, None),
            ("UserPromptSubmit", {"by": "hook", "event": "UserPromptSubmit"}, None),
            ("Reply", MODEL, None),
            ("Read", MODEL, None),
            ("Bash", MODEL, ["/code/widget/b.md"]),
            ("Bash", MODEL, ["/code/widget/sub/c.md", "/code/widget/sub/d.md"]),
            ("Reply", MODEL, None),
            ("Skill", MODEL, None),
            ("Reply", {"by": "model", "skill": "tidy"}, None),
            ("Bash", {"by": "model", "skill": "tidy"}, None),
        ]),
        (at(15), "task", REPORTED, [
            ("task-notification", {"by": "task"}, None),
            ("Reply", MODEL, None),
            ("Glob", MODEL, None),
            ("Date", PROGRAM, None),
        ]),
        (at(19), "relay", RELAYED_AS, [(MESSAGE, {"by": "relay"}, None)]),
    ]


def test_what_claude_code_records_itself_is_no_request(tmp_path):
    """An interruption and its context commands start no turn and match no
    input's word; a command of a skill does both."""
    log = Log()
    log.prompt("Plan the widget.")
    for text in ("[Request interrupted by user for tool use]", "[Request interrupted by user]", "<command-name>/context</command-name>",
                 "<command-name>/compact</command-name>", "<command-name>/tidy</command-name>"):
        log.prompt(text)
    record = read(log.data(), tmp_path)
    assert [turn["text"] for turn in record.turns[1:]] == ["Plan the widget.", "/tidy"]
    assert record.words == {"plan", "the", "widget", "tidy"}
    assert [name for name, *_ in told(record)[1][3]] == ["Your prompt"] * 5


@pytest.mark.parametrize("asked", [
    "[Request interrupted by user] why did you stop? Plan the version",
    [{"type": "text", "text": "[Request interrupted by user for tool use]"}, {"type": "text", "text": "Plan the version"}],
    "<command-name>/context-map</command-name>\n<command-args>of the version</command-args>",
    "<command-name>/compact:notes</command-name>\n<command-args>of the version</command-args>",
])
def test_a_request_that_starts_like_such_a_record_is_one(tmp_path, asked):
    log = Log()
    log.prompt("Go on.")
    log.prompt(asked)
    record = read(log.data(), tmp_path)
    assert len(record.turns) == 3 and "version" in record.words


def test_a_queued_prompt_with_a_picture_has_its_words(tmp_path):
    log = Log()
    attached(log, type="queued_command", commandMode="prompt",
             prompt=[{"type": "text", "text": "Plan the widget"}, {"type": "image", "source": {"data": ""}}])
    record = read(log.data(), tmp_path)
    _, turn = told(record)
    assert turn[2] == "Plan the widget" and [name for name, *_ in turn[3]] == ["Your prompt", "Image"]
    assert record.words == {"plan", "the", "widget"}


def test_a_background_tasks_turn_says_what_its_report_sums_up(tmp_path):
    log = Log()
    for report in (SUMMED_UP, SUMMED_UP.replace("</summary>", "")):
        attached(log, type="queued_command", prompt=report, commandMode="task-notification", origin=TASK)
    start, whole, cut = told(read(log.data(), tmp_path), "target")
    assert whole[2] == '"lint && test" passed' and cut[2].startswith("<task-notification> <task-id>")
    assert whole[3][0][2] == cut[3][0][2] == cut[2], "the item keeps the report's own first words"


def test_a_compaction_starts_the_turns_again_and_what_waits_is_in_them(tmp_path):
    assert told(read(whole().data(), tmp_path), "files", "tokens") == [
        (at(21), "compacted", "", [
            ("Compaction summary", PROGRAM, None, 102),
            ("Date", PROGRAM, None, 48),
            ("Bash", MODEL, ["/code/widget/late.md"], 19),
            ("Environment", PROGRAM, None, 15),
        ]),
        (at(25), "prompt", "/tidy", [("Your prompt", {"by": "person"}, None, 416)]),
        (at(30), "prompt", "Also the docs", [("Your prompt", {"by": "person"}, None, 3)]),
        (at(31), "prompt", "See this.", [
            ("Your prompt", {"by": "person"}, None, 2), ("Image", {"by": "person"}, None, sessions.IMAGE_TOKENS)]),
    ]


def named(record: sessions.Record) -> list[dict | None]:
    """What named each file and note the session read, in reading order."""
    return [item.get("named_by") for turn in loads(CLAUDE, record) for item in turn["items"]
            if item["name"] in ("Read", "read_note", "Bash") and item["cause"]["by"] == "model"]


PROMPT = {"name": "Your prompt", "kind": "prompt", "target_kind": "text"}
LISTING = {"name": "list_notes", "kind": "tool"}
START = {"name": "SessionStart", "kind": "hook", "event": "SessionStart"}
ON_PROMPT = {"name": "UserPromptSubmit", "kind": "hook", "event": "UserPromptSubmit"}
HINT = {**ON_PROMPT, "hint": True}


def listing(log: Log, text: str) -> None:
    log.tool("mcp__n__list_notes", {}, text)


def reads_note(log: Log, path: str) -> None:
    log.tool("mcp__n__read_note", {"path": path}, "# A note")


def test_the_latest_item_to_name_a_note_named_it(tmp_path):
    log = Log()
    hook(log, "SessionStart", "Today is about [[Widget]].")
    log.prompt("Go on.")
    reads_note(log, "01-Projects/Widget.md")
    listing(log, "- 01-Projects/Widget.md\n- 01-Projects/Beds.md")
    reads_note(log, "01-Projects/Widget.md")
    log.tool("Grep", {"pattern": "x"}, "01-Projects/Widget.md:1:x")
    reads_note(log, "01-Projects/Widget.md")
    assert named(read(log.data(), tmp_path)) == [
        START, LISTING, {"name": "Grep", "kind": "tool", "target": "x", "target_kind": "text"}]


def test_erudition_s_hint_wins_over_a_later_item(tmp_path):
    """Only for what its line hints at: not for the project's note it is
    from, nor for what another line of the hook's text names."""
    log = Log()
    log.prompt("Go on.")
    line = inputs.hint_line("Shop", "beds", ["`specs/beds.md`", "[[Widget]]"], "the sizes")
    hook(log, "UserPromptSubmit", f"See 01-Projects/Oven.md.\n{line}")
    for path in ("01-Projects/Widget.md", "01-Projects/Oven.md", "01-Projects/Shop.md"):
        reads_note(log, path)
        listing(log, f"- {path}")
        reads_note(log, path)
    log.tool("Bash", {"command": "cat specs/beds.md"}, "1 m")
    assert named(read(log.data(), tmp_path)) == [HINT, HINT, ON_PROMPT, LISTING, ON_PROMPT, LISTING, HINT]


def test_a_hint_of_a_file_at_the_top_is_of_the_sessions_own(tmp_path):
    """Its name says no folder: another folder's file of that name isn't
    hinted, and a path named elsewhere doesn't take the hint's place."""
    log = Log()
    log.prompt("Go on.")
    hook(log, "UserPromptSubmit", inputs.hint_line("Shop", "beds", ["`README.md`"], ""))
    log.tool("Glob", {"pattern": "*"}, "/code/widget/README.md")
    for path in ("/code/widget/README.md", "/elsewhere/README.md"):
        log.tool("Read", {"file_path": path}, "x")
    assert named(read(log.data(), tmp_path)) == [HINT, ON_PROMPT]


def test_a_hint_in_a_tools_result_is_no_hint(tmp_path):
    log = Log()
    log.prompt("Go on.")
    log.tool("Grep", {"pattern": "x"}, inputs.hint_line("Shop", "beds", ["`specs/beds.md`"], ""))
    log.tool("Read", {"file_path": "/code/widget/specs/beds.md"}, "x")
    assert named(read(log.data(), tmp_path)) == [{"name": "Grep", "kind": "tool", "target": "x", "target_kind": "text"}]


def test_another_hook_on_the_prompt_is_an_item_like_any_other(tmp_path):
    log = Log()
    log.prompt("Go on.")
    hook(log, "UserPromptSubmit", "For this: 01-Projects/Widget.md")
    reads_note(log, "01-Projects/Widget.md")
    listing(log, "- 01-Projects/Widget.md")
    reads_note(log, "01-Projects/Widget.md")
    assert named(read(log.data(), tmp_path)) == [ON_PROMPT, LISTING]


@pytest.mark.parametrize("text, path, does", [
    ("read access.py first", "/code/widget/erudition/access.py", True),
    ("read `erudition/access.py`, then go", "/code/widget/erudition/access.py", True),
    ("(see ./erudition/access.py:12).", "/code/widget/erudition/access.py", True),
    ("in /code/widget/erudition/access.py.", "/code/widget/erudition/access.py", True),
    ("in ~/code/widget/a.py", "/home/me/code/widget/a.py", True),
    ("in Erudition\\Access.py", "C:\\code\\erudition\\access.py", True),
    ("in C:\\code\\erudition\\access.py", "C:/code/erudition/access.py", True),
    ("see “erudition/access.py”…", "/code/widget/erudition/access.py", True),
    ("see Año/Größe.md", "/v/Año/Größe.md", True),
    ("see ../../erudition/access.py", "/code/widget/erudition/access.py", True),
    ("read other/access.py", "/code/widget/erudition/access.py", False),
    ("read ition/access.py", "/code/widget/erudition/access.py", False),
    ("read my_access.py", "/code/widget/erudition/access.py", False),
    ("read /erudition/access.py", "/code/widget/erudition/access.py", False),
    ("read access first", "/code/widget/erudition/access.py", False),
    ("the erudition/ folder", "/code/widget/erudition/access.py", False),
    ("see [[Widget Plan|the plan]]", "/v/Notes/Widget Plan.md", True),
    ("see [[notes/widget plan#State]]", "/v/Notes/Widget Plan.md", True),
    ("see [[Other/Widget Plan]]", "/v/Notes/Widget Plan.md", False),
    ("see [[Plan]]", "/v/Notes/Widget Plan.md", False),
])
def test_what_counts_as_naming_a_file(tmp_path, text, path, does):
    log = Log()
    log.prompt(text)
    log.tool("Read", {"file_path": path}, "x")
    (found,) = named(read(log.data(), tmp_path))
    assert (found is not None) is does


def test_a_bare_name_counts_only_when_no_path_does(tmp_path):
    log = Log()
    log.prompt("look at sub/a.py")
    listing(log, "a.py")
    log.tool("Read", {"file_path": "/code/widget/sub/a.py"}, "x")
    log.tool("Read", {"file_path": "/code/widget/top/a.py"}, "x")
    assert named(read(log.data(), tmp_path)) == [{**PROMPT, "target": "look at sub/a.py"}, LISTING]


def test_the_models_own_words_name_nothing(tmp_path):
    log = Log()
    log.prompt("Go on.")
    said(log, "a1", 8_100, {"type": "text", "text": "I will read a.py, b.md and [[c]]."}, call("t1", "Bash", command="cat a.py"))
    result(log, "t1", "pass")
    log.tool("Read", {"file_path": "/code/widget/a.py"}, "x")
    log.tool("Bash", {"command": "cat b.md"}, "x")
    reads_note(log, "c.md")
    assert named(read(log.data(), tmp_path)) == [None] * 4


def test_only_a_read_of_one_file_is_named(tmp_path):
    log = Log()
    log.prompt("a.py and b.py")
    log.tool("Bash", {"command": "cat a.py b.py"}, "x")
    log.tool("Bash", {"command": "make a.py"}, "x")
    log.tool("Bash", {"command": "head a.py"}, "x")
    log.tool("Read", {"file_path": "/code/widget/a.py"}, "<tool_use_error>No.", error=True)
    log.tool("Edit", {"file_path": "/code/widget/a.py"}, "The file has been updated.")
    by_prompt = {**PROMPT, "target": "a.py and b.py"}
    assert named(read(log.data(), tmp_path)) == [None, None, by_prompt, None]
    assert not any("named_by" in item for turn in loads(CLAUDE, read(log.data(), tmp_path)) for item in turn["items"]
                   if item["name"] == "Edit")


def test_what_named_a_file_came_before_the_call_and_after_the_compaction(tmp_path):
    """Two calls of one answer: the first one's result can't have led to the
    second call, in whatever order Claude Code writes them. After a
    compaction only what is in the context again counts."""
    log = Log()
    log.prompt("Go on.")
    said(log, "a1", 8_100, call("t1", "mcp__n__list_notes"), call("t2", "Read", file_path="/code/widget/a.py"))
    result(log, "t1", note("a.py\nb.py"))
    said(log, "a1", 8_100, call("t3", "Read", file_path="/code/widget/b.py"))
    result(log, "t2", "x")
    result(log, "t3", "x")
    said(log, "a2", 8_200, call("t4", "Read", file_path="/code/widget/b.py"))
    result(log, "t4", "x")
    assert named(read(log.data(), tmp_path)) == [None, None, LISTING]
    log.compaction(8_100, 3_000)
    log.tool("Read", {"file_path": "/code/widget/a.py"}, "x")
    assert named(read(log.data(), tmp_path)) == [None]


@pytest.mark.parametrize("add", [
    lambda log: attached(log, type="instructions", files=[{"path": "/code/widget/CLAUDE.md", "content": "Read plan.md"}]),
    lambda log: log.prompt("It was about plan.md", isCompactSummary=True),
    lambda log: log.prompt(REPORT + " plan.md", promptSource="system", origin=TASK),
    lambda log: log.tool("Grep", {"pattern": "x"}, "plan.md:1:x"),
])
def test_any_other_item_can_name_a_file(tmp_path, add):
    log = Log()
    add(log)
    log.tool("Read", {"file_path": "/code/widget/plan.md"}, "x")
    assert named(read(log.data(), tmp_path))[-1] is not None


def test_a_skills_body_names_files_as_its_call(tmp_path):
    log = Log()
    log.tool("Skill", {"skill": "tidy"}, "Launching skill: tidy")
    log.prompt("Follow plan.md", isMeta=True)
    log.tool("Read", {"file_path": "/code/widget/plan.md"}, "x")
    assert named(read(log.data(), tmp_path)) == [{"name": "Skill", "kind": "tool", "target": "tidy", "target_kind": "text"}]


def test_names_are_bounded_an_item_and_a_session(tmp_path):
    many = sessions.NAMES_AN_ITEM
    log = Log()
    log.prompt("first.py")
    listing(log, "\n".join(f"f{n}.py" for n in range(many + 1)))
    for name in (f"f{many - 1}.py", f"f{many}.py", "first.py"):
        log.tool("Read", {"file_path": f"/code/widget/{name}"}, "x")
    assert [found and found["kind"] for found in named(read(log.data(), tmp_path))] == ["tool", None, "prompt"]
    for turn in range(sessions.NAMES_KEPT // many):
        listing(log, "\n".join(f"g{turn}-{n}.py" for n in range(many)))
    log.tool("Read", {"file_path": "/code/widget/first.py"}, "x")
    log.tool("Read", {"file_path": "/code/widget/g0-5.py"}, "x")
    assert [found and found["kind"] for found in named(read(log.data(), tmp_path))][3:] == [None, "tool"]


def test_names_no_answer_has_seen_are_bounded_too(tmp_path):
    """The first file is named by the oldest text, and by the oldest hint:
    neither is kept when ever more come in before an answer."""
    texts = sessions.NAMES_KEPT // 1_000 + 1
    log = Log()
    log.prompt("Go on.")
    for turn in range(texts):
        attached(log, type="instructions", files=[
            {"path": "/code/widget/CLAUDE.md", "content": "\n".join(f"d/f{turn}-{n}.py" for n in range(1_000))}])
        line = '[[Shop]] declares for "beds": ' + " ".join(f"`d/h{turn}-{n}.py`" for n in range(1_000)) + ". Read what you need."
        hook(log, "UserPromptSubmit", line)
    for name in ("f0-5", "h0-5", f"f{texts - 1}-5", f"h{texts - 1}-5"):
        log.tool("Read", {"file_path": f"/code/widget/d/{name}.py"}, "x")
    found = named(read(log.data(), tmp_path))
    assert [by and by.get("hint", False) for by in found] == [None, None, False, True]


LONG = pytest.mark.parametrize("text", ["a/" * 200_000, "a.b " * 100_000, "x" * 400_000, "\\" * 400_000, "[[" * 200_000, "[[a" * 130_000,
                                        "../" * 700_000, "~/" * 700_000])


def naming_a_file_after(text: str) -> bytes:
    log = Log()
    listing(log, text + "\nplan.md")
    log.tool("Read", {"file_path": "/code/widget/plan.md"}, "x")
    return log.data()


@LONG
def test_a_long_text_is_searched_for_names_in_time_that_grows_with_it(tmp_path, text):
    """And a name that stands after it is found. The time is the next test's."""
    assert [found and found["kind"] for found in named(read(naming_a_file_after(in_short(text)), tmp_path))] == ["tool"]


@pytest.mark.speed
@LONG
def test_a_long_text_is_searched_for_names_in_no_time(tmp_path, within, text):
    data = naming_a_file_after(text)
    record = within.passes(lambda: read(data, tmp_path), pace.SLOW)
    assert [found and found["kind"] for found in named(record)] == ["tool"]


def test_a_result_is_in_the_turn_that_called_for_it(tmp_path):
    log = Log()
    log.prompt("Go on.")
    said(log, "a1", 8_100, call("t1", "Bash", command="make"))
    attached(log, type="queued_command", prompt="And the docs", commandMode="prompt")
    result(log, "t1", [{"type": "text", "text": "ok"}, {"type": "image", "source": {"data": ""}}])
    assert told(read(log.data(), tmp_path)) == [
        (at(0), "start", "", []),
        (at(0), "prompt", "Go on.", [("Your prompt", {"by": "person"}), ("Bash", MODEL), ("Image", MODEL)]),
        (at(2), "prompt", "And the docs", [("Your prompt", {"by": "person"})]),
    ]


def test_what_claude_code_adds_by_itself_is_the_programs(tmp_path):
    log = Log()
    log.prompt("Go on.")
    said(log, "a1", 8_100)
    log.prompt("<local-command-stdout>Set the model.</local-command-stdout>")
    log.prompt("Mind the time.", isMeta=True)
    attached(log, type="hook_additional_context", hookName="PostToolUse:Edit", content=["Formatted."])
    assert told(read(log.data(), tmp_path))[-1] == (at(0), "prompt", "Go on.", [
        ("Your prompt", {"by": "person"}), ("Command output", PROGRAM), ("System text", PROGRAM),
        ("PostToolUse:Edit", {"by": "hook", "event": "PostToolUse"})])


def test_a_record_that_opens_with_its_type_is_read_like_any_other(tmp_path):
    """Claude Code writes no spaces, and some records with their type ahead:
    those are told apart before they are parsed."""
    log = whole()
    log.raw(json.dumps({"type": "ai-title", "aiTitle": "Widget plan"}))
    log.raw(json.dumps({"type": "progress", "data": "x"}))
    ahead = [json.dumps({"type": record["type"], **record}, separators=(",", ":")) for record in map(json.loads, log.lines)]
    assert all(line.startswith('{"type":"') for line in ahead)
    record = read("".join(line + "\n" for line in ahead).encode(), tmp_path)
    assert record == read(log.data(), tmp_path)
    assert record.title == "Widget plan"
    named_by_hand = json.dumps({"type": "custom-title", "customTitle": "Beds"}, separators=(",", ":"))
    assert read("\n".join([*ahead, named_by_hand, ""]).encode(), tmp_path).title == "Beds"


def test_what_the_whole_session_read_is_kept_past_a_compaction(tmp_path):
    log = Log()
    log.prompt("Go on.")
    log.tool("Read", {"file_path": "/code/widget/a.py"}, "x")
    log.tool("Read", {"file_path": "/code/widget/no.py"}, "<tool_use_error>No.", error=True)
    reads_note(log, "Notes/A.md")
    log.tool("mcp__n__read_note", {"path": "Notes/No.md"}, "Note not found: Notes/No.md")
    log.tool("Bash", {"command": "cat a.py b.py"}, "x")
    log.tool("Bash", {"command": "cat no.py"}, "No such file", error=True)
    log.tool("Bash", {"command": "cat c.py"}, "x", cwd="/code/widget/sub")
    log.tool("PowerShell", {"command": "gc d.py"}, "x")
    log.tool("Grep", {"pattern": "x", "path": "/code/widget/README.md"}, "x")
    log.tool("Grep", {"pattern": "x", "path": "docs/plan.md"}, "x")
    log.tool("Grep", {"pattern": "x", "path": "beds.md"}, "x", cwd="/code/widget/sub")
    log.tool("Grep", {"pattern": "x", "path": "/code/widget/src"}, "x")
    log.tool("Edit", {"file_path": "/code/widget/e.py"}, "The file has been updated.")
    log.tool("Read", {"file_path": "/code/widget/side.py"}, "x", isSidechain=True)
    attached(log, type="instructions", files=[{"path": "/code/widget/CLAUDE.md", "content": "x"}, {"path": 5}, "junk"])
    log.compaction(8_000, 3_000)
    attached(log, type="instructions", files=[{"path": "/code/widget/CLAUDE.md", "content": "x"}])
    log.tool("Read", {"file_path": "/code/widget/a.py"}, "x")
    assert read(log.data(), tmp_path).reads == {
        "/code/widget/a.py": 3, "Notes/A.md": 1, "/code/widget/b.py": 1, "/code/widget/sub/c.py": 1, "/code/widget/d.py": 1,
        "/code/widget/README.md": 1, "/code/widget/docs/plan.md": 1, "/code/widget/sub/beds.md": 1, "/code/widget/CLAUDE.md": 2}


def test_the_words_are_those_of_the_prompts(tmp_path):
    log = Log()
    log.prompt("Plan the PRE-Release: naïve\n<system-reminder>\nhidden\n</system-reminder>")
    log.prompt("<command-message>tidy</command-message>\n<command-name>/tidy-up</command-name>\n<command-args>beds</command-args>")
    log.prompt("unsaid", isMeta=True)
    log.prompt(REPORT, promptSource="system", origin=TASK)
    log.compaction(8_000, 3_000)
    log.prompt("summary", isCompactSummary=True)
    attached(log, type="queued_command", prompt="also v20", commandMode="prompt")
    attached(log, type="queued_command", prompt=REPORT, commandMode="task-notification", origin=TASK)
    log.prompt(RELAYED.replace("Build the second part.", "relayed-word"))
    said(log, "a1", 8_100, {"type": "text", "text": "answered"})
    words = read(log.data(), tmp_path).words
    assert words >= {"plan", "the", "pre-release", "pre", "release", "naïve", "tidy-up", "tidy", "up", "beds", "also", "v20",
                     "relayed-word", "relayed"}
    assert not words & {"hidden", "unsaid", "summary", "answered", "notification", "command", "PRE"}


def test_the_folders_are_those_the_records_name_in_order(tmp_path):
    log = Log()
    for folder in ("/code/widget", "/code/widget/sub", "/code/widget", 5, ""):
        log.prompt("Go.", cwd=folder)
    log.prompt("Go.", cwd="/elsewhere", isSidechain=True)
    assert read(log.data(), tmp_path).cwds == ["/code/widget", "/code/widget/sub"]
    for n in range(sessions.CWDS_KEPT + 5):
        log.prompt("Go.", cwd=f"/f{n}")
    assert read(log.data(), tmp_path).cwds[2:] == [f"/f{n}" for n in range(sessions.CWDS_KEPT - 2)]


def test_a_report_and_a_relayed_message_are_no_prompt_of_the_persons(tmp_path):
    log = Log()
    log.prompt("Go on.")
    log.prompt(RELAYED)
    attached(log, type="queued_command", prompt=RELAYED, commandMode="prompt")
    attached(log, type="queued_command", prompt=REPORT, commandMode="task-notification", origin=TASK)
    attached(log, type="queued_command", prompt="And the docs", commandMode="prompt", origin={"kind": "human"})
    said(log, "a1", 8_400)
    record = read(log.data(), tmp_path)
    assert record.prompts == 2
    assert [(item["kind"], item["name"], item["target"], item["times"]) for item in message_items(record, SETUP)["items"]] == [
        ("prompt", MESSAGE, RELAYED_AS, 2), ("other", "task-notification", REPORTED, 1),
        ("prompt", "Your prompt", "And the docs", 1), ("prompt", "Your prompt", "Go on.", 1)]


@pytest.mark.parametrize("prompts, title", [
    ([RELAYED], "Build the second part."),
    ([RELAYED, "Paint the fence"], "Paint the fence"),
    ([RELAYED, "[Request interrupted by user]", "<command-name>/context</command-name>"], "Build the second part."),
    (["<command-name>/context</command-name>", RELAYED], "Build the second part."),
    (["Paint the fence", RELAYED], "Paint the fence"),
    (["[T3 Code: sent by a tool, not the user.]"], "[T3 Code: sent by a tool, not the user.]"),
    (["[T3 Code: sent by a tool, not the user.]\n\n", RELAYED], "Build the second part."),
    (["[T3 Code: sent by a tool, not the user.]", RELAYED, "Paint the fence"], "Paint the fence"),
    (["<command-name>/context</command-name>", "[T3 Code: sent by a tool, not the user.]"], "[T3 Code: sent by a tool, not the user.]"),
    (["<command-name>/context</command-name>"], "/context"),
])
@pytest.mark.parametrize("tail", [2_000_000, 300])
def test_a_session_is_called_by_the_first_prompt_a_person_typed(tmp_path, monkeypatch, prompts, title, tail):
    """Without one by the text T3 Code relayed. The long tail of the listing
    holds the whole file, the short one only its last answer."""
    monkeypatch.setattr(sessions.ClaudeCode, "TAIL_BYTES", tail)
    log = Log()
    for prompt in prompts:
        log.prompt(prompt)
    log.answer(5_000)
    path = log.save(tmp_path)
    assert (CLAUDE.open(path).read().title, CLAUDE.glance(path).title) == (title, title)


def test_a_sessions_own_title_stands_over_every_prompt(tmp_path):
    log = Log()
    log.prompt(RELAYED)
    log.prompt("Paint the fence")
    log.raw(json.dumps({"type": "ai-title", "aiTitle": "The fence"}))
    path = log.save(tmp_path)
    assert (CLAUDE.open(path).read().title, CLAUDE.glance(path).title) == ("The fence", "The fence")


def test_the_items_are_those_of_the_steps(tmp_path):
    record = read(before_the_compaction().data(), tmp_path)
    in_steps = [item for step in CLAUDE.steps(record, SETUP) for item in step["items"]]
    in_turns = [{key: value for key, value in item.items() if key not in ("cause", "named_by", "files", "shell")}
                for turn in loads(CLAUDE, record, SETUP) for item in turn["items"]]
    assert sorted(map(str, in_turns)) == sorted(map(str, in_steps))
    assert not any({"cause", "named_by", "files", "shell"} & item.keys() for item in in_steps)


def test_growth_no_record_explains_is_in_the_latest_turn_before_it(tmp_path):
    log = Log()
    log.prompt("One.")
    said(log, "a1", 8_100)
    log.prompt("Two.")
    said(log, "a2", 8_200)
    said(log, "a3", 8_300)
    log.prompt("Three.")
    unseen = {"name": sessions.UNSEEN, "kind": "other", "tokens": 100, "source": "estimate"}
    assert [[item["name"] for item in turn["items"]] for turn in loads(CLAUDE, read(log.data(), tmp_path), SETUP)] == [
        [], ["Your prompt"], ["Your prompt", sessions.UNSEEN], ["Your prompt"]]
    assert loads(CLAUDE, read(log.data(), tmp_path), SETUP)[2]["items"][1] == unseen


def test_an_empty_session_is_one_turn_and_a_provider_without_steps_has_none(tmp_path):
    record = read(b"", tmp_path)
    assert loads(CLAUDE, record) == [{"at": "", "kind": "start", "text": "", "items": []}]
    assert loads(Toy(), record) is None
    assert loads(StepsToy(), record) == [{"at": "", "kind": "start", "text": "", "items": []}]


WHOLE = whole().data()


@settings(max_examples=40, deadline=None)
@given(cuts=st.lists(st.integers(0, len(WHOLE)), max_size=12))
def test_turns_read_in_pieces_are_the_turns_read_in_one_go(tmp_path_factory, cuts):
    tmp = tmp_path_factory.mktemp("turns")
    path = tmp / f"{SESSION}.jsonl"
    path.write_bytes(b"")
    reader = CLAUDE.open(path)
    edges = [0, *sorted(cuts), len(WHOLE)]
    for begin, end in zip(edges, edges[1:], strict=False):
        with path.open("ab") as f:
            f.write(WHOLE[begin:end])
        before = reader.read()
        kept = json.dumps(loads(CLAUDE, before), default=repr)
        reader.read()
        assert json.dumps(loads(CLAUDE, before), default=repr) == kept
    one_go = tmp / "one"
    one_go.mkdir()
    assert reader.read() == read(WHOLE, one_go)


def test_a_record_read_before_more_came_in_stays_as_it_was(tmp_path):
    log = Log()
    log.prompt("Go on.")
    path = tmp_path / f"{SESSION}.jsonl"
    path.write_bytes(log.data())
    reader = CLAUDE.open(path)
    before = reader.read()
    kept = json.dumps([loads(CLAUDE, before), before.reads, sorted(before.words), before.cwds])
    log.prompt("A body.", isMeta=True)
    log.tool("Read", {"file_path": "/code/widget/a.py"}, "x", cwd="/code")
    log.prompt("More.")
    path.write_bytes(log.data())
    assert len(reader.read().turns) == 3
    assert json.dumps([loads(CLAUDE, before), before.reads, sorted(before.words), before.cwds]) == kept


# --- what no result spells out (v21/15) ----------------------------------------------------------


def test_the_files_the_program_showed_and_the_commands_that_ran(tmp_path):
    """The files of attachments other than the instructions, and the shell
    commands and searches with the folder each started in. They are no
    `reads`, and a record that was taken doesn't change."""
    log = Log()
    log.prompt("Go on")
    attached(log, type="file", filename="/notes/a.md", displayPath="a.md", content={"type": "text"})
    attached(log, type="edited_text_file", filename="/notes/b.md", snippet="1\ttext")
    attached(log, type="compact_file_reference", filename="/notes/c.md", displayPath="c.md", pathOnly=True)
    attached(log, type="directory", path="/notes", content="a.md")
    attached(log, type="file", filename=4)
    reader = CLAUDE.open(log.save(tmp_path))
    before = reader.read()
    assert (before.shown, before.ran, before.reads) == ({"/notes/a.md", "/notes/b.md", "/notes/c.md"}, [], {})
    calls = [("Bash", {"command": "cat /notes/*.md"}), ("Grep", {"pattern": "x", "path": "/notes"}), ("PowerShell", {"command": "gc /notes/*.md"})]
    for tool, asked in calls:
        log.tool(tool, asked, "text")
    log.tool("Read", {"file_path": "/notes/d.md"}, "text")
    log.tool("Bash", {"command": "cat /notes/of-a-subagent.md"}, "text", isSidechain=True)
    log.save(tmp_path)
    after = reader.read()
    assert after.ran == [(tool, asked, "/code/widget") for tool, asked in calls]
    assert (before.ran, after.shown, after.reads) == ([], before.shown, {"/notes/d.md": 1})


HANDED_OVER = T3_NOTICES["a hand-over"] + "\n\nUser message:\n"


@pytest.mark.parametrize("queued", [False, True], ids=["at rest", "while it worked"])
def test_a_notice_of_t3_code_is_its_own_and_not_the_persons_prompt(tmp_path, queued):
    log = Log()
    for text in ("Go on.", *T3_NOTICES.values(), *TYPED_LIKE_A_NOTICE):
        attached(log, type="queued_command", prompt=text, commandMode="prompt") if queued else log.prompt(text)
    record = read(log.data(), tmp_path)
    _, first, *turns = told(record)
    news, typed = turns[:len(T3_NOTICES)], turns[len(T3_NOTICES):]
    assert {(kind, *((name, cause["by"]) for name, cause in items)) for _, kind, _, items in news} == {
        ("notice", ("Message from T3 Code", "notice"))}
    assert {(kind, *((name, cause["by"]) for name, cause in items)) for _, kind, _, items in (first, *typed)} == {
        ("prompt", ("Your prompt", "person"))}
    assert record.prompts == 1 + len(TYPED_LIKE_A_NOTICE)


@pytest.mark.parametrize("queued", [False, True], ids=["at rest", "while it worked"])
@pytest.mark.parametrize(("message", "kind", "name", "by"), [
    ("Paint the fence", "prompt", "Your prompt", "person"), (RELAYED, "relay", MESSAGE, "relay"),
    ("<system-reminder>\nhidden\n</system-reminder>\nPaint the <b>gate</b>", "prompt", "Your prompt", "person")])
def test_a_message_under_a_hand_over_starts_the_turn(tmp_path, queued, message, kind, name, by):
    log, text = Log(), HANDED_OVER + message
    attached(log, type="queued_command", prompt=text, commandMode="prompt") if queued else log.prompt(text)
    said(log, "a1", 8_000)
    record = read(log.data(), tmp_path)
    _, turn = told(record)
    words = message.replace("<system-reminder>\nhidden\n</system-reminder>\n", "").replace("<b>gate</b>", "gate")
    assert turn[1:3] == (kind, sessions._one_line(words, sessions.ITEM_NAME_LIMIT)) and turn[3] == [
        ("Message from T3 Code", {"by": "notice"}), (name, {"by": by})]
    assert [item["chars"] for item in record.steps[0]["items"]] == [len(HANDED_OVER), len(message)]
    assert record.prompts == (by == "person")


@pytest.mark.parametrize(("prompts", "title"), [
    ([T3_NOTICES["a restart"], "Paint the fence"], "Paint the fence"),
    ([HANDED_OVER + "Paint the fence"], "Paint the fence"),
    ([T3_NOTICES["delegates, by name"], RELAYED], "Build the second part."),
    (["<command-name>/context</command-name>", "Note: the T3 server restarted, and this background work was cancelled early."],
     "Note: the T3 server restarted, and this background work was cancelled early."),
])
def test_a_session_is_not_called_by_a_notice(tmp_path, prompts, title):
    """But by one that nothing else came with."""
    log = Log()
    for prompt in prompts:
        log.prompt(prompt)
    log.answer(5_000)
    path = log.save(tmp_path)
    assert (CLAUDE.open(path).read().title, CLAUDE.glance(path).title) == (title, title)
