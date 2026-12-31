"""Tests for erudition/pending.py and the pending MCP tools / CLI (v3 ticket 05)."""

from __future__ import annotations

import datetime as dt

import pytest

from erudition import pending, state
from erudition.interface import load_interface
from erudition.dailynote import find_heading, insert_pending
from erudition.logline import Draft, append_log_line, existing_line, read_log_lines, upsert_log_line
from erudition.manifest import Manifest, load_manifest

INTERFACE = """[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:session@*", "auto:git"]
"""

TEMPLATE = """---
type: daily
date: {{date:YYYY-MM-DD}}
---

# {{date:YYYY-MM-DD}}

## Goals
-

## Log
-

## AI News
-

## Notes
"""

DAY = "2026-12-05"
DAILY = "Daily/2026-12/2026-12-05.md"


def _write(vault, rel, body):
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path

TODAY = dt.date(2026, 12, 5)


@pytest.fixture
def vault(tmp_path):
    _write(tmp_path, "System/note-interface.toml", INTERFACE)
    _write(tmp_path, "Templates/Daily.md", TEMPLATE)
    _write(tmp_path, "01-Projects/Alpha/Alpha.md", "---\ntype: project\n---\n")
    return tmp_path


@pytest.fixture
def interface(vault):
    return load_interface(vault, Manifest(notes_interface="System/note-interface.toml"))


def draft(id="aaaaaaaaaaaa", what="Fixed login", outcome="tests pass", date=DAY, project="Alpha"):
    return Draft(project, what, outcome, "auto:session@win", id, date)


def daily(vault, rel=DAILY):
    return (vault / rel).read_text(encoding="utf-8")


def test_add_creates_daily_with_pending_after_log(vault, interface):
    result = pending.add_pending(vault, interface, draft())
    assert result.status == "written"
    text = daily(vault)
    assert "## Log\n-\n\n## Log (pending)\n- [[Alpha]] Fixed login → tests pass (auto:session@win) ^aaaaaaaaaaaa\n\n## AI News" in text


def test_add_to_daily_without_log_section(vault, interface):
    _write(vault, DAILY, "---\ntype: daily\n---\n\n# x\n\n## Notes\nhi\n")
    pending.add_pending(vault, interface, draft())
    text = daily(vault)
    assert text.index("## Log\n") < text.index("## Log (pending)")
    assert text.endswith("## Notes\nhi\n\n## Log\n-\n\n## Log (pending)\n- [[Alpha]] Fixed login → tests pass"
                         " (auto:session@win) ^aaaaaaaaaaaa\n")
    assert "^aaaaaaaaaaaa" in text


def test_same_id_pending_is_replaced_and_logged_is_duplicate(vault, interface):
    pending.add_pending(vault, interface, draft())
    again = pending.add_pending(vault, interface, draft(what="Fixed login and logout"))
    assert again.status == "updated"
    assert daily(vault).count("^aaaaaaaaaaaa") == 1
    assert "Fixed login and logout" in daily(vault)
    assert pending.add_pending(vault, interface, draft(what="Fixed login and logout")).status == "duplicate"

    pending.resolve_pending(vault, interface, approve=["aaaaaaaaaaaa"], today=TODAY)
    assert pending.add_pending(vault, interface, draft(what="new text")).status == "duplicate"


def test_refusals(vault, interface):
    assert pending.add_pending(vault, interface, Draft("Alpha", "x", source="auto:session@win")).status == "refused"
    assert pending.add_pending(vault, interface, Draft("Alpha", "x", source="bogus", id="a1")).status == "refused"
    assert pending.add_pending(vault, interface, draft(date="2026-13-01")).status == "refused"


def test_list_newest_first_across_dailies(vault, interface):
    pending.add_pending(vault, interface, draft(id="a1", date="2026-12-03"))
    pending.add_pending(vault, interface, draft(id="b2", date="2026-12-05"))
    pending.add_pending(vault, interface, draft(id="c3", date="2026-12-05"))
    pending.add_pending(vault, interface, draft(id="d4", date="2026-11-01"))  # outside 14 days
    items, errors = pending.list_pending(vault, interface, days=14, today=TODAY)
    assert [i.id for i in items] == ["b2", "c3", "a1"]
    assert errors == []
    text = pending.format_list(items, errors)
    assert text.startswith("2026-12-05 (Daily/2026-12/2026-12-05.md):")
    assert text.count("2026-12-05 (") == 1


def test_list_empty_and_overflow(vault, interface):
    assert pending.format_list(*pending.list_pending(vault, interface, today=TODAY)) == "No pending Log lines."
    items = [pending.Pending(DAY, f"id{i}", f"- line {i}", DAILY) for i in range(55)]
    assert pending.format_list(items, []).endswith("… and 5 more")


def test_approve_edit_discard(vault, interface):
    for id in ("a1", "b2", "c3", "d4"):
        pending.add_pending(vault, interface, draft(id=id, what=f"thing {id}"))
    report = pending.resolve_pending(
        vault,
        interface,
        approve=["a1"],
        discard=["c3", "zz"],
        edits={"b2": "Rewrote it → shipped", "d4": "[[Beta]] moved project"},
        today=TODAY,
    )
    assert report.approved == ["a1", "b2", "d4"]
    assert report.discarded == ["c3"]
    assert report.unknown == ["zz"]
    text = daily(vault)
    log = text.split("## Log\n", 1)[1].split("\n## ", 1)[0]
    assert log.strip().split("\n") == [
        "- [[Alpha]] thing a1 → tests pass (auto:session@win) ^a1",
        "- [[Alpha]] Rewrote it → shipped (auto:session@win) ^b2",
        "- [[Beta]] moved project (auto:session@win) ^d4",
    ]
    assert "\n\n## Log (pending)\n\n## AI News" in text and "\n\n\n" not in text
    sessions = state.load(vault)["sessions"]
    assert sessions["c3"]["status"] == "discarded"
    assert sessions["a1"]["status"] == "approved"
    assert dt.datetime.fromisoformat(sessions["c3"]["last_seen"]).tzinfo  # the 60-day pruning needs a stamp


def test_an_edit_naming_an_aliased_project_keeps_the_link_not_the_alias(vault, interface):
    pending.add_pending(vault, interface, draft(id="a1"))
    pending.resolve_pending(vault, interface, edits={"a1": "[[Projects/Beta|Beta]] moved project"}, today=TODAY)
    assert "- [[Projects/Beta]] moved project (auto:session@win) ^a1" in daily(vault)


def test_approve_all(vault, interface):
    pending.add_pending(vault, interface, draft(id="a1"))
    pending.add_pending(vault, interface, draft(id="b2", date="2026-12-04"))
    report = pending.resolve_pending(vault, interface, approve=["all"], today=TODAY)
    assert sorted(report.approved) == ["a1", "b2"]
    assert pending.list_pending(vault, interface, today=TODAY)[0] == []


def test_crlf_preserved(vault, interface):
    _write(vault, DAILY, "")
    (vault / DAILY).write_bytes(b"# x\r\n\r\n## Log\r\n- [[Alpha]] a (manual)\r\n\r\n## Notes\r\n")
    pending.add_pending(vault, interface, draft())
    raw = (vault / DAILY).read_bytes()
    assert b"\r\n## Log (pending)\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    pending.resolve_pending(vault, interface, approve=["all"], today=TODAY)
    raw = (vault / DAILY).read_bytes()
    assert raw == b"# x\r\n\r\n## Log\r\n- [[Alpha]] a (manual)\r\n- [[Alpha]] Fixed login \xe2\x86\x92 tests pass (auto:session@win) ^aaaaaaaaaaaa\r\n\r\n## Log (pending)\r\n\r\n## Notes\r\n"


@pytest.mark.parametrize(("end", "newline"), [("\n", "\n"), ("\r\n", "\r\n"), ("", "\n"), ("\n\n", "\n")])
@pytest.mark.parametrize("verb", ["approve", "discard"])
def test_emptying_a_section_at_the_files_end_keeps_its_heading_and_what_follows(vault, interface, end, newline, verb):
    """A file that ended without a line break gets none (v21/05)."""
    logged = "- [[Alpha]] a (manual)"
    waiting = "- [[Alpha]] b (auto:session@win) ^b2"
    before = f"# x\n\n## Log\n{logged}\n\n## Log (pending)\n{waiting}".replace("\n", newline) + end
    _write(vault, DAILY, "")
    (vault / DAILY).write_bytes(before.encode())
    pending.resolve_pending(vault, interface, **{verb: ["b2"]}, today=TODAY)
    log = f"{logged}\n{waiting}" if verb == "approve" else logged
    after = f"# x\n\n## Log\n{log}\n\n## Log (pending)".replace("\n", newline) + end
    assert (vault / DAILY).read_bytes().decode() == after


def test_find_heading_is_exact():
    assert find_heading(["## Log (pending)", "## Log"], "Log") == 1


def test_a_new_pending_section_keeps_one_blank_line_before_a_heading():
    assert insert_pending(["## Log", "- a", "## Notes"], "- L") == ["## Log", "- a", "", "## Log (pending)", "- L", "", "## Notes"]


# --- surfaces -----------------------------------------------------------------


def _manifest(vault):
    _write(vault, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')


def test_mcp_tools(vault, interface, reload_server):
    _manifest(vault)
    pending.add_pending(vault, interface, draft(date=dt.date.today().isoformat()))
    server = reload_server()
    listed = server.list_pending()
    assert "^aaaaaaaaaaaa" in listed
    out = server.resolve_pending(approve=["aaaaaaaaaaaa"])
    assert out.startswith("Approved 1")
    assert server.list_pending() == "No pending Log lines."


def test_mcp_tools_off_without_interface(reload_server):
    server = reload_server()
    assert server.list_pending().startswith("list_pending is off")


def test_cli(vault, interface, monkeypatch, capsys):
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    from erudition.cli import main

    with pytest.raises(SystemExit) as exit_info:
        main(["pending", "list"])
    assert exit_info.value.code == 1
    assert capsys.readouterr().out.startswith("pending is off: ")
    _manifest(vault)
    pending.add_pending(vault, interface, draft(date=dt.date.today().isoformat()))

    with pytest.raises(SystemExit) as exit_info:
        main(["pending", "list"])
    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    assert "^aaaaaaaaaaaa" in out
    assert out == pending.format_list(*pending.list_pending(vault, interface)) + "\n"
    with pytest.raises(SystemExit):
        main(["pending", "discard", "aaaaaaaaaaaa"])
    assert "Discarded 1" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exit_info:
        main(["pending", "approve"])
    assert exit_info.value.code == 2


def test_cli_approve_all_list_days_and_usage(vault, interface, monkeypatch, capsys):
    _manifest(vault)
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault))
    today = dt.date.today()
    pending.add_pending(vault, interface, draft(id="a1", date=today.isoformat()))
    pending.add_pending(vault, interface, draft(id="b2", date=(today - dt.timedelta(days=3)).isoformat()))
    from erudition.cli import main

    def run(*args):
        with pytest.raises(SystemExit) as exit_info:
            main(["pending", *args])
        return exit_info.value.code, capsys.readouterr().out

    code, out = run("list", "1")
    assert code == 0 and "^a1" in out and "^b2" not in out
    code, out = run("list")
    assert code == 0 and "^a1" in out and "^b2" in out
    assert run("list", "two") == (2, pending._USAGE + "\n")
    assert run("frobnicate")[0] == 2
    code, out = run("--help")
    assert code == 0 and out.startswith("usage: erudition pending")
    code, out = run("approve", "--all")
    assert code == 0 and out.startswith("Approved 2")
    assert pending.list_pending(vault, interface)[0] == []
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault / "missing"))
    code, out = run("list")
    assert code == 1 and out.startswith("⚠️ Configured vault path does not exist")


def test_resolve_keeps_the_draft_for_edits_it_cannot_use_and_reports_an_id_named_twice(vault, interface):
    _write(vault, DAILY, "## Log\n-\n\n## Log (pending)\n"
           "- [[Alpha]] hand-edited, no source ^a1\n"
           "- [[Alpha]] drafted (auto:session@win) ^a1\n"
           "- [[Alpha]] second (auto:session@win) ^b2\n"
           "- [[Alpha]] third (auto:session@win) ^c3\n"
           "- [[Alpha]] fourth (auto:session@win, tundra) ^d4\n")
    report = pending.resolve_pending(
        vault, interface, approve=["a1", "a1"],
        edits={"a1": "new", "b2": "[[Beta]] moved\n project", "c3": "→ ", "d4": "fourth, edited"},
        today=TODAY, account="tundra",
    )
    assert (report.approved, report.unknown, report.paths) == (["a1", "b2", "c3", "d4"], ["a1"], [DAILY])
    assert daily(vault) == (
        "## Log\n"
        "- [[Alpha]] hand-edited, no source ^a1\n"
        "- [[Beta]] moved project (auto:session@win, tundra) ^b2\n"
        "- [[Alpha]] third (auto:session@win) ^c3\n"
        "- [[Alpha]] fourth, edited (auto:session@win, tundra) ^d4\n"
        "\n## Log (pending)\n"
    )


def test_the_next_draft_goes_under_the_heading_that_an_approved_one_left(vault, interface):
    pending.add_pending(vault, interface, draft())
    pending.resolve_pending(vault, interface, approve=["aaaaaaaaaaaa"], today=TODAY)
    pending.add_pending(vault, interface, draft(id="b2", what="Next"))
    assert ("## Log\n- [[Alpha]] Fixed login → tests pass (auto:session@win) ^aaaaaaaaaaaa\n\n"
            "## Log (pending)\n- [[Alpha]] Next → tests pass (auto:session@win) ^b2\n\n## AI News\n") in daily(vault)


# --- a union merge can put Log lines under the pending heading, and drafts that were approved back there ---

EARLY, STUCK = "- [[Alpha]] early (manual)", "- [[Alpha]] stuck (manual)"
COMMITS = "- [[Alpha]] 3 commits → latest: Add x (auto:git) ^git-20261205-alpha"
FEWER = "- [[Alpha]] 2 commits → latest: Add w (auto:git) ^git-20261205-alpha"
NEXT = "- [[Alpha]] next (manual)"
D1, D2 = "- [[Alpha]] one (auto:session@win) ^d1", "- [[Alpha]] two (auto:session@win) ^d2"
D1_EDITED = "- [[Alpha]] one, edited (auto:session@win) ^d1"
MIXED_UP = [
    pytest.param([EARLY], [[STUCK, D1, COMMITS, "a note by hand"]], [EARLY, STUCK, COMMITS], [D1, "a note by hand"], id="log-lines-under-pending"),
    pytest.param([EARLY, D1_EDITED], [[D1, D2]], [EARLY, D1_EDITED], [D2], id="an-approved-draft-is-back"),
    pytest.param([EARLY], [[D1], [STUCK, D2, "a note by hand"]], [EARLY, STUCK], [D1, D2, "a note by hand"], id="two-pending-headings"),
    pytest.param([EARLY], [[D1], []], [EARLY], [D1], id="an-empty-second-heading"),
    pytest.param(["-"], [[STUCK, D1]], [STUCK], [D1], id="only-a-placeholder-in-the-log"),
    pytest.param([EARLY], [[STUCK, "  - its detail", D1]], [EARLY, STUCK, "  - its detail"], [D1], id="a-log-line-with-one-below-it"),
    pytest.param([EARLY, FEWER, D2], [[COMMITS, D1]], [EARLY, COMMITS, D2], [D1], id="more-commits-under-pending"),
    pytest.param([EARLY, COMMITS], [[FEWER, D1]], [EARLY, COMMITS], [D1], id="fewer-commits-under-pending"),
    pytest.param([EARLY], [[FEWER, D1, COMMITS]], [EARLY, COMMITS], [D1], id="two-commit-lines-under-pending"),
    pytest.param([EARLY, STUCK], [[STUCK, D1]], [EARLY, STUCK], [D1], id="a-log-line-that-is-in-the-log-too"),
]


def _day(log, sections):
    return "\n".join(["# x", "", "## Log", *log, "", *(line for waits in sections for line in ("## Log (pending)", *waits, "")), "## Notes", ""])


@pytest.mark.parametrize(("log", "sections", "logged", "waiting"), MIXED_UP)
def test_what_a_merge_mixed_up_is_read_in_its_place_and_put_there_by_the_next_write(vault, interface, log, sections, logged, waiting):
    path = _write(vault, DAILY, _day(log, sections))
    drafts = [line for line in waiting if "^" in line]

    assert [entry.line for entry in read_log_lines(vault, interface, None, 0, "oldest", TODAY)] == [line.strip() for line in logged]
    assert [item.line for item in pending.list_pending(vault, interface, today=TODAY)[0]] == drafts
    assert daily(vault) == _day(log, sections)

    append_log_line(vault, interface, "Alpha", "next", date=DAY)
    assert daily(vault) == _day([*logged, NEXT], [waiting])

    path.write_text(_day(log, sections), encoding="utf-8")
    pending.add_pending(vault, interface, draft(id="d9", what="nine", outcome=""))
    assert daily(vault) == _day(logged, [[*waiting, "- [[Alpha]] nine (auto:session@win) ^d9"]])

    path.write_text(_day(log, sections), encoding="utf-8")
    pending.resolve_pending(vault, interface, discard=["all"], today=TODAY)
    assert daily(vault) == _day(logged, [[line for line in waiting if line not in drafts]])


@pytest.mark.parametrize(("sections", "logged", "left"), [([[STUCK, D1]], [EARLY, STUCK], [[D1]]), ([], [EARLY], [])])
def test_the_pending_heading_in_an_example_is_only_text(vault, interface, sections, logged, left):
    example = "```\n## Log (pending)\n- [[Alpha]] an example (manual)\n```\n"
    _write(vault, DAILY, _day([EARLY], sections) + example)
    append_log_line(vault, interface, "Alpha", "next", date=DAY)
    assert daily(vault) == _day([*logged, NEXT], left) + example


@pytest.mark.parametrize(("log", "waits"), [
    ([EARLY], ["- [[Alpha]] a summary that lost its id (auto:session@win)"]),
    ([EARLY], ["- [[Alpha]] ask why they pay late (soon)"]),
    ([EARLY], [D1, "  - [[Alpha]] see also (manual)"]),
    ([EARLY], ["```", STUCK, "```"]),
    ([EARLY], [STUCK, "  ```", "  its code", "  ```"]),
    ([EARLY], [STUCK, f"  {D1}"]),
    ([EARLY], [D1, "```", "## Log (pending)", "```"]),
    ([EARLY, D1_EDITED], [D1, "  - what a person added"]),
])
def test_what_no_merge_put_under_the_pending_heading_stays_there(vault, interface, log, waits):
    """A line that no writer of the Log wrote, one below another line or in a
    code block, and a draft that somebody added to."""
    _write(vault, DAILY, _day(log, [waits]))
    assert [entry.line for entry in read_log_lines(vault, interface, None, 0, "oldest", TODAY)] == log
    append_log_line(vault, interface, "Alpha", "next", date=DAY)
    assert daily(vault) == _day([*log, NEXT], [waits])


def test_a_comment_in_the_code_below_a_line_ends_no_section(vault, interface):
    code = ["  ```sh", "  # install", "  uv sync", "  ```"]
    later = "- [[Alpha]] later (manual)"
    _write(vault, DAILY, _day([EARLY, *code, later], [[D1, *code, D2]]))
    assert [entry.line for entry in read_log_lines(vault, interface, None, 0, "oldest", TODAY)] == [EARLY, later]
    assert [item.line for item in pending.list_pending(vault, interface, today=TODAY)[0]] == [D1, D2]
    append_log_line(vault, interface, "Alpha", "next", date=DAY)
    assert daily(vault) == _day([EARLY, *code, later, NEXT], [[D1, *code, D2]])


def test_an_indented_pending_heading_is_one_too(vault, interface):
    text = _day([EARLY], [[D1]]).replace("## Log (p", " ## Log (p")
    for merged in (text, text.replace(D1, f"{STUCK}\n ## Log (pending)\n{D1}")):
        _write(vault, DAILY, merged)
        append_log_line(vault, interface, "Alpha", "next", date=DAY)
        assert daily(vault) == text.replace(EARLY, "\n".join([EARLY, *([STUCK] if STUCK in merged else []), NEXT]))


def test_the_digest_finds_the_higher_count_under_the_pending_heading(vault, interface):
    _write(vault, DAILY, _day([EARLY, FEWER], [[COMMITS]]))
    assert existing_line(vault, interface, DAY, "git-20261205-alpha") == COMMITS


def test_a_commit_line_under_the_pending_heading_is_updated_in_the_log(vault, interface):
    _write(vault, DAILY, _day([EARLY], [[COMMITS, D1]]))
    upsert_log_line(vault, interface, Draft("Alpha", "4 commits", "latest: Add y", "auto:git", "git-20261205-alpha", DAY))
    assert daily(vault) == _day([EARLY, "- [[Alpha]] 4 commits → latest: Add y (auto:git) ^git-20261205-alpha"], [[D1]])


# --- a union merge of two machines' Dailies can leave one id on two pending lines ---

MERGED = (
    "## Log\n- [[Alpha]] manual (manual)\n\n## Log (pending)\n"
    "- [[Alpha]] first draft (auto:session@win) ^aaaaaaaaaaaa\n"
    "- [[Alpha]] other (auto:session@win) ^bbbbbbbbbbbb\n"
    "- [[Alpha]] updated draft (auto:session@win) ^aaaaaaaaaaaa\n"
)


def test_list_shows_a_merged_id_once(vault, interface):
    _write(vault, DAILY, MERGED)
    items, _ = pending.list_pending(vault, interface, today=TODAY)
    assert [i.id for i in items] == ["aaaaaaaaaaaa", "bbbbbbbbbbbb"]


def test_add_collapses_merge_copies_of_its_id(vault, interface):
    _write(vault, DAILY, MERGED)
    assert pending.add_pending(vault, interface, draft(what="Final")).status == "updated"
    text = daily(vault)
    assert text.count("^aaaaaaaaaaaa") == 1 and "Final" in text and "^bbbbbbbbbbbb" in text


@pytest.mark.parametrize("action", ["approve", "discard"])
def test_resolve_takes_every_merge_copy_of_an_id(vault, interface, action):
    _write(vault, DAILY, MERGED)
    report = pending.resolve_pending(vault, interface, **{action: ["aaaaaaaaaaaa"]}, today=TODAY)
    assert getattr(report, "approved" if action == "approve" else "discarded") == ["aaaaaaaaaaaa"]
    text = daily(vault)
    assert text.count("^aaaaaaaaaaaa") == (1 if action == "approve" else 0)
    assert "^aaaaaaaaaaaa" not in text.split("## Log (pending)")[1]
    if action == "approve":
        assert "- [[Alpha]] first draft (auto:session@win) ^aaaaaaaaaaaa" in text.split("## Log (pending)")[0]


# --- resolving only what was read (v13/07) ---------------------------------------


def _two_drafts(vault, interface):
    for id in ("a1", "b2"):
        assert pending.add_pending(vault, interface, Draft("Alpha", f"draft {id}", source="auto:session@x", id=id, date=DAY)).status == "written"
    items, _ = pending.list_pending(vault, interface, today=TODAY)
    return {item.id: item.line for item in items}


def test_a_draft_that_changed_since_it_was_read_is_left_alone(vault, interface):
    seen = _two_drafts(vault, interface)
    pending.add_pending(vault, interface, Draft("Alpha", "rewritten", source="auto:session@x", id="a1", date=DAY))

    report = pending.resolve_pending(vault, interface, ["a1", "b2"], today=TODAY, expected=seen)

    assert (report.changed, report.approved, report.failed) == (["a1"], ["b2"], {})
    assert "a1" in report.message()
    text = (vault / DAILY).read_text(encoding="utf-8")
    log, waiting = text.split("## Log (pending)")
    assert "draft b2" in log and "rewritten" not in log and "rewritten" in waiting


def test_nothing_is_written_when_every_draft_changed(vault, interface):
    seen = _two_drafts(vault, interface)
    before = (vault / DAILY).read_bytes()
    report = pending.resolve_pending(vault, interface, [], ["a1"], today=TODAY, expected={"a1": seen["a1"] + " "})
    assert report.changed == ["a1"] and report.paths == [] and (vault / DAILY).read_bytes() == before
    assert "a1" not in state.load(vault)["sessions"]


def test_a_failed_write_names_its_ids(vault, interface, monkeypatch):
    seen = _two_drafts(vault, interface)

    def refuse(*args):
        raise PermissionError("read-only")

    monkeypatch.setattr(pending, "_write", refuse)
    report = pending.resolve_pending(vault, interface, ["a1"], ["b2"], today=TODAY, expected=seen)
    assert report.failed.keys() == {"a1", "b2"} and "can't be written" in report.failed["a1"]
    assert report.approved == report.discarded == []


INTERFACE_OF_ANY_AUTO = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:*"]
"""


def test_resolve_pending_keeps_what_it_wrote_when_a_later_file_fails(vault_path, monkeypatch):
    _write(vault_path, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')
    _write(vault_path, "System/note-interface.toml", INTERFACE_OF_ANY_AUTO)
    _write(vault_path, "01-Projects/Alpha/Alpha.md", "---\ntype: project\n---\n")
    interface = load_interface(vault_path, load_manifest(vault_path))
    pending.add_pending(vault_path, interface, Draft("Alpha", "first", source="auto:x", id="a1", date="2026-12-04"))
    pending.add_pending(vault_path, interface, Draft("Alpha", "second", source="auto:x", id="b2", date="2026-12-05"))
    import datetime as dt

    real_write = pending._write

    def fail_on_second(vault, target, text, newline):
        if target.name == "2026-12-05.md":
            raise PermissionError(13, "held open by another program")
        real_write(vault, target, text, newline)

    monkeypatch.setattr(pending, "_write", fail_on_second)
    report = pending.resolve_pending(vault_path, interface, discard=["all"], today=dt.date(2026, 12, 6))

    assert report.discarded == ["a1"]
    assert any("2026-12-05" in u for u in report.unreadable), report.unreadable
    assert state.load(vault_path)["sessions"]["a1"]["status"] == "discarded"


def test_list_pending_reports_non_utf8_daily(vault, interface):
    (vault / "Daily/2026-12").mkdir(parents=True)
    (vault / "Daily/2026-12/2026-12-05.md").write_bytes(b"## Log (pending)\n- caf\xe9\n")
    items, errors = pending.list_pending(vault, interface, today=dt.date(2026, 12, 5))
    assert items == [] and len(errors) == 1 and "2026-12-05.md" in errors[0]


def test_resolve_skips_unreadable_daily(vault, interface, monkeypatch):
    pending.add_pending(vault, interface, Draft("A", "did", "", "auto:session@win", "a1", "2026-12-05"))
    target = vault / "Daily/2026-12/2026-12-05.md"
    broken = target.read_bytes().replace(b"did", b"d\xe9d")  # Latin-1 byte: not UTF-8
    target.write_bytes(broken)
    report = pending.resolve_pending(vault, interface, approve=["a1"], today=dt.date(2026, 12, 5))
    assert report.approved == [] and report.unknown == ["a1"]
    assert target.read_bytes() == broken

    pending.add_pending(vault, interface, Draft("A", "did", "", "auto:session@win", "b2", "2026-12-06"))
    later = vault / "Daily/2026-12/2026-12-06.md"
    listed = pending.list_pending

    def then_broken(*args, **kwargs):  # the Daily turns unreadable between the listing and the lock
        found = listed(*args, **kwargs)
        later.write_bytes(later.read_bytes().replace(b"did", b"d\xe9d"))
        return found

    monkeypatch.setattr(pending, "list_pending", then_broken)
    report = pending.resolve_pending(vault, interface, approve=["b2"], today=dt.date(2026, 12, 6))
    assert report.approved == [] and report.unreadable == ["Daily/2026-12/2026-12-06.md (UnicodeDecodeError)"]


def test_edit_is_neutralised(vault, interface):
    pending.add_pending(vault, interface, Draft("A", "did", "", "auto:session@win", "a1", "2026-12-05"))
    pending.resolve_pending(
        vault, interface, edits={"a1": "[[B|alias]] used [[X]] and ^ref → done → twice"}, today=dt.date(2026, 12, 5)
    )
    text = (vault / "Daily/2026-12/2026-12-05.md").read_text(encoding="utf-8")
    assert "- [[B]] used [X] and ref → done -> twice (auto:session@win) ^a1" in text


def test_pending_list_bad_days_is_usage(capsys):
    assert pending.run(["list", "abc"]) == 2
    assert pending.run(["list", "²"]) == 2  # a digit int() rejects
