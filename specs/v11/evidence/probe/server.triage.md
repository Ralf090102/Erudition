# Probe triage: server group (erudition/server.py, erudition/search_index.py)

Survivors from `server.survivors.tsv` and `search_index.survivors.tsv` (clean rerun). Line numbers refer to
4936cc1 (erudition/ identical to 440a32d). "Subprocess" means `tests/test_personal_snapshot.py` /
`tests/test_canary.py::test_personal_mode_matches_the_0_5_4_canary_snapshot`, which run
`scripts/make_snapshot.py` in a child process the probe's coverage could not see.

## erudition/server.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 88 | dead (keep) | `run_as` returns a non-None name only for `account.kind == "account"` (built only from an `AccessTable` lock, access.py:947-951) or after its own `isinstance(lock, AccessTable)` check (access.py:990). The assert never fires; it is the type narrowing `AccountView(name, lock, ...)` needs. | Keep: deleting it fails `mypy erudition`. |
| 102 | gap-high | A scoped session calling a memory tool still gets the refusal text, but nothing is written to the refusal log (`.erudition/access-refusals.jsonl`), so `erudition access show`/doctor never see it. `test_memory_tools_refuse` checks only the text. | test_server_scope.py::test_memory_tools_refuse: after the calls, `refusals.read(vault)` holds one `action == "memory"` entry per tool, surface = the tool's name. |
| 108 | dead | `_SURFACE` is read only by `_record` and `_log_session`, both reached only inside a `_fail_closed` wrapper, which sets it first (line 99); no wrapped tool calls another, and no module outside server.py reads it (cli.py only calls `server.mcp.run()`). A stale value is always overwritten before it is read. | Delete the reset: set the surface without the token/finally. |
| 156-157 | equivalent-ish | Deleting turns `list_notes("02-Nope")` into "No notes found." instead of "Folder not found: 02-Nope". Pinned by the subprocess snapshot `tests/fixtures/{personal,canary}_snapshot/list_notes_missing.txt`. | None (subprocess-pinned). |
| 188 | gap-low | The interface's `archive` is used as written (interface.py does not normalise folders); with `archive = "04-Archive/"` the strip is what makes `_under("04-Archive/Old/old.md", "04-Archive/")` true. Deleted: archived notes show up in default searches. | test_server.py::test_search_notes_archive_prefix_does_not_hide_lookalike_folders, parametrize archive as `"04-Archive"` and `"04-Archive/"`. |
| 201-202 | gap-low | Only reachable from a dry-run overwrite with identical content (the write path checks `old != new` first, line 388). Deleted: `"Dry run: would overwrite idea.md\n\n"` with nothing after instead of `(no changes)`. | test_server.py::test_write_note_dry_run_overwrite_shows_diff_and_writes_nothing: an identical dry run ends with `(no changes)`. |
| 212-213 | gap-low | Deleted: a diff past 50 lines is cut silently, without the "... diff truncated (N more line(s))" note. | Same test: a 60-line note overwritten dry-run shows `diff truncated (`. |
| 294 | caught (timeout) | `stop += 1` removed loops forever. | None. |
| 297-298 | gap-high | A scalar `touched_by: zeta` is dropped from the names; the next stamped write rewrites the key as `[tuncarp]`, losing `zeta` from the provenance record (audit data loss). Only the block-list form is tested. | test_provenance.py::test_the_stamp_is_a_sorted_union_never_duplicated, parametrize the starting key as block list and as scalar; both end `touched_by: [tuncarp, zeta]`. |
| 309-310 | gap-high | With no names to record and no key (a scoped account writing a frontmatter-less note in its own zone), deleting either line falls through to `end is None` and prepends `---\ntouched_by: []\n---\n` to the user's note. `test_writes_inside_notes_work` writes `# New\n` in the own zone but never reads it back. | test_provenance.py::test_own_professional_zone_is_never_stamped: a plain note written in the own zone reads back byte-identical. |
| 376-378 | equivalent-ish | Deleted: a dry run on a new note says "would overwrite" with a diff from empty. Pinned by the subprocess snapshot `write_note_dry.txt` ("Dry run: would create 00-Inbox/idea.md"). In-process `test_write_note_dry_run_on_new_note_writes_nothing` only checks "Dry run". | None (subprocess-pinned); optionally tighten the in-process assertion. |
| 407-408 | gap-low | A `MEMORY.md` that does not end in a newline gets the new entry glued onto its last line (`- [Old](old.md): kept- [New](...)`). | test_server.py::test_save_memory_writes_note_and_index_entry: seed MEMORY.md without a trailing newline; its first line stays `- [Old](old.md): kept`. |
| 412-413 | gap-low | With auto_commit on, the MEMORY.md index update is left uncommitted (git state). | test_server.py::test_write_note_auto_commit_produces_a_tagged_commit, parametrize with save_memory: last commit is `erudition: update index Memory/MEMORY.md`. |
| 494 | gap-low | `unlit` is only otherwise bound in the fallback branch (499); an FTS match with no line holding a literal term (porter stemming: "runs" matches "running") then raises NameError and the tool call errors. | test_server.py::test_search_notes_written_note_is_immediately_searchable: `search_notes("runs")` on "running" returns the note with "(matched by the search index; no single line to highlight)". |
| 509-510 | gap-low | Only the linear-scan fallback leaves `note_count` None; deleted, its slow-search note reads "across None note(s)". | test_server.py::test_search_notes_appends_hint_once_threshold_crossed, parametrize index/linear-scan; both say "across 1 note(s)". |
| 511-512 | gap-high | A scoped session's slow-search note would report the index's total note count (whole vault, personal notes included) instead of the notes it may read: a count leak across the access boundary. `no_slow_notice` keeps every scoped search under the threshold. | test_server_scope.py::test_search_finds_scope_hits: with the threshold at -1 the note says "across 6 note(s)" (the scope's count, as rebuild reports). |
| 600-601 | gap-low | `_write_vault_file` repeats the check (line 360) but only after `_resolve` (line 359). Deleted, `append_to_note("../x.txt", ...)` raises ValueError ("Path escapes vault") instead of returning "Error: path must end with .md"; any in-vault non-.md path gets the same message either way. | test_server.py::test_write_note_requires_md_extension: `append_to_note("../idea.txt", "x")` returns the .md error. |
| 779 | gap-high | A scoped `resolve_pending(edits={"home2222": ...})` for an id it may not touch: deleted, the edit is dropped silently and the result is "Nothing to resolve for account 'tuncarp'." instead of "Refused: id home2222 not found.", and no refusal is logged. | test_server_scope.py::test_resolve_pending_personal_and_unknown_ids_refuse_alike: the edits form gives the same refusal. |
| 806 | gap-low | Personal mode only (`project_named` strips for scoped): `recent_log(project=" Fitness ")` finds nothing, since `read_log_lines` casefolds but does not strip. | test_server_scope.py::test_recent_log_personal_mode_sees_everything: `" Fitness "` still finds "ran 5k". |
| 816-817 | gap-low | Deleted: no lines returns "" instead of "No Log lines in the last 14 day(s)." | Same test: `recent_log(project="Erudition") == "No Log lines in the last 14 day(s)."`. |
| 895 | gap-high | Wrong refusal: with `require_sessions`, `sessions="   "` passes the emptiness check unstripped and the memory is written with a blank `sessions:` line. | test_server.py::test_save_memory_requires_sessions: whitespace sessions is "Not saved:" too. |

Tally server.py: dead 2 (88 keep for mypy, 108 delete), gap-high 6 (102, 297-298, 309-310, 511-512, 779, 895),
gap-low 10 (188, 201-202, 212-213, 407-408, 412-413, 494, 509-510, 600-601, 806, 816-817), equivalent-ish 2
(156-157, 376-378, subprocess-pinned), caught 1 (294).

## erudition/search_index.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 39 | dead | Python's sqlite3 (legacy isolation, 3.6+) opens an implicit transaction only before INSERT/UPDATE/DELETE/REPLACE; the `CREATE ... IF NOT EXISTS` statements on a fresh connection run in autocommit, so `commit()` has nothing to commit. | Delete; a second connection still sees both tables (test_open_index_creates_the_db_file plus every search test opening a fresh connection). |
| 81 | gap-low | Without the commit, `closing(conn)` rolls the upsert back; a write through the tools is searchable only because the next `search()` re-syncs by mtime. That contradicts update_file's docstring and makes a just-written note unsearchable when that sync hits a lock (search swallows it). | test_search_index.py::test_update_file_makes_a_write_immediately_searchable: before searching, a fresh connection finds `new.md` in `notes_fts`. |
| 84 | dead (keep) | Falling off the end returns None too; kept because the function returns `str | None` with other explicit returns (mypy's missing-return check). | Keep unless mypy accepts its removal. |
| 111 | gap-low | A note deleted on disk keeps its FTS row while its `file_meta` row goes, so nothing ever cleans it: search keeps returning the deleted path (server shows it with the "matched by the search index" line). | test_search_index.py::test_sync_index_drops_deleted_files: `notes_fts` is empty too. |
| 115-116 | equivalent-ish | Same connection sees its own uncommitted rows, so results and counts are unchanged; the rollback on close makes every later search reindex externally changed notes again (performance only). | None. |
| 125 | gap-low | Rebuild clears `file_meta` first, so without clearing `notes_fts` a note deleted on disk before the rebuild keeps its FTS row with no `file_meta` row, and search returns it forever: the escape hatch can no longer recover. | test_search_index.py::test_rebuild_index_reindexes_everything: index c.md, delete it, rebuild, `search("gone")` is empty. |
| 127 | equivalent-ish | Matters only when the rebuild then reindexes nothing (sync commits otherwise, same transaction). The rolled-back rows are all still in `file_meta`, so the next search's sync drops them; only FTS rows with no `file_meta` row (a corrupted index in an empty vault) would survive. | None. |

Tally search_index.py: dead 2 (39 delete, 84 keep), gap-high 0, gap-low 3 (81, 111, 125), equivalent-ish 2 (115-116, 127).

gap-high list: server.py 102, 297-298, 309-310, 511-512, 779, 895.
