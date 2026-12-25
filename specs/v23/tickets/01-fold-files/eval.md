# 01 fold-files: eval

## Checks

1. **Claude-runs.** `pytest --collect-only -q` before and after, each ID cut to what follows `::`, sorted: the two lists are the same, counts included. Broken once on purpose: with one test left out, the comparison names it.
2. **Claude-runs.** Every moved function's source, compared as a syntax tree without its docstring, is the same before and after but for the names of helpers and constants listed in the pull request. The text of each constant it uses is the same as before.
3. **Claude-runs.** The target files pass with `-n auto`, and each alone with `-n 0`.
4. **Claude-runs.** The rule fails for a file named `test_bug_sweep_v8.py`, `test_smoke_fixes.py` and `test_home_v2.py`, and passes for the files as they are, `test_versions.py` included.
5. **Claude-runs.** No key of `.test_durations` names a file that is gone, and it has as many keys as before.
6. **Claude-runs.** On the pull request every check is green, and `Tests summary` counts as many tests as `main`'s last run did, plus the rule's own.

## Edge cases

Two tests or fixtures of one name in the target (a later one would silently replace the first: check 1 catches it); a test skipped on this system; an `autouse` fixture in the target.

## Done when

1 to 6.
