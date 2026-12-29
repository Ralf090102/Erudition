# A quiet page (v23/10)

## Left alone for 33 real minutes

One page beside a thread, in Chromium on the Mac, on a server with the released limits (`ui.py` ends itself when no page
was open for 30 minutes). Nobody touched the page. What it asked, for each five minutes:

| Minutes | `/api/ping` | `/api/hello` | `/api/changes` | documents |
|---|---|---|---|---|
| 0 to 5 | 0 | 300 | 297 | 4, at the load |
| 5 to 10 | 280 | 20 | 20 | 0 |
| 10 to 15 | 280 | 20 | 20 | 0 |
| 15 to 20 | 280 | 20 | 20 | 0 |
| 20 to 25 | 280 | 20 | 20 | 0 |
| 25 to 30 | 280 | 20 | 20 | 0 |
| 30 to 33 | 170 | 12 | 12 | 0 |

The server still ran at the end. A line was then written to the day's log and the mouse moved: the page showed the line
0.72 s after the move.

## What 18 tabs cost

`scripts/tabs_replay.py` on the PC on 2026-12-29 (Windows 11, 12 cores, 4 to 9% busy), the server's share of a core, the
three cases side by side, three times:

| | Share of a core | Middle one | Of 18 used |
|---|---|---|---|
| 18 tabs, all used | 29.0, 24.8, 27.8% | 27.8% | 100% |
| 17 of them quiet | 10.6, 10.5, 10.9% | 10.6% | 38%, target 40 |
| all quiet | 6.9, 6.9, 7.5% | 6.9% | 25%, target 25 |

The Mac's numbers are taken at night, when nothing else runs on it.

## Page checks

All 627 passed on the Mac on 2026-12-29, in light and dark, the 17 of `scripts/ui_checks/quiet.py` among them. Those move the
page's clock and count its requests; the run above is the one with the real clock.

Three of the checks' own helpers were at fault before that:

- **`Site.close()`** waited until the port of the server it had killed was free. A program that this server was just
  starting holds the port for as long as it lives, so one check in 627 failed after its last step (0.25.0's own run had
  seen the same once). Only a server that is started again at the same address needs that port, so only `kill()` waits.
- **`up_to_date()`** took the page for current one question after a change. The server may answer with what it saw up to
  a second ago, and the checks turn the page's clock, so that question came some milliseconds after the change: "an open
  reword follows its objective" pressed Save on the list from before. With the check's premise written down (the new line
  is on the page) it failed in 1 of 8 plays; since the helper waits for that second, in none of 24.
- **The clock of the quiet checks** was turned up to 16 seconds at once. The page gives up a request after ten, so
  whatever was on its way then made it take the server for gone (2 of 9 plays). The clock now waits for the page's
  answers. On a server that is 0.3 s slower the old helper failed in each check it reached; with the new one they pass.
