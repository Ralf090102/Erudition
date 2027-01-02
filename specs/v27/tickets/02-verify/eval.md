# 02 verify: eval

## Checks

1. **Claude-runs.** In a repo built for the test: a pass leaves a receipt; `--status` says so; then each of these makes it "not checked", with the file's name: one byte changed, a new file, a file deleted, a file renamed, a file made executable (not on Windows), a link that points elsewhere. Each of these doesn't: staging, committing, amending, a switch to another branch and back, a new ignored file, a changed `*.md`.
2. **Claude-runs.** With `texts = true` a changed `*.md` counts.
3. **Claude-runs.** The fingerprint of 200 random trees (seeded) is the same for the same files however they came about (committed, staged, loose, in a worktree, staged with CRLF and read with `core.autocrlf` on, in a repo with a filter as for large files), and another for any single change.
4. **Claude-runs.** An edit that keeps the size, in the same second as the hash was kept, is seen: 500 times in a row.
5. **Claude-runs.** The repo's objects and index are byte for byte the same before and after `verify` and `--status`. A repo whose settings name a filter, a file monitor and a pager of the test's own: none was started.
6. **Claude-runs.** Every edge case of `prd.md`, with its exit code and its sentence.
7. **Claude-runs.** A check that starts a child which would run for a minute: at its limit, and at Ctrl-C, both are gone. On Windows too.
8. **Claude-runs.** A check that prints 100 MB: memory stays under 100 MB, the log under 5 MB, and the last 60 lines are the right ones.
9. **Claude-runs.** Three checks started at once in three checkouts run one after the other, and each leaves its own receipt.
10. **Claude-runs, measured.** The fingerprint of this repo on the Mac: at most 150 ms with the hashes kept, at most 400 ms without.
11. **Claude-runs.** `scripts/check.py` on ten real commits of this repo, each as it stood before its merge: which test files it picks, and how long it takes. At most four minutes each on the Mac. For three whose pull request had a red run first, it finds the red one, or the evidence says why not.
12. **Claude-runs.** Interrupted at every moment, with v26's tool: the receipt is the old one or the new one, never half of one.

## Done when

All twelve are in `evidence/verify.md` with their output.
