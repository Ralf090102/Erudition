# 08 page

The four screens of the mix on the canvas, in today's plain look. `ui_static/`, split by screen.

## Behaviour

1. **One tab, several views**, in the address's hash: `#/` home, `#/thread`, `#/note/<path>`, `#/search/<query>`, `#/memories`. The browser's Back works. A tab opened for a thread starts on `#/thread` and remembers its thread; Home and "Back to the thread" move between them.
2. **Thread** (D3, D4): the header's bar has its parts in colour with a legend in the opened list; until the split is there the used part is one colour. The bar's whole width is `limit` (plan, A2): the free part is what is left until it compacts. Text beside it: "53% full, compacted once"; without a limit the tokens ("182k tokens"). Over 80 %: "compacts soon". The list ends with "Compacts at about 368k tokens. The model can hold 1M." Colours differ in lightness as well as hue, pass 3:1 against their neighbours or have a gap, and the list names each part, so colour never carries it alone. The notes part says "estimated".
   Story: reads in a row fold ("Read 6 notes", opens). A changed note shows its first part, "Show all" for the rest. Newest first, "Show more" after 30.
   It refreshes every 5 s while visible and every time it becomes visible, and redraws only on a change. The split is asked for at opening and when the context moved.
3. **Note:** 03's tree, properties folded, "Linked from", Back, "Open in Obsidian" (counted). An image loads through the key; a failed one shows its name. A long note scrolls; opening a link starts at the top, Back returns to where one was.
4. **Search:** the box is on every view, `/` focuses it. Results appear 150 ms after typing stops, the hit marked, arrow keys and Enter work; a later answer never replaces a newer one. Filters: project, "Include archive". A result opens its note; a Log line opens its day, or nothing when it has no path; an outside memory opens in Memories.
5. **Home:** "Waiting for you" (today's Needs you), the story over projects by day, and beside it Projects, Recent threads with how full, What agents remember, Sync. Health and Access stay as folds below. Under 900 px it is one column. A recent thread opens its thread view.
6. **Objectives** in the thread view and in a project's view: tick and untick at once with Undo; "Add an objective", reword and move through a small menu per item. `changed` shows the current text with "This changed meanwhile".
7. **Memories:** the list by place, filter by text; open to read, Edit (whole text), Delete (asks, then "Deleted. Undo"), "Deleted in the last 30 days" with Undo. Read-only ones say so.
8. **Sync line:** "Synced 14:20", "Syncing…", "Not synced: …". Held: names the files in plain words and "Sync now". On an account's page only synced or failed.
9. **Settings** at the foot: "Open this page in every new thread" on/off. Counts of the last 7 days, personal page.
10. Keyboard, focus and screen reader rules of v13 hold. Everything works at 400 px. Light and dark.

## UI states

Each view: loading, empty ("Nothing yet…" in words that fit), error (the part says so, the rest works), gone (the banner). Thread `waiting`: "This thread has just started." `unknown`: what is known plus why.

## Files

**May touch:** `erudition/ui_static/*`, `erudition/ui.py` (`STATIC`), `tests/test_ui_static.py`, `tests/ui_world.py`, `scripts/ui_check.py`.
