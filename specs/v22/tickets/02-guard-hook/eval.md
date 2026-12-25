# 02 guard-hook: eval

## Checks

1. **Claude-runs.** `evidence/hook-shells.md`: on the Mac and on the PC a real `claude -p` in a scratch folder, with a hook that writes down its shell, one that ends with 2, one whose program is missing, and one with the net. For each: was the command run? The same with Git Bash out of reach on Windows.
2. **Claude-runs. Damage.** An install without the launcher (a wheel in a new environment) and one with it. Each file of the prd's list in turn: missing, empty, cut in half, a syntax error, no right to read; then `erudition` gone from the PATH, and the Python gone. For each, the command as `bootstrap` wrote it is run by the hook's shell with a harmless command and with a forbidden one: 2 every time, with rule 3's sentences on stderr. With the net taken out, at least the rows of "Why it isn't so today" let the command through (the table shows both columns).
3. **Claude-runs.** The same damage for `thread-filter`: ends with 0 and prints exactly the hiding note, valid JSON, in both shells.
4. **Claude-runs.** Unbroken, the guard's verdict and words are the same with the net and without it over the recorded cases of `tests/test_guard_reads.py`, exit codes included.
5. **Claude-runs. From 0.24.1:** settings as 0.24.1's `bootstrap` wrote them → doctor warns and fails nothing, the session start names the command, `bootstrap` once, twice and killed at each write leaves one hook for each matcher, in the new form. `pytest -m wheels tests/test_versions.py`: the newest release on PyPI upgrades to this one beside a work account, `bootstrap` runs, and `upgrade --back` goes back; with the exception taken out it doesn't (shown). In 0.24.1 a forbidden command is still refused.
6. **Claude-runs, on the PC:** 2 and 3 there, with uv's `erudition.exe` and with Erudition's launcher, each with its Python renamed away.
7. **Claude-runs.** The time of 200 hooks with and without the net, on both machines (rule 8).

## Done when

1 to 7.
