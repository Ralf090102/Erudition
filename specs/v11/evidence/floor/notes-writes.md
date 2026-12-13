# Ticket 13 floor: notes + writes cluster

Branch `v11/13-notes` from 4f99c6a. Files: `test_interface`, `test_lint`, `test_manifest`, `test_render_current`,
`test_render_dashboard`, `test_render_nested` (notes); `test_ci_flakes`, `test_dailynote`, `test_git_sync`,
`test_git_utils`, `test_logline`, `test_single_lock` (writes).

## Numbers

| | before | after |
|---|---|---|
| tests collected, cluster files | 278 | 265 |
| distinct cases checked (collected + extra rows run in a loop) | 282 | 275 |
| test tokens, cluster files (`measure.py --files`) | 20565 | 19915 |
| code lines, cluster files | 2752 | 2675 |
| `measure.py` tests row (code / tokens) | 18933 / 156382 | 18856 / 155732 |
| `pytest --co -q`, whole suite | 2042/2043 | 2029/2030 |

Distinct cases: loops counted as rows are `test_l1_absolute_repo_is_a_warning` (3), the hosts loop in
`test_malformed_manifest_error_names_the_file` (2), `test_both_syncs_skip_with_a_warning_when_the_marker_search_fails`
(2) before and after, plus the new loops below. The 7 cases fewer are the 3 removals and the 4 same-input merges.

Per file, collected (tokens) before → after: interface 40 (1131) → 39 (1094); lint 52 (3873) → 51 (3805);
manifest 33 (1538) → 30 (1452); render_current 14 (1458) → 14 (1426); render_dashboard 18 (2283) → 18 (2251);
render_nested 6 (904) → 6 (904); ci_flakes 5 (827) → 4 (815); dailynote 4 (523) → 4 (523); git_sync 24 (2464) →
21 (2316); git_utils 18 (1317) → 16 (1235); logline 39 (1899) → 38 (1834); single_lock 25 (2348) → 24 (2260).

## Removals (move 2: strict subset)

- `test_lint.py::test_l14_ignores_a_daily_without_pending_lines` → subsumed by `test_clean_daily_has_no_findings`:
  same Daily and the same call; that test asserts no finding of any rule for the file, L14 included.
- `test_single_lock.py::test_stale_takeover_puts_back_a_lock_that_turned_out_fresh` → subsumed by
  `test_stale_takeover_never_moves_or_removes_a_fresh_lock`: same fresh lock and the same `_take_over` call; that test
  makes the same two assertions and also asserts the lock was never moved (its recorders call the real functions).
- `test_logline.py::test_crlf_files_stay_crlf` → subsumed by `test_append_keeps_the_dailys_line_endings[\r\n]`, whose
  assertion is now the exact bytes written (it used to check only "no bare LF"). Both rows of that test now
  compare written bytes exactly, which is stronger.

## Same-input merges (one case; the assertions are combined)

- `test_interface.py::test_defaults_fill_omitted_keys` → into `test_fixture_sections_are_typed` (same fixture
  interface; both read fields of the loaded object).
- `test_manifest.py::test_no_automation_table_means_off_with_defaults` → into
  `test_missing_manifest_gives_defaults_with_nothing_enabled` (both are `load_manifest` on an empty folder).
- `test_manifest.py::test_host_returns_known_section_or_none` and `test_current_host_uses_this_machines_key` → into
  `test_full_manifest_parses_into_typed_fields` (all three parse `FULL_MANIFEST`; `host`/`current_host` are lookups
  into the parsed `[hosts]`; `ERUDITION_HOST` is set after the other assertions, and `load_manifest` does not read it).

## Rows run in one test over a shared expensive setup (coordinator ruling)

- `test_git_sync.py` (the `machines` fixture: a bare remote, a seed and two clones):
  - `test_session_start_pulls_when_behind` + `test_session_start_counts_the_commits_it_pulled` →
    `test_session_start_pulls_when_behind`, rows (1, "Pulled 1 commit"), (2, "Pulled 2 commits"); both rows now
    also check the pulled file and the exit code.
  - `test_stop_commits_but_warns_when_the_push_is_rejected` + `test_stop_commits_and_warns_without_a_remote` →
    `test_stop_commits_but_warns_when_the_push_fails`, rows "push rejected", "no remote"; each row also asserts
    one new commit, so the second row cannot pass on the first row's commit.
  - `test_stop_retries_past_a_briefly_held_index_lock` + `test_stop_retries_past_a_briefly_held_ref_lock` →
    `test_stop_retries_past_a_briefly_held_lock`, rows `index.lock`, `refs/heads/main.lock`; both rows assert
    `"failed" not in err` (only the ref-lock test did before) and one new remote commit. Timer stays at 0.8 s.
- `test_git_utils.py` (a git repo):
  - `test_commit_write_succeeds_in_a_real_git_repo` + `test_commit_write_tags_the_action_label` →
    `test_commit_write_succeeds_in_a_real_git_repo_and_tags_the_action_label`, rows "write", "append"; each
    asserts `None` and its label in the log, then the repeated commit's "git commit failed".
  - `test_daily_scan_reads_an_untracked_daily_in_a_repo_with_no_commit` +
    `test_daily_scan_reads_a_staged_daily_whole_in_a_repo_with_no_commit` →
    `test_daily_scan_reads_an_untracked_then_staged_daily_whole_in_a_repo_with_no_commit` (untracked, then
    `git add -A`, same expected list; the staged step now also has `Project.md` staged, which must not be reported).
- `test_ci_flakes.py` (a git repo): `test_a_subprocess_git_reads_background_maintenance_off` +
  `test_an_existing_git_config_count_is_appended_to` → one test, same assertions in order. No timing test changed.

## Parametrised merges (move 1; collected count unchanged)

- `test_lint.py`: `test_stop_is_silent_for_an_unchanged_files_old_finding` + `..._for_an_old_finding_in_a_changed_file`
  → `test_stop_is_silent_for_an_old_finding[2 rows]` (the second row now has `Notes/other.md` present too).
- `test_interface.py`: `test_malformed_toml_names_the_path` → a row of `test_wrong_shapes_raise_one_line_error_with_path`
  (the file name still has to appear in the message, and the message now must also be one line).
- `test_logline.py`: `test_missing_log_is_inserted_after_goals`, `test_missing_log_and_goals_goes_at_the_end`,
  `test_goals_as_last_section_gets_log_after_it`, `test_level_three_headings_stay_inside_the_log` →
  `test_where_the_line_lands_in_an_existing_daily[4 rows]`, exact text kept. The level-three row now goes through
  `append_log_line` instead of `dailynote.insert_log_line` (move 3: same text in, same text out).
- `test_single_lock.py`: `test_append_to_note_and_log_line_both_survive` + `test_str_replace_and_log_line_both_survive`
  → `test_an_edit_and_a_log_line_both_survive[2 rows]`. The 0.4 s pause and all lock timeouts are unchanged.

## Fixtures folded (moves 4, 5)

- `test_single_lock.py::test_memory_index_append_waits_for_the_lock` uses the file's `held_lock` fixture instead of an
  inline copy of it (same file, same content, same 0.05 s timeout).
- `test_manifest.py`: `_automation_manifest` and the 0.6.x test write through `_write_manifest`; the mid-file imports
  moved to the top.
- The HOME/USERPROFILE re-set in `test_lint.py::hook_vault`, `test_render_current.py::hook_env`,
  `test_render_dashboard.py::hook_env` and `test_git_sync.py::machines` is removed: conftest's autouse `_no_real_home`
  already points both at an empty temp folder before these fixtures run. `conftest.py` is not edited.

## Looked at and left

- `test_render_current.py`, `test_render_dashboard.py`, `test_render_nested.py`, `test_dailynote.py`: every test has its
  own input and assertion. Merging the two `parse_board` tests, or the nested-lint tests, would put cheap distinct
  cases into one test, which the ruling does not allow.
- `test_interface.py::test_daily_path_formats_a_date` / `test_daily_date_parses_back`: different dates and functions,
  kept apart.
- `test_git_utils.py::test_only_a_linked_worktree_of_a_main_checkout_is_found`: the four shapes would share the main
  repo, but the submodule and worktree rows change it and reuse `wt/`; kept parametrised.
- `test_ci_flakes.py`'s three `_vault_with_remote` tests: each Stop commits and changes the repo, so they cannot share one.

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run --with pytest-cov pytest -q --cov=erudition --cov-branch --cov-report=term`:
  `2020 passed, 8 skipped, 1 deselected in 498.68s`. Every module's Miss and BrPart equal coverage-13-start.md
  (TOTAL 8230 / 273 / 2768 / 100). This run came before `test_daily_path_formats_a_date` was split back out,
  which only adds a test; `tests/test_interface.py` passes after it (39 passed).
- `uv run ruff check tests`: all checks passed.
- Eval-named names: the cluster's named files (`test_ci_flakes`, `test_lint`, `test_logline`, `test_manifest`) all
  exist; no eval-named function lives in these files.
- `measure.py` tests row 18933 / 156382 → 18856 / 155732; `pytest --co -q` 2042 → 2029.
- mutmut was not run (brief).
