# v26: 0.30.1 before and after its release

Tickets 01 and 02. On the Mac this is built on (macOS 27.3, arm64, 16 GB) and on GitHub's machines, 2027-01-02. The times of the Mac are its own (UTC+8). Besides the two tickets the release holds only the docstrings that v25/12 changed.

## The checks

| Check | Result |
|---|---|
| each ticket's own | [brief](brief.md) and [saved answers](saved-answers.md); on the merged tree the files of both pass: 712 |
| after the last cure (d53fd572) | `test_threads` 250, `test_thread_hook` 60, `test_code_rules` 51 pass |
| the new tests with pauses (`stalls`) | seeds 1, 2 and 3: 10 pass with each |
| `pytest -m speed -n 0` on the Mac | 393 pass |
| every page check on the Mac | 749 of 749, in three parts. The 30-minute limit of a background command cut them at 732; the 17 left ran after that |
| the screenshots | 21 views looked at, day and night. No file of the page changed since 0.30.0 |
| every saved walk | 311 of 311 hold, in two parts |
| a random walk | none: no view changed |
| a fresh reviewer of the whole diff (676dce94) | "don't release yet": one point, cured, below |
| a fresh look at that cure (d53fd572) | "release" |
| CI on c180474f | 37 pass, 1 skipped |

## What the hooks cost

`scripts/hook_speed.py --beside` (from 03's branch), 0.30.1's wheel beside the installed 0.30.0, 40 in turns, 1,500 notes, on a quiet Mac (others used 0.6 of ten cores). The limit is 5 % or 10 ms, whichever is more.

| Hook | 0.30.1 | 0.30.0 | Difference |
|---|---|---|---|
| start | 477 ms | 473 ms | +3.2 ms |
| message | 114 ms | 112 ms | −0.8 ms |
| Stop, nothing to do | 374 ms | 374 ms | +2.7 ms |
| Stop with a note | 478 ms | 475 ms | −4.9 ms |
| git-guard | 42 ms | 42 ms | 0.0 ms |

The difference is the middle of the rounds' own differences, so it isn't that of the two columns. An earlier run while others used 5.5 cores took twice as long and stayed inside the limit too.

## What the runs found

| Found by | What | What became of it |
|---|---|---|
| the release's reviewer | with the map of projects or T3 Code's settings held for a single read, the account's own saved answers were emptied | both are read once before the first answer is touched; if either can't be read, the look waits for the next start. Tests red before |
| the fresh look at it | three rarer relatives | two go to ticket 06 (its point 10), one to the backlog |
| CI's first run | a sentence of `threads.py` with "this machine", which the page's test of such sentences refuses | reworded; the builders' rules now name that test |
| the daily `Stalls` on the commit before (seed 7) | two tests red, each time with that seed | both counted on a thread not being overtaken, and Erudition does right in both. Cured in #263 |

## The release

- #262, merged as 1a5ceb8a. Tests on `main` green, then [the Release run](https://github.com/Ralf090102/Erudition/actions/runs/53245225983): "releasing 0.30.1", green. PyPI serves it, and the tag `v0.30.1` is on the merge commit.
- Pinned in the vault at 12:00.
- `Daily Mac` on the tag ([53245338107](https://github.com/Ralf090102/Erudition/actions/runs/53245338107)) was **red** in eleven jobs, by the tests' own guard of #261: it ends a process above 4 GB, and while a test plays Linux it took a Mac's bytes for kilobytes. No fault of Erudition's, so the pin stayed. Cured in #268.
- The whole Mac run on that cure ([53253807357](https://github.com/Ralf090102/Erudition/actions/runs/53253807357), 03903950, with the same `erudition/` as the tag): **green**, all 13 jobs of tests and upgrade.
