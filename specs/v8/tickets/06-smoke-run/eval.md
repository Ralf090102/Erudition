# 06 smoke-run: eval

- **Claude-runs (GitHub):** each check below is pasted as evidence with its command and output.
  - **Step 1:** the PR's `release-check` log shows rule 2.
  - **Step 2:** the PR's `release-check` log shows rule 3.
  - **Step 3:**
    - the Release run on `M` shows "releasing 0.9.0" with publish and tag green
    - the PyPI JSON lists both files
    - the provenance endpoint answers 200
    - `ls-remote` shows `v0.9.0` → `M`
    - no tag push appears in any agent's shell history for this ticket
  - **Step 4:** the Release run on the duplicate's merge is red with the PR number. The PyPI file list is unchanged.
  - **Step 5:** the dispatch run shows "already released" with only `decide` run.
- **Claude-runs (personal account, Mac):** each step-6 command, with its output and exit code.
- **User-checks (Windows machine):** step 7's outputs and both doctors, pasted from that machine's session.

**Done when:** every step's evidence is on the board, and the vault close-out from Q14 is listed for the personal account: replace the tagging gotchas and the "Claude pushes tags" decisions, and add the Codex release-PR reviewer to the backlog.
