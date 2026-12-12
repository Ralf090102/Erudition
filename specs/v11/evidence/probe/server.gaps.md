# Probe gaps: server group (erudition/server.py, erudition/search_index.py)

Branch `v11/gaps-server`, based on 4936cc1 (erudition/ identical to 440a32d, the probe's line numbers).
Triage: `server.triage.md`. Bite proof for each pinned row: the statement (or the whole `if`) replaced by `pass`
with line numbers kept, the named test run with `-x`, file restored
(script: the probe's mutation, one row at a time). Every bite run failed the test; the passing run is the
unmutated code.

## Rows

### erudition/server.py

| lines | verdict | final state | bite run (mutated) |
|---|---|---|---|
| 88 | dead (keep) | left: the assert is the `AccessTable` narrowing `AccountView(...)` needs; mypy fails without it | n/a |
| 102 | gap-high | pinned by test_server_scope.py::test_memory_tools_refuse (refusal log holds one `memory` entry per tool, surface = tool name) | 1 failed |
| 108 | dead | deleted (the `finally: _SURFACE.reset(token)` and the token); every read of `_SURFACE` happens inside a wrapper that sets it first | n/a, suite green |
| 156-157 | equivalent-ish | left: pinned by the subprocess snapshot `list_notes_missing.txt` (test_personal_snapshot, canary snapshot) | n/a |
| 188 | gap-low | pinned by test_server.py::test_search_notes_archive_prefix_does_not_hide_lookalike_folders, new case `archive = "04-Archive/"` | 1 failed, 1 passed |
| 201-202 | gap-low | pinned by test_server.py::test_write_note_dry_run_overwrite_shows_diff_and_writes_nothing (identical dry run `== "...\n\n(no changes)"`) | 1 failed |
| 212-213 | gap-low | pinned by the same test (60-line rewrite ends `... diff truncated (73 more line(s))`) | 1 failed |
| 294 | caught (timeout) | nothing to do | n/a |
| 297-298 | gap-high | pinned by test_provenance.py::test_the_stamp_is_a_sorted_union_never_duplicated, new `scalar` case | 1 failed, 1 passed |
| 309-310 | gap-high | pinned by test_provenance.py::test_own_professional_zone_is_never_stamped (plain own-zone note reads back byte-identical) | 1 failed (309-310), 1 failed (310 alone) |
| 376-378 | equivalent-ish | left: pinned by the subprocess snapshot `write_note_dry.txt` | n/a |
| 407-408 | gap-low | pinned by test_server.py::test_save_memory_writes_note_and_index_entry (MEMORY.md seeded without a trailing newline keeps its first line) | 1 failed |
| 412-413 | gap-low | pinned by test_server.py::test_write_note_auto_commit_produces_a_tagged_commit, new `save_memory-index` case (last commit `erudition: update index Memory/MEMORY.md`) | 1 failed, 1 passed |
| 494 | gap-low | pinned by test_server.py::test_search_notes_written_note_is_immediately_searchable (`runs` finds `running` with the "no single line to highlight" line; mutated: NameError) | 1 failed |
| 509-510 | gap-low | pinned by test_server.py::test_search_notes_appends_hint_once_threshold_crossed, new `linear-scan` case | 1 failed, 1 passed (both 509-510 and 510) |
| 511-512 | gap-high | pinned by test_server_scope.py::test_search_finds_scope_hits (slow note says "across 6 note(s)", the scope's count) | 1 failed |
| 600-601 | gap-low | pinned by test_server.py::test_write_note_requires_md_extension (`append_to_note("../idea.txt", ...)` returns the .md error; mutated: ValueError) | 1 failed (600-601 and 601) |
| 779 | gap-high | pinned by test_server_scope.py::test_resolve_pending_personal_and_unknown_ids_refuse_alike (edits form refuses alike) | 1 failed |
| 806 | gap-low | pinned by test_server_scope.py::test_recent_log_personal_mode_sees_everything (`" Fitness "`) | 1 failed |
| 816-817 | gap-low | pinned by the same test (`"No Log lines in the last 14 day(s)."`) | 1 failed |
| 895 | gap-high | pinned by test_server.py::test_save_memory_requires_sessions (`sessions="   "` is "Not saved:") | 1 failed |

### erudition/search_index.py

| lines | verdict | final state | bite run (mutated) |
|---|---|---|---|
| 39 | dead | deleted: DDL on a fresh connection runs in autocommit (checked: `conn.in_transaction` is False after `open_index`, and a second connection sees both tables) | n/a, suite green |
| 81 | gap-low | pinned by test_search_index.py::test_update_file_makes_a_write_immediately_searchable (a fresh connection finds the row before any search) | 1 failed |
| 84 | dead (keep) | left: removing it makes mypy report `[return] Missing return statement` (tried) | n/a |
| 111 | gap-low | pinned by test_search_index.py::test_sync_index_drops_deleted_files (`notes_fts` empty too) | 1 failed |
| 115-116 | equivalent-ish | left: performance only (later searches reindex again); results unchanged | n/a |
| 125 | gap-low | pinned by test_search_index.py::test_rebuild_index_reindexes_everything (a note deleted before the rebuild is not found after it) | 1 failed |
| 127 | equivalent-ish | left: only matters when the rebuild reindexes nothing; the next search's sync drops the same rows | n/a |

Counts: 19 rows pinned (6 gap-high and 10 gap-low in server.py; 3 gap-low in search_index.py), 2 deleted (server 108,
search_index 39), 2 dead kept for mypy (server 88, search_index 84), 5 left (4 equivalent-ish, 1 caught by timeout). No real bugs
found: every pinned behaviour was judged correct as it stands.

## Tests

No new test functions. Extended: test_server_scope.py (test_memory_tools_refuse, test_search_finds_scope_hits,
test_resolve_pending_personal_and_unknown_ids_refuse_alike, test_recent_log_personal_mode_sees_everything),
test_provenance.py (test_own_professional_zone_is_never_stamped; test_the_stamp_is_a_sorted_union_never_duplicated
parametrized block/scalar), test_server.py (5 tests extended; test_search_notes_appends_hint_once_threshold_crossed
parametrized index/linear-scan, test_write_note_auto_commit_produces_a_tagged_commit parametrized write_note/
save_memory-index, test_search_notes_archive_prefix_does_not_hide_lookalike_folders parametrized by archive value),
test_search_index.py (3 tests extended). No existing assertion changed.

## Gates

- `uv run ruff check erudition tests`: All checks passed.
- `uv run mypy erudition`: no errors (only the pre-existing lint.py annotation-unchecked notes).
- `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check`: `oracle: identical`.
- `uv run python specs/v11/oracle.py strings`: output byte-identical to the same command with erudition/server.py and
  erudition/search_index.py at 4936cc1 (`431 gone or fewer, 339 new or more`, all from earlier v11 work); these changes
  remove no string.
- `uv run python specs/v11/measure.py --files` (code lines / tokens): server.py 556/4678 -> 554/4668,
  search_index.py 80/587 -> 79/582.
- Full suite (`env -u CLAUDE_CONFIG_DIR uv run pytest -q`, run once at the end): 1896 passed, 8 skipped, 1 deselected in 411.39s.
