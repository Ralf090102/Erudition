# 03 roadmap

The project's `specs/` as a timeline on the project page (D5).

## Behaviour

1. A "Roadmap" section on the project page, after Threads, when the project's note has a `repo:` this machine can resolve.
2. `roadmap.py` (new) builds it, from the repo resolved as `render._attach_board` does (one shared resolver, moved or exported, used by both):
   - `specs/board.md`: each `## vN…` heading with its table rows (ticket number, name, status, depends on, wave, the status cell's evidence text).
   - `specs/vN/plan.md` for each version: frontmatter `status`, `build`; the title line (its release in brackets if given, e.g. "Erudition 0.18.3"); the `## Goal` paragraph; the `## Amendments` bullets.
   - Versions ordered by number, newest first (v10 after v9). A version in the board with no plan, or a plan with no board table, is drawn with what is known.
3. The page draws one vertical timeline, as Activity draws its days: each version a dot with its name, release and status. The version with `status: building` (or, with none building, the newest) is open: its goal, its tickets grouped by wave (name, status, evidence text muted), its amendments. Every other version is one line and opens on click (a disclosure; several may be open).
4. A wave with more than 12 tickets shows 12 and "N more", which shows the rest.
5. The section rides in `/api/project`'s answer as `roadmap`; nothing is stored.

## States

- No `repo:`, or a URL: no section.
- The repo folder missing on this machine: the section says "The repo isn't on this machine."
- No `specs/` or no board and no plans: "No roadmap yet."
- A plan or board that doesn't parse: that version's line says "Couldn't be read" and the others draw.
- 400 to 1280 px, night and day.

## Edge cases

- A Windows path in `repo:` (relative with backslashes).
- An account sees the section only for a project it may read (the project page's own rule); no repo path is sent to the page.

## Non-goals

Ticket bodies, editing, a roadmap across projects, a time-scaled chart.

## Files

**May touch:** `erudition/roadmap.py` (new), `erudition/project.py`, `erudition/render.py` (the shared resolver), `erudition/ui_static/project.js`, `erudition/ui_static/project.css`, `tests/test_roadmap.py` (new), `tests/test_project.py`, `tests/test_render.py`, `tests/test_canary_v6.py`, `tests/fixtures/page/*.json`, `scripts/ui_checks/project.py`.
**Must not touch:** `gate.py` (it keeps its own plan reader), `hooks.py`.

## Depends on

Nothing.
