# 03 append_log_line

## Behaviour
MCP tool `append_log_line(project, what, outcome="", source="manual", id="", date="")` writes one line to the Daily note's `## Log`:

`- [[project]] what → outcome (source) ^id` (`→ outcome` only when given, `^id` only when given).

- `date` defaults to today (local); the path comes from the interface's daily pattern.
- Missing Daily → created from the interface's daily template, `{{date:YYYY-MM-DD}}`-style placeholders filled. Missing `## Log` → inserted after `## Goals` (else at the end). A lone `-` placeholder line in the Log is replaced, not kept.
- The line goes at the end of the Log section (before the next `##`).
- Refuses (returns the reason, writes nothing): `source` not in `log.sources`; an `auto:` source with no `id`; an empty `project` or `what`.
- `^id` already in that Daily → returns "already logged", writes nothing.
- `[[project]]` resolving to no note → writes, and the result carries a ⚠.
- A per-machine file lock in `.erudition/` around read-modify-write; the search index is updated like other writes.

## Non-goals
Redaction (v2.1). Rewriting skills to call it (Eru Phase 6). Editing or deleting Log lines.

## Files
May touch: new `erudition/logline.py`, `erudition/server.py`, new `tests/test_logline.py`.
Must not touch: `_stamp_completed_tasks` behaviour.
