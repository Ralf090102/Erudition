# v4 acceptance (ticket 09), 2026-12-06

Each historical bug reintroduced on its own scratch branch `v4-acceptance/<bug>` (never committed, deleted after the run), Windows 11, on top of 02–06 and 08.

| Bug | Reintroduced as | Failing check | Command | Failing output |
|---|---|---|---|---|
| Swallowed `sync_memory` exception | `except Exception: pass` around the memory sync in `hooks.stop_payload` | ruff S110 + BLE001 (CI lint job; the PostToolUse hook blocked the edit too) | `ruff check erudition tests` | `S110 try-except-pass detected, consider logging the exception` / `BLE001 Do not catch blind exception: Exception` / `Found 2 errors.` |
| Summariser hang, tree | `_kill_tree` kills the top process only (`proc.kill()`, no `taskkill /T` / `killpg`) | `test_summariser_timeout_kills_the_whole_tree` | `pytest tests/test_review_fixes.py -k whole_tree` | `E assert not True` (the grandchild is alive) / `1 failed` |
| Summariser hang, timeout | `proc.communicate(prompt)` without `timeout=` | R1 (tightened in this ticket, see below) | `pytest tests/test_code_rules.py` | `R1 summarise.py:167: subprocess.Popen waited on without a timeout, or never; …` / `1 failed, 8 passed` |
| `index.lock` race at Stop | `_git_retrying_lock` never retries (`while False:`) | `tests/test_stress.py` (2 runs, both failed) | `pytest tests/test_stress.py` | `⚠️ git add failed: fatal: Unable to create '…/.git/index.lock': File exists.` |
| `DETACHED_PROCESS` console flash (0.5.1) | the 0.5.1 flags `DETACHED_PROCESS \| CREATE_NEW_PROCESS_GROUP \| CREATE_NO_WINDOW` in `launch.py` | `test_launch_has_a_hidden_console` (Windows only) | `pytest tests/test_review_fixes.py -k hidden_console` | `E AssertionError: assert 'True True' == 'True False'` (the child's console is visible) |

**Missed on the first run, then fixed:** the timeout half of the summariser bug passed R1, because R1 accepted a Popen function with *any* bounded wait, and `_run` keeps a bounded `communicate(timeout=5)` in its timeout handler. R1 now requires every `.wait()` and `.communicate()` in the function to pass `timeout=` (plus a rule self-test for that shape); rerun, it fails as shown above.

`git branch | grep v4-acceptance` is empty after the runs; the only change kept is the R1 tightening in `tests/test_code_rules.py`.
