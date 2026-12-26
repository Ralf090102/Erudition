# 13 stop: eval

## Checks

1. **Claude-runs.** 30 made-up repos (no origin, an origin rewritten by the person's `insteadOf`, an include in the repo's own config, a broken config, a linked folder, a worktree): the answers and the deny rules are the same as those of the code before, in the same order, in 50 runs.
2. **Claude-runs.** One repo whose git never answers: the others' answers come, the time allowed holds, and no git is left when the hook has ended. The same when the hook itself is killed.
3. **Claude-runs.** The programs that a Stop starts, in order, before and after, for: nothing changed, one note changed, ahead of the remote, a conflict, a held Daily line, a work account with a changed manifest. The list is in the pull request, and the ends are the same.
4. **Claude-runs.** `tests/test_sync_safety.py`, `tests/test_sync_cut_off.py`, `tests/test_git_sync.py` and `tests/test_canary_v6.py` pass unchanged.
5. **Claude-runs.** 12's check 6 again (200 rounds beside a fetch).
6. **Claude-runs.** Ten Stops with one changed note, on a vault of the real size with a remote on the same disk, a version built from the branch against the one before, in turns: the median is at most 75% of before. The same for ten starts: under 1 s on the Mac.
7. **Claude-runs.** A speed test (marker `speed`): ten repos take less than half as long as asked one after another in the same test.

## Edge cases

No repo at all; 200 repos; a projects folder on a share; a repo that is deleted meanwhile; a machine with one core.

## Done when

1 to 7.
