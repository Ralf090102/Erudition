# 03 jobs: eval

## Checks

1. **Claude-runs.** A table of made-up worktrees and branches, one for each condition of 8 to 10 and 14, each failing exactly one of them: offered or kept as the table says, with the reason it names.
2. **Claude-runs, random.** 2,000 seeded histories (commits, amends, rebases, merges, squashes, resets, detached work, ignored and loose files, stashes, a default branch that moved), each followed by a look and `do --all --yes`. Counted without the cleaner's own code: every commit that could be reached before, from any ref or any reflog, can be reached after; every file's content that was in a worktree is in the default branch, in a hidden ref, equal to one in the main folder, or a build's.
3. **Claude-runs.** Check 2 finds the fault when one is planted: with each condition of 8 switched off in turn it goes red.
4. **Claude-runs.** Between the look and `do`: a file changed, a commit made, a thread opened, a session begun, the branch checked out elsewhere, the worktree locked. Each is skipped and said, and the others are done.
5. **Claude-runs.** Killed at each of its file events and after each git call: nothing is without its ref, and the next run ends the removal or takes it back. Three seeds.
6. **Claude-runs.** `undo` after `git gc --prune=now`: branch, upstream, worktree and files as before. With the name or the place taken: nothing changes.
7. **Claude-runs.** Every edge case of `prd.md`. Held files and long paths on Windows, on the PC.
8. **Claude-runs.** git is watched: no call names a remote, and the command works with the network off.
9. **Claude-runs.** `jobs` from a work account's shell is refused, and prints no repo's name. The records are in the sweep of `tests/test_canary_v6.py`, which the coordinator extends.
10. **Claude-runs.** `look --due`: once a day, again after an hour when it failed, once when two start together, not when it is off; a look that hangs ends after its five minutes.
11. **Claude-runs, on the real machine, a look alone.** The list of this repo beside the count in `evidence/before.md`: each worktree that is offered is gone through by hand, and each that differs from the count is explained. Time at most 60 seconds for the owner's repos. No name of a work repo is written down.
12. **User-checks.** The owner reads the first list and removes what they want.

## Done when

1 to 11 are in `evidence/jobs.md` with their output. 12 comes with the release.
