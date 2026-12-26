# 12 session-start

A session starts with the notes that are here, and those of the other machine come in behind it (D14).

## Why

A start took 1.9 s at the median and 6.3 s at the 95th percentile, 613 times in 8 days. In one that was watched, `git fetch` was 1.1 of 1.8 s.

## What one sees

A start takes about a second less. If newer notes came from the other machine meanwhile, the next message in that session is told so, once:

> Pulled 3 commits since this session began.

## Behaviour

1. **At the start,** what was fetched before is merged as today, and nothing asks the network. The lines about conflicts, a merge somebody began, the pin, the host and the deny rules come as today, from the notes as they are then. What the pull behind the start brings of these counts from the next start on (D14's price).
2. **Behind it,** one program of its own fetches and merges, at every start. It holds back nothing of the start and outlives the session; on Windows no window opens. One runs at a time: a start that comes while one runs starts no second one, and the running one fetches once more when it is done, so that no start goes without a fetch that began after it.
3. **A change of access takes effect with that merge:**
   - the program refreshes the deny rules when it has merged, as a start does;
   - the guard, the MCP server and the page read the approved lock at each question, as today;
   - the zone of a session's repo, which the start judges and `prompt` goes by (`hook_inputs._Kept`), is kept with the lock and the manifest it was judged by, and counts for nothing under others. `prompt` then names none of the repo's files until the next start.
4. **What came in is told once,** at the next message of each session that began before it. The program writes down, for each merge, from which commit to which, how many commits, and for each account whether a note came in that it may read, judged by the lock as merged. A session keeps the last merge it knows of, from its start on. One message tells all that came since as one line:
   - the personal account: "Pulled 3 commits since this session began.", and later "since your last message";
   - another account, only if a note that it may read came in, with no name and no number: "Newer notes arrived: read again what you rely on."
5. **A conflict or a failed fetch** is told at the next message in today's words (another account: today's fixed sentences), once for each session while the reason stays the same. What no message told, since the setup has no `prompt` hook, the next start says.
6. **A session in a vault that isn't this machine's own** (the project folder's, while the config names another) pulls at the start and waits for it, as today: its messages ask the machine's vault.
7. **A Stop that comes first loses nothing and warns of nothing.** When its push is refused since the remote is ahead, it merges under the same locks as today's merges and pushes once more. A work account's commit is checked against the access files again after the merge, and held as today if they differ. Notes that aren't committed yet can be in the way of the merge behind the start: it leaves them, and the Stop, which commits first, merges then. Only what still fails is told.
8. **Two gits at once.** The fetch holds no lock, so a Stop doesn't wait for it; only the merge does (the sync lock, then the vault's writer lock, as today). When the fetch meets a push or another fetch (`repo-stop`, the page's Sync) at the same reference, it is tried once more; the reference as the other left it is good enough. `sync-hung.json` is written by one at a time.
9. **Ended half-way** (the machine sleeps, the program is killed): the next start or Stop finds the vault as after a pull that was cut off today, and undoes a half merge. A program that is gone keeps no later one from starting.
10. `repo-start`, the start of a personal session in a code repo, goes the same way. A session of the digest's own (`ERU_AUTOMATION`) starts none.
11. `git_sync_enabled = false`, no upstream, or a vault that is no repo: nothing is started and nothing is said, as today.

## Non-goals

Fetching while no session starts; a session that hears of notes without a message being sent; rendering `CURRENT.md` or a `CLAUDE.md` again behind the start; the page's own Sync.

## Files

**May touch:** `erudition/hook_start.py`, `erudition/hook_repo.py`, `erudition/hook_inputs.py`, `erudition/hook_account.py`, `erudition/hook_stop.py`, `erudition/hooks.py`, `erudition/syncing.py`, `erudition/git_utils.py`, `erudition/launch.py`, `erudition/cli.py`, `tests/test_git_sync.py`, `tests/test_syncing.py`, `tests/test_sync_cut_off.py`, `tests/test_sync_safety.py`, `tests/test_hooks.py`, `tests/test_hooks_scope.py`, `tests/test_hook_inputs.py`, `tests/test_canary_v6.py` (its own functions at the end), `CLAUDE.md`.
**Must not touch:** `erudition/access.py`, `erudition/bootstrap.py` (the hooks' commands stay), `erudition/guard.py`, `erudition/hook_guard.py`.

## Depends on

11 (the same files, and its list of what `prompt` loads).
