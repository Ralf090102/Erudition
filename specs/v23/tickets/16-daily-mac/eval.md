# 16 daily-mac: eval

GitHub starts a workflow by hand only once the file is on `main`. On the branch `daily-mac.yml` therefore has a `push` trigger for that branch, which goes out before the merge; a test refuses it there.

## Checks

1. **Claude-runs.** On the ticket's branch: the run's list of jobs is the small one, the 12 macOS shards, `upgrade (macos-26-intel)` and `Tests summary`, all green, the others skipped. The time from start to end is written down.
2. **Claude-runs. It is red when it should be,** in four runs on a throwaway branch, each cut down to the jobs that matter: a test that fails on macOS alone; a shard left out of the matrix; `upgrade` skipped; `walks` run where it should be skipped. Each makes `Tests summary` red, by name. The branch is deleted.
3. **Claude-runs.** The names of the jobs of an ordinary pull request, a release pull request and a push to `main`, before and after, compared as text: the same.
4. **Claude-runs.** Tests of the files: in a daily run only macOS cells are left; `Tests summary` takes a skipped job there and nowhere else; each fails with the expression turned round. A daily run in the list that `release_check.py` reads changes no decision, whether it is green, red or going on.
5. **Claude-runs.** The small job's decision, by tests with GitHub's answers written down: a green full run of this head skips; a red one, a lost one, one going on, one of another commit and one that itself skipped don't; an answer that can't be read runs everything.
6. **Claude-runs, once it is on `main`.** The first scheduled run: it ran, no Release run came of it, and nothing was published. Then one started by hand at the same head: it runs. The next scheduled one with nothing new: green in three minutes, and it names the run it relies on.
7. **Claude-runs, a week later (with 07).** The first five scheduled runs: when each really began, how long it took, what it found, how many jobs GitHub lost. The hour is moved by that (prd, rule 4).

## Edge cases

A push to `main` while the daily run goes on; a start by hand on a branch without a pull request; `main` that moves between the small job and the shards (all of them test the commit that the run began with).

## Done when

1 to 5 before the merge; 6 in the days after it, while 17 goes on; 7 goes into `evidence/real-run.md`. The runs of check 2 are red on purpose and stay out of 07's count.
