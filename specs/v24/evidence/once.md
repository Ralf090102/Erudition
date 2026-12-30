# 01 to 03: a run tests only what is left

Written while the pull request (#240) was open; what only `main` can show comes at the end of this file with the next one.

## 01, check 1: the script's rules

`tests/test_what_to_test.py`, 95 tests. Each of the script's 44 rules was taken out of a copy, one at a time, and the tests were run on it: 43 turn red, each at the test named for it. The one that doesn't is git's flag that shows a moved file as two changes. Without it git tells of one entry with both paths, which isn't a text either, so everything runs all the same.

Real answers of GitHub, read on this machine with the script as it is:

| Merge | What the script says |
|---|---|
| ddc7afda (0.26.1), and #238's | the run "handed in no `tested`", so everything runs: both are from before this change |
| b8af7380, eb93e083, cdd706ca, which changed only `specs/` | texts alone |

## 01, check 2: the summary

Its steps' own text is run in tests: red, by name, for a run with another tree, for a cell that nobody tested, for one that ran without being asked for, and for a named run that wasn't green.

## 01, check 3: the jobs' names

The names of the checks of #237 and of #240, sorted and compared with `diff`:

```
6c6
< locked
---
> look
26a27
> texts
```

The eight that `main` requires are the same: New tests, Speed, Tests summary, bootstrap-smoke, lint, release-check, smoke (ubuntu-latest), smoke (windows-latest).

## 02, check 1: the tests that read texts

In a copy of the repo all 634 `.md` files at the root and under `specs/` were emptied, and the whole suite ran on macOS: 11 failed, 18,948 passed, 194 were skipped, in 35:34. The 11 are exactly the marked ones. Beside it every file that was opened was written down: the same 11 tests open such a text, and no other does. `pytest -m texts -n 2` takes 10 s.

The reviewer looked for the other direction, a test that wants something *not* to stand in a text, which an empty file can't show: there are none beyond these 11.

## 03, check 1: what `uv.lock` names

The reviewer compared the 49 packages that a Linux part with Python 3.11 lists (`uv pip list` in its log, run 52760562843) with `uv.lock`, by a script: the same.

## 03, check 3: the times of ordinary pull requests

| Run | From start to end | Which job ended last |
|---|---|---|
| 52760562843 (#240, its first) | 11:56, red | test (ubuntu-latest, 3.15, 3), then the summary |
| 52762685329 (#240, its second) | 12:18, green | upgrade (windows-latest), then the summary |

Before: #235 20:57, #236 24:08, #237 17:06, #238 15:51.

## What the first run found

`test_two_servers_that_look_at_the_same_moment_ask_once` was red on Windows. The fault was Erudition's: the daily look at PyPI read `latest.json` with the reader that takes a held file for an empty one, so a second look asked PyPI again while the first one's answer was just being put in place. It now waits for the file, and asks nobody when it stays held. The test for it holds the file itself and was red four times out of four before.

A throwaway line: how long a change of texts alone takes (v24/02, check 3).
