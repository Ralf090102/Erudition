# 04: the Macs come after a release

## Check 1: what the report says of a run

`tests/test_mac_report.py`, 47 tests. How jobs end was written down from real ones, whose numbers stand beside them: three lost Macs of 2026-12-28 to 30, one that never began, a job that a test held up until its limit, a red one of 2026-12-30, a run that somebody ended, one that skipped everything, and one with a lost Mac beside a red part. Each of the script's 29 rules was taken out of a copy, one at a time: each turns a test red.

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

5 comes with the release (`times.md`). 6 is the user's: whether GitHub's mail about #241 arrived.
