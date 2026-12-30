# 01 once: eval

## Checks

1. **Claude-runs, first of all (spike).** On a throwaway branch with a pull request: what GitHub reports for a required matrix check whose job is skipped, and for one whose steps are left out. D6 stands or falls with it.
2. **Claude-runs.** Tests of the script with GitHub's answers written down: the same tree, another tree, a red run, one going on, one of a fork, one of another workflow, a file with a cell missing, no pull request, two, an answer that is cut off. Only the first gives less than `everything`, and the one with a missing cell gives `the rest`. Each rule taken out turns a test red.
3. **Claude-runs.** The jobs' names of an ordinary pull request before and after, compared as text: the required ones are the same.
4. **Claude-runs, on `main`.** The first ordinary merge runs Windows 3.15 alone, and the shards of both runs together had every collected test. Its times are written down.
5. **Claude-runs.** `Tests summary` is red, by name, on a throwaway branch in which a cell that was asked for doesn't run, and in one in which `look` says `nothing` while the tree is another.
6. **Claude-runs, with 06.** After the release's merge `Tests` is green in under a minute and the Release run follows.

## Edge cases

Two merges within a minute; a pull request merged while its last run goes on; a run whose file GitHub keeps no longer (90 days); a revert, whose tree an older run had.

## Done when

1 to 5 are written down with their runs; 6 comes with ticket 06.
