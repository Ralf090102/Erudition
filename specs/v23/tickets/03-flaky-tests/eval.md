# 03 flaky-tests: eval

"Under load" is five copies of the test's file at once, each with `-n auto`, on Linux.

## Checks

1. **Claude-runs.** Each of the two fails at least once before the cure, with the message CI had, or by a played order of events that ends in it. The command and its output are in the board.
2. **Claude-runs.** After the cure: 200 runs of each under load on Linux, 50 on Windows and 50 on the Mac, none red.
3. **Claude-runs. They still bite:** with the second look of a file that may hide a write taken out of `vaultscan`, the first test fails every time; with "start doctor if its result is old" taken out, the second does.
4. **Claude-runs.** `git diff` of the two tests: no number in a comparison is looser, no `sleep` longer.
5. **Claude-runs, if Erudition changed.** The new test fails on the code from before, every time in 20 runs.

## Done when

1 to 4, and 5 where it applies; or the ticket is with the user by rule 4 of the prd.
