# 03 jobs: eval

## Checks

1. **Claude-runs.** A table of made-up worktrees and branches, one for each condition of 8 to 10 and 14, each failing exactly one of them: offered or kept as the table says, with the reason it names.
2. **Claude-runs, the critic's holes.** Each was shown to lose work on 2027-01-02 with the rules as they stood then, and is a test of its own: a commit that only `refs/worktree/` or `refs/bisect/` holds; edited files marked assume-unchanged and skip-worktree; an untracked file with `status.showUntrackedFiles` set to `no`; a commit that only a branch's own reflog names; an uncommitted file in a worktree inside another; a branch whose work was taken back.
3. **Claude-runs, random.** 2,000 seeded histories, each followed by a look and `do --all --yes`. They are made of commits, amends, rebases, merges, squashes, resets, detached work, branches moved without a checkout, refs of a worktree's own, worktrees deleted by hand, nested ones, ignored, loose, unwatched and hidden files, stashes, reflogs switched off, and a default branch that moved. Counted without the cleaner's own code: every commit that could be reached before, from any ref or any reflog, can be reached after `git gc --prune=now`; every file's content that was in a worktree is in the default branch, in a hidden ref, equal to one in the main folder, or a build's.
4. **Claude-runs.** Check 3 finds the fault when one is planted: with each condition of 8 and each ref of 12 switched off in turn it goes red.
5. **Claude-runs.** Between the look and `do`: a file changed, a commit made, a thread opened, a session begun, the branch checked out elsewhere, the worktree locked. Each is skipped and said, and the others are done.
6. **Claude-runs.** Interrupted at every moment, with v26's tool (`tests/operations/jobs.py`): nothing is without its refs, and the next run ends the removal or takes it back.
7. **Claude-runs.** `undo` after `git gc --prune=now`: branch, upstream, worktree and files as before. With the name or the place taken: nothing changes.
8. **Claude-runs.** Every edge case of `prd.md`. Held files and long paths on Windows, on the PC.
9. **Claude-runs.** git is watched: no call names a remote, also in a partial clone whose reflog names a commit that only the remote has, and the command works with the network off.
10. **Claude-runs.** From a work account's shell each form but `look --due` is refused and prints no repo's name; `look --due` writes the records and prints nothing, also when it fails. The records are in the sweep of `tests/test_canary_v6.py`, which the coordinator extends.
11. **Claude-runs.** `look --due`: once a day, again after an hour when it failed, once when two start together, not when it is off; a look that hangs ends after its five minutes.
12. **Claude-runs, on the real machine, a look alone.** The list of this repo beside the count in `evidence/before.md`: each worktree that is offered is gone through by hand, and each that differs from the count is explained. Time at most 60 seconds for the owner's repos. No name of a work repo is written down.
13. **User-checks.** The owner reads the first list and removes what they want.

## Done when

1 to 12 are in `evidence/jobs.md` with their output. 13 comes with the release.
