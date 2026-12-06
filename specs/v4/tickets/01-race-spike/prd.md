# 01 race-spike

**Goal:** settle by experiment whether an in-process test can reproduce Erudition's real race classes, or whether 03 and 04 need real processes. Throwaway code; the output is a written result.

**Races to reproduce, each in two modes (threads in one process; separate OS processes):**
1. **Lost update on a Daily note:** `server.str_replace_in_note` (no lock today) and `logline.append_log_line` editing the same Daily note at once. Expected: the read-modify-write without a lock drops the other writer's line.
2. **git `index.lock` contention at Stop:** `git_utils.sync_at_stop` (`add -A`, `commit`) while a second git process holds `.git/index.lock`. `_git_retrying_lock` retries 3 times at 0.5 s and has no stale-lock handling.

**Output:** `specs/v4/spike.md`: a table race × mode with reproduced (y/n), runs, failures out of 20, runtime per run, and the command + output for every reproduced row; then a recommendation for 03 and 04's shape. Log the decision as an Amendment in `plan.md` and update 03/04's `prd.md` if the shape changes.

**Edge cases:** a race reproduces in neither mode → record the attempts; 03/04 then force the interleaving by monkeypatching a pause inside the read-modify-write. A race reproduces only on Windows → note it; 04 must run on Windows CI.

**Non-goals:** fixing anything (02 fixes the lock); TLA+.

**May touch:** `tests/spike/` (deleted at the end), `specs/v4/spike.md`, `specs/v4/plan.md` (Amendments), 03/04 `prd.md`. **Must not touch:** `erudition/`.

**Depends on:** nothing.
