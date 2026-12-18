# 05 page

`ui_static/context.js` draws 04's data. Layout from v15 stays; rows are added inside "show what fills it". D15: build, then screenshots to the user.

## Behaviour

1. **Bar.** Unchanged: groups in colour before expanding.
2. **Largest 10** (D9): one compact line of chips above the groups when the list is open: name, tokens, mark.
3. **Three levels** (D4): group → kind or server → item; each level sorted by size, top 8 then "N more", items under 0.5 % of the window folded into "the rest". Each row: name, tokens, share of the window, mark.
4. **Marks** (D3): none for exact, "reported", `≈`; a one-line key under the list.
5. **Notes** are their own group with their notes as items (03 §7), never inside Messages too. **Repeats** inside the Messages group: "facts.md read 3 times, ≈9k".
6. **Never used** (D1-D): a short list under setup, "Loaded, never used since the last compaction", with size; no buttons yet (07).
7. **Growth chart:** each step is a point; hovering or focusing one shows its growth and its 3 largest items; steps over 2 % of the window are marked. Keyboard reachable.
8. **States:** no split yet (Messages items only, setup as one row "asking…"); split failed (setup as one row, its total); a program with no items (today's list); 0 steps after a compaction ("Just compacted: the summary, ≈Nk").
9. **Width:** readable from 400 px; long names cut with an ellipsis and the full name on hover and to screen readers. Motion follows v15 (none with reduced motion).
10. **Colours:** existing roles only; a new colour is a new role in `themes.py` first (`DESIGN.md`).

## Files

**May touch:** `erudition/ui_static/context.js`, `erudition/ui_static/style.css`, `erudition/ui_static/thread.js` (only to pass data), `erudition/themes.py` (only for a new role), `scripts/ui_check.py`, browser tests, `tests/page_world.py` and `tests/fixtures/page/` (new worlds for item 8's states only).
**Must not touch:** `erudition/threadpage.py`, `erudition/sessions.py`, `erudition/ui.py`.
