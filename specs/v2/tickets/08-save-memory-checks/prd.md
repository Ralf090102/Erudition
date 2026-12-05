# 08 save_memory checks

## Behaviour
`save_memory(type, name, description, content, sessions="", overwrite=False, dry_run=False)`:

- Frontmatter keeps `name`, `description`, `metadata.type`, and adds top-level `sessions` (when given) and `updated: <today>`.
- With the interface's `memory.require_sessions`: empty `sessions` → refused with the reason.
- With `memory.require_provenance`: a body with no `(stated YYYY-MM-DD)` or `(adopted YYYY-MM-DD)` → refused with the reason.
- After writing, size vs the memory-file tier: past caution/action → the result carries `⚠ N KB past caution|action`. Never refused for size.
- No interface → both requirements off, behaviour as 0.3.1 plus the `updated` field.

## Non-goals
Narrowing a vault's taxonomy (config, Eru Phase 8); checking `MEMORY.md` size (lint L10).

## Files
May touch: `erudition/server.py`, `tests/test_server.py`.
Must not touch: `taxonomy.py` defaults.

## Decisions made while building
- Provenance uses lint's own L10 regex, so `save_memory` and `erudition lint` can't disagree.
- Size is measured on the whole file (frontmatter + body), in KiB, as lint measures it; the warning also shows on a dry run.
- A manifest or interface that fails to load doesn't block the write: checks are off and the result carries the warning.
- `memory.types` is not enforced here (lint L10 warns); narrowing the taxonomy stays a non-goal.
