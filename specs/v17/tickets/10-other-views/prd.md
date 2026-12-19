# 10 other-views

The views v17 doesn't redesign, moved into Ridge with their review faults fixed: the note reader, search, memories, Health, the whole log and the objectives list (the full Waiting list is 06's). Same content and actions as 0.17.

## Behaviour

1. **All:** the shell's header band and tokens; section labels, buttons, links and the timeline as 04 and 02 define them; no ruler unless a view has two areas side by side.
2. **Note reader** (F10, R10): text capped near 70 characters a line; headings on the scale (0.17.2 fixed their spacing); inline code never breaks inside a word unless the word is wider than the column; tables scroll sideways with a fade instead of wrapping; a contents list from h2 and h3 on a note over three screens.
3. **Search** (F8): a result opens the note at the matching line with the match marked; a Log result is a link to its day; snippets are cut at word ends and show no raw backticks.
4. **Health** (F5, F11): the summary line agrees with the counts under it (errors named first); a machine on an older version than this one is marked; code is drawn as code; every command has Copy.
5. **Memories and objectives** (R12): "0 next" shows nothing; memory names in words; a copy marked "also in …".
6. **New since you last looked** (D17): at the top of Memories, when `new` isn't empty, a section "New since <when>" listing each memory and decision (kind, title, project, when; a decision opens its project, a memory opens itself) and one **Mark seen** button that posts the newest shown item's time, empties the section and clears the rail's count; a failed post says so and keeps the list.
6. Every existing check for these views still passes; each numbered fault gets a check that fails first.

## Files

**May touch:** `erudition/ui_static/note.js`, `search.js`, `memories.js`, `objectives.js`, `health.js`, `log.js`, `views.css`, `scripts/ui_checks/views.py` (its worlds are built there). `erudition/reader.py` and `erudition/search_index.py` only where a fault is in the data (F8's line number), with a test in their own test files. Health's summary text (F5) is fixed in `health.js` from the counts the data already gives.
**Must not touch:** `style.css`, `home.js`, `thread.js`, `context.js`, `drafts.js`, `server.js`, `app.js`, `state.js`, `erudition/home.py`, `erudition/threadpage.py`, `erudition/sessions.py`, `tests/page_world.py`, `tests/fixtures/`.
