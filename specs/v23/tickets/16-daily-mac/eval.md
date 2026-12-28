# 16 daily-mac: eval

## Checks

1. **Claude-runs.** Started by hand on the ticket's branch: the run's list of jobs is the 12 macOS shards, `upgrade (macos-26-intel)` and `Tests summary`, all green, the others skipped. The time from start to end is written down.
2. **Claude-runs. It is red when it should be:** on a throwaway branch a test that fails on macOS alone, and in another run a shard left out of the matrix. Each makes `Tests summary` red, by name. The branch is deleted.
3. **Claude-runs.** The names of the jobs of an ordinary pull request, a release pull request and a push to `main`, before and after, compared as text: the same.
4. **Claude-runs.** Tests of the files: with `schedule` and `workflow_dispatch` only macOS cells are left, and a skipped job counts as passed there and nowhere else; each fails with the expression turned round. A daily run in the list that `release_check.py` reads changes no decision, whether it is green, red or going on.
5. **Claude-runs.** The first scheduled run on `main` by itself: it ran, Release's run after it is skipped, and nothing was published.
6. **Claude-runs.** A scheduled run with no commit in the last 26 hours ends green within three minutes and says why. Played with the time as an input on a throwaway branch, since a quiet day can be long in coming.
7. **Claude-runs, a week later (with 07).** The first five scheduled runs: how long, what they found, how many jobs GitHub lost. Two or more runs with a lost job move the hour.

## Edge cases

A push to `main` while the daily run goes on (each has its group: a run by schedule or by hand gets one of its own, since both would have the commit's); a start by hand on a branch without a pull request; a schedule that GitHub starts hours late.

## Done when

1 to 6; 7 goes into `evidence/real-run.md`.
