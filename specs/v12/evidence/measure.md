# v12/01 measure-windows: evidence

Measure run [49211531275](https://github.com/Ralf090102/Erudition/actions/runs/49211531275) on draft PR #99 (`v12/measure`, head `v12/01: measure workflow`), 2026-12-14, `windows-latest`, every job installed with `pip install -e . --group dev pytest-xdist pytest-timeout` (pytest-xdist 3.9.0, pytest-timeout 2.4.0, timeout method `thread`). `PYTEST_SECONDS` is wall time around the pytest command; job seconds are `started_at` → `completed_at` from the jobs API.

## Timings

| Job | Python | Result | pytest s | Job s | Workers |
|---|---|---|---|---|---|
| serial 1 (`--durations=50`) | 3.13 | 2017 passed, 25 skipped, 1 deselected | 603 | 654 | 1 |
| xdist 1 | 3.13 | 2017 passed, 25 skipped | 432 | 485 | 4 workers [2042 items] |
| xdist 2 | 3.13 | 2017 passed, 25 skipped | 365 | 415 | 4 [2042] |
| xdist 3 | 3.13 | **1 failed**, 2016 passed, 25 skipped | 1308 | 1460 | 4 [2042] |
| xdist 4 | 3.13 | 2017 passed, 25 skipped | 287 | 330 | 4 [2042] |
| xdist 5 | 3.13 | 2017 passed, 25 skipped | 405 | 456 | 4 [2042] |
| xdist 1 | 3.11 | 2017 passed, 25 skipped | 349 | 397 | 4 [2042] |
| temp-d 1 (TEMP, TMP, `--basetemp` on `D:\t`) | 3.13 | 2017 passed, 25 skipped | 170 | 219 | 4 [2042] |
| temp-d 2 | 3.13 | 2017 passed, 25 skipped | 174 | 224 | 4 [2042] |
| temp-d 3 | 3.13 | 2017 passed, 25 skipped | 154 | 201 | 4 [2042] |
| devdrive 1 (trusted ReFS Dev Drive `E:`, `setup-dev-drive` v4.1.0) | 3.13 | 2017 passed, 25 skipped | 140 | 191 | 4 [2042] |
| devdrive 2 | 3.13 | 2017 passed, 25 skipped | 232 | 295 | 4 [2042] |
| devdrive 3 | 3.13 | 2017 passed, 25 skipped | 173 | 240 | 4 [2042] |

Medians (py3.13): serial 603 s; xdist on `C:` 405 s; temp-d 170 s; devdrive 173 s (plus ~8 s to create the drive).

## D5 verdict

- **TEMP on `D:` kept.** `D:` exists on `windows-latest` today. Median 170 s vs 405 s for xdist on `C:`: 58% faster (bar: 15%), and the spread is narrow (154–174 s) where `C:` ranged 287–1308 s.
- **Dev Drive dropped.** Median 173 s: no faster than `D:`, a wider spread (140–232 s), and it adds a third-party action and a drive-creation step.

So the Windows cost was the temp-file disk, not process count: xdist alone gave 1.5x, `D:` on top 3.5x over serial.

## Flake list

One failure in 12 xdist runs:
- `tests/test_model_concurrency.py::test_writers_never_lose_an_acknowledged_write` (xdist 3, `C:`): `[gw0] node down: Not properly terminated`, then `worker 'gw0' crashed`. 65 s serially; under xdist on `C:` it passed 300 s and pytest-timeout's thread method ended the worker (`replacing crashed worker gw0`; the run then took 1308 s). This is what a Windows timeout looks like (02's edge case). It is already in the D8 `serial` group; no run on `D:` or the Dev Drive failed. No other failure.

## Count baseline (latest green `main` Tests run before v12: [49195687682](https://github.com/Ralf090102/Erudition/actions/runs/49195687682), `94af856`)

| Cell | Passed | Skipped | Deselected | pytest s |
|---|---|---|---|---|
| windows 3.13 | 2017 | 25 | 1 | 763.70 |
| windows 3.11 | 2017 | 25 | 1 | 826.19 |
| macos 3.13 | 2034 | 8 | 1 | 204.44 |
| macos 3.11 | 2034 | 8 | 1 | 210.86 |
| ubuntu 3.13 | 2027 | 15 | 1 | 127.86 |
| ubuntu 3.11 | 2027 | 15 | 1 | 146.50 |

The Measure runs' counts match the Windows rows in every job but the failed one.

## The `serial` group (D8) against the parallel time

From the serial run's slowest 50 (the group's tests below the top 50 each take under 1.5 s):

| File | Seconds in the top 50 |
|---|---|
| `test_model_concurrency.py` | 65.1 |
| `test_concurrency_accounts.py` | 31.0 (14.9 + 12.9 + 1.7 + setup) |
| `test_stress.py` | 16.1 |
| `test_single_lock.py` | none in the top 50 |

About 112 s on one worker against a ~170 s parallel pytest on `D:`: over half. Under D8, 03 has to split the group before its merge.

## Slowest 50 (serial, py3.13, `C:`)

```
65.07s call     tests/test_model_concurrency.py::test_writers_never_lose_an_acknowledged_write
16.14s call     tests/test_stress.py::test_real_processes_lose_nothing
14.88s call     tests/test_concurrency_accounts.py::test_without_the_vault_lock_a_line_is_lost
12.89s call     tests/test_concurrency_accounts.py::test_two_accounts_and_the_stop_loop_lose_nothing
12.15s call     tests/test_bootstrap_scope.py::test_unscoped_erudition_hooks_are_dropped_and_doctor_flags_them
7.52s call     tests/test_release_check.py::test_changes_version_refuses_a_shallow_boundary_instead_of_calling_it_a_root
6.82s call     tests/test_release_check.py::test_decide_command_dispatch_on_a_commit_that_changes_the_version_publishes
5.14s call     tests/test_git_sync.py::test_stop_warns_when_the_index_lock_never_clears
5.09s call     tests/test_dailynote.py::test_a_reader_looping_during_rewrites_never_sees_a_torn_note
4.49s call     tests/test_canary_v6.py::test_a_zone_name_in_refusal_text_is_caught
4.46s call     tests/test_canary_v6.py::test_decide_ignoring_deny_reaches_the_deny_marker
4.31s call     tests/test_release_check.py::test_decide_command_dispatch_on_a_release_pr_merge_publishes
4.28s call     tests/test_canary_v6.py::test_written_deny_rules_hold_only_paths
4.25s call     tests/test_canary_v6.py::test_every_allowed_marker_is_reached[acme]
4.20s call     tests/test_release_check.py::test_decide_command_an_ordinary_merge_after_an_untagged_release_merge_defers_to_it
4.17s call     tests/test_canary_v6.py::test_every_allowed_marker_is_reached[tuncarp]
4.16s call     tests/test_canary_v6.py::test_no_account_reaches_what_it_is_not_granted[tuncarp]
4.11s call     tests/test_canary_v6.py::test_no_account_reaches_what_it_is_not_granted[acme]
4.04s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[access.current_account]
3.89s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[AccountView.decision]
3.89s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[access_cli.export_log_lines]
3.85s call     tests/test_canary_v6.py::test_a_widened_live_manifest_without_approve_changes_nothing
3.72s call     tests/test_release_check.py::test_decide_command_an_ordinary_merge_after_a_release_merge_whose_tests_failed_goes_red
3.57s call     tests/test_canary.py::test_every_allowed_marker_is_reachable
3.45s call     tests/test_canary.py::test_scope_mode_never_outputs_a_canary
3.45s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[hooks.scope_skips_mirror]
3.40s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[digest.scope_session_filter]
3.34s call     tests/test_release_check.py::test_decide_command_the_version_change_itself_without_a_release_pr_is_still_unpublished
3.34s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[server._visible]
3.27s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[logline.read_log_lines project filter]
3.26s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[hooks.scope_brief]
3.26s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[hooks.scope_status]
3.19s call     tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[pending.scope_lines]
3.16s call     tests/test_review_fixes.py::test_summariser_timeout_kills_the_whole_tree
2.20s call     tests/test_release_check.py::test_decide_command_refuses_a_dispatch_on_an_ordinary_commit_over_an_unpublished_release
2.00s call     tests/test_render_installed.py::test_a_hanging_version_is_cut_at_the_timeout
1.95s call     tests/test_readme_examples.py::test_every_access_command_runs_as_shown
1.83s setup    tests/test_release_check.py::test_decide_command_dispatch_on_a_commit_that_changes_the_version_publishes
1.80s setup    tests/test_canary_v6.py::test_decide_ignoring_deny_reaches_the_deny_marker
1.79s call     tests/test_render_dashboard.py::test_repo_forms
1.76s call     tests/test_release_check.py::test_changes_version_turns_a_git_failure_into_a_refusal
1.74s call     tests/test_release_check.py::test_gather_annotated_tag_is_peeled
1.66s call     tests/test_concurrency_accounts.py::test_a_lock_revoking_write_mid_run_refuses_later_writes_whole
1.61s setup    tests/test_canary_v6.py::test_a_lock_with_conflict_markers_makes_every_call_refuse
1.61s call     tests/test_release_check.py::test_remote_tag_commit_absent_lightweight_and_annotated
1.60s setup    tests/test_canary_v6.py::test_a_stale_deny_list_after_a_revoke_is_fixed_at_session_start
1.60s setup    tests/test_concurrency_accounts.py::test_a_lock_revoking_write_mid_run_refuses_later_writes_whole
1.58s setup    tests/test_canary.py::test_bite_each_filter_removed_fails_the_sweep[hooks.scope_brief]
1.52s setup    tests/test_canary_v6.py::test_no_account_reaches_what_it_is_not_granted[acme]
1.51s call     tests/test_release_check.py::test_decide_command_released_from_follows_main_not_the_release_branch
```
