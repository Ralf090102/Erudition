# 01 quiet-ground

S1 and S2 of the plan's audit.

## Behaviour

1. No view draws the hairline grid behind its content. `body` keeps `background-color: var(--canvas)` and loses its `background-image`; the `--grid-line` variable goes with it. The rulers, the cards' borders and the panel are unchanged.
2. The rail's counts are all in the muted colour (`.places .count`), with no accent:
   - Memories: `N new` when there are new memories, else the count, as today.
   - Health: `N to fix`, with a red dot (`.dot.accent`, 7 px, the existing class) inside the same `span.count`, after the words, when `health_to_fix > 0`. `.places a` is a two-column grid, so the dot sits in the count's column, not as a third child. The dot is `aria-hidden`; the words already say it.
   - Log: unchanged (`N today`).
   - On the current page's link every count is muted like the others (the `#rail a[aria-current] .count.accent` rule goes with the accent class); the link itself is marked by its background and red edge.
3. The `.new` class (Log's "N new since your last visit" and a line's "New") is in the text colour at its current weight, not the accent.

## States

- No rail counts (the rail is off, or a count isn't known): nothing changes from today.
- `health_to_fix` 0 or missing: no dot.
- Health is the current page: the count muted; the dot stays red.
- Night and day, 400 to 1280 px: as above in both.

## Non-goals

- Changing what the counts count, or adding counts.
- Any other place's red (04 and 05).

## Files

**May touch:** `erudition/ui_static/style.css` (the `body` rule, `--grid-line`, `.places .count*`, the current-page count rule, `.new`), `erudition/ui_static/rail.js` (the counts' classes and the dot), `erudition/ui_static/log.js` only if `.new` needs a class change, `scripts/ui_checks/shell.py`, `scripts/ui_checks/views.py` (Log's check).
**Must not touch:** `erudition/themes.py`, `DESIGN.md` and `DIRECTION.md` (06 updates them), any other view's stylesheet.

## Depends on

Nothing.
