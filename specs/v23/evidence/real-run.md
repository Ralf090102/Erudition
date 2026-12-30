# 07: the new checks in real work

Ticket 06 came on `main` with #221 on 2026-12-28 at 19:40 UTC. Counted since then: each run of Tests on a pull request or on `main` that came to its end, and each in which a job had failed before the next push cancelled the rest. A run that was cancelled with nothing red says nothing and doesn't count. The times are UTC.

## The count: 40 of 40, 12 red, 5 of them false alarms

The goal was at most one false alarm in 40, so it is missed. In two more of the red runs a false one stood beside what was real. Each was cured at its cause, all but the names in `test_lint.py` on the same day, and nothing was rerun. Until 2026-12-30 this page counted 35 with 7 red: it left out four cancelled runs with something red in them and held three others like them (the reviewer of #232). A second reader, who had seen none of the verdicts, judged the twelve red runs again on 2026-12-30 from their logs and the code (check 2): the same twelve verdicts and the same causes.

| Run | Verdict | What failed, and its cure |
|---|---|---|
| [52408805409](https://github.com/Ralf090102/Erudition/actions/runs/52408805409) (#224) | real | One of 08's own new tests on Windows (`test_hook_speed.py`), wrong there. |
| [52410539690](https://github.com/Ralf090102/Erudition/actions/runs/52410539690) (#224) | real | 08's own new tests again, on Windows and on Linux: a folder that they took for granted wasn't there. |
| [52434459594](https://github.com/Ralf090102/Erudition/actions/runs/52434459594) (#225) | **false alarm** | Two tests on Windows, neither about the change. `test_new_tests.py::test_a_test_that_hangs_ends_with_the_time_and_never_counts_as_passed`: the report took the end of a run for a crash. `test_suite_runs.py::test_no_test_gets_a_path_that_another_had`: a pytest that the test starts looked at a neighbour's folder that went away. Both cured in 6e6c3543. |
| [52439897420](https://github.com/Ralf090102/Erudition/actions/runs/52439897420) (#225) | **false alarm** | `test_ui_server.py::test_what_counts_as_a_use_of_a_server_in_the_background` raced a server's deadline on a busy machine (Linux, `locked`). It reads the deadline itself since d67e78f6. |
| [52439961394](https://github.com/Ralf090102/Erudition/actions/runs/52439961394) (#226) | real, with a false one beside it | The upgrade test, on Linux and Windows: 11 had changed what the guard says when it is damaged. Beside it `test_lint.py::test_no_file_of_terms_makes_a_run_much_longer[5,000 names]` (Windows): one of the note's made-up words was among the 5,000 made-up names, which happens in one of 390 runs. Seen only when these runs were read again on 2026-12-30; the note's words begin otherwise since then. |
| [52443090097](https://github.com/Ralf090102/Erudition/actions/runs/52443090097) (#225) | **false alarm** | `test_ui_check.py::test_a_run_that_is_ended_in_the_middle_leaves_no_folder_and_no_server[SIGINT]` (Linux): the page checks' stand-in could lose a Ctrl-C that came while it was still starting. Cured in 14ccac7c. |
| [52448857302](https://github.com/Ralf090102/Erudition/actions/runs/52448857302) (#227) | real | The walks (`saved`, 1 and 2): since 12 a start leaves the pull to a program, which may write the deny rules of the approved access; the walks' rule didn't know of it (89d46c49). |
| [52460943983](https://github.com/Ralf090102/Erudition/actions/runs/52460943983) (#228) | real | Two of 13's own new tests were wrong on Windows and failed there each time: a stand-in refused the threads that Python's reader starts, and git's objects are read-only (271465e3). |
| [52474015261](https://github.com/Ralf090102/Erudition/actions/runs/52474015261) (#230) | real, with a false one beside it | Windows: #230's own new test took a folder for a lock that nobody can remove, and Windows answers that otherwise. Linux: `test_stalls.py::test_the_walks_own_server_has_pauses_for_the_test_at_work_and_the_message_names_them`, with nothing wrong in the change: a seed draws its pauses by the numbers of Erudition's lines, #230 moved one, and none was left. No clock and no busy machine, but a test that falls by luck; each place is held up there now. |
| [52494908413](https://github.com/Ralf090102/Erudition/actions/runs/52494908413) (#231) | **false alarm** | The walks (`saved`, 1): `discards-as-the-page-reloads.json` met a fault that is known, on a path that isn't its own. A walk plays the server's clock, but the machine's real seconds counted beside it, so on a slow machine the server gave up on a file that the walk held. While a walk holds something, only its own clock counts now (58f37730, 07538fcb). |
| [52497248175](https://github.com/Ralf090102/Erudition/actions/runs/52497248175) (#231) | real | The walks (`saved`, 2): the cure of the line above called a method that one kind of machine in the walks didn't have (451bb1d9). |
| [52585117377](https://github.com/Ralf090102/Erudition/actions/runs/52585117377) (#232) | **false alarm** | One Intel Mac (3.11, 5): `test_launcher.py::test_no_start_fails_while_current_is_changed[as Windows does when that is slow]`. The test rested 0.3 s between two changes and took for granted that a start is over by then; on that machine the three looks of one start fell into three changes. The next change waits for the starts now (#233). |

The run after the 40th, [52593261691](https://github.com/Ralf090102/Erudition/actions/runs/52593261691) (#233), was a false alarm too: `discards-as-the-page-reloads.json` again. Its first cure took for granted that the walk's clock matters only while something is held; it stands still now until the server has done what had waited (#233).

`Speed` measures on `main` and on a release pull request alone; on the others it ends green without measuring. It measured each of `main`'s runs in the list and was never red there. On the release's pull request it was, for a real fault: [release-26.md](release-26.md).

| Started | Where | Run | Result |
|---|---|---|---|
| 12-28 19:40 | `main` | [52370835400](https://github.com/Ralf090102/Erudition/actions/runs/52370835400) | green |
| 12-28 19:53 | #222 | [52373145871](https://github.com/Ralf090102/Erudition/actions/runs/52373145871) | green |
| 12-28 20:18 | #222 | [52377548196](https://github.com/Ralf090102/Erudition/actions/runs/52377548196) | green |
| 12-28 21:16 | `main` | [52387241008](https://github.com/Ralf090102/Erudition/actions/runs/52387241008) | green |
| 12-28 22:01 | #223 | [52394775251](https://github.com/Ralf090102/Erudition/actions/runs/52394775251) | green |
| 12-28 23:06 | `main` | [52405134191](https://github.com/Ralf090102/Erudition/actions/runs/52405134191) | green |
| 12-28 23:30 | #224 | [52408805409](https://github.com/Ralf090102/Erudition/actions/runs/52408805409) | red, then cancelled |
| 12-28 23:42 | #224 | [52410539690](https://github.com/Ralf090102/Erudition/actions/runs/52410539690) | red, then cancelled |
| 12-28 23:51 | #224 | [52411891659](https://github.com/Ralf090102/Erudition/actions/runs/52411891659) | green |
| 12-29 00:06 | `main` | [52413986660](https://github.com/Ralf090102/Erudition/actions/runs/52413986660) | green |
| 12-29 00:16 | #225 | [52415455216](https://github.com/Ralf090102/Erudition/actions/runs/52415455216) | green |
| 12-29 00:44 | #225 | [52419375768](https://github.com/Ralf090102/Erudition/actions/runs/52419375768) | green |
| 12-29 02:37 | #225 | [52434459594](https://github.com/Ralf090102/Erudition/actions/runs/52434459594) | red |
| 12-29 02:58 | #225 | [52437213438](https://github.com/Ralf090102/Erudition/actions/runs/52437213438) | green |
| 12-29 03:18 | #225 | [52439897420](https://github.com/Ralf090102/Erudition/actions/runs/52439897420) | red |
| 12-29 03:18 | #226 | [52439961394](https://github.com/Ralf090102/Erudition/actions/runs/52439961394) | red, then cancelled |
| 12-29 03:31 | #226 | [52441628411](https://github.com/Ralf090102/Erudition/actions/runs/52441628411) | green |
| 12-29 03:42 | #225 | [52443090097](https://github.com/Ralf090102/Erudition/actions/runs/52443090097) | red, then cancelled |
| 12-29 03:55 | #225 | [52444701188](https://github.com/Ralf090102/Erudition/actions/runs/52444701188) | green |
| 12-29 04:12 | `main` | [52446852384](https://github.com/Ralf090102/Erudition/actions/runs/52446852384) | green |
| 12-29 04:12 | `main` | [52446902268](https://github.com/Ralf090102/Erudition/actions/runs/52446902268) | green |
| 12-29 04:27 | #227 | [52448857302](https://github.com/Ralf090102/Erudition/actions/runs/52448857302) | red |
| 12-29 05:04 | #227 | [52453510986](https://github.com/Ralf090102/Erudition/actions/runs/52453510986) | green |
| 12-29 05:39 | #227 | [52458157725](https://github.com/Ralf090102/Erudition/actions/runs/52458157725) | green |
| 12-29 06:00 | `main` | [52460804745](https://github.com/Ralf090102/Erudition/actions/runs/52460804745) | green |
| 12-29 06:01 | #228 | [52460943983](https://github.com/Ralf090102/Erudition/actions/runs/52460943983) | red |
| 12-29 06:28 | #228 | [52464684138](https://github.com/Ralf090102/Erudition/actions/runs/52464684138) | green |
| 12-29 06:49 | `main` | [52467554410](https://github.com/Ralf090102/Erudition/actions/runs/52467554410) | green |
| 12-29 07:01 | #229 | [52469134226](https://github.com/Ralf090102/Erudition/actions/runs/52469134226) | green |
| 12-29 07:23 | `main` | [52472396266](https://github.com/Ralf090102/Erudition/actions/runs/52472396266) | green |
| 12-29 07:35 | #230 | [52474015261](https://github.com/Ralf090102/Erudition/actions/runs/52474015261) | red, then cancelled |
| 12-29 07:52 | #230 | [52476422642](https://github.com/Ralf090102/Erudition/actions/runs/52476422642) | green |
| 12-29 08:14 | `main` | [52479754112](https://github.com/Ralf090102/Erudition/actions/runs/52479754112) | green |
| 12-29 08:52 | #231 | [52485499823](https://github.com/Ralf090102/Erudition/actions/runs/52485499823) | green |
| 12-29 09:27 | #231 | [52491068474](https://github.com/Ralf090102/Erudition/actions/runs/52491068474) | green |
| 12-29 09:50 | #231 | [52494908413](https://github.com/Ralf090102/Erudition/actions/runs/52494908413) | red, then cancelled |
| 12-29 10:05 | #231 | [52497248175](https://github.com/Ralf090102/Erudition/actions/runs/52497248175) | red, then cancelled |
| 12-29 10:26 | #231 | [52500759618](https://github.com/Ralf090102/Erudition/actions/runs/52500759618) | green |
| 12-29 10:47 | `main` | [52504135183](https://github.com/Ralf090102/Erudition/actions/runs/52504135183) | green |
| 12-29 18:24 | #232 | [52585117377](https://github.com/Ralf090102/Erudition/actions/runs/52585117377) | red |

## What the report on new tests named

33 runs on ten pull requests, #222 to #231; those of #232, #233 and #234 named none. One named a test under "Failed under load": `test_catchup.py::test_a_program_killed_at_any_moment_leaves_a_whole_vault`, once in five copies, in the last run of #227 ([52458157697](https://github.com/Ralf090102/Erudition/actions/runs/52458157697)). The check was green whatever it found (until #236), and #227 was merged without anybody having read it. The log says only "it didn't happen". Repeated under load on GitHub with a look at what was left ([52470244644](https://github.com/Ralf090102/Erudition/actions/runs/52470244644)), it failed 15 times of 335, each time beside a lock without a name: the program had been killed before it wrote its name in it, and the next start left its fetch to that program. Cured in #230; with the cure, 345 repeats passed ([52471857760](https://github.com/Ralf090102/Erudition/actions/runs/52471857760)).

## What the tests take now (checks 3 and 5)

| | 2026-12-25 | the last green pull request of the 40 ([52500759618](https://github.com/Ralf090102/Erudition/actions/runs/52500759618)) |
|---|---|---|
| Linux, Python 3.15, all tests added up | 54.5 minutes for 15,386 cases | 56.2 minutes for 19,031 |
| Windows, Python 3.11 | 162.7 minutes | 198.7 minutes for 18,787 |
| test functions | 4,580 in 0.25.0 | 4,859 with 0.26.1's code |
| an ordinary pull request, from start to end | 13.6 minutes, median of 17 green ones | **18.9 minutes**, median of 17 green ones, 13.9 to 26.8 |

- **On Linux 24% more cases take 3% more time;** on Windows they take 22% more. The tests that held a time run in `Speed` alone since 05.
- **The wait has grown by five minutes, and mostly one job decides it.** `locked` plays the whole suite in one piece with the versions of `uv.lock`, while the other jobs of the suite have a third or a tenth of it. It was the longest job in each of the 17 runs (17.4 minutes, median) and the last to end in 13. Everything else was over after 13.6 minutes (median), the wait from before. In the backlog.
- **No test was dropped.** Four names of 0.25.0 are gone, each with its successor in the same commit: the three about what a start pulls, since a start no longer waits for it (12), and the one on the checks that `main` requires, which now names `Speed` too (05).

## Still to come

- The first pull request of Dependabot's: none has come since. The first ordinary one was #222: all checks green.
- The owner decided on 2026-12-30 that the report on new tests blocks a merge from now on (check 4). The one test that it named had shown a real fault, and was merged unread. The change comes in a pull request of its own right after 0.26.1.
