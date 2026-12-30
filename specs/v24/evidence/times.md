# 06: 0.26.2's own times

In UTC, on 2026-12-30, as GitHub and PyPI wrote them down. What the reviewer took, the checks on the Mac and when the macOS run was read come from the session that built this. No other run of this account went on between the last push and PyPI.

## Beside 0.26.1

| Step | 0.26.1 (#239) | 0.26.2 (#244) | Target |
|---|---|---|---|
| The full macOS run before the release pull request | 50 min, 70 with a lost Mac | none | none |
| The release pull request's checks, from the last push on | 11:22:18 to 12:10:21, 48 min | 15:35:18 to 15:55:15, 19 min 57 s | 20 min |
| From green to the merge | 1 min 35 s | 15:56:43, 1 min 28 s | |
| `Tests` on `main`, which the release waits for | 12:11:59 to 12:31:26, 19 min 27 s | 15:56:46 to 15:57:39, 53 s | under 1 min |
| `Release`, to the file on PyPI | 12:31:28 to 12:32:57, 1 min 29 s | 15:57:42 to 15:58:54, 1 min 12 s | the same |
| **From the last push to PyPI** | **1 h 10 min** | **23 min 36 s** | **25 min, 30 at most** |

Every target holds. The pull request was opened 10 seconds after its only push, so from its opening it is the same time.

**What the table leaves out.** A fresh reviewer read the release before it was pushed, from 14:44:16 to 14:58:42 (14 min 26 s), and said "ship with fixes". Their findings were cured and the page checks run again until 15:35. So from the moment the five fixes were ready for a reader it took 1 h 15 min to PyPI, and half of that was curing. The ticket has the reader look while the checks run; here that would have meant a second push and the 20 minutes again.

**What took the 20 minutes.** Windows: its last three parts waited 5 to 7 minutes for a machine, since an account gets 20 at once, and then ran 12.5 minutes each. Everything but the Windows parts was done by 15:46.

## `main` tested nothing twice

- `Tests` on the merge ([52786013384](https://github.com/Ralf090102/Erudition/actions/runs/52786013384)): "…/runs/52782217317 was green for these very files, so nothing is left."
- `Speed` ([52786013364](https://github.com/Ralf090102/Erudition/actions/runs/52786013364)), 40 s: the same of the pull request's 52782217363.
- `Release` ([52786171879](https://github.com/Ralf090102/Erudition/actions/runs/52786171879)): "releasing 0.26.2", green at 15:59:16. The tag `v0.26.2` stands on the merge, 5bfb124c.

## Every test once in each cell (check 2)

From the lists that the parts of [52782217317](https://github.com/Ralf090102/Erudition/actions/runs/52782217317) handed in, downloaded and compared with `scripts/shard_union.py`: none missing, none twice, and each part of a cell collected the same tests. A test that skips itself on a system counts as run there.

| Cell | Collected | Ran | Of these skipped | Parts |
|---|---|---|---|---|
| Linux, 3.11 | 19,458 | 19,458 | 234 | 3 |
| Linux, 3.15 | 19,458 | 19,458 | 240 | 3 |
| Windows, 3.11 | 19,214 | 19,214 | 574 | 6 |
| Windows, 3.15 | 19,214 | 19,214 | 574 | 6 |

## On the Mac before the merge

| Check | Result |
|---|---|
| 3: `pytest -m wheels tests/test_versions.py` | 12 pass, one skipped, 1 min 27 s: 0.26.1 as it is on PyPI upgrades to this build beside an account that it set up, and goes back |
| `pytest -m speed -n 0`, alone on the machine | 385 pass, none misses, 4 min 55 s |

## The macOS run after the release (check 4)

`Daily Mac` started by itself on `v0.26.2` at 15:59:14, 20 seconds after the files were on PyPI: [52786435142](https://github.com/Ralf090102/Erudition/actions/runs/52786435142). It is green, at the first try and with no Mac lost: twelve parts, `upgrade` and the summary, until 16:51:54, which is 53 minutes that nobody waited for. A task of the thread's read it at 17:19.

## A pull request of texts alone

This file came in with one, #245. Its first run ([52801065913](https://github.com/Ralf090102/Erudition/actions/runs/52801065913)) took 1 min 14 s, from 17:19:42 to 17:20:56, where 5 minutes were the target.

## The first five runs of ordinary pull requests (03, check 3)

| Run | From start to end |
|---|---|
| 52760562843 (#240) | 11:13, red |
| 52762685329 (#240) | 12:18 |
| 52764900282 (#240) | 13:06 |
| 52770257270 (#243) | 13:17 |
| 52772853434 (#243) | 14:51, beside the macOS run that was started by hand |

The middle value is 13:06, where 15 minutes were wanted and the four pull requests before v24 took 16 to 24.
