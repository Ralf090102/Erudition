# Unreached statements: server group

Branch `v11/unreached-server` from c779cc5. Modules: server, search_index, transcript, summarise, redact, lint, render.
Inputs: `unreached/<module>.tsv` (line numbers at 4936cc1; each row mapped to c779cc5 by its text, shown as `→ n`).

Re-measured at c779cc5 first: the full suite (stress, smoke, model-concurrency and the FTS5 test left out, as the probe
did) under `coverage run` with `[run] patch = subprocess`, `parallel = true`, `dynamic_context = test_function`,
coverage 7.10+, Python 3.11, macOS; then `coverage combine`. Rows a test now runs are marked **reached** with the
test the coverage context names (most were pinned by the gap branches merged after 4936cc1).

Bite runs: each pinned statement replaced by `pass` in `erudition/`, the named test run, the file restored. Every
listed mutant failed its test (`1 failed`; in a parametrized test the case that reaches the line failed, the other
passed) and the test passes on c779cc5.

## server.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 202 → 200 | reached | coverage at c779cc5 | `test_server.py::test_write_note_dry_run_overwrite_shows_diff_and_writes_nothing` |
| 213 → 211 | reached | coverage | same test |
| 264 → 262 | external | `_index_written` stat/read fails after a successful write (note removed in between); the write is still reported, without an index warning, instead of the tool raising | pinned: `test_write_note_surfaces_index_warning_but_still_succeeds` (extra assertion, `dailynote.read_text` raises OSError → `"Written: other.md"`); bite: 1 failed |
| 298 → 296 | reached | coverage | `test_provenance.py::test_the_stamp_is_a_sorted_union_never_duplicated` |
| 332 → 330 | gap-low | reachable when the written path and its normalised form resolve to different places, e.g. `a/c/../b.md` where `a/c` links inside the vault and `a/b.md` links outside: `normalise` collapses `..` lexically, `_resolve` follows the link. Left: needs two symlinks in a scoped fixture for a case no user is likely to build; the fallback only adds the account to `touched_by` | left |
| 408 → 406 | reached | coverage | `test_server.py::test_save_memory_writes_note_and_index_entry` |
| 413 → 411 | reached | coverage | `test_server.py::test_write_note_auto_commit_produces_a_tagged_commit` |
| 459 → 457 | gap-high | `_matching_lines` on an unreadable note (chmod 000) in the linear-scan fallback: the note is left out instead of the search raising | pinned: new `test_search_notes_leaves_out_a_note_it_cannot_read[linear-scan]`; bite: 1 failed |
| 512 → 510 | reached | coverage | `test_server_scope.py::test_search_finds_scope_hits` |
| 542 → 540 | external | sqlite3 built without FTS5; user-visible message | pinned: new `test_without_fts5_a_write_still_succeeds_and_rebuild_says_why` (`"Search index unavailable: no fts5"`); bite: 1 failed |
| 749 → 747 | gap-high | `resolve_pending` while another writer holds the vault lock: real held lock, no monkeypatch of the tool | pinned: new `test_single_lock.py::test_resolve_pending_under_a_held_lock_changes_nothing` (message and Daily unchanged); bite: 1 failed |
| 817 → 815 | reached | coverage | `test_server_scope.py::test_recent_log_personal_mode_sees_everything` |
| 929 → 927 | external | another writer takes the lock between the memory note write and the index append (faked by wrapping `logline.vault_lock`); user-visible message, index untouched | pinned: new `test_save_memory_keeps_the_note_when_the_index_cannot_be_updated[lock]`; bite: 1 failed |
| 931 → 929 | gap-high | `MEMORY.md` unreadable (chmod 000, real, no monkeypatch); user-visible message, note kept | pinned: same test `[unreadable]`; bite: 1 failed |

## search_index.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 41 → 40 | reached | the probe deselects this test (it replaces `sqlite3.connect`, which coverage needs); it runs in the suite. `conn.close()` on the fake is a no-op, so the close itself is run, not asserted | `test_search_index.py::test_open_index_raises_search_index_unavailable_without_fts5` |
| 42-44 → 41 | reached | same; `pytest.raises(SearchIndexUnavailable)` pins it | same test |
| 77 → 76 | external | `update_file` without FTS5: the write reports no index warning | pinned: `test_without_fts5_a_write_still_succeeds_and_rebuild_says_why` (`"Written: a.md"`); bite: 1 failed |
| 106 → 105 | gap-high | `sync_index` meets an unreadable note (chmod 000, real): skipped, search still answers | pinned: `test_search_notes_leaves_out_a_note_it_cannot_read[index]`; bite: 1 failed |

## transcript.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 110 → 109 | reached | coverage | `test_transcript.py::test_parse_tolerates_odd_records` |
| 122 → 121 | reached | coverage | same |
| 125 → 124 | reached | coverage | same |
| 140 → 139 | reached | coverage | same |
| 151 → 150 | reached | coverage | same |
| 188 → 187 | reached | coverage | same |
| 192 → 191 | gap-low | a log call's `tool_result` with no `content` (neither string nor list): not counted as logged. Pinned because it cost two records in an existing test | pinned: `test_parse_tolerates_odd_records` (a `log2` call whose result has no content; `logged_projects == ["Widget"]` unchanged); bite: 1 failed (AttributeError) |
| 251 → 250 | reached | coverage | `test_transcript.py::test_commit_messages` |
| 262 → 261 | reached | coverage | `test_transcript.py::test_project_for_posix_paths` |
| 292 → 291 | reached | coverage | same |

## summarise.py (PROMPT, its sha256 lock and DEFAULT_SUMMARIZER untouched)

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 112 → 112 | windows | `parse_summarizer` on win32; the `fake` fixture quotes the interpreter, and no summarise test skips on Windows | reached on Windows CI: `test_summarise.py::test_json_reply` (and every `fake` test), `test_parse_summarizer_keeps_tools_equals_as_one_word` |
| 128 → 128 | gap-high | an unparsable `[automation] summarizer` (unbalanced quote) drafts the fallback with reason "summarizer not found" | pinned: `test_missing_executable_falls_back` (extra assertion, `'claude "-p'`); bite: 1 failed (ValueError) |
| 153 → 153 | gap-high | a reply with a `{…}` that is not JSON → "summarizer reply unreadable" | pinned: `test_fallback_uses_title[badjson-unreadable]` (new fake mode `badjson`); bite: 1 failed |
| 155 → 155 | reached | coverage | `test_summarise.py::test_fallback_uses_title` |
| 188 → 187 | gap-high | an executable that `which` finds but the OS cannot exec (no interpreter line, ENOEXEC; real, no monkeypatch) | pinned: new `test_a_summarizer_that_cannot_start_falls_back` (POSIX only; `"summarizer failed to start (OSError)"`); bite: 1 failed |
| 211 → 210 | windows | `CREATE_NO_WINDOW` on win32; every `fake` summariser run goes through `_run` | reached on Windows CI: `test_summarise.py::test_json_reply` |
| 240-246 → 239 | windows | `taskkill` in `_kill_tree` on win32 | reached on Windows CI: `test_summarise.py::test_timeout_falls_back` (no skip; 5 s sleep, 1 s timeout) |

## redact.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 69 → 69 | reached | coverage | `test_redact.py::test_benign_text_is_untouched` |

## lint.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 140 → 140 | reached | coverage | `test_lint.py::test_frontmatter_subset` |
| 148 → 148 | reached | coverage | same |
| 224 → 223 | reached | coverage | `test_lint.py::test_l7_link_forms` |
| 252 → 251 | gap-high | a dangling symlink in the vault: `os.stat` fails; skipped, so lint, render and Stop don't crash | pinned: new `test_scan_vault_skips_a_broken_link_and_keeps_an_unreadable_file_out_of_notes`; bite: 1 failed |
| 271 → 270 | gap-high | an unreadable `.md` (chmod 000): listed in `files`, left out of `notes` | pinned: same test; bite: 1 failed |
| 632 → 631 | reached | coverage | `test_lint.py::test_cli_with_a_broken_interface_exits_2` |
| 633 → 632 | reached | coverage | same |
| 636 → 635 | gap-high | `erudition lint` without `--vault` (the default use) takes the configured vault | pinned: `test_cli_warnings_only_exit_0` (extra assertions: `ERUDITION_VAULT_PATH` set, `lint.run([])` gives the same output); bite: 1 failed |
| 637 → 636 | gap-high | same | pinned: same; bite: 1 failed |

## render.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 196 → 196 | reached | coverage | `test_render_dashboard.py::test_blocked_cell_and_empty_values` |
| 254 → 254 | reached | coverage | `test_render_current.py::test_parse_board_all_done_and_garbage` |
| 263 → 263 | reached | coverage | same |
| 266 → 266 | reached | coverage | same (and `test_hooks_scope.py::test_session_start_brief_for_a_mapped_repo`) |

## Counts

49 rows: 29 reached, 3 windows (all reached on Windows CI), 0 dead, 11 gap-high (all pinned), 2 gap-low (1 pinned,
1 left: server 330), 4 external (all pinned: user-visible messages or results). 16 rows pinned, 16 bite runs failed.

## Bug found (reported, not fixed)

**A note that is not valid UTF-8 breaks search** (pre-existing: `git show 5a35ca2:erudition/search_index.py`, line 127,
reads with `encoding="utf-8"` and catches only `OSError`). `search_index.sync_index` raises `UnicodeDecodeError`, which
nothing between it and `search_notes`/`rebuild_search_index` catches; one such `.md` anywhere in the vault makes every
search fail. Reproduced with `search_index.search` on a temp folder holding `bad.md` = `b"widgets \xff\xfe\n"`.
`server._matching_lines` has the same shape (catches only `OSError`). Not fixed: skipping the file and reading it
with `errors="replace"` (as `lint.scan_vault` does) are both plausible, and neither README nor the fallback audit
says which.

## Tests

New test functions (6): `test_server.py::test_without_fts5_a_write_still_succeeds_and_rebuild_says_why`,
`test_server.py::test_search_notes_leaves_out_a_note_it_cannot_read` (index, linear-scan),
`test_server.py::test_save_memory_keeps_the_note_when_the_index_cannot_be_updated` (lock, unreadable),
`test_single_lock.py::test_resolve_pending_under_a_held_lock_changes_nothing`,
`test_summarise.py::test_a_summarizer_that_cannot_start_falls_back`,
`test_lint.py::test_scan_vault_skips_a_broken_link_and_keeps_an_unreadable_file_out_of_notes`.

Extended (no existing assertion changed): `test_write_note_surfaces_index_warning_but_still_succeeds` (one assertion),
`test_missing_executable_falls_back` (one assertion), `test_fallback_uses_title` (one parametrize case and a fake
mode), `test_parse_tolerates_odd_records` (two input records), `test_cli_warnings_only_exit_0` (two assertions).

The chmod and symlink tests skip on Windows and as root (chmod 000 does not deny reads there).

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: `1968 passed, 8 skipped, 1 deselected in 380.42s`
- `uv run ruff check erudition tests`: `No issues found`
- `uv run mypy erudition`: `Success: no issues found in 35 source files`
- `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check`: `oracle: identical`
- `uv run python specs/v11/oracle.py strings`: `438 gone or fewer, 343 new or more`; this branch changes nothing in
  `erudition/`, so every line predates it (the last shown, `"❌ upgrade: couldn't start the background install ("`,
  is upgrade.py's)
- `uv run python specs/v11/measure.py --files`: unchanged, no module edited: server 554 code / 4668 tokens, lint
  480 / 5003, render 424 / 4178, transcript 244 / 2205, summarise 202 / 1088, redact 97 / 751, search_index 79 / 582
