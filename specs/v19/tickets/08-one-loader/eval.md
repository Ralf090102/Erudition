# 08 one loader: eval

## Checks

1. **Claude-runs.** The differences no test held before are held, each test passing on 0.19.0's code and failing when its difference is broken on purpose: a session-start uses the manifest its own pull brought for the note and the digest, and the one before it for the pin and the host; the repo hooks, the deny rules and the memory mirror skip an `erudition.toml` in the working folder; the commands, the ticket gate, the session-end and the server follow one; every caller that holds a config follows its `manifest_path`, and every caller that holds only a vault doesn't; the server and the page read the files for each call; and what each of them says when the manifest can't be read.
2. **Claude-runs.** The same breaks applied to the finished code are caught too.
3. **Claude-runs.** Every hook, run as its own process on throwaway vaults with 0.19.0's code and with the branch's, gives the same exit code, stdout and stderr, reads the same `.toml` files in the same order, and leaves the same files: as the personal and as a work account, with a good setup, a broken manifest, a broken interface, a broken lock, and no vault. The comparison is shown finding a difference that was planted.
4. **Claude-runs.** R6 fails on a loader called outside `vault.py`, and passes on the tree.
5. **Claude-runs.** The full suite passes with no test removed or skipped and no assertion changed; `git diff` on `tests/` shows only new tests, fixtures and the new homes of patched names. Ruff and mypy are clean, for the host and for Linux. The snapshots under `tests/fixtures/` don't change.
6. **Claude-runs.** `git-guard`, which runs on every Bash call, is not slower as a process.
7. **Claude-runs.** The wheel holds every new module, and the installed copy runs a hook.
8. **Claude-runs, on the personal account.** Check 3 on a copy of the real vault that has no remote. It reports only "same" or "differs" for each hook.
9. **Claude-runs.** A fresh reviewer reads each PR against this ticket before it merges.

## Stops

The PR stays open, with the reason, when a test can only pass by weakening it, when check 3 or 8 shows a difference, or when the reviewer and the builder still disagree after two rounds.

## Done when

Checks 1 to 9 pass, `hooks.py` holds only what the table gives it, and the five PRs are merged.
