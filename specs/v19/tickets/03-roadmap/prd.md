# 03 roadmap

The project's `specs/` as a timeline on the project page (D5).

## Behaviour

1. A "Roadmap" section on the project page, after Threads, when the project's note has a `repo:` the resolver accepts (rule 2).
2. **One resolver**, shared by `render._attach_board` and `roadmap.py` (new), so the Dashboard and the page agree:
   - `repo:` must be a single folder name (no `/`, `\`, `..`, `~`, drive or URL scheme); it names `projects_root / <name>` on this machine (`manifest.current_host()`), which, resolved, must lie inside `projects_root`. Anything else: no repo (the Dashboard shows the project without a board, as for a URL today).
   - For an account other than personal, the repo's zone (`access.repo_zone(view.table, repo_dir, remote, projects_root, …)`) must be a zone the account holds; else no repo. Personal sees any accepted repo.
   - No path from the resolver is sent to the page.
3. `roadmap.py` reads:
   - `specs/board.md`: each `## vN…` heading with its table rows: ticket number, name, status, depends on, wave, and the status cell's text after its first word as evidence. A row with too few cells is skipped and the version says "1 row couldn't be read" (or N).
   - `specs/vN/plan.md` for each version: frontmatter `status`, `build`; the title line after `# vN: `, with any parenthesised part shown as it is (e.g. "Ridge, polished (Erudition 0.18.3)"); the `## Goal` paragraph; the `## Amendments` bullets.
   - A version whose plan frontmatter has no `status`, or whose plan or board heading can't be read at all, is drawn as one line saying "Couldn't be read".
   - Versions are ordered by number, newest first: v19, v18, …, v10, v9, …, v1. A version in the board with no plan, or a plan with no board table, is drawn with what is known.
4. The page draws one vertical timeline, as Activity draws its days: each version a dot with its name, title and status. Every version with `status: building` is open (with none building, the newest); open: its goal, its tickets grouped by wave (name, status, evidence muted and cut at 160 characters with "…", the whole in its `title`), its amendments. Every other version is one line and opens on click (a disclosure; several may be open).
5. A wave with more than 12 tickets shows 12 and "N more", which shows the rest.
6. The section rides in `/api/project`'s answer as `roadmap`; nothing is stored.

## States

- No `repo:`, or one the resolver refuses: no section.
- The repo folder missing on this machine: "The repo isn't on this machine."
- No `specs/`, or no board and no plans: "No roadmap yet."
- 400 to 1280 px, night and day.

## Non-goals

Ticket bodies, editing, a roadmap across projects, a time-scaled chart.

## Files

**May touch:** `erudition/roadmap.py` (new), `erudition/project.py`, `erudition/render.py` (the shared resolver), `erudition/ui_static/project.js`, `erudition/ui_static/project.css`, `tests/test_roadmap.py` (new), `tests/test_project.py`, `tests/test_render.py` (new cases only), `tests/test_canary_v6.py` (its own section), `tests/page_world.py` (a `repo:` and `specs/` for the Bakery), `tests/fixtures/page/*.json`, `scripts/ui_checks/project.py`.
**Must not touch:** `gate.py` (it keeps its own plan reader), `hooks.py`, `access.py`.

## Depends on

Nothing.
