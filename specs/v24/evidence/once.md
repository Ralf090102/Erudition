# 01 to 03: a run tests only what is left

What a pull request can show was written while #240 was open; what only `main` can show came after its merge.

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

## 01, check 4: the first merge

Its files were those that the pull request's last run had tested, so `main`'s [`Tests`](https://github.com/Ralf090102/Erudition/actions/runs/52767291153) ran Windows with Python 3.15 alone, in six parts, and the jobs that only report. Green, 14:12:24 to 14:25:49 UTC: 13:25, where 0.26.1's took 19:27.

| Cell | Where it ran | Collected and run |
|---|---|---|
| Windows, 3.11 | #240 | 19,051 |
| Linux, 3.11 | #240 | 19,295 |
| Linux, 3.15 | #240 | 19,295 |
| Windows, 3.15 | `main` | 19,051 |

`Speed` measured both systems, 13:31, since the pull request's run had measured none; `Release` looked and had nothing to publish.

## 01, check 5: the daily run

`Daily Mac` was started by hand on that merge ([52769381873](https://github.com/Ralf090102/Erudition/actions/runs/52769381873)). It asked for all 12 parts and `upgrade`, and ended after 59 minutes: ten parts and `upgrade` green, and two whose Macs GitHub lost (by all three signs). They weren't started again, since the run on 0.26.2's tag plays everything anew.

## 02, check 1: the tests that read texts

In a copy of the repo all 634 `.md` files at the root and under `specs/` were emptied, and the whole suite ran on macOS: 11 failed, 18,948 passed, 194 were skipped, in 35:34. The 11 are exactly the marked ones. Beside it every file that was opened was written down: the same 11 tests open such a text, and no other does. `pytest -m texts -n 2` takes 10 s.

The reviewer looked for the other direction, a test that wants something *not* to stand in a text, which an empty file can't show: there are none beyond these 11.

## 02, check 3: on GitHub

A throwaway pull request, #242, never merged. With one line of `specs/` changed it was opened at 14:24:24 and could be merged at 14:25:47, all eight required checks green: 1 min 23 s. With a line of `erudition/` beside it, `look` asked for everything again: 16 parts of `Tests`, the walks and both `upgrade`s.

## 03, check 1: what `uv.lock` names

The reviewer compared the 49 packages that a Linux part with Python 3.11 lists (`uv pip list` in its log, run 52760562843) with `uv.lock`, by a script: the same.

## 03, check 2: a `uv.lock` that doesn't fit

On #242 a dependency's lower bound in `pyproject.toml` was raised and `uv.lock` left as it was. The three Linux parts with Python 3.11 were red in seconds, at the step "Install what uv.lock names, and show it": "The lockfile at `uv.lock` needs to be updated, but `--locked` was provided."

## 03, check 3: the times of ordinary pull requests

| Run | From start to end | Which job ended last |
|---|---|---|
| 52760562843 (#240, its first) | 11:13, red | test (ubuntu-latest, 3.15, 3), then the summary |
| 52762685329 (#240, its second) | 12:18 | upgrade (windows-latest), then the summary |
| 52764900282 (#240, its last) | 13:06 | test (windows-latest, 3.11, 2), then the summary |

The other two of the five come with the next pull requests, in `times.md`.
| 52762685329 (#240, its second) | 12:18, green | upgrade (windows-latest), then the summary |

Before: #235 20:57, #236 24:08, #237 17:06, #238 15:51.

## What the first run found

`test_two_servers_that_look_at_the_same_moment_ask_once` was red on Windows. The fault was Erudition's: the daily look at PyPI read `latest.json` with the reader that takes a held file for an empty one, so a second look asked PyPI again while the first one's answer was just being put in place. It now waits for the file, and asks nobody when it stays held. The test for it holds the file itself and was red four times out of four before.
