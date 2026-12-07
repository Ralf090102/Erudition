# 03 mcp-scope-mode

**Goal:** with `ERUDITION_SCOPE` set, every MCP tool only reads and returns content the scope may see and only writes where it may write. Personal mode (unset) behaves exactly as 0.5.4.

## Startup

**Only when `ERUDITION_SCOPE` is set**, the server loads the manifest and resolves the scope at import, next to `VAULT_PATH`. Personal mode keeps today's lazy, per-call manifest loading and its warnings, so a broken manifest never stops the personal server.

In scope mode, an unknown name or an unreadable manifest makes `erudition` (MCP stdio) exit non-zero before serving, with the error on stderr. Claude Code then shows the server as failed rather than silently serving the whole vault. If the manifest becomes unreadable mid-session, the scope's on-demand reads fail closed: every tool call returns `Refused: scope '<name>' could not be loaded.` until it is fixed.

## Named seams (07 patches these)

All scope-mode filtering goes through these functions. 07's bites bypass them one at a time.
- `server._scope_paths(paths) -> list`: used by `list_notes`, the `search_notes` index loop and the fallback scan.
- `pending.scope_lines(lines, scope) -> list`.
- `logline.read_log_lines(vault, interface, projects, days, order)`.

A builder may add helpers, but these names exist and are the only filter points.

## Refusal format

One shape for every refusal: `Refused: <what> is outside scope '<name>'.` The message never includes the target file's contents. The same message is returned whether or not the path exists, and whether a pending id is out of scope or unknown (`Refused: id <id> not found in scope '<name>'.`). So no reply reveals existence.

**Folder arguments** (`list_notes`, `search_notes`), using 01's `covers_folder`:
- `inside` → normal, filtered;
- `contains` (e.g. `01-Projects`) → the scope's readable paths beneath it, never a refusal;
- `outside` → refusal.

## Tools in scope mode

| Tool | Scope-mode behaviour |
|---|---|
| `read_note(path)` | allowed if `scope.readable(path)`, else refusal |
| `list_notes(folder)` | `""` lists the union of `notes` and `shared`. A folder outside the scope is refused. Results are filtered with `readable` before returning. |
| `search_notes(query, folder, include_archive)` | hits are filtered with `readable` **before** any file is read for snippets (index and fallback scan both). A folder outside the scope is refused. Counts and the slow-search message report the scoped count only. No hits: `No matches in scope '<name>'.` |
| `rebuild_search_index()` | allowed (the index is shared); the result reports the scoped note count only |
| `write_note`, `append_to_note`, `str_replace_in_note` | allowed if `scope.writable(path)`, else refusal (a shared file refuses writes) |
| `save_memory`, `sync_memory`, `list_memory_types` | always refuse: `Refused: memory tools are personal-only (scope '<name>').` |
| `append_log_line(project, ...)` | `project` must be in `scope.projects`, else refusal. The unknown-project check runs inside the scope only (so no warning reveals a note elsewhere). Returns only the written line, as today. |
| `list_pending(days)` | only pending lines whose project is in `scope.projects`. Daily paths in the output are kept (they are dates, not content). |
| `resolve_pending(approve, discard, edits)` | ids outside the scope's lines are refused individually (others proceed). `["all"]` means all of the scope's lines. An edit whose `[[X]]` names a project outside the scope is refused. |

## New tools (both modes)

- `recent_log(project="", days=14)`: Log lines from `## Log` (not pending) of the Daily notes dated within the last `days` **calendar** days (today included), newest first, as written. This is the same day rule as `list_pending`. Personal mode: all projects, or the one named. Scope mode: only `scope.projects`; a named project must be in the scope, else refusal.
- It is implemented in `logline.py` as `read_log_lines(vault, interface, projects: set[str] | None, days: int | None, order: "newest" | "oldest")`. `projects=None` means all and `days=None` means no limit. 04 and 06 reuse it.
- `scope_info()`: scope mode returns name, `notes`, `shared`, `projects`. Personal mode returns `personal (full vault)`. Skills call it to choose their scope branch.

The tool count becomes 15. `tests/test_smoke.py`'s count is updated.

## Non-goals

Hiding tools; per-note ACLs; filtering inside SQL (the result loop is enough at vault scale; revisit only if a scoped search is measurably slow).

## Edge cases

- Path tricks: `..`, absolute paths, a backslash path, a case-changed path on Windows. A symlink or junction inside `notes` pointing elsewhere **in** the vault (e.g. at `02-Areas`) is refused through 01's resolved-path check; `_resolve` alone doesn't catch it.

## Personal-mode snapshot (shared with 04 and 07)

`scripts/make_snapshot.py` runs every tool, and, from 04 on, every hook, in personal mode on a given fixture vault. It writes normalised outputs (timestamps and temp paths replaced) to `tests/fixtures/personal_snapshot/`. 03 creates the script and commits the snapshot generated from a `main` (0.5.4) worktree. A test compares current outputs to the snapshot. 04 and 07 extend the same script.
- `read_note` on a shared folder entry (`Templates`) reads files under it, not the folder.
- `append_log_line` for a parent (`Tuncarp`) and a child (`Amblee`) both work.
- `resolve_pending(approve=["all"])` with zero scope lines returns "nothing to resolve in scope".

## Files

**May touch:** `erudition/server.py`, `erudition/logline.py`, `erudition/pending.py`, `erudition/search_index.py`, `tests/test_server*.py`, `tests/test_pending*.py`, `tests/test_logline*.py`, `tests/test_smoke.py` (tool count only), `tests/conftest.py` (a `scoped_server` fixture), `scripts/make_snapshot.py`, `tests/fixtures/personal_snapshot/**`, `tests/test_personal_snapshot.py`.
**Must not touch:** `hooks.py`, `bootstrap.py`, `doctor.py`, `render.py`, `lint.py`, `scope.py` (consume its interface; a needed change goes back to 01 as an amendment).

**Depends on:** 01.
