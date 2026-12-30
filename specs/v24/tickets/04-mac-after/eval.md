# 04 mac-after: eval

## Checks

1. **Claude-runs.** Tests of the script with real answers written down: the lost jobs of 2026-12-28 to 30, a red job of 2026-12-30, a job that a test held up until its limit, one that somebody cancelled, a run with a lost job and a red one, a second attempt that lost a Mac again. Only the first kind is started again, and only once.
2. **Claude-runs, on GitHub,** by hand on throwaway runs cut down to one part: a red one opens the issue, a second red one comments on it, a green one closes it. The issue holds names of tests and nothing of a log's text.
3. **Claude-runs.** The new workflow has `actions: write` and `issues: write` and no other right to write, holds `main`'s copy, and runs nothing of the commit that was tested. `tests/test_release_workflow.py` lists it.
4. **Claude-runs, with 06.** After 0.26.2 the run starts without a hand, on the released commit, and the thread's task reads it.
5. **User-checks, once:** GitHub's mail about the issue of check 2 arrived.

## Edge cases

Two releases within the hour; a release whose run is still going on when the daily one starts; the issue closed by hand while the fault stands; GitHub that doesn't give the log yet.

## Done when

1 to 3 and 5 before the release, 4 after it.
