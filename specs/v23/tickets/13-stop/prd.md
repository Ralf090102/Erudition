# 13 stop

The end of a turn asks git its questions at once instead of one after another.

## Why

A Stop took 0.47 s at the median, 1,218 times in 8 days. One that was watched took 0.74 s and started 22 programs: ten of them ask for the origin of a repo in the projects folder, one after another, to refresh the deny rules (166 ms); lint took 205 ms. Ten such questions at once take 44 ms instead of 121. `session-start` asks the same.

## Behaviour

1. **The origins** of the repos (`denyrules.survey`, `_asked_again`) are asked at once, by at most as many threads as the machine has cores and never more than ten. The answers come in the same order as today and are the same, for a repo that can't be asked too. Nothing is kept from one run to the next.
2. Each repo has a time limit of its own, from its turn on: that of one question today (10 s), for all the questions to it (amended after the review: the whole survey had it before). A repo that didn't answer by then counts as one that can't be asked, as today, and its git is ended; it takes no time from the others. What a caller allows for a file that is held (`denyrules.waiting_at_most`) holds in each thread. A hook that ends by itself or by Ctrl-C leaves no git behind; for one that the system kills outright nothing is promised, as today.
3. **The other questions to git in a Stop:** the pull request lists each with what it answers. Where two have the same answer within one step, one is asked. None is dropped because its answer is usually the same, and none that is asked again on purpose after something changed (a race with another git, the check of access before the push).
4. **The same ends:** what is committed, what is held back, what is pushed, and each line that is said.
5. **0.35 s at the median** on the Mac, and with 12 a start under a second. The origins give 77 ms of the 120; the rest has to come from what 11 took off the loading and from rule 3. If it doesn't, the ticket goes to the user with the numbers.

## Non-goals

Committing or pushing behind the turn; lint's rules; keeping origins; the time of `git push`.

## Files

**May touch:** `erudition/denyrules.py`, `erudition/git_utils.py`, `erudition/hook_stop.py`, `erudition/syncing.py`, `tests/test_denyrules.py`, `tests/test_git_sync.py`, `tests/test_syncing.py`, `tests/test_sync_safety.py`, `tests/test_hooks.py`, `tests/test_hooks_scope.py`, `CLAUDE.md`; on the user's word also three lines of `erudition/lint.py`, for the vault that is read once.
**Must not touch:** `erudition/access.py`, `erudition/guard.py`, `erudition/hook_guard.py`, `erudition/lint.py`.

## Depends on

12 (the same files).
