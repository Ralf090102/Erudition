# 12 session-start

A session starts with the notes that are here, and those of the other machine come in behind it (D14).

## Why

A start took 1.9 s at the median and 6.3 s at the 95th percentile, 613 times in 8 days. In one that was watched, `git fetch` was 1.1 of 1.8 s. 47% of the starts come within 5 minutes after another on the same machine.

## What one sees

A start takes under a second. If newer notes came from the other machine meanwhile, the next message in that session is told so, once:

> Pulled 3 commits since this session began.

## Behaviour

1. **At the start,** what was fetched before is merged as today, and nothing asks the network. The lines about conflicts, a merge somebody began, the pin, the host and the deny rules come as today, from the notes as they are then.
2. **Behind it,** unless the vault was fetched with success in the last 5 minutes, one program of its own fetches and merges. It holds back nothing of the start and outlives the session; on Windows no window opens. A second start meanwhile starts no second one.
3. **A change of access takes effect with that merge:** the program refreshes the deny rules when it has merged, as a start does. The guard, the MCP server and the page read the approved lock at each question, as today.
4. **What it found is told once in each session** that began before it was done, at that session's next message:
   - the personal account: how many commits, or git's warning, in today's words;
   - another account: one fixed line, and only if a note came in that it may read, with no name and no number: "Newer notes arrived after this session began: read again what you rely on." Of a failure the fixed sentences it gets today.
5. **Without a network** the start is as quick. The next message says once that the fetch failed. For 5 minutes no other start tries again.
6. **A Stop doesn't wait for the fetch:** the fetch holds no lock, only the merge does (the sync lock, then the vault's writer lock, as today). If a push and the fetch meet at the same reference of git, the push goes through and nobody gets a warning for it.
7. **Ended half-way** (the machine sleeps, the program is killed): the next start or Stop finds the vault as after a pull that was cut off today, and undoes a half merge.
8. The start of a personal session in a code repo (`repo-start`) goes the same way. A session of the digest's own (`ERU_AUTOMATION`) starts none.
9. `git_sync_enabled = false`, no upstream, or a vault that is no repo: nothing is started and nothing is said, as today.

## Non-goals

Fetching while no session starts; a session that hears of notes without a message being sent; rendering `CURRENT.md` or a `CLAUDE.md` again behind the start (the next start does); the page's own Sync.

## Files

**May touch:** `erudition/hook_start.py`, `erudition/hook_repo.py`, `erudition/hook_inputs.py`, `erudition/hook_account.py`, `erudition/hooks.py`, `erudition/syncing.py`, `erudition/git_utils.py`, `erudition/launch.py`, `erudition/cli.py`, `tests/test_git_sync.py`, `tests/test_syncing.py`, `tests/test_sync_cut_off.py`, `tests/test_sync_safety.py`, `tests/test_hooks.py`, `tests/test_hooks_scope.py`, `tests/test_hook_inputs.py`, `tests/test_canary_v6.py` (its own functions at the end), `CLAUDE.md`.
**Must not touch:** `erudition/access.py`, `erudition/bootstrap.py` (the hooks' commands stay), `erudition/guard.py`, `erudition/hook_guard.py`.

## Depends on

11 (the same files, and its list of what `prompt` loads).
