"""What a compaction's summary no longer names (v21 ticket 13): the notes and
files that were in the context, less those the summary names and those that
stayed.

The transcripts are made up in the record shapes counted in real ones on
2026-12-24 (Claude Code 2.1.353): the boundary, some attachments, then the
summary as a user record. That Claude Code still writes them so is not shown
here. Every expected list is written out by hand."""

from __future__ import annotations

import json
import os
import posixpath
import sys
import time
from pathlib import Path

import pytest

import ui_world
from test_sessions import CLAUDE, SESSION, Log, attached, call, png, read, result, said
from within import in_short

from erudition import sessions
from erudition.sessions import story

CODE = "C:/code/widget" if os.name == "nt" else "/code/widget"
READ_NOTE = "mcp__my-notes__read_note"


class Session(Log):
    """A session that reads, each result in a record of its own id."""

    def __init__(self) -> None:
        super().__init__(cwd=CODE)
        self.prompt("Plan the widget")

    def reads(self, path: str, chars: int, uuid: str = "") -> None:
        """A note by its vault path, any other file by its whole one."""
        tool, given = ("Read", {"file_path": path}) if os.path.isabs(path) else (READ_NOTE, {"path": path})
        self.returns(tool, given, "x" * chars, uuid)

    def runs(self, command: str, text: str, uuid: str = "", error: bool = False, **more) -> None:
        self.returns("Bash", {"command": command, **more}, text, uuid, error)

    def returns(self, tool: str, given: dict, text: str, uuid: str = "", error: bool = False, **fields) -> None:
        self.calls += 1
        said(self, f"a{self.calls}", 9_000 + self.calls, call(f"t{self.calls}", tool, **given), **fields)
        content = json.dumps({"result": text}) if tool.startswith("mcp__") else text
        result(self, f"t{self.calls}", content, error, uuid=uuid or f"r{self.calls}", **fields)

    def compacts(self, *kept: str) -> None:
        meta = {"trigger": "auto", "preTokens": 150_000, "postTokens": 9_000}
        if kept:
            meta["preservedMessages"] = {"anchorUuid": "a", "uuids": list(kept[:1]), "allUuids": list(kept)}
        self.add("system", subtype="compact_boundary", compactMetadata=meta)
        attached(self, type="compact_file_reference", filename=f"{CODE}/app.py", displayPath="app.py", pathOnly=True)
        attached(self, type="instructions", files=[{"path": f"{CODE}/CLAUDE.md", "type": "Project", "content": "Be brief."}])

    def sums_up(self, text: str) -> None:
        self.prompt(text, isCompactSummary=True)


def counts(record: sessions.Record, vault: Path) -> list[int | None]:
    """What each compaction's event says; None when it says nothing."""
    told = sessions.with_unnamed(story(record, vault, outside=posixpath.dirname), record, sessions.Files(vault, record.cwd))
    return [event.get("unnamed") for event in told if event["kind"] == "compacted"]


def slashed(path: str) -> str:
    return path.replace("\\", "/") if os.name == "nt" else path


def lists(record: sessions.Record, vault: Path) -> list[list[tuple]]:
    """Each compaction's list, an item as its path, its folder, its tokens,
    how often it came and whether it came again. On Windows a shell's path
    has that system's slashes and a tool's those it was given: here `/`."""
    times = [event["at"] for event in record.events if event["kind"] == "compacted"]
    return [[(slashed(one["path"]), one.get("folder"), one["tokens"], one["times"], one["again"])
             for one in sessions.unnamed(record, at, sessions.Files(vault, record.cwd), lambda path: posixpath.dirname(slashed(path)))] for at in times]


def paths(told: list[tuple]) -> list[str]:
    return [path for path, *_ in told]


def two_compactions(vault: Path) -> Session:
    log = Session()
    log.reads("Memory/Style.md", 4_000)
    log.reads("Recipes/Bread.md", 4_000)
    log.reads("Recipes/Soup.md", 4_000)
    log.reads("Ideas/order-form.md", 4_000)
    log.reads("Ideas/v21.md", 4_000)
    log.reads("Ideas/Cake.md", 1_200)
    log.reads("Memory/State.md", 400)
    log.reads(f"{CODE}/specs/v1/plan.md", 800)
    log.reads(f"{CODE}/specs/v2/plan.md", 8_000)
    log.reads(f"{CODE}/app.py", 2_000, uuid="kept-2")
    log.reads(f"{CODE}/CLAUDE.md", 900)
    log.runs("cat menu.py", "m" * 1_600)
    log.reads(f"{CODE}/menu.py", 1_600)
    log.compacts("kept-1", "kept-2")
    log.sums_up("The state is good. See memory/STYLE.md, [[Bread|the loaf]], `soup`, the order-form note and v21.\n"
                "Pancake.md, cake.md.bak and cake-tin.md are other files. In specs/v2/plan.md the plan stands.")
    log.reads(f"{CODE}/menu.py", 40)
    log.returns("Grep", {"pattern": "x", "path": f"{CODE}/specs/v1/plan.md"}, "3:x")
    log.runs(f"grep -n x {CODE}/specs/v1/plan.md", "3:x")
    log.reads("Ideas/Plan.md", 6_000)
    log.reads("Ideas/Cake.md", 1_000)
    log.compacts()
    log.sums_up("The plan is to bake the cake.")
    return log


def test_a_compaction_lists_what_its_summary_does_not_name(tmp_path):
    """The words "the state" and "the plan" name no note. What stayed in a
    kept message, or is loaded by the program itself, isn't gone; the first
    is, once the next compaction drops it."""
    vault = tmp_path / "my-notes"
    record = read(two_compactions(vault).data(), tmp_path)
    assert lists(record, vault) == [
        [(f"{CODE}/menu.py", CODE, 800, 2, True), ("Ideas/Cake.md", None, 300, 1, True), (f"{CODE}/specs/v1/plan.md", f"{CODE}/specs/v1", 200, 1, False),
         ("Memory/State.md", None, 100, 1, False)],
        [("Ideas/Plan.md", None, 1_500, 1, False), (f"{CODE}/app.py", CODE, 500, 1, False), ("Ideas/Cake.md", None, 250, 1, False),
         (f"{CODE}/menu.py", CODE, 10, 1, False)],
    ]
    assert counts(record, vault) == [4, 4]


def test_nothing_is_said_until_the_summary_has_come(tmp_path):
    vault, log = tmp_path / "my-notes", two_compactions(tmp_path / "my-notes")
    whole = read(log.data(), tmp_path)
    log.lines.pop()
    record = read(log.data(), tmp_path)
    assert counts(record, vault) == [4, None] and lists(record, vault)[1] == []
    assert "held" not in record.events[-1] and record.events[:-1] == whole.events[:-1]


def test_a_session_read_as_it_is_written_is_read_as_in_one_go(tmp_path):
    """After every record, so also with the boundary there and its summary
    not yet; and what was read before doesn't change."""
    vault = tmp_path / "my-notes"
    lines = two_compactions(vault).data().splitlines(keepends=True)
    (tmp_path / "whole").mkdir()
    path = tmp_path / f"{SESSION}.jsonl"
    path.write_bytes(b"")
    reader, before = CLAUDE.open(path), []
    for n, line in enumerate(lines, 1):
        with path.open("ab") as file:
            file.write(line[:-9])
            file.flush()
            reader.read()
            file.write(line[-9:])
        record, whole = reader.read(), read(b"".join(lines[:n]), tmp_path / "whole")
        assert record == whole and lists(record, vault) == lists(whole, vault)
        before.append((record, counts(record, vault)))
    assert [counts(record, vault) for record, _ in before] == [said for _, said in before]
    assert {tuple(said) for _, said in before} == {(), (None,), (4,), (4, None), (4, 4)}


NAMES = {
    "plan.md": {
        "I read plan.md first": True, "(PLAN.MD)": True, "in specs/v2/plan.md:12 it says": True, "the end of plan.md.": True, "a plan.md-only rule": True,
        "see [[plan]]": True, "see [[Plan#Goal|the goal]]": True, "[the goal](plan)": True, "[plan](x.html)": True, "edit `plan`": True, "`specs/v2/plan` too": True,
        "C:\\code\\plan.md is there": True, "the plan": False, "plan": False, "masterplan.md": False, "my-plan.md": False, "old_plan.md": False, "old.plan.md": False,
        "plan.mdx": False, "plan.md.bak": False, "`the-plan`": False, "`plans`": False, "[[masterplan]]": False, "`a\nplan\nb`": False, "": False,
        "まずplan.mdを読む": True, "plan.md를 읽었다": True, "[[plan]]を読む": True, "读`plan`吧": True, "\u00e9plan.md": False, "планplan.md": False, "2plan.md": False,
        "my-plan.md is not plan.md": True, "my-plan.md " * 900 + "plan.md": True,
        "_plan.md_": True, "_`plan`_": True, "[the goal](my%2Fplan.md)": True, "plan.md_old": False, "`plan_old`": False, "`plan__old`": False, "_old_plan.md_": False},
    "计划.md": {"请读计划.md。": True, "[[计划]]": True, "请读计划。": False, "`计划`": True, "计划": False},
    "a.py": {
        "请阅读a.py文件": True, "在 a.py中有": True, "_a.py_": True, "__a.py__": True, "see __a.py__, then": True, "_see a.py_": True, "(_a.py_)": True,
        "_a.py__": False, "x_a.py_": False, "_a.py_x": False, "__a.py": False, "_a.py": False, "-_a.py_": False},
    "test_a_b.py": {
        "test\\_a\\_b.py": True, "**test\\_a\\_b.py**": True, "[it](tests/test\\_a\\_b.py)": True, "my\\_test\\_a\\_b.py": False, "test\\a\\b.py": False},
    "_b.py": {"C:\\code\\_b.py": True, "code/_b.py": True},
    "order-form.md": {"the order-form note": True, "the order form": False, "order-forms": False, "order-form-2": False, "pre-order-form": False, "order-form.md": True},
    "v21.md": {"in v21, all": True, "v21/plan": True, "v210": False, "v21.md": True},
    "menu.py": {"menu.py is short": True, "the menu": False, "`menu`": False, "menu.pyc": False},
    "Makefile": {"the makefile": True, "makefiles": False},
    "Working style.md": {"see [[Working style]]": True, "working style": False, "Memory/Working style.md": True,
                         "[style](Memory/Working%20style.md)": True, "[style](Working%20style)": True, "Memory/Working%20style.md": False,
                         "[[Working\u00a0style]]": False, "[style](Working%style.md)": False},
    "my_big note.md": {"[[my\\_big note]]": True, "my\\_big note.md": True},
    "Cafe\u0301.md": {"caf\u00e9.md": True, "[[CAF\u00c9]]": True, "cafe.md": False},
    "Cafe.md": {"`caf\u00e9`": False, "`cafe\u0301`": False, "`cafe`": True},
    "Stra\u00dfe.md": {"STRASSE.md": True},
    "eval.md": {
        "`specs/v2/{prd,eval}.md`": True, "(specs/{PRD,Eval}.md, both)": True, "{prd,eval}.{md,txt}": True, "{{prd,eval},plan}.md": False, "{prd,ev{en,al}}.md": False,
        "[both](specs/{prd,eval}.md)": True, "`{prd,eval}`": True, "C:\\specs\\{prd,eval}.md": True, "{prd,eval}.md and {a,b": True,
        "{prd,eval}": False, "{prd,evals}.md": False, "{prd,eval}.mdx": False, "{,my-}eval.md": True, "{the,my-}eval.md": False, "{eval}.md": False, "{prd,eval.md": True,
        "{prd, eval}.md": False, "请看{prd,eval}.md。": True,
        "{" + ",".join(f"n{n}" for n in range(99)) + ",eval}.md": True, "{" + ",".join(f"n{n}" for n in range(100)) + ",eval}.md": False,
        "{a,b,c,d,e}{a,b,c,d,e}/{1,2}/{prd,eval}.md": True, "{a,b,c,d,e}{a,b,c,d,e}/{1,2,3}/{prd,eval}.md": False},
    "README.md": {"the README says": True, "README, then": True, "**README**": True, "{README,WHY}": True, "the readme": False, "the Readme": False, "READMEs": False,
                  "MY-README": False, "README-2": False, "README_OLD": False, "README.txt": False, "readme.md": True, "[[readme]]": True, "_README_": True, "请看README。": True, "README__OLD": False},
    "HOW_TO.md": {"see HOW_TO": True, "see how_to": False},
    "Readme.md": {"the README": False},
    "well-known.md": {"the well-known note": True, "the well\u2011known note": False},
    "UX.md": {"the UX": False, "`UX`": True},
    "TODO.txt": {"TODO": False, "TODO.txt": True},
}


@pytest.mark.parametrize("name, said, is_named", [(name, said, named) for name, table in NAMES.items() for said, named in table.items()])
def test_what_names_a_file(tmp_path, name, said, is_named):
    log = Session()
    log.reads(f"Notes/{name}" if name.endswith(".md") else f"{CODE}/{name}", 40)
    log.compacts()
    log.sums_up(said)
    assert counts(read(log.data(), tmp_path), tmp_path / "my-notes") == [0 if is_named else 1]


HOSTILE = pytest.mark.parametrize("hostile", [
    "{a,b}" * 20_000, "{" * 100_000, "{a," * 30_000, "{,}" * 30_000 + "{", "x" * 100_000, "{a,{b,c}}{}" * 10_000, ("{" + "a," * 99 + "b}" + "c" * 300 + " ") * 200, "[" * 100_000,
    "`{a,b}" * 20_000, "{a" + ",a" * 50_000, "xplan.md " * 11_000, "\\_" * 50_000, "](%20" * 20_000, "_" * 100_000, "_plan.md" * 12_000,
    "-a" * 100_000], ids=range(16))


def summed_up_as(summary: str, reads: int) -> bytes:
    log = Session()
    for n in range(reads):
        log.reads(f"{CODE}/{n}/plan{n}.md", 40)
        log.reads(f"{CODE}/{n}/plan.md", 40)
        log.reads(f"{CODE}/{n}/{'a-' * (n % 50)}a.md", 40)
    log.compacts()
    log.sums_up(summary + " and plan7.md")
    return log.data()


def finds_what_it_names_at_its_end(record: sessions.Record, tmp_path: Path) -> bool:
    return [f"{CODE}/7/plan7.md" in told for told in map(paths, lists(record, tmp_path / "my-notes"))] == [False]


@HOSTILE
def test_no_summary_makes_the_reader_slow(tmp_path, hostile):
    """And what it names at its end is found. The time is the next test's."""
    assert finds_what_it_names_at_its_end(read(summed_up_as(in_short(hostile), 20), tmp_path), tmp_path)


@pytest.mark.speed
@HOSTILE
def test_no_long_summary_makes_the_reader_slow(tmp_path, within, hostile):
    """The limit is well above the part of a second it takes, and far below
    what trying every spelling, or every place of a name, would."""
    data = summed_up_as(hostile, 200)
    began = time.process_time()
    record = read(data, tmp_path)
    within(time.process_time() - began, 3)
    assert finds_what_it_names_at_its_end(record, tmp_path)


@pytest.mark.parametrize("said, unnamed", [
    ("plan.md", ["Beds/plan.md", "Oven/Plan.md"]), ("oven/plan.md", ["Beds/plan.md"]), ("[[Beds/plan]] and `oven/plan`", []),
    ("the plan of beds and the plan.md of the oven", ["Beds/plan.md", "Oven/Plan.md"]), ("hotbeds/plan.md", ["Beds/plan.md", "Oven/Plan.md"])])
def test_two_files_of_one_name_are_told_apart_by_their_folder(tmp_path, said, unnamed):
    log = Session()
    log.reads("Beds/plan.md", 40)
    log.reads("Oven/Plan.md", 40)
    log.compacts()
    log.sums_up(said)
    assert [path for path, *_ in lists(read(log.data(), tmp_path), tmp_path / "my-notes")[0]] == unnamed


@pytest.mark.parametrize("said, unnamed", [
    ("menu.py is short", []), ("src/menu.py", []), ("the menu", [f"{CODE}/src/menu.py", f"{CODE}-2/src/Menu.py"]),
    ("menu.py and shop/index.py", [f"{CODE}/oven/index.py"])])
def test_one_file_in_two_checkouts_is_named_by_its_name(tmp_path, said, unnamed):
    """Their folders share a name too, which tells neither from the other."""
    log = Session()
    for path, chars in ((f"{CODE}/src/menu.py", 80), (f"{CODE}-2/src/Menu.py", 40), (f"{CODE}/shop/index.py", 40), (f"{CODE}/oven/index.py", 40)):
        log.reads(path, chars)
    log.compacts()
    log.sums_up(said if "index" in said else f"{said}, shop/index.py, oven/index.py")
    assert [path for path, *_ in lists(read(log.data(), tmp_path), tmp_path / "my-notes")[0]] == unnamed


HOMES, READMES = ("Home.md", "Projects/Home.md"), (f"{CODE}/README.md", f"{CODE}/docs/README.md")


@pytest.mark.parametrize("read_before, said, unnamed", [
    (HOMES, "Home.md and Projects/Home.md", []), (HOMES, "[[Home]] and [[Projects/Home]]", []), (HOMES, "./Home.md", ["Projects/Home.md"]),
    (HOMES, "Home.md", ["Projects/Home.md"]), (HOMES, "Projects/Home.md", ["Home.md"]), (HOMES, "../Home.md", list(HOMES)), (HOMES, "Old/Home.md", list(HOMES)),
    (READMES, "README.md and docs/README.md", []), (READMES, "the README", [READMES[1]]), (READMES, "docs/README.md", [READMES[0]]),
    (READMES, "| docs | README.md |", [READMES[1]]),
    ((f"{CODE}/v1/plan.md", f"{CODE}/v2/plan.md"), "plan.md", [f"{CODE}/v1/plan.md", f"{CODE}/v2/plan.md"]),
], ids=str)
def test_a_file_at_the_top_is_named_by_its_name_alone(tmp_path, read_before, said, unnamed):
    """At the vault's top, or right in the folder the session started in, no
    folder can stand before it: the name without one means that file."""
    vault, log = tmp_path / "my-notes", Session()
    for path in read_before:
        log.reads(path, 40)
    log.compacts()
    log.sums_up(said)
    assert sorted(path for path, *_ in lists(read(log.data(), tmp_path), vault)[0]) == sorted(unnamed)


def test_a_session_that_starts_in_the_vault_has_its_folders_top_there(tmp_path):
    log = Session()
    log.reads("widget/README.md", 40)
    log.reads("widget/docs/README.md", 40)
    log.compacts()
    log.sums_up("The README.")
    assert paths(lists(read(log.data(), tmp_path), Path(CODE).parent)[0]) == ["widget/docs/README.md"]


def test_a_name_counts_from_the_folder_its_call_ran_in(tmp_path):
    """Not from the one the session began in; and a name without a place is no note of the vault's."""
    log, vault = Session(), tmp_path / "my-notes"
    log.returns("Read", {"file_path": "notes/near.md"}, "x" * 80, cwd=f"{CODE}/deep")
    log.returns("Read", {"file_path": "~/home.md"}, "x" * 40)
    log.returns(READ_NOTE, {"path": "Oven.md"}, "x" * 20)
    log.compacts()
    log.sums_up("Nothing is named.")
    log.returns("Read", {"file_path": "Oven.md"}, "text", cwd="")
    home = Path.home()
    assert lists(read(log.data(), tmp_path), vault) == [[
        (f"{CODE}/deep/notes/near.md", f"{CODE}/deep/notes", 20, 1, False),
        ((home / "home.md").as_posix(), home.as_posix(), 10, 1, False), ("Oven.md", None, 5, 1, False)]]


def test_only_what_was_surely_read_from_a_known_place_counts(tmp_path):
    """Each of these names a file that no text came from, or one that nobody
    can tell the place of."""
    log, vault = Session(), tmp_path / "my-notes"
    log.returns("Read", {"file_path": f"{CODE}/gone.py"}, "<tool_use_error>File does not exist.</tool_use_error>", error=True)
    log.returns("Read", {"file_path": f"{CODE}/refused.py"}, "Refused by a hook", error=True)
    log.returns("Read", {"file_path": f"{CODE}/empty.py"}, "")
    for place in ("", "//server/share/far.md", f"{CODE}/late.md "):
        log.returns("Read", {"file_path": place}, "text")
    for place in (("/code/no-drive.md", "\\code\\no-drive.md", "C:near.md", f"{CODE}/x.md:stream", "\\\\?\\C:\\x.md") if os.name == "nt" else ("C:/code/x.md", "C:\\x.md")):
        log.returns("Read", {"file_path": place}, "text")
    log.returns(READ_NOTE, {"path": "Gone.md"}, "Note not found: Gone.md")
    log.returns(READ_NOTE, {"path": "../Outside.md"}, "text")
    log.returns(READ_NOTE, {"path": "//server/share/Far.md"}, "text")
    log.returns("mcp__my-notes__write_note", {"path": "Made.md", "content": "# Made"}, "Written: Made.md")
    log.returns("Edit", {"file_path": f"{CODE}/changed.py", "old_string": "a", "new_string": "b"}, "Done")
    log.returns("Grep", {"pattern": "x", "path": f"{CODE}/searched.md"}, "3:x")
    log.runs("grep x searched.py", "3:x")
    log.runs("cat missing.py; ls", "cat: missing.py: No such file or directory")
    log.runs("cat failed.py", "Exit code 1", error=True)
    log.runs("cat later.py", "text", run_in_background=True)
    log.runs('cd "$SOMEWHERE" && cat lost.py', "text")
    log.runs("cat extra-*.py", "text")
    said(log, "image", 9_900, call("image", "Read", file_path=f"{CODE}/photo.png"))
    result(log, "image", [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": png(75, 40)}}])
    log.reads(f"{CODE}/read.py", 40)
    log.compacts()
    log.sums_up("Nothing is named.")
    assert lists(read(log.data(), tmp_path), vault) == [[(f"{CODE}/read.py", CODE, 10, 1, False)]]


def test_a_command_shares_its_result_between_the_files_it_read(tmp_path):
    log, vault = Session(), tmp_path / "my-notes"
    log.runs("cat a.py b.py", "x" * 800)
    log.runs(f"cd docs && cat ../a.py '{(vault / 'Beds.md').as_posix()}'", "y" * 80)
    log.compacts()
    log.sums_up("Nothing is named.")
    log.runs("head -3 b.py", "x")
    assert lists(read(log.data(), tmp_path), vault) == [
        [(f"{CODE}/a.py", CODE, 110, 2, False), (f"{CODE}/b.py", CODE, 100, 1, True), ("Beds.md", None, 10, 1, False)]]


def test_a_note_is_one_file_by_whatever_path_it_came(tmp_path):
    """So one spelling that stayed, or that is read again, says it of the
    other, and it shares its name with no other file."""
    vault, log = tmp_path / "my-notes", Session()
    for rel in ("Beds.md", "Oven.md", "Soup.md"):
        log.reads(rel, 400)
        log.reads(str(vault / rel), 40, uuid=f"whole {rel}")
    log.compacts("whole Oven.md")
    log.sums_up("In soup.md.")
    log.reads(str(vault / "Beds.md"), 40)
    assert lists(read(log.data(), tmp_path), vault) == [[("Beds.md", None, 110, 2, True)]]
    if sys.platform != "linux":
        log.reads("beds.MD", 40)
        log.compacts()
        log.sums_up("Nothing is named.")
        assert lists(read(log.data(), tmp_path), vault)[1] == [
            ("Beds.md", None, 20, 2, False), ("Oven.md", None, 10, 1, False)]


@pytest.mark.parametrize("said, kept, unnamed", [
    ("Beds.md", "", []), ("garden.md", "", []), ("Nothing is named.", "way", []), ("Nothing is named.", "note", []), ("Nothing is named.", "", ["garden.md"])])
@pytest.mark.parametrize("where", ["my-notes", "code"])
def test_a_note_and_a_link_to_it_are_one_file(tmp_path, where, said, kept, unnamed):
    """What names or keeps the one names or keeps the other."""
    vault, folder, log = tmp_path / "my-notes", tmp_path / where, Session()
    ui_world.write(folder, "Notes/Beds.md", "# Beds\n")
    ui_world.link(folder / "garden.md", folder / "Notes/Beds.md")
    spelled = {rel: rel if where == "my-notes" else str(folder / rel) for rel in ("garden.md", "Notes/Beds.md")}
    log.reads(spelled["garden.md"], 40, uuid="way")
    log.reads(spelled["Notes/Beds.md"], 400, uuid="note")
    log.compacts(*filter(None, [kept]))
    log.sums_up(said)
    log.reads(spelled["Notes/Beds.md"], 40)
    assert [(path, tokens, times, again) for path, _, tokens, times, again in lists(read(log.data(), tmp_path), vault)[0]] == [
        (spelled[rel], 110, 2, True) for rel in unnamed]


def test_what_the_program_loads_isnt_gone_by_whatever_path_it_was_read(tmp_path):
    """And shares its name with no other file."""
    vault, log = tmp_path / "my-notes", Session()
    log.reads("CLAUDE.md", 400)
    log.reads("Notes/CLAUDE.md", 400)
    attached(log, type="instructions", files=[{"path": str(vault / "CLAUDE.md"), "type": "Project", "content": "Be brief."}])
    log.compacts()
    log.sums_up("Nothing is named.")
    log.reads("Notes/CLAUDE.md", 400)
    log.compacts()
    log.sums_up("See CLAUDE.md.")
    assert [[path for path, *_ in one] for one in lists(read(log.data(), tmp_path), vault)] == [["Notes/CLAUDE.md"], []]


def test_a_way_with_dots_in_it_leads_to_the_same_file(tmp_path):
    """The one `..` takes back is the folder a link leads to, and the file is
    told by that way; a tool on Windows takes back the link's own name."""
    vault, log = tmp_path / "my-notes", Session()
    ui_world.write(tmp_path, "far/deep/x.md", "x")
    ui_world.write(tmp_path, "far/a.md", "x")
    ui_world.write(tmp_path, "near/a.md", "x")
    ui_world.link(tmp_path / "near/to-deep", tmp_path / "far/deep")
    for path in (f"{CODE}/a.md", "Beds.md", str(tmp_path / "near/a.md"), str(tmp_path / "far/a.md")):
        log.reads(path, 40)
    log.compacts()
    log.sums_up("Nothing is named.")
    for path in (f"{CODE}/docs/../a.md", "docs/../Beds.md", f"{tmp_path / 'near/to-deep'}/../a.md"):
        log.reads(path, 40)
    again, other = ((tmp_path / name).as_posix() for name in (("near/a.md", "far/a.md") if os.name == "nt" else ("far/a.md", "near/a.md")))
    assert {path: is_again for path, *_, is_again in lists(read(log.data(), tmp_path), vault)[0]} == {
        f"{CODE}/a.md": True, "Beds.md": True, other: False, again: True}
    log.compacts()
    log.sums_up("Nothing is named.")
    assert sorted(paths(lists(read(log.data(), tmp_path), vault)[1])) == sorted((f"{CODE}/a.md", "Beds.md", again))


def test_the_largest_200_not_named_are_told(tmp_path):
    """Of what is gone and not named, so that nothing larger that stayed or is
    named takes a place. A file is as large as all its readings."""
    log, vault = Session(), tmp_path / "my-notes"
    log.reads("Kept.md", 9_000, uuid="kept")
    log.reads("Named.md", 9_000)
    for _ in range(2):
        log.reads("Twice.md", 700)
    for n in range(300):
        log.reads(f"Notes/Note {n}.md", 4 * (n + 1))
    log.compacts("kept")
    log.sums_up("Only Named.md.")
    record = read(log.data(), tmp_path)
    assert [path for path, *_ in lists(record, vault)[0]] == ["Twice.md", *(f"Notes/Note {n}.md" for n in range(299, 100, -1))]
    assert counts(record, vault) == [200]


@pytest.mark.parametrize("hidden", [0, 190, 200, 2_000])
def test_a_file_the_viewer_may_not_know_of_takes_no_place(tmp_path, hidden):
    log, vault = Session(), tmp_path / "my-notes"
    for n in range(20):
        log.reads(f"{CODE}/own{n}.py", 40)
    for n in range(hidden):
        log.reads(f"{CODE}-secret/{n}.py", 400)
    log.compacts()
    log.sums_up("Nothing is named.")
    record = read(log.data(), tmp_path)
    [at] = [event["at"] for event in record.events if event["kind"] == "compacted"]
    told = sessions.unnamed(record, at, sessions.Files(vault, record.cwd, knows=lambda path, end, links: "secret" not in path), posixpath.dirname)
    assert sorted(one["path"] for one in told) == sorted(f"{CODE}/own{n}.py" for n in range(20))


def test_only_a_boundary_is_a_compaction(tmp_path):
    """`/clear` starts another transcript, and one that goes on from another
    session may begin with that one's summary."""
    log, vault = Session(), tmp_path / "my-notes"
    log.sums_up("Of the session before.")
    log.reads("Beds.md", 400)
    log.prompt("<command-name>/clear</command-name>")
    attached(log, type="hook_success", hookName="SessionStart:clear", stdout="")
    log.sums_up("Nothing is named.")
    record = read(log.data(), tmp_path)
    assert counts(record, vault) == [] and sessions.unnamed(record, record.updated, sessions.Files(vault), posixpath.dirname) == []


def test_a_compaction_that_never_gets_its_summary_says_nothing_of_the_next_one(tmp_path):
    log, vault = Session(), tmp_path / "my-notes"
    log.reads("Beds.md", 400)
    log.compacts()
    log.reads("Oven.md", 400)
    log.compacts()
    log.sums_up("Nothing is named.")
    log.sums_up("Beds.md and Oven.md, said too late.")
    record = read(log.data(), tmp_path)
    assert counts(record, vault) == [None, 1]
    assert lists(record, vault) == [[], [("Oven.md", None, 100, 1, False)]]


@pytest.mark.parametrize("preserved", [None, "kept", ["kept"], {"uuids": "kept"}, {"uuids": [["kept"], None, 3, ""]}, {"allUuids": {"kept": 1}}])
def test_kept_messages_of_another_shape_keep_nothing(tmp_path, preserved):
    log, vault = Session(), tmp_path / "my-notes"
    log.reads("Beds.md", 400, uuid="kept")
    result(log, "t0", "no record id")
    log.add("system", subtype="compact_boundary", compactMetadata={"preservedMessages": preserved})
    log.sums_up("Nothing is named.")
    assert lists(read(log.data(), tmp_path), vault) == [[("Beds.md", None, 100, 1, False)]]
