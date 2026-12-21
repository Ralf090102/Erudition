# 05 peek

A read-only side panel for a vault note (D8).

## Behaviour

1. A vault note link in the thread's Story, the project page's links (Links, Linked from, the links graph's list) and search results opens the peek instead of the note view, on a plain click or Enter. Ctrl/Cmd-click, Shift-click and middle-click keep the link's normal behaviour (the note view, a new tab).
2. The peek (`peek.js`, new) is a panel on the right, 480 px wide, over a scrim, with role `dialog`, `aria-modal="true"` and the note's title as its name. Under 900 px it fills the screen.
3. It holds the note as the note view draws it (`/api/note`, the same block drawing, shared from `note.js`), with ✕ and, at its top, "Open note" (the note view) and "Open in Obsidian" (as the note view offers it).
4. Escape, the scrim or ✕ closes it; the focus goes back to the link that opened it. The focus stays inside the panel while it is open. Links inside the peek open the note view (and close the peek).
5. It is a new overlay component: DESIGN.md gains its entry in 06, using existing roles (surface, rule, and the rail sheet's scrim).

## States

- Loading: "Loading" in the panel.
- A note gone or that the account may not read: the note view's own message for it.
- An empty note: its title only.
- Night and day.

## Non-goals

Editing, files outside the vault, a peek from Home or the rail.

## Files

**May touch:** `erudition/ui_static/peek.js` (new), `erudition/ui_static/style.css`, `erudition/ui_static/note.js` (share the drawing), `erudition/ui_static/story.js`, `erudition/ui_static/project.js`, `erudition/ui_static/search.js`, `erudition/ui_static/index.html` (the script), `scripts/ui_checks/views.py`, `scripts/ui_checks/thread.py`, `scripts/ui_checks/project.py`.
**Must not touch:** `reader.py`, `ui.py`.

## Depends on

02 and 04 (it touches `project.js` and `story.js` after them).
