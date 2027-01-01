# 02 verify: eval

## Checks

1. **Claude-runs.** In a repo built for the test: a pass leaves a receipt; `--status` says so; then each of these makes it "not checked": one byte changed, a new file, a file deleted, a file renamed, a file made executable (not on Windows), a link that points elsewhere. Each of these doesn't: staging, committing, amending, a switch to another branch and back, a new ignored file, a changed `*.md`.
2. **Claude-runs.** With `texts = true` a changed `*.md` counts.
3. **Claude-runs.** The fingerprint of 200 random trees (seeded) is the same for the same files however they came about (committed, staged, loose, in a worktree, in a clone with `core.autocrlf` on), and another for any single change.
4. **Claude-runs.** The repo's objects and index are byte for byte the same before and after `verify` and `--status`. A repo whose settings name a filter, a file monitor and a pager of the test's own: none was started.
5. **Claude-runs.** Every edge case of `prd.md`, with its exit code and its sentence.
6. **Claude-runs.** A check that starts a child which would run for a minute: at its limit, and at Ctrl-C, both are gone. On Windows too.
7. **Claude-runs.** A check that prints 100 MB: memory stays under 100 MB, the log under 5 MB, and the last 60 lines are the right ones.
8. **Claude-runs, measured.** The fingerprint of this repo: at most 150 ms on the Mac with nothing changed, at most 400 ms with 200 changed files.
9. **Claude-runs.** `scripts/check.py` on ten real commits of this repo, each as it stood before its merge: which test files it picks, and how long it takes. At most four minutes each on the Mac. For three whose pull request had a red run first, it finds the red one, or the evidence says why not.
10. **Claude-runs.** `verify` is killed at each of its file events: the receipt is the old one or the new one, never half of one.

## Done when

All ten are in `evidence/verify.md` with their output.
