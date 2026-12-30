# 06: 0.26.2's own times

As GitHub and PyPI wrote them down, in UTC. The account ran nothing else beside the release's own jobs.

## Beside 0.26.1

| Step | 0.26.1 (#239) | 0.26.2 | Target |
|---|---|---|---|
| The full macOS run before the release pull request | 50 min, 70 with a lost Mac | none | none |
| The release pull request's checks, from the last push on | 11:22:22 to 12:10:21, 48 min | | 20 min |
| From green to the merge | 1 min 35 s | | |
| `Tests` on `main`, which the release waits for | 12:11:59 to 12:31:26, 19 min 27 s | | under 1 min |
| `Release`, to the file on PyPI | 12:31:28 to 12:32:57, 1 min 29 s | | the same |
| **From the last push to PyPI** | **1 h 10 min** | | **25 min, 30 at most** |

## The first five runs of ordinary pull requests (03, check 3)

| Run | From start to end |
|---|---|
| 52760562843 (#240) | 11:13, red |
| 52762685329 (#240) | 12:18 |
| 52764900282 (#240) | 13:06 |
| 52770257270 (#243) | 13:17 |
| 52772853434 (#243) | 14:51, beside the macOS run that was started by hand |

The middle value is 13:06, where 15 minutes were wanted and the four pull requests before v24 took 16 to 24.
