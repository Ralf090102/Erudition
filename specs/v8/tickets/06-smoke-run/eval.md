# 06 smoke-run: eval

- **Claude-runs (GitHub):** paste each command and its output as evidence.
  - **Step 1:** the PR's `release-check` log shows rule 2.
  - **Step 2:** the PR's `release-check` log shows rule 3.
  - **Step 3:**
    - `ls-remote` before the merge shows no `v0.9.0`.
    - The Release run on `M` shows "releasing 0.9.0", with `build`, `publish` and `tag` green.
    - The PyPI JSON lists both files, and the provenance endpoint answers 200.
    - `ls-remote` after the run shows `v0.9.0` → `M`.
    - The tag job's log shows the ref being created.
  - **Step 4:** the dispatch run shows "already released", and only `decide` ran.
- **Claude-runs (personal account, Mac):** every step-5 command, with its output and exit code.
- **Claude-runs (a Claude session on the Windows machine, pasting what the plain terminal printed):** step 6's outputs, and both doctors run after the sessions reopen.
- **User-checks (Windows machine):** close and reopen the Claude sessions in step 6.

**Done when:**
- every step's evidence is on the board;
- the vault close-out from Q14 is listed for the personal account: replace the tagging gotchas and the "Claude pushes tags" decisions, and add the Codex release-PR reviewer to the backlog.
