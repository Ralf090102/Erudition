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

## Page checks

All 624 (312 in light, 312 in dark) passed on the Mac, the 14 of `scripts/ui_checks/quiet.py` among them. Those move the
page's clock and count its requests; the run above is the one with the real clock.
