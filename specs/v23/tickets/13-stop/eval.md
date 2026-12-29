# 13 stop: eval

## Checks

1. **Claude-runs.** 30 made-up repos (no origin, an origin rewritten by the person's `insteadOf`, an include in the repo's own config, a broken config, a linked folder, a worktree): the answers and the deny rules are the same as those of the code before, in the same order, in 50 runs.
2. **Claude-runs.** One repo whose git never answers: the others' answers come, on one core too, the survey ends in that repo's time, and no git is left when the hook has ended. The same after Ctrl-C.
3. **Claude-runs.** The programs that a Stop starts, in order, before and after, for: nothing changed, one note changed, ahead of the remote, a conflict, a held Daily line, a work account with a changed manifest. The list is in the pull request, and the ends are the same.
4. **Claude-runs.** `tests/test_sync_safety.py`, `tests/test_sync_cut_off.py`, `tests/test_git_sync.py` and `tests/test_canary_v6.py` pass unchanged.
5. **Claude-runs.** 12's checks 6 and 7 again.
6. **Claude-runs.** Ten Stops with one changed note, on a vault of the real size with a remote on the same disk, a version built from the branch against 0.25.0, in turns: the median is at most 75% of 0.25.0's. The same for ten starts: at most 53% of 0.25.0's, and under 1 s on the Mac. The same on the PC.
7. **Claude-runs.** With a stand-in for git that waits 0.2 s, ten repos are asked by as many at once as rule 1 says, counted, not timed; on one core one after another.

## Edge cases

No repo at all; 200 repos; a projects folder on a share; a repo that is deleted meanwhile; a machine with one core.

## Done when

1 to 7.
