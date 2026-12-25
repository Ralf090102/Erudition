# 07 real-run: eval

## Checks

1. **Claude-runs.** `evidence/real-run.md` names the pull requests of rule 1 with the links to their runs.
2. **Claude-runs.** The table of the 40 runs, made from `gh run list`, with the failing tests and the verdict of every red run, those of `Speed` beside them. A second reader who hasn't seen the verdicts judges the red runs again; where the two differ, the run counts as a false alarm.
3. **Claude-runs.** Tests' time per system over those runs beside the 54.5 and 162.7 minutes from before, and the wait of an ordinary pull request beside 13.6 minutes.
4. **User-checks.** Whether the report blocks from now on.
5. **Claude-runs.** The number of tests is no smaller than after v22, but for those a later change removed on purpose, each named.

## Done when

1 to 5. The release pull request of rule 2 may come after the version is closed: it is then the first line of the next plan.
