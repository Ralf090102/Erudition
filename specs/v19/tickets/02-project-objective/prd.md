# 02 project-objective

The note view's "Add an objective" control on the project page.

## Behaviour

1. Under the project page's Objectives list, the same control the note view draws (`objectives.js`): "Add an objective" opens a text field and a Now / Later / Someday choice, Now selected.
2. It sends the existing `objectives.change` `add` request for the project note; on success the new objective is in the list without a reload and the counts in the band (Done tile) follow the next answer.
3. The control is drawn only when the account may write the project note (the rule the note view uses). A note with no `## Objectives` gets the existing answer.
4. The control is shared, not copied: `objectives.js` exports it and both views use it.

## Non-goals

Any change to the write path or to undo.

## Files

**May touch:** `erudition/ui_static/project.js`, `erudition/ui_static/project.css`, `erudition/ui_static/objectives.js`, `erudition/ui_static/note.js` (to use the shared control), `scripts/ui_checks/project.py`, `scripts/ui_checks/views.py`.
**Must not touch:** `objectives.py`, `ui.py`.

## Depends on

03 (both touch `project.js`).
