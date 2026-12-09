# 12 digest-logged-skip (0.7.2)

**Goal:** the SessionEnd digest writes no pending draft for a session that already logged its own work with `append_log_line`, so a session closed with `/eru-session-end` doesn't get a duplicate draft to review.

Added 2026-12-09 (user approved the 2026-12-08 proposal, reshaped by the 0.7.2 council): one `append_log_line` early in a long session must not drop the draft for the work after it.

## Behaviour

- `transcript.parse` records, per session, the projects named by `append_log_line` tool calls (any MCP server prefix: the tool name ends in `__append_log_line` or is `append_log_line`) and whether work came after the last such call. Work is a new user prompt, a file-editing tool call or a `git commit` in a shell call. Vault bookkeeping after the log (other MCP tools, reads, lint) is not work.
- Only a call whose tool result confirms the line counts (`Logged to …`, `Already logged: …`): Erudition reports a failure (`Not logged:`, `Refused:`, `append_log_line is off`) as ordinary text, not `is_error`, and a call with no result never counts. A log counts as of when it was called, so an edit sent in the same message is work after it (PR #63 review).
- Text that only mentions `append_log_line` (a prompt, an assistant message, a tool argument) never counts: only a `tool_use` block with that name.
- `digest_session` skips a session as `logged in session` when its digest project (case-insensitive) is among the logged projects and no work came after the last log. State records `status = "logged"`; a resumed session with new work is digested again (the `unchanged` skip covers only pending and refused).
- Sidechain (subagent) records stay ignored, as today.
- A session that already has a pending draft (an earlier SessionEnd before it was resumed) is digested as before, so its line stays current instead of going stale.

## Files

**May touch:** `erudition/transcript.py`, `erudition/digest.py`, `tests/test_digest_logged.py`, `README.md` (one line where the digest is described), `erudition/__init__.py` (0.7.2).
**Must not touch:** the pending-line format, `state.py`'s merge rules.

**Depends on:** v3/07.
