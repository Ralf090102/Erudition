"""Integration-style tests for erudition/server.py's tools, run against a
throwaway temp vault via the `server` / `reload_server` fixtures.
"""

import asyncio
import contextlib
import dataclasses
import datetime
import os
import shutil
import subprocess
import sys

import pytest


def _today() -> str:
    return datetime.date.today().isoformat()


# ---------------------------------------------------------------------------
# Path resolution / traversal guard
# ---------------------------------------------------------------------------


def test_resolve_rejects_paths_that_escape_the_vault(server):
    with pytest.raises(ValueError, match="escapes vault"):
        server._resolve("../outside.md")


def test_resolve_rejects_absolute_paths_outside_the_vault(server, tmp_path):
    outside = tmp_path.parent / "outside.md"
    with pytest.raises(ValueError, match="escapes vault"):
        server._resolve(str(outside))


def test_resolve_allows_a_normal_nested_path(server):
    resolved = server._resolve("00-Inbox/idea.md")
    assert resolved.is_relative_to(server.VAULT_PATH)


def test_resolve_rejects_a_sibling_directory_sharing_a_name_prefix(server, vault_path):
    # A real sibling whose name has the vault's own name as a string prefix
    # (e.g. vault "xyz", sibling "xyz-secrets"). The old
    # str(...).startswith(...) check in _resolve() let paths under a sibling
    # like this through, since the *string* "xyz-secrets" starts with "xyz"
    # even though it's a completely different directory.
    sibling = vault_path.parent / (vault_path.name + "-secrets")
    sibling.mkdir()
    (sibling / "file.md").write_text("secret", encoding="utf-8")

    with pytest.raises(ValueError, match="escapes vault"):
        server._resolve(str(sibling / "file.md"))


# ---------------------------------------------------------------------------
# read_note / list_notes / search_notes
# ---------------------------------------------------------------------------


def test_read_note_reports_missing_note(server):
    assert "not found" in server.read_note("nope.md")


def test_read_note_rejects_non_markdown(server, vault_path):
    (vault_path / "data.txt").write_text("x", encoding="utf-8")
    assert "Not a markdown file" in server.read_note("data.txt")


def test_list_notes_empty_vault(server):
    assert server.list_notes() == "No notes found."


def test_list_notes_excludes_obsidian_internals(server, vault_path):
    (vault_path / ".obsidian").mkdir()
    (vault_path / ".obsidian" / "config.md").write_text("x", encoding="utf-8")
    (vault_path / "real.md").write_text("x", encoding="utf-8")
    assert server.list_notes() == "real.md"


def test_search_notes_finds_a_matching_line(server):
    server.write_note("notes.md", "# Title\nSomething about widgets.\n")
    result = server.search_notes("widgets")
    assert "Found 1 note(s)" in result
    assert "notes.md" in result


def test_search_notes_no_matches(server):
    server.write_note("notes.md", "# Title\nNothing relevant.\n")
    assert "No matches found for: zzz" in server.search_notes("zzz")


@pytest.mark.parametrize("linear", [False, True], ids=["index", "linear-scan"])
def test_search_notes_appends_hint_once_threshold_crossed(server, monkeypatch, linear):
    server.write_note("notes.md", "widgets\n")
    if linear:
        _force_linear_scan(server, monkeypatch)
    monkeypatch.setattr(server, "_SLOW_SEARCH_THRESHOLD_SECONDS", -1)
    result = server.search_notes("widgets")
    assert "Took" in result and "across 1 note(s)" in result


def test_search_notes_no_hint_under_threshold(server):
    server.write_note("notes.md", "widgets\n")
    result = server.search_notes("widgets")  # default threshold, real scan is instant
    assert "Took" not in result


def test_search_notes_supports_fts_prefix_queries(server):
    server.write_note("notes.md", "talking about widgetry today\n")
    result = server.search_notes("widget*")
    assert "Found 1 note(s)" in result and "notes.md" in result


def test_search_notes_written_note_is_immediately_searchable(server):
    # Regression check for the hybrid FTS + line-highlight design: a file the
    # index confirms as a match must never be silently dropped because the
    # line-highlight heuristic doesn't find a line for it.
    server.write_note("notes.md", "widgets and gadgets\n")
    result = server.search_notes("widgets AND gadgets")
    assert "Found 1 note(s)" in result
    assert "notes.md" in result
    server.write_note("stem.md", "running\n")
    assert server.search_notes("runs") == (
        "Found 1 note(s) matching 'runs':\n\nstem.md\n  (matched by the search index; no single line to highlight)"
    )


def test_search_notes_excludes_erudition_cache_folder(server):
    server.write_note("notes.md", "widgets\n")
    server.search_notes("widgets")  # forces the .erudition/ index to be created
    result = server.search_notes("widgets")
    assert ".erudition" not in result


def test_rebuild_search_index_reports_count(server):
    server.write_note("a.md", "hello\n")
    server.write_note("b.md", "world\n")
    result = server.rebuild_search_index()
    assert "Rebuilt search index: 2 note(s) indexed." == result


def test_without_fts5_a_write_still_succeeds_and_rebuild_says_why(server, monkeypatch):
    """Fakes a sqlite3 build without FTS5 at open_index, where the real one fails."""

    def no_fts5(vault):
        raise server.SearchIndexUnavailable("no fts5")

    monkeypatch.setattr(server.search_index, "open_index", no_fts5)
    assert server.write_note("a.md", "hello\n") == "Written: a.md"
    assert server.rebuild_search_index() == "Search index unavailable: no fts5"


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="chmod 000 denies reads only on POSIX non-root")
@pytest.mark.parametrize("linear", [False, True], ids=["index", "linear-scan"])
def test_search_notes_leaves_out_a_note_it_cannot_read(server, vault_path, monkeypatch, linear):
    server.write_note("open.md", "widgets\n")
    (vault_path / "locked.md").write_text("widgets\n", encoding="utf-8")
    if linear:
        _force_linear_scan(server, monkeypatch)
    (vault_path / "locked.md").chmod(0)
    try:
        result = server.search_notes("widgets")
    finally:
        (vault_path / "locked.md").chmod(0o644)
    assert result.startswith("Found 1 note(s) matching 'widgets':\n\nopen.md")


@pytest.mark.parametrize("linear", [False, True], ids=["index", "linear-scan"])
def test_a_note_that_is_not_utf8_is_still_searched(server, vault_path, monkeypatch, linear):
    server.write_note("open.md", "widgets\n")
    (vault_path / "latin1.md").write_bytes("café widgets\n".encode("latin-1"))
    if linear:
        _force_linear_scan(server, monkeypatch)
    result = server.search_notes("widgets")
    assert result.startswith("Found 2 note(s) matching 'widgets':")
    assert "latin1.md" in result and "open.md" in result


# ---------------------------------------------------------------------------
# write_note
# ---------------------------------------------------------------------------


def test_write_note_creates_a_new_note(server):
    result = server.write_note("idea.md", "# Idea\n")
    assert result == "Written: idea.md"
    assert server.read_note("idea.md") == "# Idea\n"


def test_write_note_requires_md_extension(server):
    assert "must end with .md" in server.write_note("idea.txt", "content")
    assert server.append_to_note("../idea.txt", "content") == "Error: path must end with .md"


def test_write_note_surfaces_index_warning_but_still_succeeds(server, monkeypatch):
    # The note write to disk must succeed regardless of a search-index
    # hiccup (e.g. lock contention from a concurrent writer) — the warning
    # rides along in the result message instead of the call failing.
    monkeypatch.setattr(
        server.search_index, "update_file", lambda *a, **kw: "search index update skipped: locked"
    )

    result = server.write_note("idea.md", "# Idea\n")

    assert result == "Written: idea.md (search index update skipped: locked)"
    assert server.read_note("idea.md") == "# Idea\n"

    def unreadable(path):
        raise OSError("gone")

    monkeypatch.setattr(server.dailynote, "read_text", unreadable)
    assert server.write_note("other.md", "# Other\n") == "Written: other.md"


def test_write_note_refuses_to_overwrite_by_default(server):
    server.write_note("idea.md", "v1")
    result = server.write_note("idea.md", "v2")
    assert "already exists" in result
    assert server.read_note("idea.md") == "v1"  # unchanged


def test_write_note_overwrites_when_told_to(server):
    server.write_note("idea.md", "v1")
    result = server.write_note("idea.md", "v2", overwrite=True)
    assert result.startswith("Written: idea.md")
    assert server.read_note("idea.md") == "v2"


def test_write_note_overwrite_confirmation_includes_a_diff(server):
    server.write_note("idea.md", "line1\nline2\n")
    result = server.write_note("idea.md", "line1\nCHANGED\n", overwrite=True)
    assert "-line2" in result
    assert "+CHANGED" in result


def test_write_note_dry_run_on_new_note_writes_nothing(server):
    result = server.write_note("idea.md", "# Idea\n", dry_run=True)
    assert "Dry run" in result
    assert server.list_notes() == "No notes found."


def test_write_note_dry_run_overwrite_shows_diff_and_writes_nothing(server):
    server.write_note("idea.md", "line1\nline2\n")
    result = server.write_note("idea.md", "line1\nCHANGED\n", overwrite=True, dry_run=True)
    assert "Dry run" in result
    assert "-line2" in result and "+CHANGED" in result
    assert server.read_note("idea.md") == "line1\nline2\n"  # unchanged
    same = server.write_note("idea.md", "line1\nline2\n", overwrite=True, dry_run=True)
    assert same == "Dry run: would overwrite idea.md\n\n(no changes)"
    server.write_note("big.md", "".join(f"{i}\n" for i in range(60)))
    big = server.write_note("big.md", "".join(f"x{i}\n" for i in range(60)), overwrite=True, dry_run=True)
    assert big.endswith("\n... diff truncated (73 more line(s))\n")


def test_write_note_dry_run_still_respects_overwrite_false(server):
    server.write_note("idea.md", "v1")
    result = server.write_note("idea.md", "v2", dry_run=True)
    assert "already exists" in result


# ---------------------------------------------------------------------------
# task completion stamping
# ---------------------------------------------------------------------------
#
# Dataview only records a completion date when a checkbox is toggled by a
# live click in Obsidian's own UI; a programmatic write never fires that
# event. write_note/append_to_note auto-stamp a checked task line with
# `✅ yyyy-MM-dd` so it isn't silently invisible to Dashboard.md's "Recently
# completed" query, regardless of which project's Claude Code session wrote
# it.


def test_write_note_stamps_a_new_checked_task(server):
    server.write_note("todo.md", "- [x] Done thing\n")
    assert server.read_note("todo.md") == f"- [x] Done thing ✅ {_today()}\n"


def test_write_note_leaves_unchecked_tasks_alone(server):
    server.write_note("todo.md", "- [ ] Not done yet\n")
    assert server.read_note("todo.md") == "- [ ] Not done yet\n"


def test_write_note_does_not_double_stamp_an_already_stamped_task(server):
    line = "- [x] Done thing ✅ 2020-01-01\n"
    server.write_note("todo.md", line)
    assert server.read_note("todo.md") == line


def test_write_note_does_not_backdate_a_preexisting_unstamped_checkbox(server, vault_path):
    # Simulates a legacy checked box that predates this feature (written
    # directly, bypassing write_note's stamping): an unrelated later edit to
    # the same file must not retroactively back-date it to today.
    (vault_path / "todo.md").write_text("- [x] Old completed item\nline2\n", encoding="utf-8")
    server.write_note("todo.md", "- [x] Old completed item\nline2 changed\n", overwrite=True)
    lines = server.read_note("todo.md").split("\n")
    assert lines[0] == "- [x] Old completed item"
    assert lines[1] == "line2 changed"


def test_write_note_overwrite_only_stamps_the_line_that_actually_changed(server, vault_path):
    (vault_path / "todo.md").write_text(
        "- [x] Already done\n- [ ] Still pending\n", encoding="utf-8"
    )
    server.write_note(
        "todo.md", "- [x] Already done\n- [x] Still pending\n", overwrite=True
    )
    lines = server.read_note("todo.md").split("\n")
    assert lines[0] == "- [x] Already done"
    assert lines[1] == f"- [x] Still pending ✅ {_today()}"


def test_write_note_dry_run_previews_the_stamp_without_writing(server):
    result = server.write_note("todo.md", "- [x] Done thing\n", dry_run=True)
    assert f"✅ {_today()}" in result
    assert server.list_notes() == "No notes found."


def test_append_to_note_stamps_a_newly_checked_task(server):
    server.append_to_note("todo.md", "- [x] Freshly checked")
    assert server.read_note("todo.md") == f"- [x] Freshly checked ✅ {_today()}"


# ---------------------------------------------------------------------------
# append_to_note
# ---------------------------------------------------------------------------


def test_append_to_note_creates_when_missing(server):
    result = server.append_to_note("log.md", "First entry.")
    assert result.startswith("Written: log.md")
    assert server.read_note("log.md") == "First entry."


def test_append_to_note_separates_with_one_blank_line(server):
    server.append_to_note("log.md", "First entry.")
    server.append_to_note("log.md", "Second entry.")
    assert server.read_note("log.md") == "First entry.\n\nSecond entry."


@pytest.mark.parametrize(
    ("existing", "appended"),
    [
        ("- one\n- two\n", "- three"),
        ("- one\n- two", "- three"),
        ("* one\n", "* two"),
        ("1. one\n", "2. two"),
        ("- [ ] open\n", "- [ ] also open"),
        ("- parent\n  - child\n", "- sibling"),
    ],
)
def test_append_to_note_continues_a_list_without_a_blank_line(server, existing, appended):
    server.write_note("list.md", existing)
    server.append_to_note("list.md", appended)
    assert server.read_note("list.md") == existing.rstrip("\n") + "\n" + appended


@pytest.mark.parametrize(
    ("existing", "appended"),
    [
        ("- one\n", "A paragraph after the list."),
        ("A paragraph.\n", "- a list after prose"),
        ("- one\n\n", "- two"),
        ("```\n- not a list\n```\n", "- two"),
    ],
)
def test_append_to_note_keeps_the_blank_line_outside_a_list(server, existing, appended):
    server.write_note("list.md", existing)
    server.append_to_note("list.md", appended)
    body = existing if existing.endswith("\n\n") else existing.rstrip("\n") + "\n\n"
    assert server.read_note("list.md") == body + appended


def test_append_to_note_dry_run_writes_nothing(server):
    server.append_to_note("log.md", "First entry.")
    result = server.append_to_note("log.md", "Second entry.", dry_run=True)
    assert "Dry run" in result
    assert server.read_note("log.md") == "First entry."


# ---------------------------------------------------------------------------
# str_replace_in_note
# ---------------------------------------------------------------------------


def test_str_replace_in_note_replaces_the_unique_match(server):
    server.write_note("idea.md", "line1\nline2\nline3\n")
    result = server.str_replace_in_note("idea.md", "line2", "CHANGED")
    assert result.startswith("Written: idea.md")
    assert server.read_note("idea.md") == "line1\nCHANGED\nline3\n"


def test_str_replace_in_note_confirmation_includes_a_diff(server):
    server.write_note("idea.md", "line1\nline2\n")
    result = server.str_replace_in_note("idea.md", "line2", "CHANGED")
    assert "-line2" in result
    assert "+CHANGED" in result


def test_str_replace_in_note_refuses_when_no_match(server):
    server.write_note("idea.md", "line1\nline2\n")
    result = server.str_replace_in_note("idea.md", "nonexistent", "X")
    assert "No match found" in result
    assert server.read_note("idea.md") == "line1\nline2\n"  # unchanged


def test_str_replace_in_note_refuses_when_ambiguous(server):
    server.write_note("idea.md", "dup\ndup\n")
    result = server.str_replace_in_note("idea.md", "dup", "X")
    assert "Ambiguous" in result
    assert "2 matches" in result
    assert server.read_note("idea.md") == "dup\ndup\n"  # unchanged


def test_str_replace_in_note_errors_on_missing_note(server):
    result = server.str_replace_in_note("missing.md", "a", "b")
    assert "Note not found: missing.md" == result


def test_str_replace_in_note_requires_md_extension(server):
    assert "must end with .md" in server.str_replace_in_note("idea.txt", "a", "b")


def test_str_replace_in_note_dry_run_shows_diff_and_writes_nothing(server):
    server.write_note("idea.md", "line1\nline2\n")
    result = server.str_replace_in_note("idea.md", "line2", "CHANGED", dry_run=True)
    assert "Dry run" in result
    assert "-line2" in result and "+CHANGED" in result
    assert server.read_note("idea.md") == "line1\nline2\n"  # unchanged


def test_str_replace_in_note_dry_run_still_refuses_when_ambiguous(server):
    server.write_note("idea.md", "dup\ndup\n")
    result = server.str_replace_in_note("idea.md", "dup", "X", dry_run=True)
    assert "Ambiguous" in result
    assert server.read_note("idea.md") == "dup\ndup\n"


def test_str_replace_in_note_stamps_a_newly_checked_task(server):
    server.write_note("todo.md", "- [ ] Not done\n")
    server.str_replace_in_note("todo.md", "- [ ] Not done", "- [x] Not done")
    assert server.read_note("todo.md") == f"- [x] Not done ✅ {_today()}\n"


def test_the_same_words_appended_twice_stand_there_twice(server):
    server.write_note("plan.md", "# Plan\n")
    for _ in range(2):
        assert server.append_to_note("plan.md", "Mow it in May.\n").startswith("Written: plan.md")
    assert server.read_note("plan.md").count("Mow it in May.\n") == 2


# ---------------------------------------------------------------------------
# list_memory_types / save_memory
# ---------------------------------------------------------------------------


def test_list_memory_types_returns_default_taxonomy(server):
    result = server.list_memory_types()
    for name in ("user", "feedback", "project", "reference"):
        assert name in result


def test_save_memory_writes_note_and_index_entry(server, vault_path):
    (vault_path / "Memory").mkdir()
    (vault_path / "Memory" / "MEMORY.md").write_text("- [Old](old.md): kept", encoding="utf-8")
    result = server.save_memory("feedback", "Testing preference", "Short hook.", "Body.")
    assert "Written: Memory/feedback_testing-preference.md" in result
    assert "indexed in Memory/MEMORY.md" in result

    note = server.read_note("Memory/feedback_testing-preference.md")
    assert "name: testing-preference" in note
    assert "type: feedback" in note
    assert "Body." in note

    index = server.read_note("Memory/MEMORY.md")
    assert index.splitlines()[0] == "- [Old](old.md): kept"
    assert "[Testing preference](feedback_testing-preference.md)" in index
    assert "Short hook." in index


@pytest.mark.parametrize(
    "blocker",
    [
        "lock",
        pytest.param("unreadable", marks=pytest.mark.skipif(
            sys.platform == "win32" or os.geteuid() == 0, reason="chmod 000 denies reads only on POSIX non-root")),
    ],
)
def test_save_memory_keeps_the_note_when_the_index_cannot_be_updated(server, vault_path, monkeypatch, blocker):
    index = vault_path / "Memory" / "MEMORY.md"
    index.parent.mkdir()
    index.write_text("- [Old](old.md): kept\n", encoding="utf-8")
    if blocker == "lock":
        # Another writer takes the vault lock between the note write and the index append.
        real_lock = server.logline.vault_lock

        @contextlib.contextmanager
        def lock_then_other_writer(vault):
            with real_lock(vault):
                yield
            (vault_path / ".erudition" / server.logline.LOCK_NAME).write_text("999")

        monkeypatch.setattr(server.logline, "vault_lock", lock_then_other_writer)
        monkeypatch.setattr(server.logline, "_LOCK_TIMEOUT_SECONDS", 0.05)
        expected = ("Written: Memory/feedback_x.md; not indexed: Nothing written: Memory/MEMORY.md is locked "
                    "by another Erudition writer (.erudition/log.lock). Try again.")
    else:
        index.chmod(0)
        expected = f"Written: Memory/feedback_x.md; not indexed: Memory/MEMORY.md: [Errno 13] Permission denied: '{index}'"
    try:
        result = server.save_memory("feedback", "X", "hook", "Body.")
    finally:
        index.chmod(0o644)
    assert result == expected
    assert (vault_path / "Memory" / "feedback_x.md").is_file()
    assert index.read_text(encoding="utf-8") == "- [Old](old.md): kept\n"


def test_save_memory_rejects_unknown_type(server):
    result = server.save_memory("nonsense", "x", "y", "z")
    assert "Unknown memory type 'nonsense'" in result
    assert "user" in result and "feedback" in result


def test_save_memory_refuses_overwrite_by_default(server):
    server.save_memory("feedback", "Testing preference", "v1", "body v1")
    result = server.save_memory("feedback", "Testing preference", "v2", "body v2")
    assert "already exists" in result


def test_save_memory_overwrite_does_not_duplicate_index_entry(server):
    server.save_memory("feedback", "Testing preference", "v1", "body v1")
    server.save_memory("feedback", "Testing preference", "v2", "body v2", overwrite=True)

    index = server.read_note("Memory/MEMORY.md")
    assert index.count("feedback_testing-preference.md") == 1
    assert "body v2" in server.read_note("Memory/feedback_testing-preference.md")


def test_save_memory_dry_run_does_not_touch_index(server):
    result = server.save_memory("user", "Test memory", "desc", "body", dry_run=True)
    assert "Dry run" in result
    assert "Note not found" in server.read_note("Memory/MEMORY.md")


ANEW = {"type": "feedback", "name": "Diffs", "description": "Small ones", "content": "Body.\n", "sessions": "s1"}


def test_save_memory_again_says_written_and_adds_the_line_that_is_missing(server, vault_path):
    """As after a kill between the memory and its line in the index, on a later day."""
    server.save_memory(**ANEW)
    note, index = vault_path / "Memory/feedback_diffs.md", vault_path / "Memory/MEMORY.md"
    line = index.read_bytes()
    yesterdays = note.read_bytes().replace(f"updated: {_today()}".encode(), b"updated: 2026-12-31")
    note.write_bytes(yesterdays)
    index.unlink()
    assert server.save_memory(**ANEW) == "Written: Memory/feedback_diffs.md (it was there already); indexed in Memory/MEMORY.md"
    assert server.save_memory(**ANEW) == "Written: Memory/feedback_diffs.md (it was there already); indexed in Memory/MEMORY.md"
    assert (note.read_bytes(), index.read_bytes()) == (yesterdays, line)
    assert server.save_memory(**ANEW, dry_run=True) == "Dry run: would leave Memory/feedback_diffs.md as it is"


def test_save_memory_again_leaves_a_line_of_that_file_with_other_words(server, vault_path):
    server.save_memory(**ANEW)
    index = vault_path / "Memory/MEMORY.md"
    index.write_bytes(b"- [Small diffs](feedback_diffs.md): as he likes them\n")
    assert "it was there already" in server.save_memory(**ANEW)
    assert index.read_bytes() == b"- [Small diffs](feedback_diffs.md): as he likes them\n"


@pytest.mark.parametrize("other", [{"content": "Body. More.\n"}, {"description": "Large ones"}, {"sessions": "s2"}, {"sessions": ""}, {"content": "Body.\nupdated: 2026-12-31\n"}])
def test_save_memory_refuses_any_other_words(server, vault_path, other):
    server.save_memory(**ANEW)
    was = (vault_path / "Memory/feedback_diffs.md").read_bytes()
    assert server.save_memory(**{**ANEW, **other}) == "Note already exists: Memory/feedback_diffs.md. Pass overwrite=True to replace it."
    assert (vault_path / "Memory/feedback_diffs.md").read_bytes() == was


def test_save_memory_again_in_a_folder_that_is_a_link(server, vault_path):
    (vault_path / "Notes").mkdir()
    try:
        (vault_path / "Memory").symlink_to(vault_path / "Notes", target_is_directory=True)
    except OSError:  # platform: Windows without developer mode
        pytest.skip("this account may not create symlinks")
    server.save_memory(**ANEW)
    (vault_path / "Notes/MEMORY.md").unlink()
    assert server.save_memory(**ANEW).startswith("Written: Memory/feedback_diffs.md (it was there already); indexed in")
    assert "(feedback_diffs.md)" in (vault_path / "Notes/MEMORY.md").read_text(encoding="utf-8")


def test_save_memory_names_the_memory_when_the_index_is_no_text(server, vault_path):
    index = vault_path / "Memory/MEMORY.md"
    index.parent.mkdir()
    index.write_bytes(b"- caf\xe9\n")
    result = server.save_memory(**ANEW)
    assert result.startswith("Written: Memory/feedback_diffs.md; not indexed: Memory/MEMORY.md: ")
    assert index.read_bytes() == b"- caf\xe9\n"


def test_save_memory_says_that_the_line_was_not_committed(server, monkeypatch):
    monkeypatch.setattr(server, "_config", dataclasses.replace(server._config, auto_commit=True))
    monkeypatch.setattr(server, "commit_write", lambda vault, rel, action, **_: "auto-commit skipped: git add failed" if rel.endswith("MEMORY.md") else None)
    assert server.save_memory(**ANEW) == "Written: Memory/feedback_diffs.md; indexed in Memory/MEMORY.md (auto-commit skipped: git add failed)"


@pytest.mark.parametrize("left", ["Memory/feedback_diffs.md", "Memory/MEMORY.md"], ids=["the memory", "the line"])
def test_save_memory_again_commits_what_the_first_call_left_uncommitted(reload_server, vault_path, left):
    """As after a kill before git. A third call has nothing to commit, and no word of it."""
    _init_repo(vault_path)
    server = reload_server(ERUDITION_AUTO_COMMIT="true")
    with pytest.MonkeyPatch.context() as patch:
        was = server.commit_write
        patch.setattr(server, "commit_write", lambda vault, rel, *args, **more: None if rel == left else was(vault, rel, *args, **more))
        server.save_memory(**ANEW)
    assert _uncommitted(vault_path) == f"?? {left}\n"
    for _ in range(2):
        assert server.save_memory(**ANEW) == "Written: Memory/feedback_diffs.md (it was there already); indexed in Memory/MEMORY.md"
        assert _uncommitted(vault_path) == ""


def test_save_memory_again_names_what_it_cant_commit(reload_server, vault_path):
    _init_repo(vault_path)
    reload_server().save_memory(**ANEW)
    server = reload_server(ERUDITION_AUTO_COMMIT="true")
    (vault_path / ".git/MERGE_HEAD").write_text("0" * 40 + "\n", encoding="utf-8")
    said = server.save_memory(**ANEW)
    memory, index = said.split("; indexed in ")
    assert memory.startswith("Written: Memory/feedback_diffs.md (it was there already) (auto-commit skipped: ")
    assert index.startswith("Memory/MEMORY.md (auto-commit skipped: ")


def test_save_memory_again_says_that_git_ignores_it(reload_server, vault_path):
    """As the first call did, which an agent that got no answer never heard."""
    _init_repo(vault_path)
    (vault_path / ".gitignore").write_text("Memory/\n", encoding="utf-8")
    server = reload_server(ERUDITION_AUTO_COMMIT="true")
    for _ in range(2):
        said = server.save_memory(**ANEW)
        assert said.startswith("Written: Memory/feedback_diffs.md") and said.count("(auto-commit skipped: ") == 2, said


def test_save_memory_names_the_memory_when_the_index_leads_out_of_the_vault(server, vault_path, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "MEMORY.md"
    outside.write_bytes(b"- mine\n")
    (vault_path / "Memory").mkdir()
    try:
        (vault_path / "Memory/MEMORY.md").symlink_to(outside)
    except OSError:  # platform: Windows without developer mode
        pytest.skip("this account may not create symlinks")
    said = server.save_memory(**ANEW)
    assert said.startswith("Written: Memory/feedback_diffs.md; not indexed: Memory/MEMORY.md: Path escapes vault")
    assert outside.read_bytes() == b"- mine\n"


def test_a_damaged_search_index_makes_no_tool_say_that_it_failed_after_the_write(server, vault_path):
    """Or the agent appends the same words once more."""
    server.write_note("Oven.md", "Hot.\n")
    (vault_path / ".erudition/search.db").write_bytes(b"not a database, " * 200)
    said = server.append_to_note("Oven.md", "Cold.")
    assert "search index update skipped: " in said and not said.startswith("Error")
    assert (vault_path / "Oven.md").read_text(encoding="utf-8").count("Cold.") == 1


def test_save_memory_says_that_the_vault_went_before_the_line(server, vault_path, monkeypatch):
    """Not that the line isn't there: who knows where the vault is now?"""
    _elsewhere = vault_path.with_name("elsewhere")
    add = server._append_index_entry

    def goes(*args):
        vault_path.rename(_elsewhere)
        return add(*args)

    monkeypatch.setattr(server, "_append_index_entry", goes)
    said = server.save_memory(**ANEW)
    assert said.startswith("This call wasn't finished, and what it wrote is in the vault, wherever that is now: the vault isn't at its place.")
    assert not vault_path.exists() and (_elsewhere / "Memory/feedback_diffs.md").is_file()


def _memory_interface(vault_path, memory="", tier=True):
    tiers = "[tiers.memory]\nideal = 2\ncaution = 3\naction = 4\n" if tier else ""
    _with_interface(vault_path, body=f"[memory]\n{memory}\n{tiers}")


TAGGED = "Prefers small diffs (stated 2026-12-05)."


def test_save_memory_without_interface_adds_updated(server):
    server.save_memory("feedback", "Plain", "d", "No tag here.")
    note = server.read_note("Memory/feedback_plain.md")
    assert f"updated: {_today()}\n" in note
    assert "sessions:" not in note


def test_save_memory_requires_sessions(server, vault_path):
    _memory_interface(vault_path)
    result = server.save_memory("feedback", "Diffs", "d", TAGGED)
    assert result.startswith("Not saved:") and "sessions" in result
    assert server.save_memory("feedback", "Diffs", "d", TAGGED, sessions="   ").startswith("Not saved:")
    assert "Note not found" in server.read_note("Memory/feedback_diffs.md")


def test_save_memory_requires_a_provenance_tag(server, vault_path):
    _memory_interface(vault_path)
    result = server.save_memory("feedback", "Diffs", "d", "Prefers small diffs.", sessions="2026-12-05")
    assert result.startswith("Not saved:") and "(stated YYYY-MM-DD)" in result
    assert "Note not found" in server.read_note("Memory/feedback_diffs.md")


def test_save_memory_with_both_writes_sessions_and_updated(server, vault_path):
    _memory_interface(vault_path)
    result = server.save_memory("feedback", "Diffs", "d", TAGGED, sessions="2026-12-05")
    assert result.startswith("Written:") and "⚠" not in result
    note = server.read_note("Memory/feedback_diffs.md")
    assert note.startswith(
        "---\nname: diffs\ndescription: d\nmetadata:\n  type: feedback\n"
        f"sessions: 2026-12-05\nupdated: {_today()}\n---\n\n"
    )


def test_save_memory_requirements_off(server, vault_path):
    _memory_interface(vault_path, memory="require_sessions = false\nrequire_provenance = false")
    result = server.save_memory("feedback", "Diffs", "d", "Untagged.")
    assert result.startswith("Written:")
    assert "sessions:" not in server.read_note("Memory/feedback_diffs.md")


@pytest.mark.parametrize("kb, label", [(3.5, "caution"), (4.5, "action")])
def test_save_memory_over_the_tier_writes_and_warns(server, vault_path, kb, label):
    _memory_interface(vault_path)
    body = TAGGED + "\n" + "x" * int(kb * 1024)
    result = server.save_memory("feedback", "Big", "d", body, sessions="s1")
    assert result.startswith("Written:")
    assert f"KB past {label} (" in result


def test_save_memory_dry_run_previews_the_frontmatter(server, vault_path):
    _memory_interface(vault_path)
    result = server.save_memory("feedback", "Diffs", "d", TAGGED, sessions="s1", dry_run=True)
    assert result.startswith("Dry run")
    assert "sessions: s1" in result and f"updated: {_today()}" in result
    assert "Note not found" in server.read_note("Memory/feedback_diffs.md")


def test_save_memory_broken_interface_writes_with_a_warning(server, vault_path):
    _with_interface(vault_path, body="[memory\n")
    result = server.save_memory("feedback", "Diffs", "d", "Untagged.")
    assert result.startswith("Written:") and "(memory checks off)" in result


# ---------------------------------------------------------------------------
# sync_memory
# ---------------------------------------------------------------------------


def test_sync_memory_unconfigured_mirrors_into_the_project_slug_folder(
    reload_server, vault_path
):
    from erudition.memory_sync import claude_project_slug

    server = reload_server()  # no ERUDITION_LOCAL_MEMORY_DIR
    (vault_path / "Memory").mkdir()
    (vault_path / "Memory" / "note.md").write_text("hi", encoding="utf-8")

    result = server.sync_memory()

    home = vault_path.parent / f"{vault_path.name}-home"
    target = home / ".claude" / "projects" / claude_project_slug(vault_path.resolve()) / "memory"
    assert "Synced 1 memory file(s)" in result
    assert (target / "note.md").read_text(encoding="utf-8") == "hi"


def test_sync_memory_copies_files_to_local_dir(reload_server, vault_path, tmp_path):
    local_mem = tmp_path / "local-mem"
    server = reload_server(ERUDITION_LOCAL_MEMORY_DIR=str(local_mem))

    server.save_memory("user", "Test memory", "desc", "body content")
    result = server.sync_memory()

    assert "Synced 2 memory file(s)" in result  # the memory note + MEMORY.md
    synced = sorted(p.name for p in local_mem.glob("*.md"))
    assert synced == ["MEMORY.md", "user_test-memory.md"]
    assert "body content" in (local_mem / "user_test-memory.md").read_text(encoding="utf-8")


def test_sync_memory_refuses_when_the_memory_folder_is_missing(reload_server, tmp_path):
    local_mem = tmp_path / "local-mem"
    local_mem.mkdir()
    (local_mem / "keep.md").write_text("still here", encoding="utf-8")
    server = reload_server(ERUDITION_LOCAL_MEMORY_DIR=str(local_mem))

    assert "sync refused" in server.sync_memory()
    assert (local_mem / "keep.md").exists()


def test_sync_memory_reports_when_memory_folder_is_empty(reload_server, vault_path, tmp_path):
    (vault_path / "Memory").mkdir()
    local_mem = tmp_path / "local-mem"
    server = reload_server(ERUDITION_LOCAL_MEMORY_DIR=str(local_mem))
    assert "nothing to sync" in server.sync_memory()


def test_sync_memory_recurses_into_subfolders(reload_server, vault_path, tmp_path):
    local_mem = tmp_path / "local-mem"
    server = reload_server(ERUDITION_LOCAL_MEMORY_DIR=str(local_mem))

    subfolder = vault_path / "Memory" / "Orion"
    subfolder.mkdir(parents=True)
    (subfolder / "note.md").write_text("orion note", encoding="utf-8")

    result = server.sync_memory()

    assert "Synced 1 memory file(s)" in result
    synced_note = local_mem / "Orion" / "note.md"
    assert synced_note.exists()
    assert synced_note.read_text(encoding="utf-8") == "orion note"


def test_sync_memory_removes_orphaned_local_files(reload_server, vault_path, tmp_path):
    local_mem = tmp_path / "local-mem"
    server = reload_server(ERUDITION_LOCAL_MEMORY_DIR=str(local_mem))

    (vault_path / "Memory").mkdir()
    (vault_path / "Memory" / "keep.md").write_text("keep me", encoding="utf-8")

    (vault_path / "Memory" / "Orion").mkdir()
    for stale in (vault_path / "Memory" / "stale.md", vault_path / "Memory" / "Orion" / "stale2.md"):
        stale.write_text("stale", encoding="utf-8")
    server.sync_memory()
    (local_mem / "own.md").write_text("the agent's own", encoding="utf-8")
    for stale in (vault_path / "Memory" / "stale.md", vault_path / "Memory" / "Orion" / "stale2.md"):
        stale.unlink()

    assert "Deleted 2" in server.sync_memory()

    assert (local_mem / "own.md").exists()
    assert not (local_mem / "stale.md").exists()
    assert not (local_mem / "Orion" / "stale2.md").exists()
    assert (local_mem / "keep.md").exists()


def test_sync_memory_leaves_non_markdown_files_alone(reload_server, vault_path, tmp_path):
    local_mem = tmp_path / "local-mem"
    server = reload_server(ERUDITION_LOCAL_MEMORY_DIR=str(local_mem))

    (vault_path / "Memory").mkdir()
    (vault_path / "Memory" / "keep.md").write_text("keep me", encoding="utf-8")

    local_mem.mkdir(parents=True)
    (local_mem / "notes.txt").write_text("unrelated", encoding="utf-8")

    server.sync_memory()

    assert (local_mem / "notes.txt").exists()


# ---------------------------------------------------------------------------
# auto_commit toggle (Phase 1's write-safety mechanism, reused across tools)
# ---------------------------------------------------------------------------


def _init_repo(path):
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True)


def _uncommitted(vault):
    return subprocess.run(["git", "status", "--porcelain", "-uall", "--", "Memory"], cwd=vault, capture_output=True, text=True, check=True).stdout


@pytest.mark.parametrize(
    ("write", "message"),
    [
        (lambda s: s.write_note("idea.md", "# Idea\n"), "erudition: write idea.md"),
        (lambda s: s.save_memory("user", "Fact", "d", "Body."), "erudition: update index Memory/MEMORY.md"),
    ],
    ids=["write_note", "save_memory-index"],
)
def test_write_note_auto_commit_produces_a_tagged_commit(reload_server, vault_path, write, message):
    _init_repo(vault_path)
    server = reload_server(ERUDITION_AUTO_COMMIT="true")

    write(server)

    log = subprocess.run(
        ["git", "log", "--oneline", "-1"], cwd=vault_path, capture_output=True, text=True
    ).stdout
    assert message in log


def test_str_replace_in_note_auto_commit_produces_a_tagged_commit(reload_server, vault_path):
    _init_repo(vault_path)
    server = reload_server(ERUDITION_AUTO_COMMIT="true")
    server.write_note("idea.md", "line1\nline2\n")

    server.str_replace_in_note("idea.md", "line2", "CHANGED")

    log = subprocess.run(
        ["git", "log", "--oneline", "-1"], cwd=vault_path, capture_output=True, text=True
    ).stdout
    assert "erudition: edit idea.md" in log


def test_a_failed_auto_commit_tells_the_owner_what_git_said(reload_server, vault_path):
    """A work account hears that it failed and no more (test_canary_v6.py)."""
    _init_repo(vault_path)
    server = reload_server(ERUDITION_AUTO_COMMIT="true")
    server.write_note("idea.md", "same\n")
    (vault_path / "other.md").write_text("new\n", encoding="utf-8")

    said = server.write_note("idea.md", "same\n", overwrite=True)

    assert said.startswith("Written: idea.md (auto-commit skipped: git commit failed (") and "other.md" in said


def test_an_account_that_isnt_known_any_more_after_its_write_hears_none_of_gits_words(reload_server, vault_path, monkeypatch):
    _init_repo(vault_path)
    server = reload_server(ERUDITION_AUTO_COMMIT="true")
    server.write_note("idea.md", "same\n")
    (vault_path / "other.md").write_text("new\n", encoding="utf-8")

    def gone():
        raise server._Refused("the access table can't be read")

    monkeypatch.setattr(server, "_view", gone)

    assert server._after_write("idea.md", "edit") == " (auto-commit skipped: git commit failed)"


def test_auto_commit_off_by_default_makes_no_commit(reload_server, vault_path):
    _init_repo(vault_path)
    server = reload_server()  # no ERUDITION_AUTO_COMMIT

    server.write_note("idea.md", "# Idea\n")

    log = subprocess.run(
        ["git", "log", "--oneline"], cwd=vault_path, capture_output=True, text=True
    ).stdout
    assert log.strip() == ""  # initial repo has no commits, and write_note added none


# ---------------------------------------------------------------------------
# search_notes: the archive (v2 ticket 02)
# ---------------------------------------------------------------------------


def _with_interface(vault_path, body='[folders]\narchive = "04-Archive"\n'):
    (vault_path / "System").mkdir(exist_ok=True)
    (vault_path / "System" / "machines.toml").write_text(
        '[notes]\ninterface = "System/note-interface.toml"\n', encoding="utf-8"
    )
    (vault_path / "System" / "note-interface.toml").write_text(body, encoding="utf-8")


def _archive_vault(server, vault_path):
    _with_interface(vault_path)
    server.write_note("04-Archive/Old/old.md", "the zanzibar plan")
    server.write_note("01-Projects/Live/Live.md", "nothing to see")


def _force_linear_scan(server, monkeypatch):
    def unavailable(*args, **kwargs):
        raise server.SearchIndexUnavailable("no fts5")

    monkeypatch.setattr(server.search_index, "search", unavailable)


@pytest.mark.parametrize("linear", [False, True], ids=["index", "linear-scan"])
def test_search_notes_skips_the_archive_by_default(server, vault_path, monkeypatch, linear):
    _archive_vault(server, vault_path)
    if linear:
        _force_linear_scan(server, monkeypatch)

    assert "No matches" in server.search_notes("zanzibar")
    assert "04-Archive/Old/old.md" in server.search_notes("zanzibar", include_archive=True)
    assert "04-Archive/Old/old.md" in server.search_notes("zanzibar", folder="04-Archive")
    assert "04-Archive/Old/old.md" in server.search_notes("zanzibar", folder="04-Archive/Old")


@pytest.mark.parametrize("archive", ["04-Archive", "04-Archive/"])
def test_search_notes_archive_prefix_does_not_hide_lookalike_folders(server, vault_path, archive):
    _archive_vault(server, vault_path)
    _with_interface(vault_path, body=f'[folders]\narchive = "{archive}"\n')
    server.write_note("04-Archive-notes/x.md", "zanzibar again")

    result = server.search_notes("zanzibar")
    assert "04-Archive-notes/x.md" in result
    assert "04-Archive/Old" not in result


@pytest.mark.parametrize("linear", [False, True], ids=["index", "linear-scan"])
def test_search_notes_without_interface_returns_archived_hits(server, vault_path, monkeypatch, linear):
    server.write_note("04-Archive/Old/old.md", "the zanzibar plan")
    if linear:
        _force_linear_scan(server, monkeypatch)

    assert "04-Archive/Old/old.md" in server.search_notes("zanzibar")


def test_search_notes_with_a_broken_interface_does_not_filter(server, vault_path):
    _with_interface(vault_path, body="[folders\n")
    server.write_note("04-Archive/Old/old.md", "the zanzibar plan")

    assert "04-Archive/Old/old.md" in server.search_notes("zanzibar")


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
def test_edits_keep_the_notes_line_endings(server, vault_path, newline):
    note = vault_path / "03-Resources" / "Endings.md"
    note.parent.mkdir(parents=True)
    note.write_bytes(newline.join([b"# Endings", b"", b"one", b"two", b""]))

    server.str_replace_in_note("03-Resources/Endings.md", "one", "uno")
    server.append_to_note("03-Resources/Endings.md", "three")

    raw = note.read_bytes()
    assert b"uno" in raw and b"three" in raw
    lf_only = raw.replace(b"\r\n", b"")
    if newline == b"\n":
        assert b"\r" not in raw, raw
    else:
        assert b"\n" not in lf_only and b"\r" not in lf_only, raw


def test_the_memory_index_keeps_its_line_endings(server, vault_path):
    index = vault_path / "Memory" / "MEMORY.md"
    index.parent.mkdir(parents=True)
    index.write_bytes(b"- [Old](old.md): kept\n")

    result = server.save_memory("user", "New fact", "a new fact", "Body.")

    assert "indexed in" in result, result
    raw = index.read_bytes()
    assert b"New fact" in raw and b"\r" not in raw, raw


# ---------------------------------------------------------------------------
# A vault that isn't at its place
# ---------------------------------------------------------------------------


@pytest.fixture
def vault_path(tmp_path):
    """A folder of its own, so that a test can move it."""
    vault = tmp_path / "my-vault"
    vault.mkdir()
    return vault


CALLS = {
    "read_note": ("Oven.md",), "list_notes": (), "search_notes": ("oven",), "rebuild_search_index": (),
    "write_note": ("Beds.md", "3 m"), "append_to_note": ("Oven.md", "hot"), "str_replace_in_note": ("Oven.md", "warm", "hot"),
    "append_log_line": ("Oven", "greased the tins"), "list_pending": (), "resolve_pending": ("x", "approve"), "recent_log": (),
    "scope_info": (), "list_memory_types": (), "save_memory": ("user", "Bread", "likes rye", "Rye."), "sync_memory": (),
}


def test_every_tool_has_a_call_here(server):
    assert set(CALLS) == {tool.name for tool in asyncio.run(server.mcp.list_tools())}


@pytest.mark.parametrize("tool", CALLS)
def test_a_tool_says_that_the_vault_was_moved_and_makes_none(server, vault_path, tool):
    """0.26.0 made the folder again and said "Written". Back at its place, the vault is used as before."""
    (vault_path / "Oven.md").write_text("warm\n", encoding="utf-8")
    elsewhere = vault_path.with_name("elsewhere")
    vault_path.rename(elsewhere)
    said = getattr(server, tool)(*CALLS[tool])
    assert said.startswith("Nothing was read or written: the vault isn't at its place.") and str(vault_path) not in said
    assert not vault_path.exists() and [p.name for p in elsewhere.iterdir()] == ["Oven.md"]
    elsewhere.rename(vault_path)
    assert "warm" in server.read_note("Oven.md")


SIGNS = {"a manifest": "System/machines.toml", "git": ".git/HEAD", "git that lies elsewhere": ".git"}


@pytest.mark.parametrize("left", ["", ".obsidian/workspace.json", "Oven.md"], ids=["an empty folder", "obsidian's", "a note"])
@pytest.mark.parametrize("sign", SIGNS)
def test_a_tool_writes_into_no_folder_that_stands_at_a_moved_vaults_place(reload_server, vault_path, left, sign):
    """A program that knew the old path made one, or a disk isn't connected and the folder that it hangs in is empty."""
    def write(name: str) -> None:
        (vault_path / name).parent.mkdir(parents=True, exist_ok=True)
        (vault_path / name).write_text("", encoding="utf-8")

    write(SIGNS[sign])
    server, elsewhere = reload_server(), vault_path.with_name("elsewhere")
    vault_path.rename(elsewhere)
    vault_path.mkdir()
    if left:
        write(left)
    there = sorted(vault_path.rglob("*"))
    for tool, args in CALLS.items():
        assert getattr(server, tool)(*args).startswith("Nothing was read or written: the vault isn't at its place."), tool
    assert sorted(vault_path.rglob("*")) == there
    vault_path.rename(vault_path.with_name("stray"))
    elsewhere.rename(vault_path)
    assert server.write_note("Beds.md", "3 m").startswith("Written")


def test_a_vault_is_known_by_the_manifest_that_the_config_names(reload_server, vault_path):
    config = vault_path.parent / f"{vault_path.name}-home/.config/erudition/erudition.toml"
    config.parent.mkdir(parents=True)
    config.write_text('manifest_path = "machines.toml"\n', encoding="utf-8")
    (vault_path / "machines.toml").write_text("", encoding="utf-8")
    server = reload_server()
    vault_path.rename(vault_path.with_name("elsewhere"))
    vault_path.mkdir()
    assert server.write_note("Beds.md", "3 m").startswith("Nothing was read or written")


def test_a_vault_that_was_made_anew_or_lost_its_manifest_is_at_its_place(reload_server, vault_path):
    """A copy in place of the folder is the vault, one from a backup without git too, and so is the folder itself,
    whatever a person deletes there."""
    manifest = vault_path / "System/machines.toml"
    manifest.parent.mkdir()
    manifest.write_text("", encoding="utf-8")
    (vault_path / ".git").mkdir()
    server = reload_server()
    shutil.copytree(vault_path, vault_path.with_name("clone"), ignore=shutil.ignore_patterns(".git"))
    vault_path.rename(vault_path.with_name("old"))
    vault_path.with_name("clone").rename(vault_path)
    assert server.write_note("Beds.md", "3 m").startswith("Written")
    server = reload_server()
    manifest.unlink()
    assert server.write_note("Oven.md", "warm").startswith("Written")


def test_a_vault_with_nothing_to_know_it_by_is_any_folder_at_its_place(server, vault_path):
    """It has neither a manifest nor git: a person may have put another one there."""
    vault_path.rename(vault_path.with_name("old"))
    vault_path.mkdir()
    assert server.write_note("Beds.md", "3 m").startswith("Written")


@pytest.mark.parametrize("stands", ["nothing", "another folder"])
def test_a_tool_whose_vault_goes_meanwhile_says_that_it_wasnt_finished(reload_server, vault_path, monkeypatch, stands):
    (vault_path / ".git").mkdir()
    server, elsewhere, was = reload_server(), vault_path.with_name("elsewhere"), os.replace

    def goes(*args, **kwargs):
        if not elsewhere.exists():
            vault_path.rename(elsewhere)
            if stands == "another folder":
                vault_path.mkdir()
        return was(*args, **kwargs)

    monkeypatch.setattr(os, "replace", goes)
    said = server.write_note("Beds.md", "3 m")
    assert said.startswith("This call wasn't finished, and what it wrote is in the vault, wherever that is now: the vault isn't at its place.")
    assert not (vault_path / "Beds.md").exists() and not (elsewhere / "Beds.md").exists()
