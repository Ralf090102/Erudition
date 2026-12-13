# Ticket 13 floor: cluster "setup" (setup + upgrade)

Branch `v11/13-setup` from `4f99c6a`. Files: `test_bootstrap.py`, `test_bootstrap_scope.py`,
`test_claude_md_refresh.py`, `test_doctor.py`, `test_doctor_json.py`, `test_doctor_summarizer.py`,
`test_portable_hooks.py`, `test_render_installed.py`, `test_scope.py`, `test_upgrade.py`.

## Numbers

Tests collected for the cluster: **336 → 261**. Whole suite (`pytest --co -q | tail -1`): 2042/2043 → 1967/1968.

| file | tests | code lines | tokens |
|---|---|---|---|
| `tests/test_bootstrap.py` | 51 → 42 | 600 → 588 | 5154 → 5088 |
| `tests/test_bootstrap_scope.py` | 43 → 33 | 612 → 589 | 4826 → 4606 |
| `tests/test_claude_md_refresh.py` | 14 → 13 | 202 → 196 | 1534 → 1470 |
| `tests/test_doctor.py` | 36 → 33 | 344 → 341 | 2725 → 2696 |
| `tests/test_doctor_json.py` | 41 → 33 | 446 → 428 | 4317 → 4217 |
| `tests/test_doctor_summarizer.py` | 18 → 15 | 183 → 178 | 981 → 893 |
| `tests/test_portable_hooks.py` | 18 → 16 | 153 → 151 | 1217 → 1215 |
| `tests/test_render_installed.py` | 11 → 10 | 219 → 217 | 1657 → 1646 |
| `tests/test_scope.py` | 28 → 8 | 103 → 101 | 815 → 792 |
| `tests/test_upgrade.py` | 76 → 58 | 1015 → 1001 | 8228 → 8077 |
| cluster | 336 → 261 | | 31454 → 30700 |

`measure.py` tests row: 72 files, 18933 → 18846 code lines, 156382 → 155628 tokens.

## How the count drops

A parametrised table collects one test per row, so merging into "one parametrised test" leaves the count unchanged.
Where the rows leave the fixture's state as they found it (or the rows can be ordered so that they do),
the table became a loop inside one test: every input and expected value is kept, and the assertions are
the same ones, with the row named in the failure where it was not obvious. Tests that ran on the same
fixture state with the same call were merged into one test that runs each call in turn (move 1). No test was
deleted without its assertions moving into the test named below.

## Merges (old names → new name)

`test_bootstrap.py`
- `test_fresh_home_writes_the_user_config`, `test_fresh_home_registers_the_mcp_server`,
  `test_fresh_home_gets_the_claude_md_import`, `test_fresh_home_links_each_vault_skill`,
  `test_fresh_home_gets_the_fragment_with_placeholders_filled`, `test_known_host_is_left_alone`
  → `test_fresh_home_is_set_up` (the same one bootstrap run on a fresh home; every assertion kept).
- `test_vault_rule_per_os` (4 rows) → `test_vault_rule_per_os` (one table loop); it also asserts each row with
  `os.name` faked, which `test_bootstrap_scope.py::test_deny_rule_absolute_form` asserted for two of these rows.
- `test_no_vault_found_under_yes_fails`, `test_no_vault_found_asks_for_one`
  → `test_no_vault_found_fails_under_yes_and_asks_for_one_without` (neither run writes anything).

`test_bootstrap_scope.py`
- `test_scope_bootstrap_builds_the_config_folder`, `test_scope_settings_hooks_deny_and_fragment`,
  `test_mcp_added_with_scope_env_under_the_config_dir`, `test_next_steps_printed`
  → `test_scope_bootstrap_builds_the_config_folder` (the same one `--scope tuncarp` run).
- `test_deny_rule_absolute_form` (2 rows) → folded into `test_bootstrap.py::test_vault_rule_per_os` (its two rows
  are rows of that table; the faked-`os.name` assertion now covers all four).
- `test_doctor_scope_all_ok_after_bootstrap`, `test_doctor_scope_flags_vault_project_hooks_a_scope_session_runs`
  → `test_doctor_scope_all_ok_after_bootstrap_then_flags_vault_project_hooks_a_scope_session_runs` (the second's
  first doctor run was the first's whole test).
- `test_personal_bootstrap_refuses_in_a_scope_shell`, `test_personal_doctor_refuses_in_a_scope_shell`
  → `test_personal_bootstrap_and_doctor_refuse_in_a_scope_shell` (bootstrap's refusal writes nothing; doctor runs
  on the same state).
- `test_identity_warns_only_when_work_and_personal_match` (4 rows) → same name, one table loop (pure function).

`test_claude_md_refresh.py`
- `test_the_render_is_none_without_a_valid_lock`, `test_session_start_with_a_bad_lock_writes_nothing_and_still_starts`
  → `test_the_render_is_none_without_a_valid_lock_and_session_start_writes_nothing_and_still_starts` (identical
  setup: a broken lock hash and a changed template).

`test_doctor.py`
- `test_a_freshly_bootstrapped_machine_passes_every_check`, `test_doctor_writes_nothing`
  → `test_a_freshly_bootstrapped_machine_passes_every_check_and_doctor_writes_nothing`.
- `test_the_version_fix_is_upgrade_except_on_windows` (3 rows) → same name, one table loop.

`test_doctor_json.py`
- `test_no_vault_is_one_vault_fail_with_a_null_vault`, `test_a_folder_that_is_no_vault_is_a_vault_fail`,
  `test_no_vault_and_a_folder_that_is_no_vault_name_their_own_fix`
  → `test_no_vault_and_a_folder_that_is_no_vault_name_their_own_fix` (JSON and text forms of the same two early exits).
- `test_a_bad_manifest_is_a_vault_fail`, `test_a_bad_manifest_caches_nothing_for_the_personal_account`
  → `test_a_bad_manifest_is_a_vault_fail_and_caches_nothing_for_the_personal_account` (both runs kept: with
  `--home` and without).
- `test_a_scope_run_caches_under_the_account`, `test_a_personal_json_run_caches_what_it_printed`,
  `test_a_personal_text_run_caches_too`
  → `test_a_scope_run_caches_under_the_account_and_a_personal_run_caches_what_it_printed` (scope run first, so
  its "no personal cache yet" assertion still holds).
- `test_no_cache_for_another_home_a_bad_scope_name_or_an_unknown_account` (4 rows) → same name, one loop (no row
  writes a cache).

`test_doctor_summarizer.py`
- `test_a_claude_that_lists_every_default_option_passes`, `test_the_summarizer_line_comes_right_after_commands`
  → `test_a_claude_that_lists_every_default_option_passes`.
- `test_an_alias_in_a_two_name_entry_is_found`, `test_a_custom_summarizer_is_not_checked`,
  `test_a_summarizer_not_on_path_fails`, `test_an_empty_or_unparsable_summarizer_fails` (2 rows)
  → `test_a_set_summarizer_gets_its_line` (one parametrised table, same rows, exact lines and exit codes; count
  unchanged, tokens down). `test_another_option_missing_from_help_only_warns` keeps its name (`specs/board.md`
  v10/02 cites it) and calls the table test with its row.
- `test_an_unreadable_help_warns` (3 rows) → same name, one loop.

`test_portable_hooks.py`
- `test_stop_survives_garbage_stdin` (3 rows) → same name, one test running the three inputs.

`test_render_installed.py`
- `test_empty_home_says_none_found_everywhere`, `test_corrupt_json_says_none_found`
  → `test_empty_home_or_corrupt_json_says_none_found` (render only reads; empty first, then the corrupt files).

`test_scope.py`
- `test_readable_writable_truth_table` (20 rows) → same name, one loop over `READABLE_WRITABLE_CASES` (kept as
  is: `test_access.py::test_v5_parity_through_decide` imports it and uses the readable column).
- `test_unset_scope_is_personal_mode`, `test_empty_scope_counts_as_unset` → `test_unset_or_empty_scope_is_personal_mode`.

`test_upgrade.py`
- `test_no_pin_and_no_to_is_refused`, `test_to_the_installed_version_with_no_pin_says_the_vault_pins_nothing`
  → `test_no_pin_and_no_to_is_refused_and_to_the_installed_version_says_the_vault_pins_nothing` (the refusal runs
  first, so `_uv_calls == []` still holds).
- `test_check_prints_the_plan_and_installs_nothing`, `test_to_an_older_version_says_downgrading`
  → `test_check_prints_the_plan_and_installs_nothing`.
- `test_a_version_pypi_does_not_have_is_refused`, `test_pypi_unreachable_is_refused`
  → `test_a_version_pypi_does_not_have_or_pypi_unreachable_is_refused`.
- `test_check_names_a_leftover_prev_and_exits_as_the_run_would` (3 rows) → same name, one loop.
- `test_uv_exiting_0_without_a_good_install_is_rolled_back` (2 rows) → same name, one loop (each row rolls back
  to the same tree).
- `test_an_install_that_cannot_run_is_rolled_back` (3 rows) → same name, one loop, each fault patched inside
  `monkeypatch.context()`.
- `test_a_leftover_prev_still_in_use_on_windows_is_refused`, `test_a_leftover_prev_is_deleted_first`
  → `test_a_leftover_prev_still_in_use_on_windows_is_refused_else_deleted_first` (refused run first, held via
  `monkeypatch.context()`).
- `test_to_a_version_before_0_10_0_is_refused_and_installs_nothing` (4 rows), `test_a_pin_before_0_10_0_is_refused_like_to`
  → `test_to_or_a_pin_before_0_10_0_is_refused_and_installs_nothing`.
- `test_windows_with_other_erudition_processes_refuses_with_the_raw_uv_line`,
  `test_windows_check_counts_the_processes_and_fails_when_any_run`
  → `test_windows_with_other_erudition_processes_refuses_and_check_counts_them`.
- `test_windows_refuses_when_it_cannot_list_processes_or_start_the_child` (2 rows) → same name, one loop.
- `test_the_child_gives_up_and_changes_nothing` (3 rows) → same name, one loop (the `.prev` the second row makes
  is removed before the third, which ran without one).
- `test_version_prints_and_exits_without_starting_the_server` (2 rows) → same name, one loop.

## Removals

None outright: every test that disappeared is listed above with the test its assertions moved into.

## Fixtures folded

None. No `conftest.py` change.

## Left as is

The rows that change the fixture's state in ways later rows would see stay parametrised:
`test_each_broken_part_gets_its_own_line`, `test_scope_steps_that_cant_finish_say_why`,
`test_a_broken_or_unset_file_gets_its_own_line`, `test_unreadable_settings_or_fragment_fail_and_write_nothing`,
`test_a_failing_claude_mcp_command_fails_the_step`, `test_vault_falls_back_to_the_configured_vault`,
`test_a_manifest_without_hosts_skips_the_host_step`, `test_without_a_vault_or_an_approved_lock_only_the_personal_doctor_runs`,
`test_after_the_install_doctor_and_cleanup_failures_are_reported` (the install succeeds). The four doctor golden-file
tests, every exact-message test and the subprocess tests are untouched.

## Gates

- Full suite with coverage, `env -u CLAUDE_CONFIG_DIR uv run --with pytest-cov pytest -q --cov=erudition --cov-branch --cov-report=term`:
  `1959 passed, 8 skipped, 1 deselected in 503.32s`. Every module's Stmts/Miss/Branch/BrPart equals
  `coverage-13-start.md` (TOTAL `8230 273 2768 100 96%`). (An earlier full run stopped at collection in 1 s on the
  `READABLE_WRITABLE_CASES` import, fixed by keeping the constant; the cluster files were rerun green after the
  last edit, 8 passed for `test_scope.py`.)
- Eval-named tests (`eval-named-tests.md`): 38 names, none missing.
- `uv run ruff check tests`: no issues.
- `measure.py` tests row: 156382 → 155628 tokens; `pytest --co -q | tail -1`: 2042/2043 → 1967/1968.
- mutmut not run (per the brief).
