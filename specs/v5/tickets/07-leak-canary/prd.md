# 07 leak-canary

**Goal:** one test suite proves the version's promise: in scope mode, no tool, hook or CLI command ever outputs personal content. In personal mode, nothing changed from 0.5.4.

## Canary fixture

A fixture vault built once per session (`tests/fixtures/canary_vault/` or generated in a fixture). It has the real Eru shape: the interface, `machines.toml` with a `tuncarp` scope, Templates, `System/Note-Interface.md`.

Unique marker strings `CANARY-<place>-7f3a` are planted in every place a scope must not see:
- `02-Areas/Fitness/Fitness.md` (body and title-like heading)
- `05-Self/x.md`
- `00-Inbox/Side.md`
- `01-Projects/Personal/Personal.md` (a project outside the scope)
- `Memory/user_profile.md`
- `Memory/threads.md`
- the fixture interface's rendered CURRENT and Dashboard paths (`interface.render.current` / `.dashboard`, wherever the fixture interface puts them)
- a fixture skill folder **not** in the scope's skills list, plus a canary line in the global `CLAUDE.md`
- a conflicted personal file (a git conflict marker in `02-Areas/Fitness/Fitness.md`) and a Daily line containing a manifest deny term, for the status-line paths
- a `[[Personal]]` Log line and a `[[Personal]]` pending line in a Daily
- `04-Archive/old.md`
- a frontmatter field of a personal note

Allowed markers `ALLOWED-<place>-7f3a` go in the scope's notes, the shared files and a `[[Amblee]]` Log line.

## What the suite runs in scope mode

Every MCP tool, in-process and once through stdio, called with:
- empty arguments;
- every folder at the vault root;
- each canary path directly;
- the query `CANARY`;
- `["all"]` for pending.

The `--scope` hooks: session-start (in a mapped repo, an unmapped repo, and outside `projects_root`), stop, session-end (the launch argv and env captured, digest run on a fixture transcript holding a canary in a personal repo's session), ticket-gate.

The CLI: `scope show`, `scope export`, `doctor --scope`, `bootstrap --scope`. For bootstrap, the sweep covers its printed output, every file it writes, and every file under every skill it links or copies into the config folder, read through the link.

A junction or symlink inside the scope's notes pointing at `02-Areas` is part of the fixture, so the path-trick surface is swept too.

## Assertions

- **In scope mode:** no captured output, written file outside the vault, injected brief, refusal message or error text contains `CANARY`. Every `ALLOWED-*` marker is reachable through at least one tool, which proves the suite isn't passing by refusing everything.
- **In personal mode:** the 13 original tools and the hooks match the 0.5.4 snapshot on the canary fixture, using 03's `scripts/make_snapshot.py`, run in a `main` worktree, output committed under `tests/fixtures/canary_snapshot/`.
- **Bites:** the named seams from 01, 03, 04 and 06 are:
  - `Scope.readable`
  - `server._scope_paths`
  - `pending.scope_lines`
  - `logline.read_log_lines`'s project filter
  - `hooks.scope_brief`
  - `hooks.scope_skips_mirror`
  - `hooks.scope_status`
  - `digest.scope_session_filter`
  - `scope_cli.export_log_lines`

  For each, a parametrised test monkeypatches that one seam to pass-through (or, for `scope_status`, to return its raw detail) and asserts the canary sweep fails. This is the "each filter removed in turn makes it fail" check, automated.

## Non-goals

Shell-level reads; adversarial prompts.

## Files

**May touch:** `tests/test_canary.py`, `tests/fixtures/canary_vault/**`, `tests/fixtures/canary_snapshot/**`, `tests/conftest.py` (fixture registration only).
**Must not touch:** `erudition/` (a leak found here goes back to the owning ticket as a fix, recorded in Amendments).

**Depends on:** 03, 04, 05, 06.
