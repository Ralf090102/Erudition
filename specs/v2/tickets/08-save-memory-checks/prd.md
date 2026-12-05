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
