# 12 session-start

A session starts with the notes that are here, and those of the other machine come in behind it (D14).

## Why

A start took 1.9 s at the median and 6.3 s at the 95th percentile, 613 times in 8 days. In one that was watched, `git fetch` was 1.1 of 1.8 s.

## What one sees

A start takes about a second less. If newer notes came from the other machine meanwhile, the next message in that session is told so, once:

> Pulled 3 commits into the vault since this session began.

## Behaviour

1. **At the start,** what was fetched before is merged as today, and nothing asks the network. A sync that holds the lock meanwhile, which can wait for the network itself, is waited for a moment only (a second at most); the merge is then left to the program behind the start, without a line. The lines about conflicts, a merge somebody began, the pin, the host and the deny rules come as today, from the notes as they are then. What the pull behind the start brings of these counts from the next start on (D14's price).
2. **Behind it,** one program of its own fetches and merges, at every start. It holds back nothing of the start and outlives the session; on Windows no window opens. One runs at a time, and **no start goes without a fetch that began after it:** the start writes down its wish before it looks whether a program runs; the program looks for wishes again after it has let go of its own lock, and goes on until there is none. That lock is the outermost, before the sync lock and the vault's writer lock, and no Stop takes it. The program tries at each wish, also shortly after a fetch that hung (`back_off` is for those who make somebody wait).
3. **A change of access takes effect with the merge, whoever merges:** the start, the program, a Stop, `repo-stop` or the page's Sync. All of them do the same thing after a merge that brought something, by one function: write it down (rule 4) and refresh the deny rules.
   - A Stop refreshes them before its git step today, and Sync never does;
   - the guard, the MCP server and the page read the approved lock at each question, as today;
   - the zone of a session's repo, which the start judges and `prompt` goes by (`hook_inputs._Kept`), is kept with a mark of the lock and the manifest that judged it, not of those on the disk by then, and counts for nothing under others. A start that merged a new lock judges by the new one. `prompt` then names none of the repo's files until the next start.
4. **What came in is told once,** at the next message of each session that began before it. Each merge is written down (rule 3): from which commit to which, how many commits, and for each account whether a note came in that it may read, judged by the lock as merged. A session keeps the last merge it knows of, from its start on. One message tells all that came since as one line:
   - the personal account: "Pulled 3 commits into the vault since this session began.", and later "since your last message";
   - another account, only if a note that it may read came in, with no name and no number: "Newer notes arrived: read again what you rely on."
5. **A conflict or a failed fetch** is told at the next message in today's words (another account: today's fixed sentences), once for each session while the reason stays the same. What no message told, since the setup has no `prompt` hook, the next start says.
6. **Two setups pull at the start and wait for it, as today:**
   - a session in a vault that isn't this machine's own (the project folder's, while the config names another), since its messages ask the machine's vault;
   - a vault whose git tracks a file that the start renders (`CURRENT.md`, the Dashboard, `Installed.md`). Its first line holds the minute and the machine, so a render before the merge would be a conflict each time the other machine was first.
7. **A Stop that comes first loses nothing and warns of nothing.** When its push is refused since the remote is ahead, it fetches, merges under the same locks as today's merges, and pushes once more. Only what still fails is told.
   - A work account's push is judged anew after the merge: `may_push` is asked about the merged commit, and only that one is pushed. Access files that came from the remote are the pushed ones and hold nothing back; one that was changed here in between does, as today.
   - Notes that aren't committed can be in a merge's way. The merge behind the start leaves them to the Stop, which commits first. What another session wrote during the Stop's own fetch is left to the next Stop, without a line; this one makes no second commit.
8. **Two gits at once.** The fetch holds no lock, so a Stop doesn't wait for it; only the merge does (the sync lock, then the vault's writer lock, as today). When the fetch meets a push or another fetch (`repo-stop`, the page's Sync) at the same reference, it is tried once more; the reference as the other left it is good enough. `sync-hung.json` is written by one at a time.
9. **Ended half-way** (the machine sleeps, the program is killed): the next start or Stop finds the vault as after a pull that was cut off today, and undoes a half merge. A program that is gone keeps no later one from starting.
10. `repo-start`, the start of a personal session in a code repo, goes the same way. A session of the digest's own (`ERU_AUTOMATION`) starts none.
11. `git_sync_enabled = false`, no upstream, or a vault that is no repo: nothing is started and nothing is said, as today.

## Non-goals

Fetching while no session starts; a session that hears of notes without a message being sent; rendering `CURRENT.md` or a `CLAUDE.md` again behind the start; how long the page's own Sync takes.

## Files

**May touch:** `erudition/hook_start.py`, `erudition/hook_repo.py`, `erudition/hook_inputs.py`, `erudition/hook_account.py`, `erudition/hook_stop.py`, `erudition/hooks.py`, `erudition/syncing.py`, `erudition/git_utils.py`, `erudition/launch.py`, `erudition/cli.py`, `tests/test_git_sync.py`, `tests/test_syncing.py`, `tests/test_sync_cut_off.py`, `tests/test_sync_safety.py`, `tests/test_hooks.py`, `tests/test_hooks_scope.py`, `tests/test_hook_inputs.py`, `tests/test_canary_v6.py` (its own functions at the end), `CLAUDE.md`.
**Must not touch:** `erudition/access.py`, `erudition/bootstrap.py` (the hooks' commands stay), `erudition/guard.py`, `erudition/hook_guard.py`.

## Depends on

11 (the same files, and its list of what `prompt` loads).
