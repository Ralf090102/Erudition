# v21/06: 0.21.0, released and installed

2026-12-24, on the Mac this is built on (macOS, Python 3.15), with four to six other agents testing beside it: a load of 30 to 45.

| Check | Result |
|---|---|
| 1 the suite, ruff, mypy | 6,824 passed, 55 skipped on the merged tree (#187); ruff and mypy clean. The release's own run (#188): all 28 jobs green, on Windows, macOS and Linux |
| 2 page checks | 431 pass |
| 3 the release | run "releasing 0.21.0" on the merge's commit, green; on PyPI; the wheel's 119 files are the source's, byte for byte; tag `v0.21.0` made by the run |
| 4 installed by `erudition upgrade` | 0.20.0 before, 0.21.0 after, no approval needed, doctor fails nothing for either account |
| 4 Home after one note's change | 41 ms, the median of 10 (limit 50) |
| 4 the largest project page | 43.5 KB (limit 45) |
| 4 Inputs asked again | 227 ms (limit 200): **missed at this load**, to be measured again |
| 4 nothing changes for 20 s | can't be seen while agents write: no vault file was read, 6 to 14 documents were sent |
| 5 a new thread is in the open tab | six threads, from their session file being made to the card being drawn: 0.8, 1.6, 2.4, 2.6, 2.8 and 4.5 s. **Two of six within 2 s** |

## What the misses come from

The page's server asks T3 Code about every thread whose transcript was written in the last 26 hours, each 15 s, and every ask starts a program for a second of processor time (0.86 s of its own, 0.13 s of the system's). A day of delegates leaves a hundred such threads, so four of these programs run without end while a page is open, in 0.20.0 as in 0.21.0; and an answer older than 30 s counts as none, so rows change that didn't. Beside that the server itself takes 2 to 9% of a core.

`t3 thread list` would answer for a whole project at once, but it leaves out delegated threads, which are the many.

The cure, for 0.22.0: a thread that T3 Code said is done, and whose transcript is as it was at that ask, isn't asked about for an hour. Checks 4 (Inputs, the quiet 20 s) and 5 are repeated on 0.22.0.

## The upgrade didn't restart the page's server

0.20.0's `upgrade` has no such step; 0.21.0's has. The old server ran on until `erudition ui` of the new version told it to stop. From 0.21.0 on the upgrade does it.
