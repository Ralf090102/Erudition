# 09 acceptance-bugs

**Goal:** the version's acceptance test (decision Q4): each historical bug, reintroduced on a scratch branch, fails at least one check. The summariser bug has two halves and both are reintroduced separately.

| Bug | Reintroduce | Expected to fail |
|---|---|---|
| Swallowed `sync_memory` exception (a bare `except: pass` hid a misconfiguration) | an `except Exception: pass` around the memory sync in `hooks.py` | ruff `BLE001`/`S110` (CI lint job and the PostToolUse hook) |
| Summariser hang, tree (only the top process died on timeout, 0.5.2) | replace `_kill_tree` with killing the top process only | `test_summariser_timeout_kills_the_whole_tree` |
| Summariser hang, timeout | remove the `timeout=` from the summariser's wait | R1 |
| `index.lock` race at Stop | remove `_git_retrying_lock`'s retry | 04 stress test (the competing git process makes the Stop hook print a git failure warning) |
| `DETACHED_PROCESS` console flash (0.5.1) | restore the old launch flags in `launch.py` | the Windows hidden-console test |

**Procedure:** one branch per bug, `v4-acceptance/<bug>`, never merged, deleted afterwards. A bug that no check catches gets a new check in this ticket (Amendment), and is rerun.

**May touch:** scratch branches only; a new check if one is missing. **Must not touch:** `main` beyond such a check.

**Depends on:** 02–06.
