# 04: the Macs come after a release

## Check 1: what the report says of a run

`tests/test_mac_report.py`, 56 tests. How jobs end was written down from real ones, whose numbers stand beside them: three lost Macs of 2026-12-28 to 30, one that never began, a job that a test held up until its limit, a red one of 2026-12-30, a run that somebody ended, one that skipped everything, and one with a lost Mac beside a red part. Each of the script's 44 rules was taken out of a copy, one at a time: each turns a test red. Played against seven real runs with every write refused, it says of each what it should.

## Check 2: on GitHub

A throwaway branch (`try/v24-mac-report`) cut the macOS run down to two parts of one file, with a limit of five minutes for a part, and let the report speak for branches below `try/` too. Each push started `Daily Mac` with the very step that ends a release: by the workflow's own token, with `actions: write` and no other right.

| Push | The run | What the report did |
|---|---|---|
| two red tests, one of them with a case named `@not-a-person <b>x</b>` | [52765750449](https://github.com/Ralf090102/Erudition/actions/runs/52765750449), red | opened [#241](https://github.com/Ralf090102/Erudition/issues/241). The odd case isn't named, only its test |
| one red test, and two that sleep until their part is ended | [52766228233](https://github.com/Ralf090102/Erudition/actions/runs/52766228233), both parts `cancelled` at their limit | a comment there: the red test, whose part handed in its log although it was ended, and the other part by its name, "ended before it was done" |
| all green | [52767858292](https://github.com/Ralf090102/Erudition/actions/runs/52767858292), green | a comment, "Green again", with the link, and the issue is closed |

The issue holds names of tests and of a part, the version, the commit and links, and nothing else of the runs' text.

## Check 3: the rights

`tests/test_release_workflow.py` lists each job's rights: `report` may write issues and nothing else, holds `main`'s copy and runs the script alone; `macs`, the last job of `Release`, may start a workflow and nothing else, and checks out nothing.

## Check 4: a release by hand

`test_a_dispatch_publishes_only_a_commit_whose_own_run_on_main_was_green` plays a run that was red, one that was ended, one that goes on, none at all, one of another commit, one of the pull request, and an answer that can't be read. Each publishes nothing and says why; a green one publishes. The rest of the table's tests are as they were.

## Checks 5 and 6

5 was done with the release: `times.md`.

**6 failed at first: no mail came about #241** (the owner, 2026-12-31). GitHub had told nobody. The owner's list of notifications had none about the issue: GitHub tells of an issue those who watch the repo, and nobody watches this one, or who are assigned or named, and nobody was.

What the list has are failed runs that the owner had started, by a push or by hand. A failed run that a workflow's own token starts isn't there: the red trial run 52765750449 was one, and so is each run after a release, which only the thread that released would have read. A daily run that is red is told to whoever wrote its timetable, by GitHub's documentation; none has been red yet. A run that ends as `cancelled`, as with a lost Mac beside a red part, may be told to nobody: 52769381873, started by hand, isn't in the list.

Since then the issue is assigned to the repo's owner as it is opened, which adds nothing to its text. Tried with the same token and rights as the report's own job, on a throwaway branch (`try/v24-assign`), with the runs of check 2:

| The run it told of | What GitHub did |
|---|---|
| the red one, 52765750449 | [#246](https://github.com/Ralf090102/Erudition/issues/246) opened for the owner; in their notifications 20 seconds later (02:03:49 and 02:04:09 UTC), by the reason `assign` |
| the green one after it, 52767858292 | the comment "Green again" and the issue closed; the same notification again, unread |

**The mail about #246 arrived** (the owner, 2026-12-31), so check 6 holds with the cure.

## What the reviewer of #243 found

- **A green run of an older version closed the issue of a newer one.** It closes it now only when each red commit that the issue tells of is in the green one, asked of GitHub's comparison of the two.
- **A red part was told to nobody when no machine took the summary job.** It is told.
- **One detail that couldn't be read kept a red run from being told.** A question that hangs is asked again, and so is a list of jobs that lags behind. A part whose log can't be read is named with these words, and without the version the commit is named.
- **Two lost Macs can't be started again one by one while the run goes on.** Tried on the cancelled run [52769835980](https://github.com/Ralf090102/Erudition/actions/runs/52769835980) of a throwaway branch, which was ended again at once each time: `gh run rerun --failed` took all its jobs that were cancelled as well as those that failed and kept the green ones, and a second `gh run rerun --job` right after a first was refused ("cannot be rerun"). `CLAUDE.md` says so.
- **A red run that ends after a later commit's green one opens an issue that stays open until the next green run.** Left so, and the script says it: the issue is true of that commit, and the thread that released it reads it.
- **A release by hand was judged by the commit's own copy of the rules.** The job holds `main`'s copy now. With it, 0.26.1's merge is judged as before.
- **Five rules had no test.** Each has one now, but the comparison of a log's name, which GitHub had made already: it is gone.
