# 02 project-objective

The note view's "Add an objective" control on the project page.

## Behaviour

1. Under the project page's Objectives list, the control the note view draws (`objectives.js` `adding`), unchanged: "Add an objective" opens a text field; it adds to the section `addsTo` picks, as in the note view: `### Now` when the note has it, else directly under `## Objectives`. No section choice (user, v19 critic round).
2. The project page feeds the control the way the note view does: it asks `/api/objectives` for the project note (`feed`/`take`, so `O.lists` holds it) and, after an add, asks `/api/project` again as its tick does, so the list and the band's Done tile follow.
3. The control is drawn when `/api/objectives` says `writable`. A `## Objectives` with no items yet gets "No objectives yet." and the control in place of the hint. A note with no `## Objectives` heading, or one `/api/objectives` answers with an error, has no control and keeps what it shows today.
4. The control is shared, not copied: `objectives.js` exports what both views use.
5. Added while building: a tick or an add answered after the person has left the page no longer asks `/api/project` for the view that is open instead (ticking did so before this ticket).

## Non-goals

Any change to the write path, to undo, or a section choice.

## Files

**May touch:** `erudition/ui_static/project.js`, `erudition/ui_static/project.css`, `erudition/ui_static/objectives.js`, `erudition/ui_static/note.js` (to use the shared export), `scripts/ui_checks/project.py`, `scripts/ui_checks/views.py`.
**Must not touch:** `objectives.py`, `ui.py`.

## Depends on

Nothing. 05 and 03 change the same files after it.
