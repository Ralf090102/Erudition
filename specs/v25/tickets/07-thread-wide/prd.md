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

The drawing: [views.html](../../design/views.html).

## Behaviour

1. **From 1100 px of room** it is drawn as above. Room is the width of `#main` without the page's two sides of 36 px: a window of 1400 px with the sidebar has 1100, one of 1680 has 1380, one of 1916 has 1616. With less, everything is as in 0.27.1, today's widest (1048 px) included: the two columns from 700 px and the one column beside a chat.
   One helper (`room.js`, which 08 uses too) says which form is drawn, and draws anew when the room crosses 1100 px. A stylesheet doesn't decide it, since the order of the parts changes with it.
2. **The view grows with the window up to 1640 px,** from its left edge as every view, so the two windows above are filled up to their margin. The words above the panel (what the thread does, the question it waits on, a failure) keep lines of at most 880 px.
3. **The panel takes the whole width.** Left, 380 px wide: the share, how much of how much, the turns left, the bar, its legend and Compacting. The words beside the number go under it when they don't fit. Right: the chart, 220 px high. It is drawn at the width it has on the page, and anew when that changes, so its letters have 9 px at every width. The charts of Home and of the narrow forms stay to the pixel.
   - Without a chart (fewer than two points) Compacting stands at the right.
   - Without both, the number, the bar and the legend take the whole width, one beside the other.
4. **Names at the jumps.** Beside the dots of the three largest steps since the last compaction stands the step's largest item with that item's own size: "plan.md +18k". (The page has both already, in the steps that the tips name.) A name longer than 28 characters loses its middle. One that would lie over the line's end, another label or the edge isn't drawn, and its dot keeps the tip that it has today. The names are those a tip shows, so an account sees no other ones.
5. **Under the panel** the story stands at the left. At the right, over 36 % of the width, at least 420 and at most 600 px, stand "What fills it", the drafts and the project's card, one under the other. A line of the story ends at 880 px.
6. **The right column stays in sight** while the story scrolls, 16 px under the window's upper edge. When it is higher than the window it scrolls by itself, and the page goes on once its end is reached. When the story is shorter than the right column, nothing stays or scrolls by itself. While the bar of a lost server stands over the page, the column begins under it. While the install's window (03) is open, the column's last row can be scrolled above it.
7. **"How it got here"** takes the place of "What fills it" as today, in the same column.
8. **Nothing jumps:** while news come, a group is unfolded or a tick is drawn, the page and the right column stay where they were scrolled to. Back to the thread brings both places again.

## Look

Colours, faces, spacing and the ruler as they are. The hairline inside the panel between its two parts is the one that parts of the panel have today, upright. The names at the jumps are in the labels' mono, `panel-muted`, without a box: boxed are only where it compacts, its compactions and now, as today.

`DIRECTION.md`: under "The ridge" the names at the jumps, for the wide form alone, and under a new heading "Settled (the user, 2026-12-31)" the thread's wide form, which the frames of v17 don't show. 08 and 09 add their own line there. `DESIGN.md` gets the wide form's measures.

## Keyboard and screen reader

- Tab goes from the panel to the right column and then into the story, in every form. So nobody has to go through 300 lines to reach what is always in sight. The project's card and the drafts come before the story in the wide form and after it in the others, as they are seen there.
- The right column is a region with the name "Beside the story".
- What the focus comes to in the right column is scrolled into sight.
- The chart's text alternative stays as it is; the names at the jumps are in it already.

## Non-goals

Another content for the narrow forms; a list of the files a thread touched; a chart one can zoom; wider forms of Log, Health, Search and a note, whose lines of text would only get longer.

## Edge cases

A thread with 1 event, with 5 and with 300; every group of "What fills it" unfolded (some 60 rows); no context known at all (no panel: story left, drafts and project right); a thread that waits on an answer with a question of 600 characters; a page on another machine (nothing that is only done at the host is a button); a thread that belongs to no project and has no drafts; the note reader open over the right column; a window drawn from 1500 to 1000 px and back while a text is typed in the compaction's field, or in a draft (its part moves, and the text, the focus and the place of the cursor stay); 200 % zoom at 1920 px (960 px of room: the two columns); a chart with six compactions; a step whose item the account may not know of.

## Files

**May touch:** `erudition/ui_static/` (`thread.js`, `thread.css`, `context.js`, `ridge.js`, `style.css`, `app.js` for where a view was scrolled to, `room.js` new), `erudition/ui.py` (the list of the page's files), `erudition/__init__.py`, `tests/test_ui_static.py`, `scripts/ui_checks/`, `scripts/walks/`, `DESIGN.md`, `DIRECTION.md`, `README.md`, `CLAUDE.md`, `specs/`.
**Must not touch:** `home.js` and Home's panel (its chart stays as it is), `erudition/themes.py`, `tokens.css`, `erudition/threadpage.py`, `erudition/sessions.py`.

## Depends on

06.
