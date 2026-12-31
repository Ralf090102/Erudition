# 07 thread-wide

A thread's page uses a full window. Released as 0.28.0.

```
┌ panel ─────────────────────────────────────────────────────────────┐
│ 20 %   73K of 367K         │  COMPACTS AT 367K ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │
│        about 92 turns left │                       backlog.md +22k │
│ ▇▇▇▇▇▇──────────────▨      │          plan.md +18k   ╱│   ╱╲   NOW │
│ legend                     │        ╱╲      ╱╲   ╱   │ ╱           │
│ Compacting now frees …  [ ]│ ______╱  ╲____╱  ╲_╱    │╱            │
└────────────────────────────────────────────────────────────────────┘
 ■ STORY                 HIDE COMMANDS   ■ WHAT FILLS IT   LARGEST FIRST
 10:42  Read 3 files                     ▸ System            29k    8%
 10:41  git show origin/main:…           ▸ Memory and notes  24k    7%
 10:40  Read backlog.md                  …
 …                                       ■ MY-PROJECT      OPEN PROJECT
 (goes on for screens)                   (stays in sight while the story scrolls)
```

## Behaviour

1. **From 1100 px of room for the view** (a window of about 1400 px with the sidebar, 1170 without) it is drawn as above. Below that everything is as today, the two columns from 700 px and the one column beside a chat.
2. **The view grows with the window up to 1760 px,** from its left edge as every view. A window of 1680 or 1920 px is filled up to its margin. The words above the panel (what the thread does, the question it waits on, a failure) keep lines of at most 880 px.
3. **The panel takes the whole width.** Left, 320 px wide: the share, how much of how much, the turns left, the bar, its legend and Compacting. Right: the chart, 220 px high whatever its width. The letters in the chart have one size at every width.
   - Without a chart (fewer than two points) Compacting stands at the right.
   - Without both, the number, the bar and the legend take the whole width, one beside the other.
4. **Names at the jumps.** Beside the dots of the three largest steps since the last compaction stands what was read and how much it added: "plan.md +18k". A name longer than 28 characters loses its middle. One that would lie over the line's end, another label or the edge isn't drawn, and its dot keeps the tip that it has today. The names are those a tip shows, so an account sees no other ones.
5. **Under the panel** the story stands at the left and takes what is left. At the right, 420 px wide (480 from 1500 px of room), stand "What fills it", the drafts and the project's card, one under the other.
6. **The right column stays in sight** while the story scrolls, 16 px under the window's upper edge. When it is higher than the window it scrolls by itself, and the page goes on once its end is reached. When the story is shorter than the right column, nothing stays or scrolls by itself.
7. **"How it got here"** takes the place of "What fills it" as today, in the same column.
8. **Nothing jumps:** while news come, a group is unfolded or a tick is drawn, the page and the right column stay where they were scrolled to.

## Look

Colours, faces, spacing and the ruler as they are. The hairline inside the panel between its two parts is the one that parts of the panel have today, upright. The names at the jumps are in the labels' mono, `panel-muted`, without a box: boxed are only where it compacts, its compactions and now, as today.

`DIRECTION.md`: under "The ridge" the names at the jumps, for the wide form alone, and under a new heading "Settled (the user, 2026-12-31)" the thread's wide form, Memories' two halves (08) and the project's panel (09), which the frames of v17 don't show. `DESIGN.md` gets the wide form's measures.

## Keyboard and screen reader

- Tab goes in the order in which one reads, in each of the three forms: panel, story, right column in the wide one; as today in the two others.
- What the focus comes to in the right column is scrolled into sight.
- The chart's text alternative stays as it is; the names at the jumps are in it already.

## Non-goals

Another content for the narrow forms; a list of the files a thread touched; a chart one can zoom; wider forms of Log, Health, Search and a note, whose lines of text would only get longer.

## Edge cases

A thread with 1 event, with 5 and with 300; every group of "What fills it" unfolded (some 60 rows); no context known at all (no panel: story left, drafts and project right); a thread that waits on an answer with a question of 600 characters; a page on another machine (nothing that is only done at the host is a button); a thread that belongs to no project and has no drafts; the note reader open over the right column; a window drawn from 1500 to 1000 px and back while a text is typed in the compaction's field (it stays, with the focus); 200 % zoom at 1920 px (960 px of room: the two columns); a chart with six compactions; a step whose item the account may not know of.

## Files

**May touch:** `erudition/ui_static/` (`thread.js`, `thread.css`, `context.js`, `ridge.js`, `style.css`, `app.js` for where a view was scrolled to), `erudition/threadpage.py` (what a step added, in the chart's marks), `erudition/__init__.py`, `tests/test_threadpage.py`, `tests/test_ui_static.py`, `scripts/ui_checks/`, `scripts/walks/`, `DESIGN.md`, `DIRECTION.md`, `README.md`, `CLAUDE.md`, `specs/`.
**Must not touch:** `home.js` and Home's panel (its chart stays as it is), `erudition/themes.py`, `tokens.css`, `erudition/sessions.py`.

## Depends on

06.
