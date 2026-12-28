# What was measured on 2026-12-25

Sources: the shard logs of the green run on `main` 51724120346 (`b8af7380`), the runs of Tests from 2026-12-22 on, and copies of the repo on one Mac with other work going on. Times are the sum over all tests, not the time one waits.

## Size

| Day | Files in `tests/` | Lines of tests | Lines of `erudition/` | Test functions |
|---|---|---|---|---|
| 12-08 | 44 | 11,988 | 9,760 | 686 |
| 12-14 | 72 | 23,618 | 13,491 | 1,371 |
| 12-23 | 119 | 44,249 | 28,405 | 2,474 |
| 12-25 | 154 | 80,340 | 44,484 | 4,052 |

15,386 cases on Linux with Python 3.15: 54.5 minutes. On Windows with 3.11: 162.7 minutes. 91% of the cases take half a second or less each, 11.9 of the 54.5 minutes together.

3% of the test functions reach a private name of Erudition, 9% replace something in it: most test what it does, through its public side.

## The runs

| Day (UTC) | Green | Red | Cancelled |
|---|---|---|---|
| 12-22 | 73 | 10 | 4 |
| 12-23 | 19 | 7 | 1 |
| 12-24 | 25 | 14 | 16 |
| 12-25, to 08:36 | 10 | 0 | 4 |

An ordinary pull request's run took 13.6 minutes from start to end (median of the 17 green ones among the last 60 runs).

## The 14 red runs of 2026-12-24

| Run | What failed | Kind |
|---|---|---|
| 51536600031 | `test_changes`: Home after one note's change, 38 ms over a limit of 37 | speed |
| 51540905280 | `test_sessions`: the 50 MB transcript | speed |
| 51581407896 | `test_commands`: a command judged in time, 10.16 against 10 | speed |
| 51596370327 | `test_page_speed`: a target wasn't missed when it should be | speed |
| 51541188701 | `test_ui_live`: asked again after 0.297 s, not 0.3; loosened since | speed |
| 51540929978 | `test_ui_live::test_an_old_doctor_result_is_asked_for_once_by_a_page_that_only_asks` | a clock; cured the same day in `94c77a69`: the test's stand-in wrote doctor's result only after the page took doctor for ended (found by 03) |
| 51578729279 | `test_vaultscan::test_a_second_write_of_the_same_size_in_the_same_tick_is_seen` | a clock; cured the same day in `1b05e07f`: the test's made-up file system dates a file at a whole second once in 2,500 ticks, which Erudition rightly takes for a coarse clock (found by 03) |
| 51603615674 | `test_canary_v6`: a port in use on Windows; cured in `4c7ad0b6` | a port |
| 51604654777 | `test_guard_lines`: git took too long to start; cured in `79cf75be` | a slow machine |
| 51688510049 | `test_guard_reader`: the same in the search for tokens; cured in `89664de7` | a slow machine |
| 51527254100 | `test_ui_interrupt`: Ctrl-C at any moment, 14 tries where more than 20 were wanted; changed since in `5ec29590` | a slow machine |
| 51524073956, 51545460094, 51593400703 | several, on code being built | taken for real |

Judged by what the runs say; none was played again. 51540905280, 51540929978, 51541188701 and 51688510049 only updated a dependency.

The 50 MB test was red in 51118992132, 51146997650, 51173845623 and 51540905280, as "under two seconds", "four times what its JSON takes" and "a few times what its JSON takes". The same-tick test was red on 12-23 as well (51376915203), and rightly: a second save could go unseen, which #184 cured the same day. On 12-24 the text was right and the file was read once more than the test allows (166 reads, not 165).

## What the speed tests take

303 cases, found by their names (within a second, takes no time, in time that grows, a few times what, the four targets): 8.5 of 54.5 minutes on Linux (16%), 12.3 of 162.7 on Windows (8%). The names miss some and take in a few that stay.

## The canary

`test_canary_v6.py` takes 10.1 minutes on Linux and 29.8 on Windows. 40 of its cases (`test_a_route_without_its_filter_is_caught`, 29, and `test_the_page_without_one_of_its_filters_is_caught`, 11) switch off one filter, ask every route in five states of the vault, and then want at least one leak: 4.8 and 13.0 minutes.

Tried: `sweep_page` looks for a leak after each state and stops at the first. All 40 pass. Ten of them, both ways at the same time on the same Mac: 167 s before, 61 s after.

## Midnight

Ten test files run with a time zone in which midnight came 14 s after the start: 8 of 553 cases failed, three in `test_hooks_scope.py` and five in `test_server_scope.py`, which read the day when they are loaded. The same files in a time zone where it was noon: none failed (551 passed, 2 skipped).

## New tests on the old code

The new test functions of five merged pull requests (#183, #187, #197, #201, #202), run on the code from before each:

| | Functions |
|---|---|
| New | 438 |
| Passed there | 27, many rightly ("ordinary work runs") |
| In files that don't load there | 201 |

So the growth doesn't come from tests that check nothing, and a list of those that pass on the old code would mostly name good ones.
