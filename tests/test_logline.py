"""Tests for erudition/logline.py and the append_log_line MCP tool."""

import os
import stat
import sys
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from erudition import dailynote, logline
from erudition.interface import load_interface
from erudition.dailynote import insert_log_line
from erudition.logline import Draft, append_log_line, format_line
from erudition.manifest import Manifest

INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:session@*", "auto:git"]
"""

TEMPLATE = """\
---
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


@pytest.fixture
def vault(tmp_path):
    _write(tmp_path, "System/note-interface.toml", INTERFACE)
    _write(tmp_path, "Templates/Daily.md", TEMPLATE)
    _write(tmp_path, "01-Projects/Alpha/Alpha.md", "---\ntype: project\n---\n")
    return tmp_path


@pytest.fixture
def interface(vault):
    return load_interface(vault, Manifest(notes_interface="System/note-interface.toml"))


def _log(vault, interface, **kwargs):
    kwargs.setdefault("project", "Alpha")
    kwargs.setdefault("what", "did a thing")
    kwargs.setdefault("date", DAY)
    return append_log_line(vault, interface, **kwargs)


def _daily(vault):
    return (vault / DAILY).read_text(encoding="utf-8")


# --- format ---------------------------------------------------------------------


def test_line_formats():
    assert format_line("Alpha", "did a thing") == "- [[Alpha]] did a thing (manual)"
    assert format_line("Alpha", "did a thing", "it worked") == "- [[Alpha]] did a thing → it worked (manual)"
    assert (
        format_line("Alpha", "committed", source="auto:git", id="4f2a9c1e")
        == "- [[Alpha]] committed (auto:git) ^4f2a9c1e"
    )


def test_multiline_input_is_folded_to_one_line(vault, interface):
    _log(vault, interface, what="did\n  a\tthing", outcome="ok\nfine")
    assert "- [[Alpha]] did a thing → ok fine (manual)" in _daily(vault)


# --- the Daily note -----------------------------------------------------------------


def test_missing_daily_is_created_from_the_template(vault, interface):
    result = _log(vault, interface)

    assert result.status == "written" and "(created)" in result.message
    text = _daily(vault)
    assert "date: 2026-12-05" in text and "# 2026-12-05" in text
    assert "{{" not in text
    # The `-` placeholder in Log is replaced; Goals' placeholder stays.
    assert "## Log\n- [[Alpha]] did a thing (manual)\n\n## AI News" in text
    assert "## Goals\n-\n" in text


def test_missing_template_still_creates_a_daily(vault, interface):
    (vault / "Templates/Daily.md").unlink()

    _log(vault, interface)

    text = _daily(vault)
    assert "date: 2026-12-05" in text
    assert text.rstrip().endswith("## Log\n- [[Alpha]] did a thing (manual)")


needs_modes = pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="chmod 000 denies reads only on POSIX non-root")
"""The mode stands in for a program that holds the file, as only Windows knows one."""


@needs_modes
def test_a_daily_waits_for_its_template(vault, interface, monkeypatch):
    monkeypatch.setattr(dailynote, "_REPLACE_RETRY_SECONDS", 30)
    template = vault / "Templates/Daily.md"
    template.chmod(0)
    later = threading.Timer(0.2, lambda: template.chmod(0o644))
    later.start()
    _log(vault, interface)
    later.join()
    assert "## Goals" in _daily(vault)


def test_a_folder_in_the_templates_place_is_no_template(vault, interface):
    (vault / "Templates/Daily.md").unlink()
    (vault / "Templates/Daily.md").mkdir()
    assert _log(vault, interface).status == "written"


def test_the_same_words_said_twice_stand_there_twice(vault, interface):
    """Without an id nothing tells a second event from a call made again, and a line too many is better than one that is lost."""
    for _ in range(2):
        assert _log(vault, interface).status == "written"
    assert _daily(vault).count("- [[Alpha]] did a thing (manual)\n") == 2


def test_half_of_a_character_is_written_as_an_unknown_one(vault, interface):
    """JSON can carry it and UTF-8 can't."""
    result = append_log_line(vault, interface, "Alp\ud83dha", "sowed \ude00 and \ud83c\udf31", "\ud83d", date=DAY)
    assert result.status == "written"
    assert "- [[Alp\ufffdha]] sowed \ufffd and \U0001f331 → \ufffd (manual)\n" in _daily(vault)
    assert result.message.encode("utf-8")


def test_title_placeholder_is_the_file_name(vault, interface):
    _write(vault, "Templates/Daily.md", "# {{title}}\n\n## Log\n")
    _log(vault, interface)
    assert _daily(vault).startswith("# 2026-12-05\n")
    assert logline._from_template(vault, interface, date(2026, 12, 5), "Fri 5") == "# Fri 5\n\n## Log\n"


def test_line_lands_at_the_end_of_the_log_before_the_next_section(vault, interface):
    _log(vault, interface, what="first")
    _log(vault, interface, what="second")

    text = _daily(vault)
    assert "## Log\n- [[Alpha]] first (manual)\n- [[Alpha]] second (manual)\n\n## AI News" in text


def test_missing_log_is_inserted_after_goals(vault, interface):
    _write(vault, DAILY, "# 2026-12-05\n\n## Goals\n1. Ship\n\n## Notes\nstuff\n")

    _log(vault, interface)

    assert _daily(vault) == (
        "# 2026-12-05\n\n## Goals\n1. Ship\n\n## Log\n- [[Alpha]] did a thing (manual)\n\n## Notes\nstuff\n"
    )


def test_missing_log_and_goals_goes_at_the_end(vault, interface):
    _write(vault, DAILY, "# 2026-12-05\n\nfree text\n\n")

    _log(vault, interface)

    assert _daily(vault) == "# 2026-12-05\n\nfree text\n\n## Log\n- [[Alpha]] did a thing (manual)\n"


def test_goals_as_last_section_gets_log_after_it(vault, interface):
    _write(vault, DAILY, "## Goals\n- a\n")
    _log(vault, interface)
    assert _daily(vault) == "## Goals\n- a\n\n## Log\n- [[Alpha]] did a thing (manual)\n"


def test_level_three_headings_stay_inside_the_log():
    text = "## Log\n### Morning\n- a\n\n## Notes\n"
    assert insert_log_line(text, "- b") == "## Log\n### Morning\n- a\n- b\n\n## Notes\n"


def test_crlf_files_stay_crlf(vault, interface):
    _write(vault, DAILY, "")
    (vault / DAILY).write_bytes(b"## Log\r\n- a (manual)\r\n\r\n## Notes\r\n")

    _log(vault, interface)

    assert (vault / DAILY).read_bytes() == (
        b"## Log\r\n- a (manual)\r\n- [[Alpha]] did a thing (manual)\r\n\r\n## Notes\r\n"
    )


def test_date_defaults_to_today(vault, interface, in_zone):
    """The day it is here, played where it isn't UTC's."""
    in_zone("EST12" if datetime.now(timezone.utc).hour < 12 else "EST-12")
    before = date.today()
    result = append_log_line(vault, interface, "Alpha", "now")
    assert result.path in {interface.daily_path(day) for day in (before, date.today())}


# --- refusals ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"source": "auto:cron", "id": "x1"}, "not one of the vault's log sources"),
        ({"source": "auto:git"}, "needs an id"),
        ({"project": "  "}, "project is empty"),
        ({"what": ""}, "what is empty"),
        ({"id": "has space"}, "letters, digits and hyphens"),
        ({"date": "05/12/2026"}, "not YYYY-MM-DD"),
    ],
)
def test_refusals_write_nothing(vault, interface, kwargs, reason):
    _write(vault, DAILY, TEMPLATE)
    before = _daily(vault)

    result = _log(vault, interface, **kwargs)

    assert result.status == "refused" and reason in result.message
    assert _daily(vault) == before


def test_refusal_creates_no_daily(vault, interface):
    _log(vault, interface, source="bogus")
    assert not (vault / DAILY).exists()


def test_duplicate_id_writes_nothing(vault, interface):
    _log(vault, interface, source="auto:git", id="4f2a9c1e")
    before = _daily(vault)

    result = _log(vault, interface, what="again", source="auto:git", id="4f2a9c1e")

    assert result.status == "duplicate"
    assert _daily(vault) == before


def test_an_id_that_prefixes_another_is_not_a_duplicate(vault, interface):
    _log(vault, interface, source="auto:git", id="4f2a9c1e")
    assert _log(vault, interface, source="auto:git", id="4f2a").status == "written"


# --- link check -----------------------------------------------------------------------


def test_unresolved_project_writes_and_warns(vault, interface):
    result = _log(vault, interface, project="Nowhere")
    assert result.status == "written"
    assert "⚠️ [[Nowhere]] links to no note" in result.message
    assert "- [[Nowhere]] did a thing (manual)" in _daily(vault)


@pytest.mark.parametrize("project", ["Alpha", "01-Projects/Alpha/Alpha", "Alpha|the alpha", "Alpha#State"])
def test_resolved_project_forms_do_not_warn(vault, interface, project):
    assert "⚠️" not in _log(vault, interface, project=project).message


# --- concurrency ------------------------------------------------------------------------


def test_concurrent_appends_lose_no_line(vault, interface):
    count = 20
    barrier = threading.Barrier(count)

    def worker(n):
        barrier.wait()
        _log(vault, interface, what=f"line {n}")

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    text = _daily(vault)
    for n in range(count):
        assert f"- [[Alpha]] line {n} (manual)" in text
    assert not (vault / ".erudition" / logline.LOCK_NAME).exists()


def test_stale_lock_is_taken_over(vault, interface, monkeypatch):
    lock = vault / ".erudition" / logline.LOCK_NAME
    lock.parent.mkdir()
    lock.write_text("999")
    monkeypatch.setattr(logline, "_STALE_LOCK_SECONDS", -1)

    assert _log(vault, interface).status == "written"


def test_held_lock_times_out(vault, interface, monkeypatch):
    lock = vault / ".erudition" / logline.LOCK_NAME
    lock.parent.mkdir()
    lock.write_text("999")
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.05)

    with pytest.raises(TimeoutError):
        _log(vault, interface)


# --- the MCP tool -----------------------------------------------------------------------


def _manifest(vault):
    _write(vault, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')


def test_tool_is_off_without_an_interface(server):
    assert server.append_log_line("Alpha", "x").startswith("append_log_line is off")


def test_tool_is_off_with_a_broken_interface(server, vault_path):
    _write(vault_path, "System/machines.toml", '[notes]\ninterface = "System/missing.toml"\n')
    result = server.append_log_line("Alpha", "x")
    assert result.startswith("append_log_line is off") and "missing.toml" in result


def test_tool_writes_and_indexes(server, vault_path):
    _write(vault_path, "System/note-interface.toml", INTERFACE)
    _write(vault_path, "Templates/Daily.md", TEMPLATE)
    _manifest(vault_path)

    result = server.append_log_line("Alpha", "found the quokka", date=DAY)

    assert result.startswith(f"Logged to {DAILY}")
    assert DAILY in server.search_notes("quokka")


def test_tool_reports_lock_timeout(server, vault_path, monkeypatch):
    _write(vault_path, "System/note-interface.toml", INTERFACE)
    _manifest(vault_path)
    lock = vault_path / ".erudition" / logline.LOCK_NAME
    lock.parent.mkdir(exist_ok=True)
    lock.write_text("999")
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.05)

    assert server.append_log_line("Alpha", "x", date=DAY).startswith("Not logged:")


@needs_modes
@pytest.mark.parametrize("held", ["Templates/Daily.md", "Templates", DAILY])
def test_tool_says_that_nothing_was_written_when_a_file_it_needs_is_held(server, vault_path, monkeypatch, held):
    """It names no folder: the template may lie where the account can't read."""
    _write(vault_path, "System/note-interface.toml", INTERFACE)
    _manifest(vault_path)
    _write(vault_path, "Templates/Daily.md", TEMPLATE)
    path = _write(vault_path, DAILY, TEMPLATE) if held == DAILY else vault_path / held
    monkeypatch.setattr(dailynote, "_REPLACE_RETRY_SECONDS", 0.05)
    mode = path.stat().st_mode
    path.chmod(0)
    try:
        said = server.append_log_line("Alpha", "x", date=DAY)
    finally:
        path.chmod(mode)
    name = "2026-12-05.md" if held == DAILY else "Daily.md"
    assert said == f"Not logged: {name} can't be read or written; another program may be using it. Nothing was written. Try again."
    assert _daily(vault_path) == TEMPLATE if held == DAILY else not (vault_path / DAILY).exists()


@needs_modes
def test_tool_says_logged_when_the_project_lies_in_a_folder_that_nobody_may_enter(server, vault_path, monkeypatch):
    """The look for the project comes after the write, so it can't say that nothing was written. `Path.is_file` raises
    there on Python 3.11 to 3.13; the stand-in does on every other too."""
    def is_file(path):
        try:
            return stat.S_ISREG(os.stat(path).st_mode)
        except FileNotFoundError:
            return False

    monkeypatch.setattr(Path, "is_file", is_file)
    _write(vault_path, "System/note-interface.toml", INTERFACE)
    _manifest(vault_path)
    closed = _write(vault_path, "Closed/Plan.md", "# Plan\n").parent
    closed.chmod(0)
    try:
        said = server.append_log_line("Closed/Plan", "x", date=DAY)
    finally:
        closed.chmod(0o755)
    assert said.startswith(f"Logged to {DAILY} (created): - [[Closed/Plan]] x (manual)")
    assert _daily(vault_path).count("[[Closed/Plan]]") == 1


def test_upsert_replaces_by_id_and_keeps_crlf(vault, interface):
    from erudition.logline import Draft, upsert_log_line

    first = upsert_log_line(vault, interface, Draft("Alpha", "1 commit", "latest: a", "auto:git", "git-20261205-alpha", DAY))
    assert first.status == "written"
    raw = (vault / DAILY).read_bytes().replace(b"\n", b"\r\n")
    (vault / DAILY).write_bytes(raw)
    second = upsert_log_line(vault, interface, Draft("Alpha", "2 commits", "latest: b", "auto:git", "git-20261205-alpha", DAY))
    assert second.status == "updated"
    data = (vault / DAILY).read_bytes()
    assert data.count(b"^git-20261205-alpha") == 1
    assert "2 commits → latest: b".encode() in data and b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")
    same = upsert_log_line(vault, interface, Draft("Alpha", "2 commits", "latest: b", "auto:git", "git-20261205-alpha", DAY))
    assert same.status == "duplicate"


@pytest.mark.parametrize("first_count", ["13 commits", "10 commits"])
def test_upsert_collapses_copies_a_union_merge_left(vault, interface, first_count):
    """Two machines' Dailies union-merged can hold one id twice; seen 2026-12-10
    as ^git-20261210-erudition at 13 and 10 commits. One upsert leaves one line,
    including when the first copy already reads as the new line."""
    from erudition.logline import Draft, upsert_log_line

    path = vault / DAILY
    path.parent.mkdir(parents=True)
    path.write_text(
        "# x\n\n## Log\n"
        f"- [[Alpha]] {first_count} → latest: a (auto:git) ^git-20261205-alpha\n"
        "- [[Alpha]] fixed a thing (manual)\n"
        "- [[Alpha]] 13 commits → latest: b (auto:git) ^git-20261205-alpha\n",
        encoding="utf-8",
    )

    result = upsert_log_line(vault, interface, Draft("Alpha", "10 commits", "latest: a", "auto:git", "git-20261205-alpha", DAY))

    assert result.status == "updated"
    assert path.read_text(encoding="utf-8") == (
        "# x\n\n## Log\n"
        "- [[Alpha]] 10 commits → latest: a (auto:git) ^git-20261205-alpha\n"
        "- [[Alpha]] fixed a thing (manual)\n"
    )


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
def test_append_keeps_the_dailys_line_endings(vault, interface, newline):
    path = vault / DAILY
    path.parent.mkdir(parents=True)
    path.write_bytes(newline.join([b"# x", b"", b"## Log", b"- [[Alpha]] old (manual)", b"", b"## Notes", b""]))
    assert _log(vault, interface).status == "written"
    raw = path.read_bytes()
    assert b"did a thing" in raw
    if newline == b"\n":
        assert b"\r" not in raw, raw
    else:
        assert b"\n" not in raw.replace(b"\r\n", b""), raw


def test_a_project_note_only_under_obsidian_or_erudition_does_not_resolve(vault, interface):
    _write(vault, ".obsidian/Hidden.md", "x")
    _write(vault, ".erudition/Cache.md", "x")
    assert "⚠️ [[Hidden]] links to no note" in _log(vault, interface, project="Hidden").message
    assert "⚠️ [[Cache]] links to no note" in _log(vault, interface, project="Cache").message


def test_a_permission_error_is_not_reported_as_the_writer_lock(server, vault_path, monkeypatch):
    _write(vault_path, "03-Resources/X.md", "# X\n")

    def denied(*args, **kwargs):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(dailynote, "write_atomic", denied)
    result = server.write_note("03-Resources/X.md", "# X\n\nnew\n", overwrite=True)
    assert "locked by another Erudition writer" not in result, result
    assert result.startswith("Nothing written: 03-Resources/X.md") and "Access is denied" in result, result


def test_log_lock_is_reentrant(tmp_path):
    path = tmp_path / "x.lock"
    with logline.file_lock(path):
        with logline.file_lock(path):
            assert path.exists()
        assert path.exists()
    assert not path.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows tells whether somebody has the lock open (`test_access_at_once.py`)")
def test_an_empty_lock_is_taken_over_after_half_a_minute_and_not_before(tmp_path):
    """Its writer can be one that is stopped between making it and writing its name, which nobody can tell from one that was
    killed there. Taken over too early, both write, and a line that was answered as written is lost."""
    path = tmp_path / "log.lock"
    path.touch()
    os.utime(path, (time.time() - 25,) * 2)
    with pytest.raises(TimeoutError), logline.file_lock(path, wait=0.2):
        pass
    assert path.read_bytes() == b""
    os.utime(path, (time.time() - 31,) * 2)
    with logline.file_lock(path, wait=5):
        assert path.read_bytes()
    assert list(tmp_path.iterdir()) == []


def test_upsert_validates(vault, interface):
    bad = logline.upsert_log_line(vault, interface, Draft("A", "x", "", "nope", "git-1", "2026-12-05"))
    assert bad.status == "refused"
    no_id = logline.upsert_log_line(vault, interface, Draft("A", "x", "", "manual", "", "2026-12-05"))
    assert no_id.message == "Refused: upsert needs an id. Nothing written."
