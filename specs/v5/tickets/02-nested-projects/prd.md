# 02 nested-projects

**Goal:** a project note one level deeper (`01-Projects/Tuncarp/Amblee/Amblee.md`) is a first-class project in renders and lint. Its parent (`Tuncarp`) stays a project and lists its children.

## Behaviour

- **Project discovery:** a project is any `<dir>/<dir>.md` under the projects root at depth 1 (`<root>/<P>/<P>.md`) or depth 2 (`<root>/<G>/<P>/<P>.md`) whose frontmatter has `type: project`. 01's `Scope.projects` uses the same rule. Depth 3 and deeper is ignored.
- **Typing for lint:** the note interface types notes by location. A vault whose interface has only `"01-Projects/*/{folder}.md" = "project"` doesn't type depth-2 notes, so lint skips their section checks. That is acceptable, and nothing breaks. A vault that adds `"01-Projects/*/*/{folder}.md" = "project"` gets full section linting for them. The test fixtures include that line, and 09 adds it to Eru. Discovery for renders doesn't depend on the interface line; frontmatter decides.
- **Parents:** a depth-2 project's parent is the depth-1 project whose folder contains it, if that folder's own note exists. The model records `parent` and `children`.
- **Dashboard.md:** a child is listed under its parent, indented, with its own status and open count. A parent's row shows its own counts only, so nothing is counted twice.
- **CURRENT.md:** children appear in the Projects list in the same one-line format, after their parent.
- **Lint L13:** a folder `<root>/<G>/` with no `<G>/<G>.md` but containing nested projects keeps today's L13 finding (not migrated). Nested projects under an existing parent note don't trigger L13.
- **Size warnings and hot spots** cover nested notes.
- **Same name at two depths** (`<root>/Amblee/Amblee.md` and `<root>/Tuncarp/Amblee/Amblee.md`): lint error (basenames are unique vault-wide; the existing duplicate-basename rule may already catch it, in which case reuse it).

## Non-goals

Depth 3 and deeper; areas (`02-Areas` stays depth 1); changing the interface's location pattern syntax.

## Data and state

`VaultModel` project entries gain `parent: str | None` and `children: list[str]`. No persisted state.

## Files

**May touch:** `erudition/render.py`, `erudition/lint.py`, `tests/test_render*.py`, `tests/test_lint*.py`.
**Must not touch:** `server.py`, `scope.py`, `manifest.py`, `hooks.py`.

**Depends on:** none.
