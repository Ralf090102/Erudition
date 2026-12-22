# 03 roadmap

The project's `specs/` as a timeline on the project page (D5, D11, D16). Built last; it may move to a later version (D14).

## Behaviour

1. A "Roadmap" section on the project page, after Threads, when the project's note has a `repo:` the resolver accepts (rule 2).
2. **One resolver**, shared by `render._attach_board` and `roadmap.py` (new), so the Dashboard and the page agree:
   - `repo:` must be a single folder name (no `/`, `\`, `.`, `..`, `~`, drive or URL scheme); it names `projects_root / <name>` on this machine (`manifest.current_host()`), which, resolved, must lie inside `projects_root`. Anything else: no repo (the Dashboard shows the project without a board, as for a URL today). `render` accepts an existing absolute path today, which `erudition lint` already warns about (L1); such a note loses its Dashboard board and its most-changed files, and the README says so.
   - For an account other than personal, the repo's zone (`access.repo_zone(view.table, repo_dir, remote, projects_root, …)`) must be a zone the account may read; else no repo. That check comes before the folder is looked for: a missing folder has no origin, so only a zone's `repos` can place it, and otherwise it gives no section either. Else an account could learn which repos are on the machine by writing names into its own note. Personal sees any accepted repo. The Dashboard's boards stay personal-only, as now.
   - A file under `specs/` is read only if it resolves inside the repo.
   - No path from the resolver is sent to the page.
3. `roadmap.py` reads `specs/board.md`: each heading that starts `## vN` (what follows the number varies), with the first table under it.
   - Columns go by the header's names, any case, in any order. `Ticket` and `Status` are required; `#`, `Depends on` and `Wave` are used when there; any other column is ignored. A ticket's name is its link's text.
   - `\|` isn't a cell's end. A row with more cells than the header has a `|` inside its status text: the extra cells belong to the status. A row with fewer is skipped, and the version says "1 row couldn't be read" (or N).
   - A status cell is split at its first `:`, `.`, `,`, `;` or `(`: what stands before it is the status ("done", "GitHub half done 2026-12-10"), or only its first word when that is more than four words; what follows is the evidence.
   - Tickets group by the first number in their `Wave` cell; those without one come last, and a table without the column is one list with no wave names.
4. It reads `specs/vN/plan.md` for each version: frontmatter `status`, `build`; the title after `# vN: `, with any parenthesised part shown as it is (e.g. "Ridge, polished (Erudition 0.18.3)"), else the whole heading; the goal, which is the first paragraph under `## Goal` or the paragraph that starts `**Goal:**`; under `## Amendments`, each top-level list item or paragraph as one entry (headings, tables and code are left out).
   - A version whose plan frontmatter has no `status`, or whose plan or board heading can't be read at all, is drawn as one line saying "Couldn't be read".
   - Versions are ordered by number, newest first: v19, v18, …, v10, v9, …, v1. A version in the board with no plan, or a plan with no board table, is drawn with what is known.
5. The page draws one vertical timeline, as Activity draws its days: each version a dot (filled for one being built) with its name, title and status. Every version with `status: building` is open (with none building, the newest); open: its goal, its `build`, its tickets grouped by wave (number, name, status, "after 01, 02" while it isn't done, evidence muted and cut at 160 characters with "…", the whole in its `title`), its amendments, each cut at three lines with "More". Every other version is one line, its title cut, and opens on click (a disclosure; several may be open, and each stays as it was left until the page is loaded again). A version with nothing to open is a line without the disclosure.
6. A wave with more than 12 tickets shows 12 and "N more", and so do more than 8 amendments after the first 8; "N more" shows the rest.
7. Its own route, `POST /api/roadmap` `{path}` (D16), behind the same checks as `/api/project`. The page asks it when the project's view is entered or loaded again by hand, not with the home poll or an older Activity page; until it first answers, nothing is drawn, since only the answer says whether there is a section. Nothing is stored.

## States

- No `repo:`, or one the resolver refuses: no section.
- The repo folder missing on this machine: "The repo isn't on this machine." (another account: only as rule 2 says).
- No `specs/`, or no board and no plans: "No roadmap yet."
- A board that isn't text: "The board couldn't be read.", over the versions their plans give.
- The route fails: the section says why, with the rest of the page as it is.
- 400 to 1280 px, night and day.

## Non-goals

Ticket bodies, editing, a roadmap across projects, a time-scaled chart.

## Files

**May touch:** `erudition/roadmap.py` (new), `erudition/render.py` (the shared resolver), `erudition/ui.py` (the route), `erudition/ui_static/project.js`, `erudition/ui_static/project.css`, `erudition/ui_static/style.css` (the hidden status line, which made a long page a pixel longer), `README.md` (the `repo:` sentence), `CLAUDE.md` (the page's modules), `tests/test_roadmap.py` (new), `tests/test_render_dashboard.py` (new cases only), `tests/test_ui_routes.py`, `tests/test_canary_v6.py` (its own section), `tests/page_world.py` (`specs/` in the Bakery's repo), `tests/ui_world.py` (acme's zone gets the `remotes` that place it), `tests/fixtures/page/*.json`, `scripts/ui_checks/project.py`.
**Must not touch:** `gate.py` (it keeps its own plan reader), `hooks.py`, `access.py`, `project.py`.

## Depends on

02 and 05 (the project page), 04 (the page fixtures).
