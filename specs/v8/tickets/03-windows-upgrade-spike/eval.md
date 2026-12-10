# 03 windows-upgrade-spike: eval

- **Claude-runs (a Claude session on the Windows machine writes up what the plain terminal ran).** `specs/v8/spike.md` holds:
  - every experiment, E1–E4 and E3b, with its commands, exit codes, and the state afterwards
  - the process tree of one `erudition` call
  - the receipts for a PyPI install and for a source install
- **Claude-runs (Windows session, after the spike).** Paste the output of each:
  - `erudition --version` prints the pinned version
  - `uv-receipt.toml` names a PyPI requirement, with no path or git source
  - `erudition doctor` passes
- **User-checks (Windows machine):** close and reopen the Claude session that held the lock. Its `eru` MCP server starts.
- **Claude-runs (Mac):** E5 is recorded in `spike.md`.
- **The verdict** is one of the two in the PRD. For Install, it names the exact sequence and whether it runs in-process or in a detached child. For Check and print, it names the process-listing method and the printed command.

**Done when:** `spike.md` is committed on `v8/build` with a verdict, and the Windows machine is back on a PyPI install with doctor passing.
