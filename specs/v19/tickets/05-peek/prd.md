# 05 peek

A read-only side panel for a vault note (D8).

## Behaviour

1. One delegated click handler in `peek.js` (new), on the thread page's Story, the project page and the search view only, catches a plain click (or Enter) on a vault note link (`a[href^="#/note/"]`, as `dom.noteLink` and the links graph's list make them) and opens the peek instead of the note view. Ctrl/Cmd-click, Shift-click and middle-click keep the link's normal behaviour.
2. The peek is a panel on the right, 480 px wide, with its own scrim element (not the rail's `#scrim`), role `dialog`, `aria-modal="true"`, named by the note's title. Under 900 px it fills the screen. While it is open, `#rail`, `#bar` and `#app` are `inert`.
3. It draws the note's blocks with the note view's block drawing (`/api/note`, the drawing shared from `note.js`), **blocks only**: the objectives block is drawn as its plain list with no ticks, menus or Add. At its top: ✕, "Open note" (the note view) and "Open in Obsidian" (as the note view offers it).
4. Escape, the scrim or ✕ closes it; the focus goes back to the link that opened it. Links inside the peek open the note view and close the peek.
5. It is a new overlay: its scrim and panel use existing colour roles (surface, rule, and the rail sheet's scrim colour); DESIGN.md gains its entry in 06.

## States

- Loading: "Loading" in the panel.
- A note gone or that the account may not read: the note view's own message for it.
- An empty note: its title only.
- Night and day.

## Non-goals

Editing, files outside the vault, a peek from Home or the rail.

## Files

**May touch:** `erudition/ui_static/peek.js` (new), `erudition/ui_static/style.css`, `erudition/ui_static/note.js` (share the drawing), `erudition/ui_static/objectives.js` (a read-only drawing of the block), `erudition/ui_static/app.js` (load the module), `erudition/ui_static/index.html` (the scrim and panel elements), `scripts/ui_checks/views.py`, `scripts/ui_checks/thread.py`, `scripts/ui_checks/project.py`.
**Must not touch:** `reader.py`, `ui.py`, `rail.js`, `dom.js`, `graph.js`.

## Depends on

01, 02 and 04 (it touches `index.html`, `style.css`, `app.js`, `objectives.js` and the views they change).
