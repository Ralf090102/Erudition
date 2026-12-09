# 03 ci-flakes

**Goal:** the three CI flakes in `specs/backlog.md` stop costing reruns.

## Behaviour

1. **`tests/test_prescan.py::test_a_missing_repo_is_reported_not_skipped`** (macOS 3.11, PR #62).
   - **Cause:** removing the test repo raced git's detached auto-maintenance, which writes `.git/objects/maintenance.lock`.
   - **Fix:** there is no shared repo-init helper (about 19 test files call `git init` themselves), so add an autouse fixture in `tests/conftest.py`. It sets `GIT_CONFIG_COUNT` / `GIT_CONFIG_KEY_n` / `GIT_CONFIG_VALUE_n` for `maintenance.auto=false` and `gc.auto=0` in the environment of every test, so every git process the tests start (subprocesses included) inherits them. If a test already sets `GIT_CONFIG_COUNT`, the fixture appends to it rather than clobbering it.
2. **`tests/test_server_scope.py::test_search_hides_personal_hits`** (Windows 3.13, PR #65).
   - **Cause:** a search slower than `_SLOW_SEARCH_THRESHOLD_SECONDS` appends the slow-search notice to the text the test compares.
   - **Fix:** the test pins the threshold high with `monkeypatch`, and its comparison stays as strict as it is. Check the other tests in that file for the same exposure and pin them the same way.
3. **`tests/test_stress.py`** (macOS and Windows CI). Three symptoms: a stale `.erudition/log.lock` after the killed lock holder, a Stop-hook `git commit failed` when the obsidian-git loop commits between add and commit, and the 60 s cap.
   - **Time box: two hours.** Within it, decide whether the lock and the commit race are each a real bug or test timing. The lock is `logline.file_lock`, and the commit path is in `erudition/git_utils.py`.
   - **A real bug:** fix it in that module, with a regression test that fails before the fix.
   - **Test timing:** fix the test.
   - **Still unclear when the box ends:** write the findings into the existing `test_stress` entry in `specs/backlog.md` and leave the test as is.

## Files

**May touch:** `tests/conftest.py`, `tests/test_prescan.py`, `tests/test_server_scope.py`, `tests/test_stress.py`, a new `tests/test_ci_flakes.py`, `erudition/logline.py` (the lock helper only) and `erudition/git_utils.py` (the commit path only), each only for a confirmed real bug with a regression test, and `specs/backlog.md` (the three entries).
**Must not touch:** any other test file (01 and 02 own `test_access_cli.py`, `test_doctor.py`, `test_smoke.py` in wave 1), `erudition/access_cli.py`, `erudition/doctor.py`, `erudition/hooks.py`, `erudition/bootstrap.py`. A real bug in `hooks.py`'s Stop path goes to the backlog, not into this ticket.

**Depends on:** none.
