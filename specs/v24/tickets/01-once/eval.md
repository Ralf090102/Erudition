# 01 once: eval

## Checks

1. **Claude-runs.** Tests of the script with GitHub's answers written down: the same tree, another tree, a red run, one going on, one of a fork, one of another workflow, a file with a cell missing, a push that is no merge, an answer that is cut off. The first gives `nothing`, the one with a missing cell `the rest`, each other `everything`. Each rule taken out turns a test red.
2. **Claude-runs.** `Tests summary` is red, by name, when `look` names a run whose tree is another, when a cell that was asked for didn't run, and when one ran that wasn't asked for (the step's own text run in a test, as today's is).
3. **Claude-runs.** The jobs' names of an ordinary pull request before and after, compared as text: the required ones are the same.
4. **Claude-runs, on `main`.** The first ordinary merge runs Windows 3.15 alone, and the parts of both runs together had every collected test. Its times are written down.
5. **Claude-runs, on `main`.** `Daily Mac`, started by hand, still starts and ends green after the merge.
6. **Claude-runs, with 06.** After the release's merge `Tests` is green in under a minute, `Speed` names the run it relies on, and the Release run follows.

## Edge cases

Two merges within a minute; a pull request merged while its last run goes on; a run whose file GitHub keeps no longer (90 days); a revert, whose tree an older run had; a second attempt of a run.

## Done when

1 to 5 are written down with their runs; 6 comes with ticket 06.
