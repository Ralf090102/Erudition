# 12 inputs-and-agents (if there is time)

Two things from use: an area's note can say what to read, and a shared skill's agents are set up with it.

## Behaviour: inputs in area notes

1. **An area note may have `### Inputs`** under `## Links`, in the form that a project note has.
2. **They count for a session** whose project's note names that area in its `area` property. The project's own come first; the same target is said once.
3. **The limits stay:** the same number and length of hints for a session as today, the project's filling them first.
4. **An account gets an area's inputs** only when it may read that area note, and only targets it may read.
5. **Lint's rule for the block** covers area notes too.

## Behaviour: agents of a skill

6. **A skill with a folder `agents/`** of `*.md` files that are agent definitions (front matter with `name` and `description`) gets each linked into the account's `agents` folder when `bootstrap` links the skill, by the same rules: an own file in its place is set aside, a link of a skill that is gone is dropped.
7. **Doctor** names an agent that isn't linked, or that leads nowhere, as a warning.

## Non-goals

Inputs in any other note; an area of an area; agents that belong to no skill; agent definitions of other programs.

## Edge cases

An area that doesn't exist, or whose note is held; a project with several areas; a circle of targets; two skills with an agent of the same name (the first by name is linked, doctor says so); an `agents/` folder with other texts in it (left alone); Windows without the right to make links (as the skills do it).

## Files

**May touch:** `erudition/inputs.py`, `erudition/hook_inputs.py`, `erudition/inputsread.py`, `erudition/projectnote.py`, `erudition/lint.py`, `erudition/bootstrap.py`, `erudition/doctor.py`, `tests/test_inputs.py`, `tests/test_hook_inputs.py`, `tests/test_inputsread.py`, `tests/test_lint.py`, `tests/test_bootstrap.py`, `tests/test_bootstrap_scope.py`, `tests/test_doctor.py`, `tests/test_canary_v6.py`, `tests/operations/agents.py` (new), `tests/operations/agents.seen` (new), `specs/v27/`.
**Must not touch:** `erudition/hooks.py`, `erudition/server.py`, `erudition/ui.py`, `README.md`, `specs/board.md`.

## Depends on

09 (`bootstrap.py`), 11 when it is built, and time before 13.
