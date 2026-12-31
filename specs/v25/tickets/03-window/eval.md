# 03 window: eval

Page checks run in a real browser against a real server whose `erudition upgrade` is the stand-in of `tests/update_world.py`. The stand-in writes its record through the same code as the real run. That the real one does so too is 05's.

## Checks

1. **Claude-runs.** An install, step by step: the stand-in stops before each, and the window is compared with the table in `prd.md`, title and states included. Then the reload, the end, and the closing after 6 seconds.
2. **Claude-runs.** A failure at each step in turn, as the owner and as a work account: the right step has the cross, the reason is Home's, and what a work account copies has no path.
3. **Claude-runs.** Where it opens: the tab that pressed, a second tab, a work account's in which nobody pressed, one on another machine (`Two`), and a run from a terminal. Only the first opens by itself; each other one opens by "Show steps". A work account's tab that pressed opens by itself too.
4. **Claude-runs.** Hidden, then the end: the message at the foot, for one that worked and one that failed, and "Show steps" from there.
5. **Claude-runs.** It stays open under the pointer and with the focus in it, and closes 6 seconds after both left. With something left to do it stays.
6. **Claude-runs.** The keyboard alone: from the line to "Show steps", through the window, Escape, and the focus afterwards.
7. **Claude-runs.** 400, 599, 600, 900 and 1280 px wide, day and night, 200 % zoom, reduced motion, a reason of 400 characters: axe finds nothing, nothing scrolls sideways, no toast lies over the window, and the last line of the view can be read. The screenshots are looked at.
8. **Claude-runs.** A login that ends, and one that loses its access, while the window is open: nothing of it is left on the page.
9. **Claude-runs.** Going back to a version whose page has no window: that page says that it is in use, once.
10. **Claude-runs, measured.** The step in the window against the step in the record, over ten installs of the stand-in with steps of 0.3 to 3 seconds, with a second tab open: 2.5 seconds late at most.
11. **Claude-runs.** The random walks (`scripts/walks/run.py`) know the new controls and find no new fault in 300 walks.
12. **Claude-runs.** An idle page asks for no more than today: the counts of `/api/changes`, `/api/ping` and `/api/install` over five minutes, with no install going on and no failure standing.

## Done when

All twelve are written down, and each new page check was red once against a page that breaks its rule.
