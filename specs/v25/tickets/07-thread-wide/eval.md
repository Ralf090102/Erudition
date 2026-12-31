# 07 thread-wide: eval

The page checks run on made-up threads with 1, 5 and 300 events. "Room" is what `prd.md` 1 calls so: 400, 699, 700, 900, 1048, 1099, 1100, 1380 (a window of 1680 with the sidebar), 1616 (1916) and 2200 px.

## Checks

1. **Claude-runs.** Below 1100 px the page is as in 0.27.1: the boxes of every part have the same place and size (compared by a script, to the pixel, at 400, 699, 700, 900 and 1048 px; at 1099 it is as at 1048). Home's chart is the same to the pixel, too.
2. **Claude-runs.** From 1100 px: the panel's right edge is the right edge of the right column, the view ends at the window's margin at 1380 and 1616 px and is 1640 px wide at 2200. The words beside the number don't overlap it, with a share of 100 % and 1,000 turns.
3. **Claude-runs.** With 300 events, scrolled to the start, the middle and the end of the story: "What fills it" begins within 40 px of the window's upper edge or of the panel's end, and the last row of the right column can be reached. With every group unfolded, with the bar of a lost server and with the install's window open, too.
4. **Claude-runs.** With 1 and 5 events the right column doesn't scroll by itself.
5. **Claude-runs.** At 1100, 1380, 1616 and 2200 px the letters in the chart are 9 px high, and no two labels or names overlap in any of 50 made-up charts (a script draws them from a seed). In at least 40 of them two names or more are drawn at 1380 px. A chart whose name would lie over "NOW" leaves it out and shows it in the tip.
6. **Claude-runs.** For an account, a step that names a file it may not know of shows the same word at the jump as in the tip. `tests/test_canary_v6.py` finds nothing.
7. **Claude-runs.** News come, a group is unfolded and an objective is ticked while both columns are scrolled: neither moves. The same with the keyboard's focus in the right column. To a note and Back: both are where they were.
8. **Claude-runs.** The order of Tab at 400, 900 and 1380 px is that of `prd.md`. A half-typed draft and a half-typed wish for the compaction keep text, focus and cursor while the window is drawn over 1100 px and back. axe finds nothing in the three forms.
9. **Claude-runs.** Without a chart, without Compacting, without a context: no half of the panel is empty (each part's box holds text or a drawing).
10. **Claude-runs.** Every edge case of `prd.md` is in a page check or in a walk's map.
11. **Claude-runs.** A thread with 300 events is drawn in the wide form in no more than a tenth more time than in 0.27.1, in turns.
12. **Claude-runs.** What a release needs (`plan.md`), for `release/0.28.0`. The screenshots at 1380 and 1616 px are looked at in both appearances, and go to the user with the release.
13. **User-checks:** on both machines, a long thread in a full window: is the space used, and does the right column stay as you want it?

## Done when

1 to 12 are green. 13 is asked with the release; what the user finds there is polish of this ticket.
