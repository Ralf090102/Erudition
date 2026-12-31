# 07 thread-wide: eval

The page checks run on made-up threads with 1, 5 and 300 events. "Rooms" are the view's own widths: 400, 699, 700, 900, 1099, 1100, 1388 (a window of 1680 with the sidebar), 1624 (1916) and 2200 px.

## Checks

1. **Claude-runs.** Below 1100 px the page is as in 0.27.1: the boxes of every part have the same place and size (compared by a script, to the pixel, at 400, 699, 700, 900 and 1099 px).
2. **Claude-runs.** From 1100 px: the panel's right edge is the right edge of the right column, the view ends at the window's margin at 1388 and 1624 px and is 1760 px wide at 2200.
3. **Claude-runs.** With 300 events, scrolled to the start, the middle and the end of the story: "What fills it" begins within 40 px of the window's upper edge or of the panel's end, and the last row of the right column can be reached. With every group unfolded, too.
4. **Claude-runs.** With 1 and 5 events the right column doesn't scroll by itself.
5. **Claude-runs.** At 1100, 1388, 1624 and 2200 px the letters in the chart measure the same, and no two labels or names overlap in any of 50 made-up charts (a script draws them from a seed). A chart whose name would lie over "NOW" leaves it out and shows it in the tip.
6. **Claude-runs.** For an account, a step that names a file it may not know of shows the same word at the jump as in the tip. `tests/test_canary_v6.py` finds nothing.
7. **Claude-runs.** News come, a group is unfolded and an objective is ticked while both columns are scrolled: neither moves. The same with the keyboard's focus in the right column.
8. **Claude-runs.** The order of Tab is the order of the boxes from left to right and top to bottom at 400, 900 and 1388 px. axe finds nothing in the three forms.
9. **Claude-runs.** Without a chart, without Compacting, without a context: no half of the panel is empty (each part's box holds text or a drawing).
10. **Claude-runs.** Every edge case of `prd.md` is in a page check or in a walk's map.
11. **Claude-runs.** The thread's document costs no more than in 0.27.1 (`tests/test_page_speed.py`, and `scripts/page_speed.py` before and after).
12. **Claude-runs.** What a release needs (`plan.md`), for `release/0.28.0`. The screenshots at 1388 and 1624 px are looked at in both appearances, and go to the user with the release.
13. **User-checks:** on both machines, a long thread in a full window: is the space used, and does the right column stay as you want it?

## Done when

1 to 12 are green. 13 is asked with the release; what the user finds there is polish of this ticket.
