# 08 stop-check

A session that changed code in a repo with a named check is sent back when it stops before the check has passed on these files.

## Behaviour

1. **Only repos with an `erudition-check.toml`** at the checkout's top. Everywhere else the hook looks for that file, finds none and does nothing more.
2. **Which checkouts count for a session:**
   - those in which it edited a file with Edit, Write or NotebookEdit, or one of its agents did. The hook `ticket-gate` notes it, for every account, before anything else it does;
   - the one it runs in, when a file that counts (02's 6) is newer than the session and no other session noted an edit there. So edits by a shell are seen too.
3. **It is settled** when the newest result for these files says passed, or when the files are exactly those of a commit of the default branch (a pull, a merged branch).
4. **Else Claude Code goes on working**, with this as the reason:

   > Not finished: 3 files changed in <folder> and its check hasn't passed since (src/a.py, src/b.py, tests/test_a.py). Run `erudition verify` there. If it can't pass, or this isn't meant to be finished, tell the person so plainly.

   When the check failed on these files: "its check failed 2 minutes ago", with the log's path.
5. **Twice at most** after each message of the person's. The third time the session may stop, and the person sees: `⚠️ Code changed in <folder> and its check hasn't passed. Run erudition verify there.`
6. **It isn't held, and the person sees nothing,** while `background_tasks` or `session_crons` name something: the session will go on by itself.
7. **It isn't held, but the person sees the line of 5,** when the last message asks them something (its last paragraph ends with a question mark), since their answer is needed first.
8. **The rest of a Stop is as before:** the notes are synced whether or not the session is sent back, and both messages can stand in one answer. For every account: `stop`, `repo-stop` and the scoped Stop.
9. **It starts nothing of the repo** and runs no check: it compares the fingerprint (02) with the receipt.
10. **What a session touched** lies in `.erudition/checks/<session>.json`, a hash for a name, as the hints have it: checkouts, when it began, how often it was sent back. Files older than a week go.
11. **It fails open:** an error is one line on stderr, and the session stops.
12. **Erudition names its own check** already (02). No other repo is given one here.

## Non-goals

Holding a subagent; holding a session when the person interrupts it (Claude Code runs no Stop then); edits by a shell in a checkout that isn't the session's own folder (the evidence says how often that happens in this account's transcripts); other programs than Claude Code; proof against an agent that wants to get round it.

## Edge cases

A checkout that was removed or moved meanwhile; a repo whose `erudition-check.toml` was added or deleted in this session, or can't be read (said to the person once); a worktree of this repo in which another thread works; a file changed between the check and the Stop; `verify` still running in the foreground of another session; a session that goes on after a compaction or on another day; two Stops at once; no session id; a session in no repo at all; a state file that is held or damaged; `claude -p`; the digest's own sessions (`ERU_AUTOMATION=1`: nothing); a vault that is itself a repo with a check; 50,000 files.

## Files

**May touch:** `erudition/finishing.py` (new), `erudition/hooks.py`, `erudition/hook_stop.py`, `erudition/hook_repo.py`, `tests/test_finishing.py` (new), `tests/test_hooks.py`, `tests/test_hooks_scope.py`, `tests/test_hook_loads.py`, `specs/v27/`.
**Must not touch:** `erudition/gate.py`, `erudition/verify.py`, `erudition/fingerprint.py`, `erudition/hook_guard.py`, `erudition/bootstrap.py`, `erudition/syncing.py`, `README.md`, `specs/board.md`.

## Depends on

02; v26's 06 and 07 on `main`, which change the same hooks.
