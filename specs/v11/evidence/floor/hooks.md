# Ticket 13 floor: hooks cluster

Branch `v11/13-hooks` from `4f99c6a`. Files: `test_doctor_brief.py`, `test_gate.py`, `test_guard.py`,
`test_guard_repos.py`, `test_hooks.py`, `test_hooks_scope.py`, `test_smoke_fixes_v6.py`.

## Numbers

| | before | after |
|---|---|---|
| tests collected (cluster) | 370 | 336 |
| distinct cases checked (parametrize rows + merged sections) | 370 | 366 |
| test tokens (cluster, `measure.py --files`) | 17927 | 16788 |
| code lines (cluster) | 2089 | 1999 |
| `tests` row, `measure.py` (code / tokens) | 18933 / 156382 | 18843 / 155243 |
| full suite collected | 2042 | 2008 |

The 4 cases dropped are duplicate rows (same input, weaker assertion). The 30 other removed tests live on as
sections of a merged test; every input and expected value is kept.

Per file (tests, tokens): doctor_brief 29→24, 2167→2102; gate 30→26, 1791→1741; guard 63→59, 683→601;
guard_repos 152→149, 3029→2865; hooks 14→10, 1229→1121; hooks_scope 76→64, 8478→7824; smoke_fixes_v6 6→4,
550→534.

## Coordinator ruling (loops)

No parametrize table was turned into a loop. Every merge joins separate, non-parametrised tests that each built
the same fixture (`env` vault + approve in hooks_scope/doctor_brief, `world` with git repos in guard_repos and
smoke_fixes_v6, `machine` vault in gate, `reload_server` in hooks), so the merged test builds it once. The one
`for` loop added (`test_stop_mirrors_into_the_personal_config`, 2 rows) replaces two tests on the same `env`.

## Removals (strict subsets)

- `test_guard.py::test_never_blocks_on_its_own_bad_input` (4 rows: `""`, `not json`, `[]`, `{"tool_input": null}`)
  → subsumed by `test_an_unreadable_command_is_named_and_allowed_for_the_personal_account`: same call, the same
  four inputs among its six, asserts exit 0 and the exact stderr line.

## Merges (old → new)

test_guard.py
- `test_non_destructive_relatives_go_through` (8 rows) → rows of `test_lets_safe_commands_through` (assertion
  strengthened: they now also assert empty stderr).

test_hooks.py
- `test_session_start_payload_missing_note_returns_empty` + `test_session_start_payload_under_a_file_is_a_missing_note`
  → `test_session_start_payload_missing_note_returns_empty`.
- `test_stop_payload_calls_sync_memory` + `test_stop_payload_swallows_sync_memory_errors_but_reports_them` +
  `test_stop_payload_prints_a_warning_to_stderr_when_sync_reports_a_problem` →
  `test_stop_payload_calls_sync_memory_and_reports_its_problems`.
- `test_the_memory_mirror_is_refused_when_no_account_folder_can_be_read` →
  first section of `test_the_memory_mirror_refuses_a_v6_accounts_config_folder` (no lock yet; same assertions).

test_smoke_fixes_v6.py
- `test_git_guard_in_a_work_repo_allows_the_work_account` + `test_git_guard_in_a_personal_repo_names_the_work_account`
  → `test_git_guard_in_a_repo_judges_the_work_account`.
- `test_without_a_configured_vault_the_project_folder_is_still_the_vault` → second section of
  `test_a_scoped_hook_in_a_repo_runs_as_the_work_account`.

test_gate.py
- `test_no_projects_root_for_this_machine_gates_nothing` + `test_no_vault_configured_gates_nothing` →
  `test_no_projects_root_or_no_vault_gates_nothing` (host reset to `thisbox` before the no-vault section).
- `test_exempt_project_without_specs_passes` + `test_exempt_project_with_specs_is_gated_again` →
  `test_exempt_project_passes_until_it_has_specs`.
- `test_done_version_allows_polish_to_existing_files` + `test_done_version_blocks_new_files` →
  `test_done_version_allows_polish_and_blocks_new_files`.
- `test_notebook_edits_are_gated_too` → last assertion of `test_blocks_code_edits_in_a_project_with_no_plan`.

test_doctor_brief.py
- `test_all_ok_gives_no_line` + `test_missing_file` + `test_stale_all_ok` → `test_missing_then_all_ok_then_stale`.
- `test_bad_json_is_unreadable` + `test_a_json_list_is_unreadable` → `test_bad_json_or_a_json_list_is_unreadable`.
- `test_personal_missing_and_unreadable` → first sections of `test_personal_line`.
- `test_personal_line_shows_a_cached_fail_in_a_vault_without_hosts` + `test_personal_vault_without_hosts_and_no_file_is_quiet`
  → `test_personal_vault_without_hosts_is_quiet_until_a_cached_fail`.

test_guard_repos.py
- `test_push_in_an_unclaimed_personal_repo_is_blocked` + `test_a_read_only_grant_does_not_allow_a_commit` →
  sections of `test_push_is_allowed_once_a_zone_claims_the_repo_with_write`.
- `test_a_third_party_clone_is_not_judged` + `test_outside_projects_root_is_not_judged` →
  `test_a_third_party_clone_or_outside_projects_root_is_not_judged`.
- `test_destructive_rules_are_unchanged_for_both` keeps its two rows; ids are now `work_transcript`/`personal_transcript`.

test_hooks_scope.py
- `test_repo_mapped_outside_the_scope_gets_the_index_note` + `test_cwd_outside_projects_root_gets_the_index_note` →
  `test_repo_mapped_outside_the_scope_or_cwd_outside_projects_root_gets_the_index_note`.
- `test_brief_without_where_block_or_state_skips_it` + `test_where_label_outside_state_is_ignored` +
  `test_brief_without_gotchas_skips_them` → `test_brief_without_where_block_or_state_or_gotchas_skips_them`.
- `test_gotcha_with_inner_double_space_is_not_reported_clipped` → second section of
  `test_one_clipped_gotcha_still_points_to_the_note`.
- `test_repo_frontmatter_url_with_dot_git_matches` + `test_repo_frontmatter_outside_the_scope_is_not_matched` →
  sections of `test_nested_project_matched_by_repo_frontmatter`.
- `test_where_list_with_blank_lines_between_bullets_is_read_whole` + `test_where_list_ends_at_a_code_fence` +
  `test_long_where_list_points_to_the_state_section` → `test_where_list_shapes`.
- `test_unscoped_ticket_gate_in_a_scoped_account_allows` → last section of `test_ticket_gate_allows_in_scope_mode`.
- `test_unscoped_stop_in_a_scoped_account_mirrors_nothing` + `test_unscoped_session_start_in_a_scoped_account_injects_nothing`
  → `test_unscoped_session_start_and_stop_in_a_scoped_account_do_nothing`.
- `test_the_explicit_personal_config_dir_is_personal` → second row of `test_stop_mirrors_into_the_personal_config`
  (its own transcript folder, `-explicit`, so the first row's mirror can't satisfy it).
- `test_scoped_backfill_keeps_the_personal_watermark` + `test_scoped_digest_writes_one_amblee_draft` →
  `test_scoped_digest_writes_one_amblee_draft_and_keeps_the_personal_watermark` (a stray `print` dropped).

## Helpers folded (move 4/5)

- `test_hooks_scope.py`: `_block(brief, label)` replaces six copies of the section split; `_brief(env, capsys, cwd)`
  (already there) replaces nine inline session-start calls whose exit code nothing asserted; `_head_files` moved
  next to `_git` and reused by `test_scoped_stop_commits_and_pushes`.
- `test_guard_repos.py`: `_recorder()` replaces three copies of the recording `can_write`; `_as(world, who)`
  inlined to `world.work_transcript` / `world.personal_transcript`.
- `conftest.py` untouched. `test_hooks_scope.py`'s exports used by `test_doctor_brief.py` (`AMBLEE`, `_brief`,
  `_context`, `_hook`, `_write`, `env`) kept.

## Gates

- Full suite with coverage (one full run): `2000 passed, 8 skipped, 1 deselected in 505.06s`.
- Coverage vs `coverage-13-start.md`: every module's Miss and BrPart equal, except `erudition/hooks.py` BrPart
  5 → 4 (lower); TOTAL 273 Miss, BrPart 100 → 99.
- Eval-named names in this cluster (`test_guard`, `test_guard_repos`, `test_hooks_scope`): the files exist; no
  function names of this cluster are listed.
- `uv run ruff check tests`: `All checks passed!`
- `pytest --co -q | tail -1`: `2008/2009 tests collected (1 deselected)` (was 2042/2043).
- mutmut not run (brief: the coordinator runs it).
