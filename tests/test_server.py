"""Integration-style tests for erudition/server.py's tools, run against a
throwaway temp vault via the `server` / `reload_server` fixtures.
"""

import contextlib
import datetime
import os
import subprocess
import sys

import pytest


def _today() -> str:
    return datetime.date.today().isoformat()


# ---------------------------------------------------------------------------
# Path resolution / traversal guard
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", [lambda vault: "../outside.md", lambda vault: str(vault.parent / "outside.md")],
                         ids=["relative", "absolute"])
def test_resolve_rejects_paths_that_escape_the_vault(server, vault_path, path):
    with pytest.raises(ValueError, match="escapes vault"):
        server._resolve(path(vault_path))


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


def test_read_note_rejects_non_markdown(server, vault_path):
    (vault_path / "data.txt").write_text("x", encoding="utf-8")
    assert "Not a markdown file" in server.read_note("data.txt")


def test_list_notes_excludes_obsidian_internals(server, vault_path):
    (vault_path / ".obsidian").mkdir()
    (vault_path / ".obsidian" / "config.md").write_text("x", encoding="utf-8")
    (vault_path / "real.md").write_text("x", encoding="utf-8")
    assert server.list_notes() == "real.md"


@pytest.mark.parametrize("content, query, expected", [
    ("# Title\nSomething about widgets.\n", "widgets", ("Found 1 note(s)", "notes.md")),
    ("# Title\nNothing relevant.\n", "zzz", ("No matches found for: zzz",)),
    ("talking about widgetry today\n", "widget*", ("Found 1 note(s)", "notes.md")),
], ids=["match", "no-match", "fts-prefix"])
def test_search_notes_finds_a_matching_line(server, content, query, expected):
    server.write_note("notes.md", content)
    result = server.search_notes(query)
    assert all(part in result for part in expected), result


@pytest.mark.parametrize("linear", [False, True], ids=["index", "linear-scan"])
def test_search_notes_appends_hint_once_threshold_crossed(server, monkeypatch, linear):
    server.write_note("notes.md", "widgets\n")
    if linear:
        _force_linear_scan(server, monkeypatch)
    monkeypatch.setattr(server, "_SLOW_SEARCH_THRESHOLD_SECONDS", -1)
    result = server.search_notes("widgets")
    assert "Took" in result and "across 1 note(s)" in result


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


@pytest.mark.parametrize("dry_run", [False, True])
def test_write_note_refuses_to_overwrite_by_default(server, dry_run):
    server.write_note("idea.md", "v1")
    result = server.write_note("idea.md", "v2", dry_run=dry_run)
    assert "already exists" in result
    assert server.read_note("idea.md") == "v1"  # unchanged


@pytest.mark.parametrize("old, new, diff", [("v1", "v2", ()), ("line1\nline2\n", "line1\nCHANGED\n", ("-line2", "+CHANGED"))])
def test_write_note_overwrites_when_told_to(server, old, new, diff):
    server.write_note("idea.md", old)
    result = server.write_note("idea.md", new, overwrite=True)
    assert result.startswith("Written: idea.md")
    assert all(line in result for line in diff)
    assert server.read_note("idea.md") == new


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


@pytest.mark.parametrize("tool, content, expected", [
    ("write_note", "- [x] Done thing\n", "- [x] Done thing ✅ {today}\n"),
    ("write_note", "- [ ] Not done yet\n", "- [ ] Not done yet\n"),
    ("write_note", "- [x] Done thing ✅ 2020-01-01\n", "- [x] Done thing ✅ 2020-01-01\n"),
    ("append_to_note", "- [x] Freshly checked", "- [x] Freshly checked ✅ {today}"),
], ids=["checked", "unchecked", "already-stamped", "append"])
def test_write_note_stamps_a_new_checked_task(server, tool, content, expected):
    getattr(server, tool)("todo.md", content)
    assert server.read_note("todo.md") == expected.format(today=_today())


@pytest.mark.parametrize("old, new, lines", [
    # A legacy checked box that predates this feature (written directly, bypassing write_note's stamping):
    # an unrelated later edit to the same file must not retroactively back-date it to today.
    ("- [x] Old completed item\nline2\n", "- [x] Old completed item\nline2 changed\n",
     ["- [x] Old completed item", "line2 changed"]),
    ("- [x] Already done\n- [ ] Still pending\n", "- [x] Already done\n- [x] Still pending\n",
     ["- [x] Already done", "- [x] Still pending ✅ {today}"]),
], ids=["no-backdate", "only-the-changed-line"])
def test_write_note_overwrite_only_stamps_the_line_that_actually_changed(server, vault_path, old, new, lines):
    (vault_path / "todo.md").write_text(old, encoding="utf-8")
    server.write_note("todo.md", new, overwrite=True)
    assert server.read_note("todo.md").split("\n")[:2] == [line.format(today=_today()) for line in lines]


def test_write_note_dry_run_previews_the_stamp_without_writing(server):
    result = server.write_note("todo.md", "- [x] Done thing\n", dry_run=True)
    assert f"✅ {_today()}" in result
    assert server.list_notes() == "No notes found."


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


@pytest.mark.parametrize("content, expected, diff", [
    ("line1\nline2\nline3\n", "line1\nCHANGED\nline3\n", ()),
    ("line1\nline2\n", "line1\nCHANGED\n", ("-line2", "+CHANGED")),
])
def test_str_replace_in_note_replaces_the_unique_match(server, content, expected, diff):
    server.write_note("idea.md", content)
    result = server.str_replace_in_note("idea.md", "line2", "CHANGED")
    assert result.startswith("Written: idea.md")
    assert all(line in result for line in diff)
    assert server.read_note("idea.md") == expected


@pytest.mark.parametrize("content, old, dry_run, expected", [
    ("line1\nline2\n", "nonexistent", False, ("No match found",)),
    ("dup\ndup\n", "dup", False, ("Ambiguous", "2 matches")),
    ("dup\ndup\n", "dup", True, ("Ambiguous",)),
], ids=["no-match", "ambiguous", "ambiguous-dry-run"])
def test_str_replace_in_note_refuses_when_no_match(server, content, old, dry_run, expected):
    server.write_note("idea.md", content)
    result = server.str_replace_in_note("idea.md", old, "X", dry_run=dry_run)
    assert all(part in result for part in expected), result
    assert server.read_note("idea.md") == content  # unchanged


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


def test_str_replace_in_note_stamps_a_newly_checked_task(server):
    server.write_note("todo.md", "- [ ] Not done\n")
    server.str_replace_in_note("todo.md", "- [ ] Not done", "- [x] Not done")
    assert server.read_note("todo.md") == f"- [x] Not done ✅ {_today()}\n"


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

    (local_mem / "Orion").mkdir(parents=True)
    (local_mem / "stale.md").write_text("stale", encoding="utf-8")
    (local_mem / "Orion" / "stale2.md").write_text("stale2", encoding="utf-8")

    server.sync_memory()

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


@pytest.mark.parametrize(
    ("write", "message"),
    [
        (lambda s: s.write_note("idea.md", "# Idea\n"), "erudition: write idea.md"),
        (lambda s: s.save_memory("user", "Fact", "d", "Body."), "erudition: update index Memory/MEMORY.md"),
        (lambda s: (s.write_note("idea.md", "line1\nline2\n"), s.str_replace_in_note("idea.md", "line2", "CHANGED")),
         "erudition: edit idea.md"),
    ],
    ids=["write_note", "save_memory-index", "str_replace_in_note"],
)
def test_write_note_auto_commit_produces_a_tagged_commit(reload_server, vault_path, write, message):
    _init_repo(vault_path)
    server = reload_server(ERUDITION_AUTO_COMMIT="true")

    write(server)

    log = subprocess.run(
        ["git", "log", "--oneline", "-1"], cwd=vault_path, capture_output=True, text=True
    ).stdout
    assert message in log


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
