# 08 stop-check: eval

## Checks

1. **Claude-runs.** A table over all that decides (edited by tool, by shell, by an agent, by another session, by a pull; a file deleted, moved in with an old date, only a `*.md` edited; receipt passed, failed, old, none; background work; a question; first, second, third time, and the next message after the line was shown; personal, work account; vault, repo; new, resumed, compacted): held or not, and what each side is told.
2. **Claude-runs, real sessions.** `claude -p` in a repo with a check that fails at first: the session is sent back, runs the check, cures the fault, and stops. In one whose check can't pass it is sent back twice, says so, and the person's line is there. In one without a check nothing is different. With a question at the end it stops.
3. **Claude-runs.** What Claude Code sends is taken from a real Stop of the version in use, with background work and without, and kept as the test's input.
4. **Claude-runs.** Every edge case of `prd.md`.
5. **Claude-runs.** The notes are synced in the same Stop that sends the session back, for both kinds of account.
6. **Claude-runs, measured.** Beside 0.30.0: outside a repo with a named check a start and a Stop cost at most 5 ms more, and `ticket-gate` too. In this repo a start and a Stop cost at most 200 ms more.
7. **Claude-runs.** A work account's Stop says no path outside the checkout, and the state file is in the sweep of `tests/test_canary_v6.py`.
8. **Claude-runs.** Interrupted at every moment, with v26's tool: no session is held more often for it, and none is lost.
9. **Claude-runs.** How many of this account's last 200 sessions in this repo would have been sent back, and for how many of those the files had in fact been tested: counted from the transcripts, as numbers.
10. **User-checks.** After a week of use: how often was it wrong to send a session back?

## Done when

1 to 9 are in `evidence/stop-check.md` with their output. 10 stands on the board until its day.
