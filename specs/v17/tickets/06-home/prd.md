# 06 home

Home in Ridge (D4–D7, R7–R9). Reference: `specs/v17/design/ridge-night-home.*` and `ridge-day-home.*`. Data shapes: `specs/v17/evidence/page-data.md`.

## Behaviour

1. **Header band:** "Home", the date, and four counts: threads working, waiting on you (in the accent when over zero), objectives open, log lines today.
2. **Working now:** the fullest thread as the panel: project tile, machine, title, the share full in large numerals (accent when `near`), tokens over the compaction point, the ridge with its marked moments and the dashed compaction line, the five-part bar with its legend, one line "Compacts by itself at N, in about N turns" (the turns part only when given), "Frees N" with a **Compact** button (D7; v16's confirm and instructions unchanged) and **Open thread**. The other threads as cards: tile, machine, title, share, tokens, bar, state line. Every card and the panel open the thread page.
3. **Waiting on you** under it behind a horizontal ruler, across the column, two columns of items in 05's order: a mono kind label, the title, where it came from, and the item's own action (a waiting thread per T5; a draft's Approve and Discard as today). "All N" opens the full list as its own view, with a way back (F7).
4. **Today** on the right behind a vertical ruler: the log lines newest first as the timeline, the project under each, the newest dot in the accent, `today_lines` of them, then "Whole log".
5. **States:** no thread working ("Nothing is running. Threads show here while they work and for N hours after."); one thread (the panel alone); nothing waiting (one line, "Nothing waits on you."); no log lines today (yesterday's last three under "Yesterday"); data still loading (the frame with grey bars, no layout jump); a part whose data failed (the reason there, the rest of Home intact).
6. **Narrow** (T10): the order Working now, Waiting on you, Today; the ridge under the number; cards one a row.
7. The old Recent threads list, settings line and project card leave Home (the rail and Settings hold them).
8. **`ridge.js`** (new, shared with 07) exports two drawing functions and nothing else: `bar(el, groups, reserve)` and `ridge(el, points, marks, limit)`. 07 calls them and does not edit the file.

## Files

**May touch:** `erudition/ui_static/home.js`, `home.css`, `drafts.js`, `erudition/ui_static/ridge.js` (new), `scripts/ui_checks/home.py`, `tests/page_world.py` and `tests/fixtures/page/` (worlds for item 5).
**Must not touch:** every `.py` under `erudition/`, `style.css`, `thread.js`, `context.js`, other views' files.
