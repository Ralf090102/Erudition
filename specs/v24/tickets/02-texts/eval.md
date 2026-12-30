# 02 texts: eval

## Checks

1. **Claude-runs.** A test that opens the README without the marker fails and names it; with the marker it passes.
2. **Claude-runs.** Each marked test is seen red once with its text broken (an example of the README, a table of a spec), so `-m texts` finds what it is there for.
3. **Claude-runs.** Every root `.md` file and `specs/` moved away in a copy of the repo: the tests that then fail in the whole suite are exactly the marked ones. That finds those that read through a program.
4. **Claude-runs, on GitHub.** A pull request that changes one line of `specs/` is mergeable in at most 5 minutes; one that changes that line and one of `erudition/` runs everything.
5. **Claude-runs.** The watching costs the suite under 1% of its time, measured three times with and without it.

## Edge cases

A text that is deleted or renamed; a file under `specs/` that isn't `.md` (`cage.sb`, which a test of the guard reads); a change of a file's rights alone.

## Done when

All five are written down.
