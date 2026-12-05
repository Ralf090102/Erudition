# 05 pending

## Behaviour
New module `erudition/pending.py`. A Daily's `## Log (pending)` section holds draft lines in the normal Log-line shape (`- [[P]] what → outcome (auto:session@win) ^id`). It sits right after `## Log`'s body (created there when missing; `## Log` created first if needed).

- `add_pending(vault, interface, line_fields, date) -> LogResult`: like `append_log_line` (same lock, same checks, same `^id` dedup over the whole note) but into the pending section. If the id is already in the pending section, the line is **replaced** (a resumed session). If it is in `## Log`, it's a duplicate.
- `list_pending(vault, interface, days=14) -> list[Pending(date, id, line)]`: newest first, across Dailies of the last `days` days.
- `resolve_pending(vault, interface, approve=[], discard=[], edits={id: "what → outcome"}) -> report`: approve moves the line to the end of `## Log` (edited text replaces `what → outcome` but keeps project, source and id); discard deletes it and records the id in the digest state as `discarded`. An emptied pending section (heading included) is removed. Unknown ids are reported, others still applied.

Surfaces: MCP tools `list_pending(days=14)` and `resolve_pending(approve, discard, edits)` in `server.py` (commit via the existing auto_commit path, search index updated); CLI `erudition pending [list|approve|discard] [--all|ID…]`.

`edits` may also change the project: a value starting `[[X]] ` sets project X.

## Non-goals
Interactive TUI; editing lines inside `## Log` (that's `str_replace_in_note`).

## Data / state
Daily notes (authored, tracked). Discards → `.erudition/digest-state.json` (see 07; this ticket owns a tiny `state.py` read/write helper with a lock, which 07 reuses).

## UI states
- No pending lines → "No pending Log lines." (tool) / exit 0 (CLI).
- Overflow: `list_pending` shows at most 50, then "… and N more".
- Error: Daily unreadable → that file named, the rest still listed.

## Edge cases
CRLF Dailies keep CRLF. Two pending lines from two machines merged by git union: both kept. Approving into a Log whose only line is `-` replaces it (reuse `insert_log_line`). `## Log (pending)` must not be matched as `## Log` by `_find_heading` (check and fix: exact title match).

## Files
May touch: `erudition/pending.py` (new), `erudition/state.py` (new), `erudition/logline.py` (share the lock/format helpers; behaviour unchanged), `erudition/server.py` (two tools), `erudition/cli.py`, tests.
Must not touch: `append_log_line`'s public behaviour.

## Depends on
01
