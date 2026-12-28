# 14 release-26

0.26.0, with everything that is done and reviewed.

## Behaviour

1. **README:** "A page you leave open stays current": a page nobody touched for 5 minutes looks every 15 seconds and catches up when it is touched; a tab in the background isn't spoken of as one that doesn't ask, since a program that hosts the page can call it visible. What a session's start does and doesn't wait for, and the line a later message can bring. That a change of access made on another machine holds here once its notes are in.
2. **`CLAUDE.md`:** the lines the tickets wrote are read together and shortened; the page's rule on what a quiet tab may not leave out (10, rule 5) stands beside `live.js`.
3. **A bug sweep** (`bug-sweep`) over 08 to 13, and over what 03 and 17 changed in `erudition/`. A finding counts by v22's bar: an account that sees or does what it shouldn't, lost data, a "done" that isn't true, an everyday case that goes wrong, or anything worse than 0.25.0.
4. **The Mac's own run** before the release: the tests, `pytest -m speed -n 0`, `scripts/ui_check.py`. And the last full daily runs of 16 and 17 on `main`: `Daily Mac` green; a red of `Stalls` blocks only when its cause is in Erudition, else it goes to the backlog with its seed.
5. **The release** as the README's "Releasing" says, then `erudition pin 0.26.0`. Its pull request is the first that `Speed` can block (07, rule 2).

## Files

**May touch:** `README.md`, `CLAUDE.md`, `WHY.md`, `erudition/__init__.py`, `specs/`, and what a finding of the sweep needs.

## Depends on

10 to 13, 16, 17.
