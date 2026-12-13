# Ticket 13 floor: cluster "setup" (setup + upgrade)

Branch `v11/13-setup` from `4f99c6a`. Files: `test_bootstrap.py`, `test_bootstrap_scope.py`,
`test_claude_md_refresh.py`, `test_doctor.py`, `test_doctor_json.py`, `test_doctor_summarizer.py`,
`test_portable_hooks.py`, `test_render_installed.py`, `test_scope.py`, `test_upgrade.py`.

Applied under the coordinator's ruling: a table becomes a loop, or separate tests become one sequential test,
only when the rows share an expensive setup (a vault build, a git repo, a subprocess, a bootstrap run) that is
then built once. Each kept loop or merge below names that setup.

## Numbers

| | before | after |
|---|---|---|
| tests collected (cluster) | 336 | 295 |
| distinct cases checked (cluster) | 336 | 334 |
| tests collected (suite, `pytest --co -q \| tail -1`) | 2042/2043 | 2001/2002 |
| cluster test tokens | 31454 | 30821 |
| `measure.py` tests row: code lines / tokens | 18933 / 156382 | 18861 / 155749 |

Distinct cases: one per parametrised row and per loop row or merged-in test; a loop that existed before counts as
one case on both sides. The two lost cases are `test_bootstrap_scope.py::test_deny_rule_absolute_form`'s two rows,
which are two rows of `test_bootstrap.py::test_vault_rule_per_os`; that table now also asserts each row with `os.name`
faked, which is all the removed test added.

| file | tests | code lines | tokens |
|---|---|---|---|
| `tests/test_bootstrap.py` | 51 → 45 | 600 → 591 | 5154 → 5103 |
| `tests/test_bootstrap_scope.py` | 43 → 36 | 612 → 592 | 4826 → 4621 |
| `tests/test_claude_md_refresh.py` | 14 → 13 | 202 → 196 | 1534 → 1470 |
| `tests/test_doctor.py` | 36 → 35 | 344 → 342 | 2725 → 2711 |
| `tests/test_doctor_json.py` | 41 → 35 | 446 → 433 | 4317 → 4251 |
| `tests/test_doctor_summarizer.py` | 18 → 15 | 183 → 178 | 981 → 893 |
| `tests/test_portable_hooks.py` | 18 → 18 | unchanged | unchanged |
| `tests/test_render_installed.py` | 11 → 11 | unchanged | unchanged |
| `tests/test_scope.py` | 28 → 28 | unchanged | unchanged |
| `tests/test_upgrade.py` | 76 → 59 | 1015 → 998 | 8228 → 8083 |

## Merges kept (old names → new name; the shared setup)

`test_bootstrap.py` (fixture `setup`: a vault build and a fake `claude` on PATH)
- `test_fresh_home_writes_the_user_config`, `test_fresh_home_registers_the_mcp_server`,
  `test_fresh_home_gets_the_claude_md_import`, `test_fresh_home_links_each_vault_skill`,
  `test_fresh_home_gets_the_fragment_with_placeholders_filled`, `test_known_host_is_left_alone`
  → `test_fresh_home_is_set_up`: one bootstrap run, every assertion kept.
- `test_no_vault_found_under_yes_fails`, `test_no_vault_found_asks_for_one`
  → `test_no_vault_found_fails_under_yes_and_asks_for_one_without`: one vault build.

`test_bootstrap_scope.py` (fixture `setup`: a vault build with an approved lock and a fake `claude`)
- `test_scope_bootstrap_builds_the_config_folder`, `test_scope_settings_hooks_deny_and_fragment`,
  `test_mcp_added_with_scope_env_under_the_config_dir`, `test_next_steps_printed`
  → `test_scope_bootstrap_builds_the_config_folder`: one `--scope tuncarp` bootstrap run.
- `test_doctor_scope_all_ok_after_bootstrap`, `test_doctor_scope_flags_vault_project_hooks_a_scope_session_runs`
  → `test_doctor_scope_all_ok_after_bootstrap_then_flags_vault_project_hooks_a_scope_session_runs`: one bootstrap run
  and one doctor run (the second test's first doctor run was the first test).
- `test_personal_bootstrap_refuses_in_a_scope_shell`, `test_personal_doctor_refuses_in_a_scope_shell`
  → `test_personal_bootstrap_and_doctor_refuse_in_a_scope_shell`: one vault build and lock approval.
- `test_deny_rule_absolute_form` (2 rows) → folded into `test_bootstrap.py::test_vault_rule_per_os` (still parametrised,
  4 rows, each now also checked with `os.name` faked).

`test_claude_md_refresh.py` (fixture `acme`: a vault build and a `--scope acme` bootstrap run)
- `test_the_render_is_none_without_a_valid_lock`, `test_session_start_with_a_bad_lock_writes_nothing_and_still_starts`
  → `test_the_render_is_none_without_a_valid_lock_and_session_start_writes_nothing_and_still_starts`.

`test_doctor.py` (fixture `healthy`: a git repo and a bootstrap run)
- `test_a_freshly_bootstrapped_machine_passes_every_check`, `test_doctor_writes_nothing`
  → `test_a_freshly_bootstrapped_machine_passes_every_check_and_doctor_writes_nothing`.

`test_doctor_json.py` (fixture `scoped`: a vault build, an approved lock, a fake `claude`)
- `test_a_bad_manifest_is_a_vault_fail`, `test_a_bad_manifest_caches_nothing_for_the_personal_account`
  → `test_a_bad_manifest_is_a_vault_fail_and_caches_nothing_for_the_personal_account` (both runs kept).
- `test_a_scope_run_caches_under_the_account`, `test_a_personal_json_run_caches_what_it_printed`,
  `test_a_personal_text_run_caches_too`
  → `test_a_scope_run_caches_under_the_account_and_a_personal_run_caches_what_it_printed` (scope run first).

`test_doctor_summarizer.py` (fixture `world`: `healthy`'s git repo and bootstrap run)
- `test_a_claude_that_lists_every_default_option_passes`, `test_the_summarizer_line_comes_right_after_commands`
  → `test_a_claude_that_lists_every_default_option_passes`.
- `test_an_alias_in_a_two_name_entry_is_found`, `test_a_custom_summarizer_is_not_checked`,
  `test_a_summarizer_not_on_path_fails`, `test_an_empty_or_unparsable_summarizer_fails` (2 rows)
  → `test_a_set_summarizer_gets_its_line`, one parametrised table (count unchanged, tokens down).
  `test_another_option_missing_from_help_only_warns` keeps its name (`specs/board.md` v10/02 cites it) and calls the
  table test with its row.

`test_upgrade.py` (fixture `world`: a vault build, an approved lock, a uv tool dir, fake `uv` and `erudition`)
- `test_no_pin_and_no_to_is_refused`, `test_to_the_installed_version_with_no_pin_says_the_vault_pins_nothing`
  → `test_no_pin_and_no_to_is_refused_and_to_the_installed_version_says_the_vault_pins_nothing`.
- `test_check_prints_the_plan_and_installs_nothing`, `test_to_an_older_version_says_downgrading`
  → `test_check_prints_the_plan_and_installs_nothing`.
- `test_a_version_pypi_does_not_have_is_refused`, `test_pypi_unreachable_is_refused`
  → `test_a_version_pypi_does_not_have_or_pypi_unreachable_is_refused`.
- `test_a_leftover_prev_still_in_use_on_windows_is_refused`, `test_a_leftover_prev_is_deleted_first`
  → `test_a_leftover_prev_still_in_use_on_windows_is_refused_else_deleted_first`.
- `test_to_a_version_before_0_10_0_is_refused_and_installs_nothing` (4 rows), `test_a_pin_before_0_10_0_is_refused_like_to`
  → `test_to_or_a_pin_before_0_10_0_is_refused_and_installs_nothing`.
- `test_windows_with_other_erudition_processes_refuses_with_the_raw_uv_line`,
  `test_windows_check_counts_the_processes_and_fails_when_any_run`
  → `test_windows_with_other_erudition_processes_refuses_and_check_counts_them`.

## Loops kept (same name; the shared setup)

- `test_doctor_summarizer.py::test_an_unreadable_help_warns` (3 rows): `world`, a git repo and a bootstrap run.
- `test_doctor_json.py::test_no_cache_for_another_home_a_bad_scope_name_or_an_unknown_account` (4 rows): `scoped`.
- `test_upgrade.py` (all on `world`): `test_check_names_a_leftover_prev_and_exits_as_the_run_would` (3),
  `test_uv_exiting_0_without_a_good_install_is_rolled_back` (2), `test_an_install_that_cannot_run_is_rolled_back`
  (3, each fault inside `monkeypatch.context()`), `test_windows_refuses_when_it_cannot_list_processes_or_start_the_child`
  (2), `test_the_child_gives_up_and_changes_nothing` (3).

## Turned back into parametrize or separate tests (no shared expensive setup)

`test_scope.py::test_readable_writable_truth_table` and the `ERUDITION_SCOPE` tests (whole file restored),
`test_portable_hooks.py::test_stop_survives_garbage_stdin` (whole file restored),
`test_render_installed.py`'s empty-home and corrupt-JSON tests (whole file restored),
`test_doctor.py::test_the_version_fix_is_upgrade_except_on_windows`,
`test_doctor_json.py`'s three early-exit tests (`tmp_path` only),
`test_bootstrap.py::test_vault_rule_per_os`, `test_bootstrap_scope.py::test_identity_warns_only_when_work_and_personal_match`,
`test_upgrade.py::test_version_prints_and_exits_without_starting_the_server` (a subprocess per row, none shared).

## Removals and fixtures

No test removed without its assertions moving into a test named above. No fixture folded; `conftest.py` unchanged.

## Gates

- Cluster files plus `test_access.py` (which imports `test_scope.READABLE_WRITABLE_CASES`), after the ruling:
  `452 passed, 1 skipped`.
- `uv run ruff check tests`: no issues.
- Eval-named tests (`eval-named-tests.md`): 38 names, none missing.
- Full suite with coverage, run before the ruling (`env -u CLAUDE_CONFIG_DIR uv run --with pytest-cov pytest -q
  --cov=erudition --cov-branch --cov-report=term`): `1959 passed, 8 skipped, 1 deselected`, every module's
  Miss and BrPart equal to `coverage-13-start.md` (TOTAL `8230 273 2768 100 96%`). The ruling only restores tests
  from `4f99c6a`, so the suite after it holds a superset of those cases.
- mutmut not run (per the brief).
