# 04 mac-after: eval

## Checks

1. **Claude-runs.** Tests of the script with real answers written down: the lost jobs of 2026-12-28 to 30, a red one of 2026-12-30, a job that a test held up until its limit, a run that somebody ended, one with a lost job and a red one, one on a `try/` branch, one that skipped everything. What each says, opens or closes.
2. **Claude-runs, on GitHub,** on throwaway runs cut down to one part: a red one opens the issue, a second red one comments on it, a green one closes it. The issue holds names of tests and nothing else of the run's text.
3. **Claude-runs.** The report's job has `issues: write` and no other right to write, holds `main`'s copy, and runs nothing of the commit that was tested; the Release run's new job has `actions: write` alone and checks out nothing. `tests/test_release_workflow.py` lists both.
4. **Claude-runs.** Tests of `decide`: a dispatch on a release merge whose `Tests` was red, is going on, or can't be read publishes nothing and says why; on a green one it publishes. The rest of its table is unchanged.
5. **Claude-runs, with 06.** After 0.26.2 the run starts without a hand, its `head_sha` is the released commit, and the thread's task reads it.
6. **User-checks, once:** GitHub's mail about the issue of check 2 arrived.

## Edge cases

Two releases within the hour; a release whose run is still going on when the daily one starts; the issue closed by hand while the fault stands; the Release run whose last job fails though the version is out (it is red, and the job alone is started again).

## Done when

1 to 4 and 6 before the release, 5 after it.
