# Unreached statements, group "hooks" (base c779cc5)

Modules: `hooks.py`, `logline.py`, `digest.py`, `dailynote.py`, `state.py`, `pending.py`. Input rows are from
`unreached/<module>.tsv` (line numbers at 4936cc1); "base" is the line at c779cc5, found by text.

**Re-measured at the base** with the suite under coverage (subprocess patch, `--cov-context=test`, macOS, Python 3.11;
stress, smoke, model-concurrency and the fts5 test left out, as the probe did): 1956 passed. A row a test runs at the
base is "reached", with the first test coverage names for it.

Bite runs: each pinned statement was replaced by `pass` (or the mutation named) in a temporary copy of the module,
the pinning test run, the file restored. "timed out" means the mutation turned a give-up into an endless retry, which
the test sees as a hang (killed at 60 s).

## hooks.py

| lines (4936cc1 → base) | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 93 → 93 | reached | | `test_hooks.py::test_session_start_payload_reads_configured_note` |
| 104 → 104 | reached | | `test_hooks.py::test_run_hook_cli_unknown_subcommand_returns_empty_payload` |
| 368 → 367 | gap-low, left | `_inside` gets ValueError only for a cwd holding a NUL byte (checked: `Path("/tmp/a\0b").resolve()` raises ValueError), which Claude Code never sends; the hook then launches the digest as for any cwd outside the vault | none |
| 373, 375 → 372, 374 | external | `hooks._launch` is the frozen seam every test swaps so no real detached digest starts; calling it starts a real background process. `launch.launch_detached` itself is run by `test_review_fixes.py::test_launch_passes_the_vault` | none |
| 433 → 432 | reached | | `test_digest_hooks.py::test_session_start_without_automation_adds_nothing[False]` |
| 439 → 438 | gap-high, pinned | SessionStart's ⚠️ line when the backfill can't start (fail open, user-visible) | new `test_digest_hooks.py::test_session_start_keeps_its_context_when_the_backfill_and_the_nudges_fail`; bite: 1 failed |
| 443 → 442 | gap-high, pinned | SessionStart's ⚠️ line when the nudges raise | same test; bite: 1 failed |
| 523 → 522 | gap-high, pinned | `--scope=<name>`: without it the flag is ignored and the hook runs personal | `test_hooks_scope.py::test_unknown_scope_exits_0_with_no_output` (+1 call with `--scope=nope`); bite: 1 failed |
| 542, 543-545, 546 → 541-545 | reached | | `test_hooks_scope.py::test_a_refused_hook_is_logged` |
| 609 → 606 | dead, deleted | `doctor_line`'s last `return line` runs only if `build(short, 0)` is over 200 bytes. `short` holds no account name; with count 0 the line is `doctor (<age>): +N more → run erudition doctor --scope <this scope> from the personal account` (about 110 bytes even at `3652058d ago, stale`), or a fixed missing/unreadable/no-problems line. The loops became one `next(...)` over the same candidates in the same order | `hooks.py` `doctor_line`; `test_doctor_brief.py` 29 passed |
| 684 → 681 | reached | | `test_hooks_scope.py::test_oversize_brief_is_capped_and_keeps_the_header` |
| 721 → 718 | reached | | `test_hooks_scope.py::test_cwd_outside_projects_root_gets_the_index_note` |
| 736 → 733 | gap-low, left | `_project_note` finds no note only for a project the account may log to but not read (`view.projects` and the candidates cover the same depth-1/2 notes). The statement is the function's implicit end: `pass` changes nothing | none |
| 839 → 836 | gap-low, pinned | a board with no ready row gives no "Next ticket" line. `pass` is equivalent (implicit `None`), so the bite used `return "x"` | `test_hooks_scope.py::test_a_linked_worktree_gets_its_main_checkouts_brief` (+2 lines: 03 done → no Next ticket); bite: 1 failed |
| 898, 900, 901 → 895-898 | reached | | `test_hooks_scope.py::test_a_manifest_outside_the_vault_never_holds_the_stop` |
| 975 → 972 | dead, deleted | a bare annotation (`lock: AccessTable \| LockProblem`) compiles to no bytecode; mypy infers the same union from `access.load_lock` | `hooks.py` `_account_of`; mypy: Success |
| 1069 → 1064 | reached | | `test_denyrules.py::test_one_unreadable_settings_file_does_not_stop_the_others` |
| 1178, 1179 → 1173, 1174 | reached | | `test_hooks_scope.py::test_a_refused_hook_is_logged` |

## logline.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 105 | gap-low, pinned | a non-UTF-8 Daily is skipped by `read_log_lines` (docstring: "Unreadable Dailies are skipped"); `pass` leaves `text` unbound | `test_bug_sweep_v6.py::test_recent_log_matches_a_project_spelled_in_another_case` (+2 lines); bite: 1 failed |
| 109 | reached | | `test_server_scope.py::test_recent_log_personal_mode_sees_everything` |
| 201 | reached | only by a test: `upsert_log_line`'s one caller (`digest_git`) always passes `gitsource.rollup_id(...)`, which is never empty (`git-YYYYMMDD-<slug or "repo">`). Dead by plan A16, but deleting it means deleting `test_upsert_validates`'s assertion: left for ticket 13 | `test_review_fixes.py::test_upsert_validates` |
| 313 | gap-low, left | `_resolves` with an empty target (project `#x` or `\|x`): without it the name is `.md`, which `rglob` matches only if the vault holds a file literally named `.md`, so the warning is the same | none |
| 330, 332-339, 341 (10 rows) | windows, reached | `_pid_alive`'s Windows branch. `test_single_lock.py::test_pid_alive` runs on every OS (no skipif): its exited pid makes `OpenProcess` fail (335-336), its live pids run 337-341 | `test_single_lock.py::test_pid_alive` (Windows CI) |
| 347 | gap-low, pinned | `os.kill` refused (another user's process) counts as alive. `pass` falls through to the same `return True`, so the bite removed the `except PermissionError` clause | `test_single_lock.py::test_pid_alive` (+`_pid_alive(1)` off Windows); bite: 1 failed. Does not bite when the suite runs as root |
| 414, 416 | external | the heartbeat's `os.utime` failing (lock gone or refused); the thread stops or retries, nothing user-visible | none |
| 427 | reached | | `test_single_lock.py::test_releasing_retries_a_refused_delete_and_never_removes_the_next_holders_lock` |
| 428 | windows, pinned | release gives up on a delete Windows keeps refusing; no Windows test reaches it | new `test_single_lock.py::test_windows_refusals_are_retried_then_surface`; bite: timed out |
| 429 | reached | | same as 427 |
| 431 | external | deleting a lock that is already gone; nothing user-visible | none |
| 459, 460 | windows, pinned | `O_EXCL` create refused while the last holder's delete is pending: retried, then re-raised past the timeout | new `test_windows_refusals_are_retried_then_surface`; bite: removing the clause 1 failed, `raise`→`pass` timed out |
| 461 | windows, left | run by the same test now, but it is the retry's pacing sleep: `pass` only changes timing, no assertion can see it | none |

## digest.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 132, 133 | reached | | `test_digest.py::test_backfill_skips_quiet_window_and_advances` |
| 177 | gap-high, pinned | the report's fallback count when the summarizer fails | new `test_digest.py::test_each_failure_is_reported_and_the_run_carries_on`; bite: 1 failed |
| 187, 188 | reached | | `test_digest.py::test_a_draft_the_interface_refuses_is_an_error_and_retried` |
| 209 | gap-low, left | a scoped transcript with no cwd (`project_for` drops it, then this); the `scope is None` half is unreachable from the one caller but narrows `ctx.scope` for mypy | none |
| 213 | gap-low, left | a scoped session in the vault: `project_for` drops it, and this keeps the shared-repo lookup from claiming it. Pinning needs a scoped vault-cwd transcript, a new scenario | none |
| 216 | reached | | `test_hooks_scope.py::test_a_shared_repo_session_logs_to_its_project_with_the_account_tag` |
| 228 | gap-low, left | a shared zone whose repo name matches none of its notes; needs a new zone/repo scenario in the scoped world, more than a parametrize case | none |
| 274 | gap-high, pinned | a commit line the interface refuses (vault without `auto:git`) is an error in the report | new test; bite: 1 failed |
| 279 | external, pinned | storing the counted commits fails (OSError faked); user-visible report error | new test; bite: 1 failed |
| 294 | external | a transcript removed between the listing and its `stat`; it is skipped, nothing shown | none |
| 314 | gap-high, pinned | `--session` for an id with no transcript | new test; bite: 1 failed |
| 327 | external, pinned | the git pass raising (faked) is a report error and the sessions are kept | new test; bite: 1 failed |
| 343 | external, pinned | one session's digest raising (faked) is a report error; the others still run | new test; bite: 1 failed |
| 389, 393 | reached | | `test_digest.py::test_cli_off_and_automation_env` |
| 407 | gone at base | an earlier v11 branch replaced the `raise` with `assert isinstance(lock, access.AccessTable)` (`run_as` already refuses a named account on a lock that is no table) | none |
| 411 → 410 | reached | | `test_hooks_scope.py::test_unknown_scope_digest_fails_cleanly` |
| 432, 433 → 431, 432 | gap-high, pinned | `digest --stats` with no usable vault: ⚠️ line, exit 1 | `test_verdicts.py::test_stats_with_no_file` (+3 lines); bite: 1 failed each |

## dailynote.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 59 | windows, pinned | a read Windows keeps refusing (rename in flight) is re-raised past the retry window | new `test_single_lock.py::test_windows_refusals_are_retried_then_surface`; bite: timed out |
| 178 | reached | | `test_pending.py::test_the_pending_section_keeps_one_blank_line_before_a_heading` |
| 195 | reached | | same |

## state.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 65 → 64 | gap-high, pinned | a corrupt `last_run` reads as no last run (module docstring: reads never fail); the backfill then starts `backfill_days` back. `pass` leaves `stamp` unbound | new `test_digest.py::test_each_failure_is_reported_and_the_run_carries_on` (`report.since`); bite: 1 failed |

## pending.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 186, 196, 208, 259, 260 | reached | | `test_pending.py::test_resolve_keeps_the_draft_for_edits_it_cannot_use_and_reports_an_id_named_twice` |
| 252, 253 | external, pinned | the Daily turns unreadable between `list_pending` and the locked read (the race is faked by corrupting it right after the listing); reported as unreadable, nothing written | `test_review_fixes.py::test_resolve_skips_unreadable_daily` (+12 lines); bite: 1 failed each |
| 310, 311 | gap-high, pinned | `erudition pending` with no usable vault: ⚠️ line, exit 1 | `test_pending.py::test_cli_approve_all_list_days_and_usage` (+3 lines); bite: 1 failed each |
| 313, 314 | reached | | `test_pending.py::test_cli` |

## Counts (84 rows)

| verdict | rows |
|---|---|
| reached at base (tests added after 4936cc1) | 35 |
| windows, reached by a test Windows CI runs | 10 |
| gap-high, pinned | 11 |
| gap-low, pinned | 3 |
| external, pinned (user-visible) | 5 |
| windows, not reached on Windows, pinned | 4 |
| gap-low, left | 6 |
| external, left (not user-visible, or a real spawn) | 6 |
| windows, left (pacing sleep) | 1 |
| dead, deleted | 2 |
| gone at base | 1 |

No bugs found.

## Tests

New functions (3): `test_digest_hooks.py::test_session_start_keeps_its_context_when_the_backfill_and_the_nudges_fail`,
`test_single_lock.py::test_windows_refusals_are_retried_then_surface`,
`test_digest.py::test_each_failure_is_reported_and_the_run_carries_on`.

Extended (7, assertions added only): `test_hooks_scope.py::test_unknown_scope_exits_0_with_no_output`,
`test_hooks_scope.py::test_a_linked_worktree_gets_its_main_checkouts_brief`,
`test_bug_sweep_v6.py::test_recent_log_matches_a_project_spelled_in_another_case`, `test_single_lock.py::test_pid_alive`,
`test_verdicts.py::test_stats_with_no_file`, `test_pending.py::test_cli_approve_all_list_days_and_usage`,
`test_review_fixes.py::test_resolve_skips_unreadable_daily`.

## Gates

```
env -u CLAUDE_CONFIG_DIR uv run pytest -q
1962 passed, 8 skipped, 1 deselected in 391.69s (0:06:31)

uv run ruff check erudition tests scripts specs/v11
Ruff: No issues found

uv run mypy erudition
Success: no issues found in 35 source files

env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check
oracle: identical

uv run python specs/v11/oracle.py strings
identical to its output at c779cc5 (diffed): no string added or removed by this branch

uv run python specs/v11/measure.py --files        code  tokens (base → this branch)
erudition/hooks.py                                 778 → 773   6617 → 6612
erudition/{digest,logline,pending,dailynote,state}.py unchanged
```
