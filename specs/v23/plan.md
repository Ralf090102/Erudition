---
version: v23
status: planning
signed_off: 2026-12-25
build: sequential
---

# v23: a red run means something (tests only; no release of its own)

## Goal

A red CI run means that something is really wrong, and the tests take less time, with no correctness check dropped.

**Proof from outside:** of the first 40 finished runs of Tests after ticket 06 is on `main`, and the runs of Speed in the same days, at most one is a false alarm: red for a time, a clock, a port or a busy machine, with nothing wrong in the change. Ticket 07 counts them.

## Where it comes from

The user, 2026-12-25: is it a problem that there are so many test files, and is there a better way to test? What was measured that day is in [evidence/measured.md](evidence/measured.md). In short:

- From 2026-12-22 to 24, 31 of 148 finished runs were red. Of the 14 on 12-24, eleven were false alarms: five about how fast something ran, six about a clock, a port or a busy machine. Four of the eleven were pull requests that only updated a dependency. The ten runs of 12-25 were green, too few to call it cured.
- The slowest 9% of the tests take 78% of the time.
- The tests aren't empty: of 438 new ones in five past pull requests, 27 passed on the code from before.

## In scope

| Ticket | What |
|---|---|
| 01 fold-files | The tests of five files named after sweeps and fixes move to the files of their area, and such names are refused |
| 02 canary-first-leak | A canary test that wants to see a leak stops at the first one |
| 03 flaky-tests | The two tests that still fail now and then, cured at the cause |
| 04 midnight | A test run always starts at noon, so none crosses midnight |
| 05 speed-run | Speed limits leave the pull request's check for a run of their own |
| 06 new-tests-report | A pull request says what its new tests cost, and which of them fail when the machine is busy |
| 07 real-run | Real pull requests through the new checks, then the count of 40 |

## Order

One ticket at a time, 01 to 07: 05 and 06 share `tests/test_release_workflow.py`, 01 and 05 share `tests/test_code_rules.py`, 04 and 05 share test files. **Nothing is built before v22 is closed**, since v22 changes these files too.

Three pull requests: 01 with 02, 03 with 04, 05 with 06.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | No folders in `tests/`: names group the files already (`test_guard_*`, `test_ui_*`) (Q4) | about 40 paths and 240 imports between test files would change, and old specs would name files that are gone | one folder per area |
| D2 | A speed limit is checked on `main` and on release pull requests, where a miss blocks; on `main` it only reports (Q2) | the 50 MB test turned CI red four times while its limit was rewritten three times | looser limits; reruns |
| D3 | Speed targets and hostile inputs move; timeouts stay (Q8) | a timeout that doesn't end is a wrong answer. The price: code that hangs on a hostile text can reach `main` before the speed run says so. It can't be released | keeping hostile inputs in the pull request's check |
| D4 | Speed limits block on Linux and Windows. macOS is run on the user's Mac before a release (Q9) | GitHub's Intel Macs took 0.20.0 through five rounds, one over a limit missed by 0.03 s | blocking there too |
| D5 | One job reports on new and changed tests: their time, and five copies at once (Q3, Q5, Q10) | the time is the cost of a test, and a test that fails under load is best found before it is everyone's | a list of new tests that pass on the old code: 27 of 438, many of them rightly |
| D6 | The report never blocks and writes no comment. Whether it should block is decided at the count of 40 (Q10) | a comment needs a token that can write, which no job that runs a pull request's code may have | a comment on the pull request |
| D7 | A flaky test that shows a fault in Erudition is cured there, and goes out with the next release (Q11) | the test was right | a test that looks away |
| D8 | No release (Q7) | nobody who installs Erudition would get anything new | 0.25.1 |
| D9 | A speed test that misses is measured twice more in the same run, alone, and counts as a miss when all three miss; the summary shows all three (Q12) | a release has to have a way past a slow moment of GitHub's machine that isn't a raised limit. `pace` takes the best of three runs for the same reason | one try; a rerun by hand |

**Settled by the coordinator** (say so if you disagree):

- `test_canary_v6.py` keeps its name, as the one exception to 01's rule: `CLAUDE.md`, `README.md`, four test files and many old specs name it.
- `test_lint_scope.py::test_the_run_takes_no_longer_for_what_is_hidden` stays in the pull request's check though it measures time: it holds what an account can learn from how long a run takes.
- The page checks (`scripts/ui_check.py`) stay as they are.

## Non-goals

Fewer tests for the sake of the number; folders; running only the tests a change touches; a rerun plugin; mutation runs; Gherkin; faster page checks; any change to what Erudition does, but for D7.

## Needed from the user

Asked at the sign-off. **The user agreed to all of it on 2026-12-25**, D9 included:

1. **Build mode:** sequential.
2. Merging the three pull requests without asking once their checks are green.
3. `Speed` as a required check of `main`, set in the repo's settings after 05 is merged.

## Rules for every ticket

- What v22 changed counts: read each file anew before the ticket starts, and measure the "before" again on that day's `main`.
- No test is dropped. A ticket that moves, renames or marks tests shows the list of test IDs before and after.
- A limit is never raised to make a red run green, and no run is started again for it. A miss of `Speed` on a release that is still thought false after D9 goes to the user.
- A probe that writes runs inside pytest, from a checkout's `tests/`, with its temp home.
- The repo is public: no private project, account, machine or note name in specs, evidence, tests or commits.
- `specs/backlog.md` is changed when v22 is closed: "A test run that crosses midnight can fail" goes out with 04.

## Amendments

- 2026-12-25: signed off by the user, who wants nothing built before v22 is closed. `status` stays `planning` until that day. Then: bring this branch up to `main`, set `status: building`, take the midnight entry out of `specs/backlog.md`, and begin with 01.
