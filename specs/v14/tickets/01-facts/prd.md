# 01 facts

Close the open points of `evidence/facts.md`, so 04 and 05 build on observed behaviour.

## Behaviour

1. Separate `updatedMCPToolOutput` from `updatedToolOutput`: which one changes an MCP tool's answer, and in what shape.
2. What the model sees when the hook exits non-zero, prints invalid JSON, or takes longer than its timeout. Expected: the raw answer. 07's check and the README's limits rest on this.
3. On this thread: `t3_thread_read` with `view=messages` and the `itemId` of a `command_execution` item. Does it return the tool output? Record the item's `type`.
4. Which entries of a Claude config folder hold conversation text (looked up in this account's own folder, by name and by the docs): at least `projects/`, `history.jsonl`, `file-history/`. The list goes to 05.
5. T3 Code's data folder: every entry by name, and from the source what each holds (databases, `logs/`, `db-backup/`, `worktrees/`, `attachments/`), without opening any.
6. A very large MCP answer: when Claude Code saves it to a file instead of showing it, is the saved text the raw answer or the rewritten one? Does the session's transcript keep the raw one (the digest reads transcripts)?
7. Does a hook's environment hold `T3CODE_THREAD_ID` and `T3CODE_CLI_PATH`?
8. What isolates a `claude -p` test session: flags that keep the login but load no real settings, hooks or MCP server. 04, 05 and 09 use them.
9. Windows: 1, 7, and that `T3CODE_CLI_PATH` exists and `providerInstances.<id>.config.homePath` has the form the access lock records. A `scripts/v14_facts.py` prints all of it; the user runs it once from a T3 Code work thread there.

## Non-goals

Any change in `erudition/`.

## Edge cases

If 6 shows the raw answer reaching a file or the transcript, 04 gets a `PreToolUse` limit on the answer's size, and the digest case is listed in 08.

If the Windows run isn't possible before 04, 04 is built on the Mac's facts and 09 repeats the checks there.

## Files

**May touch:** `specs/v14/evidence/facts.md`, `scripts/v14_facts.py` (new; deleted in 09).

## Depends on

–
