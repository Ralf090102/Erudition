# 02 project-objective: eval

## Checks

1. **Claude-runs.** Page check: on a project, "Add an objective" → text → Enter → the line is under the note's `### Now` (on a note without one: directly under `## Objectives`) and in the page's list without a reload; the Done tile's total grows by one. Fails before the control is drawn there.
2. **Claude-runs.** As acme on a project it may only read (the check fakes `writable: false` in `/api/objectives` too, as `scripts/ui_checks/project.py` does for `/api/project`): no control. On a project note with an empty `## Objectives`: the control and no hint, and adding works. With no `## Objectives` heading: no control, the hint shows.
3. **Claude-runs.** The note view's existing add checks still pass (the shared control).

## Done when

Checks 1 to 3 pass, 1 shown failing first.
