# Ticket 13 floor: cluster `server`

Branch `v11/13-server` from 4f99c6a. Files: test_cli, test_config, test_personal_snapshot, test_provenance, test_search_index, test_server, test_server_scope, test_taxonomy.

## Numbers

| | before | after |
|---|---|---|
| Tests collected, cluster files | 225 | 202 |
| Distinct cases checked, cluster files (parametrize rows + rows inside loops) | 225 | 221 |
| Tests collected, full suite | 2042/2043 | 2019/2020 |
| measure.py test tokens, cluster files | 11962 | 11356 |
| measure.py `tests` row (code lines / tokens) | 18933 / 156382 | 18862 / 155776 |

Per file tokens: test_server 4686 → 4632, test_server_scope 2825 → 2733, test_config 1177 → 785, test_search_index 1059 → 1031, test_taxonomy 200 → 160; test_provenance 1547, test_cli 266, test_personal_snapshot 202 unchanged.

The 4 cases fewer are the four removals below; every other case still runs, as a parametrize row or a row of a loop.

## Merges (parametrize; per-case reporting kept)

- test_config.py: all 22 tests → `test_load_config_raises` (4 rows: no vault path ×2 messages, missing vault dir, missing ERUDITION_CONFIG file) and `test_load_config_resolves` (18 rows, one per old test: env var, config file, env > file, auto_commit default/file/env, memory_folder default/env, local_memory_dir default/env, taxonomy from file, user-level file, cwd > user, project_dir > files, env > project_dir, explicit > cwd, manifest_path default/file). Every input and expected value kept; paths still compared as `(tmp_path / name).resolve()`.
- test_search_index.py: `test_search_supports_prefix_queries`, `test_search_no_match_returns_empty` → `test_search_finds_exact_term[exact|prefix|no-match]`, each now asserting `(matched, count)` (prefix gains the count check).
- test_server.py:
  - `test_resolve_rejects_absolute_paths_outside_the_vault` → `test_resolve_rejects_paths_that_escape_the_vault[absolute]`.
  - `test_search_notes_no_matches`, `test_search_notes_supports_fts_prefix_queries` → `test_search_notes_finds_a_matching_line[no-match|fts-prefix]`.
  - `test_write_note_dry_run_still_respects_overwrite_false` → `test_write_note_refuses_to_overwrite_by_default[True]` (gains the unchanged-content check).
  - `test_write_note_overwrite_confirmation_includes_a_diff` → `test_write_note_overwrites_when_told_to` row 2 (gains Written/read checks).
  - `test_write_note_leaves_unchecked_tasks_alone`, `test_write_note_does_not_double_stamp_an_already_stamped_task`, `test_append_to_note_stamps_a_newly_checked_task` → `test_write_note_stamps_a_new_checked_task[checked|unchecked|already-stamped|append]`.
  - `test_write_note_does_not_backdate_a_preexisting_unstamped_checkbox` → `test_write_note_overwrite_only_stamps_the_line_that_actually_changed[no-backdate]`.
  - `test_str_replace_in_note_confirmation_includes_a_diff` → `test_str_replace_in_note_replaces_the_unique_match` row 2 (gains Written/read checks).
  - `test_str_replace_in_note_refuses_when_ambiguous`, `test_str_replace_in_note_dry_run_still_refuses_when_ambiguous` → `test_str_replace_in_note_refuses_when_no_match[ambiguous|ambiguous-dry-run]`.
  - `test_str_replace_in_note_auto_commit_produces_a_tagged_commit` → `test_write_note_auto_commit_produces_a_tagged_commit[str_replace_in_note]`.

## Merges into one test sharing a scoped vault build (coordinator ruling: loop/sequence only over an expensive setup)

Each scope test builds a vault of 13 notes and approves its access table (~0.1 s setup each). The merged tests are read-only or refusal-only up to their last step, so each step sees the state the old test saw.

- test_server_scope.py:
  - `test_read_note_missing_and_existing_outside_refuse_alike` and `test_read_note_path_tricks_refuse` (3 rows, now a loop) → `test_read_note_outside_refuses_without_content`.
  - `test_read_note_backslash_path_never_opens_a_personal_note` → `test_write_note_backslash_path_never_writes_a_personal_note` (read checked before the write).
  - `test_list_notes_of_an_ancestor_returns_scope_paths_under_it`, `test_list_notes_outside_refuses_identically_existing_or_not` → `test_list_notes_root_lists_notes_and_shared_only`.
  - `test_search_folder_outside_refuses` → `test_search_hides_personal_hits`.
  - `test_writes_outside_notes_refuse`: 4 parametrize rows → one test looping over the 4 paths (assert messages name the path).
  - `test_list_pending_warning_names_no_personal_daily` → `test_list_pending_hides_personal_lines` (the corrupt Daily is written after the hide checks).
  - `test_resolve_pending_edit_to_a_personal_project_refuses`, `test_resolve_pending_mixed_ids_proceed_individually` → `test_resolve_pending_personal_and_unknown_ids_refuse_alike` (refusals first, the approving mixed call last).
  - `test_recent_log_counts_calendar_days`, `test_recent_log_named_project` → `test_recent_log_scope_lines_only`.
  - `test_v6_list_notes_shows_only_granted_projects`, `test_v6_scope_info_counts_deny_entries_without_paths`, `test_v6_unknown_and_ungranted_projects_refuse_alike` → `test_v6_refusals_never_tell_whether_a_path_exists`.

## Removals (strict subsets)

- `test_server.py::test_list_notes_empty_vault` (`list_notes() == "No notes found."` on an empty vault) → subsumed by `test_write_note_dry_run_on_new_note_writes_nothing` and `test_write_note_dry_run_previews_the_stamp_without_writing`, which assert the same equality on the same empty vault.
- `test_server.py::test_search_notes_no_hint_under_threshold` (`"Took" not in result`, default threshold, index path) → subsumed by `test_search_notes_written_note_is_immediately_searchable`, which asserts the whole result text by equality at the default threshold on the same path.
- `test_server.py::test_read_note_reports_missing_note` (`"not found" in read_note(missing)`) → subsumed by `test_save_memory_dry_run_does_not_touch_index` (`"Note not found" in read_note(missing)`, same branch, longer string).
- `test_taxonomy.py::test_load_taxonomy_builds_a_custom_schema` → subsumed by `test_config.py::test_load_config_resolves` taxonomy row: the same raw table through the public `load_config`, asserting the same key set and description (move 3).

## Looked at and left

- test_cli, test_personal_snapshot: already minimal; the snapshot test's byte assertions stay as they are.
- test_provenance: parametrizing the tuncarp/personal Log-line pair and taxonomy's small pairs raised tokens with the same count; reverted.
- test_server: `test_search_notes_excludes_erudition_cache_folder`, `test_resolve_allows_a_normal_nested_path`, sync_memory tests, save_memory interface tests, line-ending tests: each has an assertion no other test makes. Sequence merges of plain `server` tests not done: their setup is an empty temp vault, so per the ruling it buys no run time.
- test_server_scope: `test_v6_lock_deleted_between_calls_refuses_and_logs_the_lock_rule` vs `test_lock_deleted_mid_session_fails_closed` kept apart: different manifests, and only the v6 one checks the refusal log. `test_scope_info` (needs both fixtures in that order) kept.
- test_search_index sync tests: cheap setup, distinct assertions; kept.

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run --with pytest-cov pytest -q --cov=erudition --cov-branch --cov-report=term`: `2011 passed, 8 skipped, 1 deselected in 507.45s`; every module's Miss and BrPart identical to coverage-13-start.md (TOTAL 8230 / 273 / 2768 / 100, 96%).
- Eval-named names: every name in eval-named-tests.md still found as a file or a `def` under tests/ (none missing).
- `uv run ruff check tests`: no issues.
- `uv run python specs/v11/measure.py`: tests row 156382 → 155776 tokens.
- `pytest --co -q | tail -1`: 2042/2043 → 2019/2020.
- mutmut not run (brief).
