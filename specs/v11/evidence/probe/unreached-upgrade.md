# Unreached statements: group "upgrade" (base c779cc5)

Input: `specs/v11/evidence/probe/unreached/upgrade.tsv` (97 rows, lines at 4936cc1). `erudition/upgrade.py` at c779cc5 is
identical to 4936cc1, so the line numbers hold. This branch changes only `tests/test_upgrade.py`; no statement was
deleted. Coverage after the change (`coverage run -m pytest tests/test_upgrade.py`, macOS, Python 3.11): missing only
200-211, 267-273, 282-339 and 730 (the `__main__` guard, not in the input), all accounted for below.

Bite runs: each statement replaced by `pass` (or the closest mutation named in the row), the named tests run with `-x`,
the file restored. Script: the scratchpad's `bite.py`; every row marked "bites" failed its tests and passed again after
the restore.

## erudition/upgrade.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 136 | external | `uv tool install` times out; user-visible (`install failed (uv timed out after 600 s); restored …`, exit 1, tree unchanged) | pinned: `test_an_install_that_cannot_run_is_rolled_back[_run-error0-…]`, bites |
| 138 | external | uv can't start (OSError); user-visible message, rollback | pinned: same test, `_run-error1` case, bites |
| 154 | external | copying the shim aside fails; user-visible, rollback | pinned: same test, `copy2` case, bites |
| 170 | gap-high | `.prev` exists when the child starts: two quick Windows runs launch two children; the second finds the first's `.prev`. The guard is what keeps the only good install from being clobbered | pinned: `test_the_child_gives_up_and_changes_nothing[prev-exists]` (log line, tree unchanged), bites |
| 174 | gap-low | tool folder gone when the child renames it (real input: folder removed) | pinned: `test_the_child_gives_up_and_changes_nothing[folder-gone]`, bites |
| 188 | external | an interrupt (KeyboardInterrupt) during install whose restore also fails; user-visible as the traceback's note with the repair line | pinned: `test_an_interrupted_install_whose_restore_fails_notes_the_manual_line` (asserts `__notes__`), bites |
| 198-211 | windows | Windows `_alive`. Reached on Windows CI by `test_the_child_script_runs_alone_on_a_bare_interpreter` (child waits on an exited pid whose Popen handle is still open: 204, 205, 207-211) and by `test_alive_tells_a_running_pid_from_an_exited_one` (own pid: still active; exited pid: exit code 0) | reached; 206 (OpenProcess fails: protected or vanished pid) left: needs a pid Windows refuses to open, no portable test input |
| 212-213, 215 | reached | coverage blind spot: run by the bare-interpreter child (`-I`, no coverage), exited `--wait` pid → ProcessLookupError | `test_the_child_script_runs_alone_on_a_bare_interpreter` (215 → `pass`: child waits 60 s and gives up, test fails, bites); also `test_alive_tells_…` |
| 217 | gap-low | a pid this user may not signal (PermissionError) still counts as alive | pinned: `test_alive_tells_a_running_pid_from_an_exited_one` (`_alive(1)`, POSIX only), mutation `return False` bites (`pass` would be equivalent: falls to 218's `return True`) |
| 218 | gap-low | a signalable live pid | pinned: same test (`_alive(os.getpid())`), bites |
| 255-256 | external | the Toolhelp snapshot fails in the child; user-visible log line, nothing changed | pinned: `test_the_child_gives_up_and_changes_nothing[no-listing]` (injected `processes`), bites |
| 267-273 | reached | coverage blind spot: `child_main` is the bare-interpreter child's entry | `test_the_child_script_runs_alone_on_a_bare_interpreter` (273 → `return 0 or (…)`: bites) |
| 282-339 | windows | Toolhelp lister. Reached on Windows CI by `test_the_lister_runs_on_every_platform` and `test_the_windows_lister_finds_this_process_and_its_parent_chain` (skipif non-Windows); 316 hit by pid 0 (Idle), which OpenProcess refuses | reached. 321 (image query fails on an opened process) and 328 (snapshot fails) left: OS failures only ctypes can fake; 328's handling is pinned at its two callers (rows 255, 662) |
| 375 | gap-high | `pypi_has` on a 200 (the happy path) | pinned: extended `test_pypi_lookup_maps_404_to_false_and_other_errors_to_unreachable`, bites |
| 379 | external | PyPI answers 503; user-visible via `PyPI unreachable (HTTP 503)` | pinned: same test, bites |
| 383 | external | OSError/ValueError (timeout) from urlopen | pinned: same test, bites |
| 392 | gap-low | no `pyvenv.cfg` | pinned: extended `test_the_base_interpreter_comes_from_pyvenv_cfg`, bites |
| 400 | gap-low | fallback to `sys._base_executable` | pinned: same assertion, bites |
| 406-407 | gap-low | `held_by_a_process` off Windows; no test called the real function (tests inject `in_use`) | pinned: `test_a_held_launcher_is_seen_only_on_windows` (refusing `os.open` + platform linux → False), bites |
| 408-410, 413 | gap-high | the Windows refusal that protects a `.prev` an old session holds; runs everywhere with `sys.platform` patched to `win32` and a refusing `os.open` | pinned: same test, 413 bites |
| 415 | gap-low | `pythonw.exe` missing → next name | pinned: same test, bites |
| 416 | gap-low, left | `os.close(fd)` after a successful open: removing it leaks an fd, which no assertion can observe | reached by the same test; mutation survives (equivalent) |
| 417 | gap-low | nothing holds the launcher | pinned: same test, bites |
| 451 | reached at base | `_pin` with no vault | `test_without_a_vault_or_an_approved_lock_only_the_personal_doctor_runs[no-vault]` (added in ffd39ea, after the probe) |
| 456 | reached at base | strict manifest refusal | `test_to_with_an_unreadable_manifest_proceeds_as_no_pin` (extended in ffd39ea) |
| 477 | external | `uv tool dir` can't start; user-visible refusal | pinned: extended `test_uv_missing_is_refused`, bites |
| 479 | reached at base | `uv tool dir` exits non-zero | `test_uv_missing_is_refused` (extended in ffd39ea) |
| 502 | gap-high | unreadable receipt (real input: malformed TOML) → refusal | pinned: extended `test_no_receipt_is_not_a_uv_tool_install`, bites |
| 507 | gap-low | receipt that doesn't name `erudition-mcp` reads as pypi | pinned: extended `test_an_editable_receipt_is_a_source_install`, bites |
| 528 | external | the background log can't be renamed to `.seen`; user-visible ⚠️ line | pinned: `test_a_log_that_cannot_be_marked_seen_is_printed_with_a_warning` (real input: `.seen` is a non-empty folder), bites |
| 543 | external | restoring an interrupted run's `.prev` fails; user-visible refusal, nothing touched | pinned: `test_an_interrupted_run_that_cannot_be_restored_is_refused` (`os.rename` faked), bites |
| 563 | reached at base | `_scoped_accounts` with no vault | ffd39ea's `[no-vault]` case |
| 569 | reached at base | no approved lock | ffd39ea's `[vault-without-lock]` case |
| 610 | external | doctor times out; user-visible line and exit 1 | pinned: `test_after_the_install_doctor_and_cleanup_failures_are_reported[timeout]`, bites |
| 612 | external | doctor can't start | pinned: same test `[unstartable]`, bites |
| 662 | external | process listing fails in the parent; user-visible refusal | pinned: `test_windows_refuses_when_it_cannot_list_processes_or_start_the_child[processes]`, bites |
| 695 | external | detached start fails; user-visible refusal | pinned: same test `[launch]`, bites |
| 704 | external | a good install whose `.prev` can't be deleted; user-visible ⚠️ line | pinned: `test_after_the_install_doctor_and_cleanup_failures_are_reported[prev-undeletable]`, bites |

## Counts (the 97 input rows)

| verdict | rows | which |
|---|---|---|
| windows, reached on Windows CI | 46 | 198-211 except 206 (10 rows), 282-339 except 321, 328 (36 rows) |
| windows, left (OS failure, no test input) | 3 | 206, 321, 328 |
| reached (coverage blind spot: the bare-interpreter child) | 10 | 212, 213, 215, 267-273 |
| reached at base (pinned by ffd39ea after the probe) | 5 | 451, 456, 479, 563, 569 |
| gap-high, pinned | 7 | 170, 375, 408, 409, 410, 413, 502 |
| gap-low, pinned | 10 | 174, 217, 218, 392, 400, 406, 407, 415, 417, 507 |
| gap-low, left | 1 | 416 |
| external, pinned | 15 | 136, 138, 154, 188, 255, 379, 383, 477, 528, 543, 610, 612, 662, 695, 704 |
| dead | 0 | |

No bugs found. No dead code: every row has an input or an OS failure that reaches it.

## Tests

Added (9 functions): `test_an_install_that_cannot_run_is_rolled_back` (3 cases),
`test_an_interrupted_install_whose_restore_fails_notes_the_manual_line`,
`test_after_the_install_doctor_and_cleanup_failures_are_reported` (3 cases),
`test_windows_refuses_when_it_cannot_list_processes_or_start_the_child` (2 cases),
`test_the_child_gives_up_and_changes_nothing` (3 cases), `test_a_log_that_cannot_be_marked_seen_is_printed_with_a_warning`,
`test_an_interrupted_run_that_cannot_be_restored_is_refused`, `test_alive_tells_a_running_pid_from_an_exited_one`,
`test_a_held_launcher_is_seen_only_on_windows`; plus a `_raise` helper.

Extended (assertions appended, none changed): `test_no_receipt_is_not_a_uv_tool_install`,
`test_an_editable_receipt_is_a_source_install`, `test_uv_missing_is_refused`,
`test_pypi_lookup_maps_404_to_false_and_other_errors_to_unreachable`, `test_the_base_interpreter_comes_from_pyvenv_cfg`.

What the fakes stand in for: uv's timeout and missing binary, a failing `shutil.copy2`/`shutil.rmtree`/`os.rename`, the
Toolhelp snapshot, the detached launcher and the doctor subprocess. A pass shows the handling; it does not show those
failures happen the way faked on a real machine. The Windows-branch `held_by_a_process` test fakes the sharing
violation with a refusing `os.open`.

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: `1975 passed, 8 skipped, 1 deselected in 393.90s`
- `uv run ruff check erudition tests scripts specs/v11`: `No issues found`
- `uv run mypy erudition`: `Success: no issues found in 35 source files`
- `oracle.py check`: `oracle: identical`
- `oracle.py strings`: `strings: 438 gone or fewer, 343 new or more`. `erudition/` is unchanged on this branch
  (`git diff --stat c779cc5 -- erudition` is empty), so every line comes from the base, including the four that name
  upgrade (`-upgrade.log.seen`, the doctor fix line, `❌ upgrade: couldn't start the background install (`).
- `measure.py --files`: `erudition/upgrade.py 730 596 4676 83`, unchanged from the base.
