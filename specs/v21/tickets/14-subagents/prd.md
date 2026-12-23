# 14 subagents

A thread shows each subagent's own window and what it read, and Inputs counts those reads apart (D13).

Facts: `<session>/subagents/agent-<id>.jsonl` holds a subagent's records, all with `isSidechain`; `agent-<id>.meta.json` holds `toolUseId`, `description`, `agentType`, `model`, `spawnDepth`. 407 of 423 name the call that started them.

## Behaviour

1. New module `subagents.py`: `of(transcript, config_dir) -> list[Subagent]`: the call it belongs to, its type, model, the most tokens its context held, when it began and last wrote, how many compactions, and its `reads` (as `Record.reads`). Read with the same reader, told that these records are the session's own. Files outside the account's config folder, links out of it, and a broken file are left out; a broken meta file leaves the call unknown.
   - Kept by stamp; read only when asked for; a session's subagents are read at most 200, the newest first.
   - One started by another subagent stands under the same call as its parent.
2. **"How it got here":** the row of a subagent's result gets "its own window: 163k tokens at most, read 14 files", which opens on the files (60 at most, then "N more"), named as other files there. A subagent still running has no result yet: it stands in the turn that started it, "still running". Those without a known call come last under "Other subagents".
3. **Inputs:** each declared input gets `by_subagent`: the matching sessions in which only a subagent read it. The page: "read in 9 of 60 sessions, by a subagent alone in 4 more". "Never read" is said only when both are 0. The undeclared list counts the session's own reads, as before.
4. **Accounts:** a subagent's description is the text of its call: shown where that is. Paths go through `filesight`.
5. The digest's list of transcripts (`transcript.find_transcripts`) stays without them.

## Non-goals

A page of its own per subagent; their replies or commands; teammates in other sessions; Codex.

## Files

**May touch:** `erudition/subagents.py` (new), `erudition/sessions.py`, `erudition/loadtree.py`, `erudition/inputsread.py`, `erudition/ui_static/loadtree.js`, `project.js`, `context.js` (the row), `thread.css`, `project.css`, `tests/test_subagents.py` (new), `test_loadtree.py`, `test_inputsread.py`, `test_sessions*.py`, `scripts/ui_checks/thread.py`, `project.py`.
**Must not touch:** `transcript.py`, `digest.py`, `ui.py`, `memories.py`, `upgrade.py`.

## Depends on

13 (both change `sessions.py`).
