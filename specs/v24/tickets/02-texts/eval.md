# 02 texts: eval

## Checks

1. **Claude-runs.** Every root `.md` file and every `.md` under `specs/` emptied in a copy of the repo: the tests that then fail in the whole suite are exactly the marked ones.
2. **Claude-runs.** Tests of the script: a file moved from `erudition/` to `specs/`, a text and a line of code, `cage.sb`, a deleted text, a change of rights alone, an empty list. Only texts give `texts`; an empty list and one that can't be read give `everything`.
3. **Claude-runs, on GitHub.** A pull request that changes one line of `specs/` can be merged after at most 5 minutes; one that changes that line and one of `erudition/` runs everything.

## Done when

All three are written down.
