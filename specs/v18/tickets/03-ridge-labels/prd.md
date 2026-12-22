# 03 ridge-labels

S4 of the plan's audit: the ridge chart names where it compacts, each compaction and now in boxes, and leaves the costliest steps as dots.

## Behaviour

1. `ridge()` draws boxed labels for three kinds only: the limit (`g.label.limit`, "COMPACTS AT 167K"), each mark of kind `compaction` (`g.label.compaction`, "COMPACTED"; today it is `g.label.mark`), and the end (`g.label.now`, "NOW 89K"). A mark of kind `step` is drawn as its dot (`circle.mark`) with no box. Every mark, compactions included, keeps its `circle.mark`.
2. Every mark keeps its dot and, where the ridge is interactive, its focusable spot and tip. The tip shows the time, the size and the mark's label as the data gives it, in its own case ("Bakery.md", "MultiEdit", "Not in the transcript").
3. The text alternative (`said`) names the steps after the compactions: "…; the costliest steps: 08:04 Bakery.md, 08:09 MultiEdit, 08:12 Not in the transcript." Steps in time order, at most `RIDGE_STEPS` (3) of them, as the data gives.
4. A step's label (`threadpage._label`) names a file or note by its file name only: a path target `01-Projects/Bakery/Bakery.md` → `Bakery.md`, `/code/garden/beds.py` → `beds.py`. A tool or kind name is unchanged. `Shown` decides first, so an account still sees only what it may; a path `Shown` hides stays hidden.
5. With fewer boxes, `place()`'s collision rules are unchanged; a compaction label with no room is still left out.

## States

- No compaction, no limit: only "NOW".
- Several compactions: one box each, as room allows.
- A step that is also the end: the end's box only.
- Non-interactive ridges: dots only, names in the text alternative.
- Panel and canvas grounds, night and day, 400 to 1280 px.

## Non-goals

- Which steps are marked (`RIDGE_STEPS`, `_fills`), the chart's shape, colours or hatching.
- Label case (uppercase boxes stay).

## Files

**May touch:** `erudition/ui_static/ridge.js`, `erudition/threadpage.py` (`_label` only), `tests/test_page_data.py`, `tests/fixtures/page/*.json` (rewritten with `PAGE_FIXTURES=write` and read), `scripts/ui_checks/shell.py` (the ridge checks: `MARKS`, label overlap, tips), `scripts/ui_checks/home.py`, `scripts/ui_checks/thread.py`.
**Must not touch:** `style.css` (the label styles stay), `sessions.py`.

## Depends on

Nothing (sequential after 02).
