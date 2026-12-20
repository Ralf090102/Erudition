# 03 fixes

Faults left from v15 and v16 that nobody sees. Starts after 01 (P4 rests on 01 §1). Each is fixed test-first: the failing test is shown before the fix.

## Behaviour

1. **P3, change records.** Context-setting change records that were undone and are older than 30 days are removed when a record is written; reading a thread's records no longer reads every record of the account (index by thread, or one folder a thread).
2. **P4, the Compact race.** A question that opens between the "is it waiting" check and the send must not receive the compact text as its answer. Close it the way 01 §1 shows T3 Code allows (check and send as one step, or re-check after the send and say so); if it cannot be closed, the route refuses whenever the answer was "unknown" and the README says what is left.
3. **P5, wall-clock tests.** Every wall-clock assert in `tests/test_thread_hook.py` (four today) measures against an injected clock or a generous bound tied to the timeout under test, so a loaded machine doesn't fail them.
4. **P6, canary.** `PAGE_FILTERS` gains entries for objectives, drafts scoping, `/api/look` and the never-used items, each shown red once with its filter removed.
5. **P7, Ctrl-C on Windows.** A test that runs on the Windows CI runner: start `erudition ui`, send it the console interrupt, assert exit 0 and no `ui.json` left. If the runner can't deliver the interrupt to a child process, say so in the evidence and P7 stays a User-check in 14.

## Files

**May touch:** `erudition/threadpage.py` (`compact`, `setting_events`), `erudition/contextsettings.py`, `tests/test_thread_hook.py`, `tests/test_canary_v6.py`, their test files, a new `tests/test_ui_interrupt.py`.
**Must not touch:** `erudition/ui_static/`, `scripts/`, `erudition/home.py`, `erudition/themes.py`.
