# 08 docs

## Behaviour

- README:
  - a section "The home screen": what it shows, `erudition ui`, how it stops, that only the personal account runs it, what the login link protects against and what it doesn't, one screenshot made from `ui_world`;
  - "Saving and syncing memories", the Hooks section's `stop` bullet and the Configuration table: 02's rules and `memory_mirror`. The sentence saying `sync_memory()` errors when no folder is set is wrong today and goes;
  - "Bootstrap and doctor": doctor writes the health summary, and when;
  - Upgrading, Windows: close the home screen first;
  - the Status line.
- A note for 0.4–0.12 users: the Stop hook could delete Claude Code's own memories in other repos; fixed in 0.13.0. The builder confirms the first affected version from the tags before writing it.
- WHY: "Not a hosted product" still holds; one paragraph on why a local page, why Obsidian stays the editor, and why the page only acts on drafts.
- `CLAUDE.md` (repo): the UI's three layers and `scripts/ui_check.py`, in two lines.

## Non-goals

The release (09). Yanking old releases (the user's call; offered at the close). Announcing anything.

## Data, state, persistence; UI states

n/a: documentation.

## Edge cases

No private vault, client, account or machine name in README, WHY or the screenshot.

## Files

**May touch:** `README.md`, `WHY.md`, `CLAUDE.md`, `docs/home-screen.png` (new), `tests/test_readme_examples.py`.

**Must not touch:** code.

## Depends on

02, 07.
