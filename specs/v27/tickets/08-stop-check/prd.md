# 08 stop-check

A session that changed code in a repo with a named check is sent back when it stops before the check has passed on these files.

## Behaviour

1. **Only repos with an `erudition-check.toml`** at the checkout's top. Everywhere else the hook looks for that file, finds none and does nothing more.
2. **Which checkouts count for a session:**
   - one in which it, or one of its agents, edited a file that counts (02's 6) with Edit, Write or NotebookEdit. The hook `ticket-gate` notes the file, for every account, before anything else it does;
   - the one it runs in, when its files aren't those that were there when the session began and no other session noted an edit there. The start of a session (`session-start`, `repo-start`) notes the fingerprint for that, only in a repo with a named check. A session that is resumed or compacted keeps the first one. So edits, deletions and moves by a shell are seen too.
3. **It is settled** when the newest result for these files says passed, or when no file that counts differs from `HEAD` and `HEAD` is in the default branch's history or differs from its tip in no file that counts (a pull, a merged branch).
4. **Else Claude Code goes on working**, with this as the reason:

   > Not finished: 3 files changed in <folder> and its check hasn't passed since (src/a.py, src/b.py, tests/test_a.py). Run `erudition verify` there. If it can't pass, or this isn't meant to be finished, tell the person so plainly.

   When the check failed on these files: "its check failed 2 minutes ago", with the log's path.
5. **Twice at most** after each message of the person's (a Stop whose `stop_hook_active` is false is the first after one). The third time the session may stop, and the person sees: `⚠️ Code changed in <folder> and its check hasn't passed. Run erudition verify there.`
6. **Once that line was shown, these files hold nobody again** in this session, until one of them changes: a check that can't pass now doesn't cost two more turns with every message.
7. **It isn't held, and the person sees nothing,** while `background_tasks` or `session_crons` name something: the session will go on by itself.
8. **It isn't held, but the person sees the line of 5,** when the last message asks them something (its last paragraph ends with a question mark), since their answer is needed first.
9. **The rest of a Stop is as before:** the notes are synced whether or not the session is sent back, and both messages can stand in one answer. For every account: `stop`, `repo-stop` and the scoped Stop.
10. **It starts nothing of the repo** and runs no check: it compares the fingerprint (02) with the receipt.
11. **What a session touched** lies in `.erudition/checks/<session>.json`, a hash for a name, as the hints have it: checkouts, the fingerprint at the start, how often it was sent back, for which files the line was shown. Files older than a week go.
12. **It fails open:** an error is one line on stderr, and the session stops.
13. **Its release** waits for v26's wave 5 on `main`, since this repo names its own check and the builders of v26 would be sent back too.

## Non-goals

Holding a subagent; holding a session when the person interrupts it (Claude Code runs no Stop then); edits by a shell in a checkout that isn't the session's own folder (the evidence says how often that happens in this account's transcripts); telling the person's own edits in the session's folder from the session's; other programs than Claude Code; proof against an agent that wants to get round it.

## Edge cases

A checkout that was removed or moved meanwhile; a repo whose `erudition-check.toml` was added or deleted in this session, or can't be read (said to the person once); a session that began before this version was installed (no fingerprint of its start: only edits by tool count); a worktree of this repo in which another thread works; a file changed between the check and the Stop; `verify` still running in the foreground of another session; a session that goes on on another day; two Stops at once; no session id; a session in no repo at all; a state file that is held or damaged; `claude -p`; the digest's own sessions (`ERU_AUTOMATION=1`: nothing); a vault that is itself a repo with a check; 50,000 files.

## Files

**May touch:** `erudition/finishing.py` (new), `erudition/hooks.py`, `erudition/hook_start.py`, `erudition/hook_stop.py`, `erudition/hook_repo.py`, `tests/test_finishing.py` (new), `tests/test_hooks.py`, `tests/test_hooks_scope.py`, `tests/test_hook_loads.py`, `tests/operations/finishing.py` (new), `tests/operations/finishing.seen` (new), `specs/v27/`.
**Must not touch:** `erudition/gate.py`, `erudition/verify.py`, `erudition/fingerprint.py`, `erudition/hook_guard.py`, `erudition/bootstrap.py`, `erudition/syncing.py`, `tests/test_canary_v6.py` (the coordinator adds the state file), `README.md`, `specs/board.md`.

## Depends on

02; v26's 06 and 07 on `main`, which change the same hooks.
