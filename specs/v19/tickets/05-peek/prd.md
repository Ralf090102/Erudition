# 05 peek

A read-only side panel for a vault note (D8).

## Behaviour

1. One delegated click handler in `peek.js` (new) catches a plain click (or Enter) on a link that names a vault note and opens the peek instead of the note view. Ctrl/Cmd-click, Shift-click and middle-click keep the link's normal behaviour. The links, chosen by where they stand and not by their address:
   - in the thread page's Story, the notes it names;
   - in the project page's Links, a note in the graph or in the list (a project there still opens as a project);
   - in the search view, a result that opens a note, also when Enter in the search box opens the first one.

   Every other link to a note goes to the note view as today: "Open the note", "The rest of Why in the note", "Open it as a note", a search result that opens the Log or the Memories.
2. The peek is a panel on the right, 480 px wide, with its own scrim element (not the rail's `#scrim`), role `dialog`, `aria-modal="true"`, named by the note's title. Under 900 px it fills the screen. While it is open, `#rail`, `#bar`, `#app` and `#skip` are `inert`, Tab goes round inside it as in the rail sheet, and a toast stays above the scrim to be clicked. The `/` shortcut does nothing meanwhile: `rail.js` doesn't open its sheet (it listens first, in the capture phase, so the peek can't stop it), and the search box is inert.
3. It draws the note's blocks with the note view's block drawing (`/api/note`, the drawing shared from `note.js`), **blocks only**: the objectives block is drawn as its plain list, done items in the note view's done style, with no boxes, menus or Add; any other checklist keeps the disabled boxes `/api/note` gives it. At its top: ✕, "Open note" (the note view) and "Open in Obsidian" (as the note view offers it).
4. A search result's peek marks the words and scrolls to the line, as the note view does with the address's `find` and `line` (`marked` in `note.js`, given the peek's own element), and says the same sentence when they aren't in the note any more. A match in the note's properties draws them, open, above the blocks, as the note view does. "Open note" keeps `find` and `line`. The note view looks for the words among the objectives too: until now a hit there was said to be gone ("it changed after the search").
5. Escape, the scrim or ✕ closes it. The focus goes back to where it was: the search box when Enter there opened the peek, else the link, found by its `data-k`, since the thread page may have been redrawn meanwhile; if that link is behind a closed fold (a lone read that became a run), to the fold's line; if it is gone, to the view's title. Under 900 px the search box is in the closed sheet, so there it is the first result. Story names one note in several events, so its links get a key of their own (`story.js`: the path and the event's time, for a run of reads the time of its first, which stays when the run grows).
6. Links inside the peek open the note view and close the peek. So does anything that changes the address, the browser's Back included. A login that ends or changes empties and closes it (`server.js` `startOver`): another login's words may not stay.
7. It is a new overlay: its scrim and panel use existing colour roles (surface, rule, and the rail sheet's scrim colour); DESIGN.md gains its entry in 06.

## States

- Loading: "Loading" in the panel.
- A note gone or that the account may not read: the note view's own message for it.
- An empty note: its title only.
- Night and day.

## Non-goals

Editing, files outside the vault, a peek from Home or the rail.

## Files

**May touch:** `erudition/ui_static/peek.js` (new), `erudition/ui_static/style.css`, `erudition/ui_static/note.js` (share the drawing and the marking), `erudition/ui_static/story.js` (the links' keys), `erudition/ui_static/app.js` (load the module), `erudition/ui_static/server.js` (`startOver`), `erudition/ui_static/rail.js` (the `/` shortcut; the sheet's Tab going round, shared), `erudition/ui_static/index.html` (the scrim and panel elements), `scripts/ui_checks/views.py`, `scripts/ui_checks/thread.py`, `scripts/ui_checks/project.py`, `scripts/ui_checks/shell.py` (its way back from a note starts with a click in Story, which now opens the peek), `tests/test_ui_static.py` (the served-files rule reads an import that names nothing).
**Must not touch:** `reader.py`, `ui.py`, `dom.js`, `graph.js`.

## Depends on

01, 02 and 04 (it touches `index.html`, `style.css`, `app.js`, `server.js`, `objectives.js`, `story.js` and the views they change).
