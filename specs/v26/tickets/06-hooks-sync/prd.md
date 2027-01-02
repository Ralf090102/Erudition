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
3. **A conflicting merge** that was ended before its `git merge --abort`: the next sync ends it (D23), if all of this holds:
   - the record names the very two commits that the open merge joins
   - at least one file is unmerged, and each of them holds what git writes there for these two commits, apart from the words behind the markers
   - every other file is in the index as git's merge has it, so that nobody staged anything since

   What git writes there is asked of git itself (`git merge-tree --write-tree`, since 2.38). Else, and with an older git, all stays as it is, and the line of today comes ("finish it there"). As today nothing is committed while a file is unmerged or holds markers; a merge in which somebody solved everything is concluded by the next Stop.
4. **Undoing a merge that was cut off** is itself interrupted at every moment, and the next run ends it.
5. **A lock that a killed git left** (D22). A git that Erudition started can outlive it, so what counts is git's own process.
   - Before a git that takes the index's lock starts (`add`, `commit`, `merge`, `reset`, `checkout-index`), a note goes into `.erudition/git-running/`, one file for each git, with the time; as soon as git runs, its number is added. After git the file goes.
   - The lock is removed only if a note names a git that is gone (no process has its number, or one that began more than two seconds after that number was noted), the lock isn't older than that note and is at least ten minutes old by its own time, and no git at all runs on this machine that began before the lock was made. The system is asked for that only when all else holds.
   - Then the run goes on and says nothing. In every other case, and where a note has no number because Erudition was killed in that very moment, it says as today which file to delete and when.
   - Gits that only read (`status`, `diff`) are started with `GIT_OPTIONAL_LOCKS=0`, so that they never take that lock.
   - **The same for git's other locks that stop a sync:** a branch's (`refs/**/*.lock`, the remote's copy of a branch among them), `HEAD.lock`, `packed-refs.lock` and `config.lock`. So `fetch` and `push` get a note too, and a worktree's locks are looked for where git keeps them (`git rev-parse --git-path`). Today nothing removes one. With the remote's branch locked nothing arrives and nothing is pushed, with the other two nothing is committed, and a session's start and doctor say nothing of it. Until such a lock is old enough, both say which file it is and when it can be deleted, as for `index.lock`. `AUTO_MERGE.lock` and `objects/maintenance.lock`, which stop no sync, stay where they are.
6. **A note that is held while git merges** (Windows): git's own refusal leaves the note, the merge isn't done, the next sync does it, and the message names the note.
7. **What the tools say of drafts whose note is held** (from 05, backlog, "The agents' tools and files that are held"), each played first:
   - `list_pending`, `erudition pending` and Home say that drafts may be missing when a project's note couldn't be read. Of a Daily they say so today already. The personal account is told the note's name, and an account too if it may read that note; else it gets the number of notes, as today.
   - `resolve_pending` says of an id that it can't look up now "can't be looked up now: a note is in use", with the name by the same rule, never "not found", and doesn't put it among the refusals.
8. **Files that are held** (backlog, as in 05), each played first: what a sync knows about a step that hung lately isn't forgotten; a session isn't given the same hint twice; a folder of memories that can't be listed deletes no copy from the mirror; a Daily that is a link to a folder or to itself holds the sync with a line that names it, and an account is told that the sync is held, not that "a Daily line needs fixing".
9. **The mirror** deletes only what it wrote and what is gone in the vault, at every moment, as today.
10. **The look at saved answers** (02, `threads.look_through_saved`) is an operation like the others: played in the four ways. Two things that are known already, each red first: an answer that can't be read for a moment is left for the next start, and named there while that lasts, where it is emptied today; and while this machine's own name can't be asked for (`scutil` fails or takes too long, so the network's name stands in), no answer is judged, since the map's part for this machine isn't found then.

## Non-goals

What a merge makes of Dailies (07); a second sync beside obsidian-git's; how long a dead holder's lock counts (backlog, "A lock file whose holder was killed"); a hook that Claude Code itself ends before it began.

## Edge cases

Git older than 2.38; a repo with a `post-merge` hook; `merge.autostash`; the vault as a linked worktree and as a submodule; a commit signed by a key that asks; obsidian-git running at the same second; the clock set back between two runs; an account's hook whose rights were taken away in between; a remote on a disk that isn't there; the number of a dead process given to another; two gits of Erudition's at once; a git that still waits for a key after Erudition was killed.

## Files

**May touch:** `erudition/hooks.py`, `erudition/doctor.py`, `tests/test_doctor.py`, `erudition/hook_start.py`, `erudition/hook_stop.py`, `erudition/hook_repo.py`, `erudition/hook_inputs.py`, `erudition/hook_account.py`, `erudition/lint.py`, `erudition/arrivals.py`, `erudition/syncing.py`, `erudition/git_utils.py`, `erudition/catchup.py`, `erudition/memory_sync.py`, `erudition/refusals.py`, `erudition/health.py`, `erudition/launch.py`, `erudition/pending.py`, `erudition/server.py`, `erudition/home.py`, `erudition/threads.py`, `erudition/manifest.py`, `tests/test_threads.py`, `tests/operations/hooks.py`, `tests/operations/hooks.seen`, `tests/test_pending.py`, `tests/test_server.py`, `tests/test_home.py`, `tests/test_hooks.py`, `tests/test_hooks_scope.py`, `tests/test_hook_inputs.py`, `tests/test_lint.py`, `tests/test_lint_scope.py`, `tests/test_catchup.py`, `tests/test_syncing.py`, `tests/test_sync_cut_off.py`, `tests/test_git_sync.py`, `tests/test_git_utils.py`, `tests/test_memory_mirror.py`, `tests/test_refusals.py`, `tests/test_health.py`, `tests/test_written_back.py`, `tests/test_canary_v6.py`, `specs/v26/`.
**Must not touch:** `tests/moments.py`, `erudition/guard.py`, `erudition/hook_guard.py`, `erudition/shellread.py`, `erudition/ui_static/`, `README.md`, `specs/board.md`, `specs/backlog.md`.

## Depends on

04 and 05. Released as 0.32.0 with 07.
