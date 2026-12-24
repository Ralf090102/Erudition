# 27 guard-checks: eval

## Checks

1. **Claude-runs.** One token of each form, made at run time, in a real repo, through each way to commit it: staged before; `git add -A && git commit`; `git add <path> && git commit`; `git commit -am`; `git commit <path>`; with `cd` and with `-C`; a new file; a path from a variable. Refused each time, the token nowhere in the output.
2. **Claude-runs.** Passes: the marker; a random hash; a token in a file the command doesn't add; a token in a line it removes; nothing staged; a merge. A 5 MB diff says what was read.
3. **Claude-runs.** On the last 300 commits of this repo and of two others here: no refusal but for real findings, listed. The hook's median time on `git commit` within 60 ms of before.
4. **Claude-runs.** The refused read-only commands of this account's real sessions (counted from transcripts): how many pass now. Thirty attempts that hide an opening behind a harmless word are a table in `tests/test_guard*.py`, each asserted refused.
5. **Claude-runs.** What the guard refused before and must still refuse: its whole test suite, unchanged.
6. **Claude-runs.** Each way 28's table reads the vault as a whole, asked of the folder above it, of the home folder and of `/`: refused for the work account, and passing for the personal one. Beside it the ordinary ones that pass. Counted from this account's real sessions: which commands of theirs would be refused now, each read by eye; more than a handful of honest ones goes to the user before the merge.

## Done when

1 to 6 pass, 1, 2, 4 and 6 shown failing first. A fresh security review of rule 2 before the merge.
