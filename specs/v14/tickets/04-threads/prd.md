# 04 threads

What a non-personal account reads of T3 Code's threads follows the access rules (D4, D7).

## Behaviour

1. A new hook, `erudition hook thread-filter --scope <account>`, on `PostToolUse` with the matcher `mcp__t3-code__(t3_thread_read|t3_thread_search|t3_thread_wait|t3_queue|t3_pending_request|t3_project_read)`. `bootstrap --scope` adds it to the account's settings like the other scoped hooks. The personal account never gets it.
2. **Whose thread:** `thread.providerInstanceId`, from the answer, or for a tool whose answer lacks it from `t3 thread show <id> --json --messages 0`. It is looked up in T3 Code's `settings.json` (`providerInstances.<id>.config.homePath`; none means the default folder), then matched to the account whose config folder that is in the approved lock. Unknown instance, unreadable settings, or another provider: not this account's.
3. **Which project:** `projectId`, looked up in a map of T3 Code project to folder, then `access.repo_zone` of that folder. The map is `.erudition/t3-projects.json`, per host, filled from:
   - the scoped `session-start` hook: for a thread it hasn't seen, `t3 thread show <own id> --json --messages 0` gives the project, paired with the repo's main checkout (git's common directory), never a worktree;
   - the filter itself, from a `t3_project_read` answer, which is never changed. This one wins: it is T3 Code's own answer.

   A project not in the map, or in no zone, is closed.
4. **`t3_thread_read`:**
   - own account: unchanged;
   - another account's thread in a project this account may read: `items` keeps only `user_message` and `assistant_message`; a note in the answer says how many items were left out and why;
   - anything else: the answer becomes `{"thread": {threadId, title, projectId}, "items": [], "note": "<reason>"}`, where the reason says whether the project is closed to the account or unknown, and for unknown that `t3_project_read` on the project makes it known.
   - a thread whose `recentRuns` name more than one instance, or an item with another `sourceThreadId`: conversation only, even when the thread is now this account's. This rule comes before "own account". A read by `itemId` carries no runs, so an item that is neither kind of message is dropped from it unless the thread is this one (`T3CODE_THREAD_ID`).
5. **`t3_thread_search`:** a match whose project is closed or unknown loses `snippet`; its title, link and ids stay. A note gives the count.
6. **`t3_thread_wait`, and reads through `t3_queue` and `t3_pending_request`:** the thread is looked up as in 2. Own account or an open project: unchanged (queued messages and questions are conversation). Closed: only ids and status stay. A call that only acts is unchanged.
7. **Fail closed (T4):** any exception, an answer in an unexpected shape, or a lock that can't be trusted gives `{"note": "Erudition couldn't check this thread, so its content is hidden. Run erudition doctor from the personal account."}`. The detail goes to the refusal log (`_scoped_error`). The hook runner's own quiet exits (`AccessRefused`, an unknown subcommand) print this note for `thread-filter` instead of `{}`. An error T3 Code returns passes unchanged, with one exception: "Output has been saved to <path>" (fact 13). Then the filter reads that file, filters it and writes it back, adding a note; if it can't, it empties the file and gives the note above.
8. The hook runs under `ERU_AUTOMATION=1` too, like the guards.
9. **Until `bootstrap` has run:** an upgrade doesn't add the hook by itself. The scoped session-start adds one line when this account's settings lack a hook of `SCOPE_HOOKS`: "Erudition's hooks for this account are out of date: run `erudition bootstrap --yes --scope <account>` from the personal account."

## Non-goals

- `t3_thread_list` (titles only), sending, steering, and starting threads.
- The `t3 thread show` command in a shell, and reading T3 Code's database through one (D2; the README says so).
- `t3_thread_handoff` and `t3_thread_transfer`: they move a thread and return ids.
- A thread whose provider is switched from one account to another: T3 Code itself hands the history to the new model, and no hook sees it. Listed as a limit.
- `list_scheduled_tasks`: task prompts, listed as a limit.

## Data, state, persistence

`.erudition/t3-projects.json`: `{host: {"projects": {projectId: folder}, "threads": [ids seen]}}`, the threads capped at 500, written with the vault's atomic writer. Local, ignored by git, safe to delete.

## Edge cases

- A personal thread that quotes a personal note in a reply, in an open project: visible, accepted (Q12).
- A worktree: the project's folder decides, not the worktree's.
- `recentRuns` holds at most 50 runs, so a switch before those is missed: accepted, listed with the switch limit.
- Search gives no account, so a match in this account's own thread loses its snippet when the project is unknown. Reading the thread still works.
- A linked machine's thread (`environmentId`): its instance and project ids aren't in this machine's files, so it is closed unless the map knows the project.
- A long message cut off and read again by `itemId`: works for conversation items; a tool item's id gives nothing.
- T3 Code renames a field: fail closed, and doctor (07) says so.

## Files

**May touch:** `erudition/threads.py` (new), `erudition/hooks.py`, `erudition/bootstrap.py` (`SCOPE_HOOKS`), `erudition/cli.py` if a subcommand list needs it, `tests/test_threads.py` (new), `tests/fixtures/t3/*.json` (new, written by hand from the recorded shape, no real text), `tests/test_bootstrap_scope*.py`, `tests/test_hooks*.py`, `tests/test_access_cli*.py`, `tests/test_doctor*.py` (both read `SCOPE_HOOKS`).

## Depends on

01.
