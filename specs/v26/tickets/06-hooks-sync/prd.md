# 06 hooks-sync

What a hook has to tell isn't lost, and an interrupted sync is finished or undone by the next one.

How this ticket works, and what goes to the backlog: `plan.md`, "How 04 to 09 work" and D4.

## The operations

The table "Ticket 06" in [writes.md](../../writes.md), played by the hooks' commands: a session's start (personal, an account, in a repo), a message, a Stop (personal, an account, in a repo), a session's end, the program behind a start, and the page's Sync. Each with a remote that has something new, one that has nothing, one that conflicts and one that is gone. `tests/operations/hooks.py` holds them, `tests/operations/merges.py` is 07's.

## What has to be true afterwards

1. **Told means told** (D18). These are kept as told only after the hook's answer has been written out and flushed:
   - a new finding of lint's
   - the line of the mirror that a file was left alone
   - what a merge couldn't undo ("may hold what somebody typed")
   - that other machines' notes came in

   A kill in between tells it at the next turn that can, and for lint only while the finding still stands. Twice is allowed, never is not. Lint's baseline itself is written as today, with the findings that are still to be told marked in it; a state that an older version wrote has no marks and nothing to tell.
2. **What a merge brought** is written down although the program was ended right after git was done. The record of the running merge (`.erudition/merge-running.json`) goes only once the arrivals are written. The next run that finds the record and the upstream's commit in the branch writes them down, once.
3. **A conflicting merge** that was ended before its `git merge --abort`: the next sync ends it (D23), if the record names the very two commits that the open merge joins, and every file in conflict still holds what git wrote there. Else all stays as it is, and the line of today comes ("finish or abort it"). Nothing is committed while a merge is open, as today.
4. **Undoing a merge that was cut off** is itself interrupted at every moment, and the next run ends it.
5. **A lock that a killed git left** (D22). Before a git of Erudition's that takes the index's lock starts (`add`, `commit`, `merge`, `reset`, `checkout-index`), Erudition writes down that it runs: its own process, by number and beginning, and the time. After git it takes that away. A run that finds such a note whose process is gone, an `index.lock` that is no older than the note, no younger than ten minutes, and no open file of any running git (where the system can tell), removes the lock and goes on. It says nothing, unless it can't be removed. In every other case it says as today which file to delete and when.
6. **A note that is held while git merges** (Windows): git's own refusal leaves the note, the merge isn't done, the next sync does it, and the message names the note.
7. **Files that are held** (backlog, as in 05), each played first: what a sync knows about a step that hung lately isn't forgotten; a session isn't given the same hint twice; a folder of memories that can't be listed deletes no copy from the mirror; a Daily that is a link to a folder or to itself holds the sync with a line that names it, and an account is told that the sync is held, not that "a Daily line needs fixing".
8. **The mirror** deletes only what it wrote and what is gone in the vault, at every moment, as today.

## Non-goals

What a merge makes of Dailies (07); a second sync beside obsidian-git's; how long a dead holder's lock counts (backlog, "A lock file whose holder was killed"); a hook that Claude Code itself ends before it began.

## Edge cases

Git older than 2.38; a repo with a `post-merge` hook; `merge.autostash`; the vault as a linked worktree and as a submodule; a commit signed by a key that asks; obsidian-git running at the same second; the clock set back between two runs; an account's hook whose rights were taken away in between; a remote on a disk that isn't there; the number of a dead process given to another.

## Files

**May touch:** `erudition/hooks.py`, `erudition/hook_start.py`, `erudition/hook_stop.py`, `erudition/hook_repo.py`, `erudition/hook_inputs.py`, `erudition/hook_account.py`, `erudition/lint.py`, `erudition/arrivals.py`, `erudition/syncing.py`, `erudition/git_utils.py`, `erudition/catchup.py`, `erudition/memory_sync.py`, `erudition/refusals.py`, `erudition/health.py`, `erudition/launch.py`, `tests/operations/hooks.py`, `tests/test_hooks.py`, `tests/test_hooks_scope.py`, `tests/test_hook_inputs.py`, `tests/test_lint.py`, `tests/test_lint_scope.py`, `tests/test_catchup.py`, `tests/test_syncing.py`, `tests/test_sync_cut_off.py`, `tests/test_git_sync.py`, `tests/test_git_utils.py`, `tests/test_memory_mirror.py`, `tests/test_refusals.py`, `tests/test_health.py`, `tests/test_written_back.py`, `tests/test_canary_v6.py`, `specs/v26/`.
**Must not touch:** `erudition/guard.py`, `erudition/hook_guard.py`, `erudition/shellread.py`, `erudition/ui_static/`, `README.md`, `specs/board.md`, `specs/backlog.md`.

## Depends on

04 and 05. Released as 0.32.0 with 07.
