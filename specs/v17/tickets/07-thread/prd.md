# 07 thread

The thread page in Ridge, drawn for 400 px first (D6–D8, R3–R6). Reference: `specs/v17/design/ridge-night-thread.*` and `ridge-day-thread.*`. Data shapes: `specs/v17/evidence/page-data.md`. Built after 06 in the same wave or with `ridge.js`'s two functions (06 §8) stubbed from the brief; it never edits `ridge.js`.

## Behaviour

1. **Top:** the way back with the project, the state (working, waiting, idle), the title at text size, one mono line (machine, started, messages).
2. **The panel:** the share full in large numerals (accent when `near`) with tokens over the compaction point and turns left; the five-part bar and legend; "How it grew" as the ridge: points spaced by step with idle gaps capped, every point inside the plot (F12), the compaction line labelled with its number, the end labelled with the total now, marked moments labelled, a tip on hover and focus that closes on blur and Escape (R6, F12); then "Compacts by itself at N." and "Compacting now frees about N." with the **Compact** button (D7).
3. **What fills it** behind a horizontal ruler: the five groups as rows with their chip, tokens and share, sorted by size, opening as `breakdown_open` says; items under a group as v16 (top 8, "N more", the rest folded, marks for reported and estimated, the key under the list); Connected servers lists each server with its switch, calls made, tokens, then "Turn off the N unused · frees N" with undo (R5); labels in plain words (R4); the same percentages as the legend.
4. **Story** behind a ruler, as the timeline, "All N".
5. **States**, v16's kept and redrawn: no split yet, split failed, a program with no items, just compacted, waiting on a question (the question card on top per T5), a thread the account may not see.
6. Wider than 700 px the panel and the breakdown sit side by side; the content is the same.

## Files

**May touch:** `erudition/ui_static/thread.js`, `context.js`, `server.js`, `thread.css`, `scripts/ui_checks/thread.py`, `tests/page_world.py` and `tests/fixtures/page/` (worlds for item 5).
**Must not touch:** every `.py` under `erudition/`, `style.css`, `home.js`, `home.css`, `ridge.js`.
