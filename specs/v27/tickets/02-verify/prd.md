# 02 verify

`erudition verify` runs the check that a repo names for itself, and leaves a receipt for exactly the files that it checked.

## Why

"Finished" was said on work that was broken or not as asked on 4 of the 15 days of the last count of corrections. What each repo wants to have run is written in prose, and nothing can tell afterwards whether it was run on the files that are there now. 08 builds on the receipt.

## Behaviour

1. **The repo names its check** in `erudition-check.toml` at its top:

   ```toml
   command = ["uv", "run", "python", "scripts/check.py"]
   timeout_minutes = 15   # optional, 15 when left out, 60 at most
   texts = false          # optional: whether *.md files count
   ```

   The command is a list of words, never a line for a shell. A first word without a slash is looked for on the PATH (`programs.find`), one with a slash from the checkout's top.
2. **`erudition verify`**, anywhere in a checkout, goes to the top, prints what it runs, and runs it there. Every account may, without a vault: nothing of a vault is read or written.
3. **It passes:** one line, `✅ Checked: 214 files, 48 s`, exit 0, and a receipt.
4. **It fails:** the last 60 lines of the output, where the whole of it lies, and the check's own exit code. The receipt notes the failure, so that 08 can name it.
5. **The receipt** is `erudition/check.json` in the checkout's own git folder (a worktree's own, not the repo's shared one). It holds the last 20 results, each with the files' fingerprint, the time, how long it took, how many files, and passed or failed. The newest passed one also holds each file with its hash, so that what changed since can be named. The log beside it holds the last run's output, 5 MB at most.
6. **The fingerprint** is made from the path, kind (file, executable, link) and content of every file that git tracks or would offer to track, but not of ignored ones and, unless `texts` is true, not of `*.md` (in capitals too). `erudition-check.toml` always counts, also when git ignores it, since the receipt speaks for its command. Whether a file is committed, staged or neither changes nothing.
   - The content is always that of the file on the disk, by `git hash-object` with the repo's filters set to nothing, never the id in git's index: the two differ for a file that was staged with other line endings or through a filter. So line endings that git would normalise change nothing.
   - Nothing is written into the repo, not even its index, and no program that the repo's settings name is started: the same settings as in `hook_guard._git`, which a test compares, since that function can't be imported cheaply by a Stop.
   - The hashes are kept beside the receipt, by size, time of change and number of the file. One that changed within two seconds of being kept is read again.
7. **Files that change while the check runs** (a formatter, another session): no receipt, exit 3, and "These files changed while the check ran: …. Run it again."
8. **Too long:** at the limit the check and what it started are ended, exit 124, counted as failed. What the system gives no way to find (on a Mac a program without a parent, in a session of its own, that hides or dropped its environment) is no promise, and the output makes none.
9. **One check at a time on a machine:** a second one waits and says so. What it runs, on which files, is read when its turn comes, and its limit begins then.
10. **`erudition verify --status`** runs nothing: "checked 12 minutes ago", "failed 3 minutes ago", "not checked since these files changed: …" (ten names, the rest counted), or "no check named", with exit 0 only for the first.
11. **Erudition's own check**, `scripts/check.py`: `ruff` and `mypy` as CI runs them, then the tests of what changed against the merge base with `origin/main`: each changed `tests/test_*.py`, for a changed module its `tests/test_<module>.py` and the test files that import it, always `test_code_rules.py`, and the marker `texts` when a text changed. More than 20 test files: the changed ones and the modules' own alone, and it says what it left to CI. It holds to four workers, and runs from a work account as the root's `CLAUDE.md` says.

## Non-goals

Any lint or test of Erudition's own making for other repos; several checks in one repo; a check for part of the files; running it from a hook; proof against someone who forges a receipt: it reminds, and is no lock.

## Edge cases

No git repo; no commit yet; no `erudition-check.toml` ("No check is named here", and how to name one, exit 2); a toml that can't be read, or a command that isn't a list (said with the line, exit 2); a program that isn't there; a file held by another program, or unreadable (named, exit 3); a file deleted but not committed; a name with a line break or letters that aren't UTF-8; a submodule (counts as the commit it points to); a sparse checkout; 50,000 files; a folder of someone else's that git calls unsafe; a full disk or a git folder nobody may write into (the check's result is still told, with a line that there is no receipt); the run ended by Ctrl-C (its children too, no receipt); a run that was killed while another one waits (the other begins).

## Files

**May touch:** `erudition/verify.py`, `erudition/fingerprint.py` (new), `tests/test_verify.py` (new), `tests/test_fingerprint.py` (new), `tests/operations/verify.py` (new), `tests/operations/verify.seen` (new), `scripts/check.py` (new), `tests/test_check.py` (new), `erudition-check.toml` (new), `specs/v27/`.
**Must not touch:** `erudition/cli.py`, `erudition/hooks.py`, `erudition/hook_guard.py`, `erudition/git_utils.py`, `scripts/what_to_test.py`, `pyproject.toml`, `README.md`, `specs/board.md`.

## Depends on

The coordinator's first commit (`plan.md`, "Order"). Its release waits for v26's 03 on `main` (the list of writes).
