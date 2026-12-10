# 03 windows-upgrade-spike: eval

- **User-checks (Windows machine; a session there runs it):** `specs/v8/spike.md` holds every experiment E1–E4 with its commands, exit codes and the state afterwards, and the receipt content for a PyPI install and for a source install.
- **User-checks (Windows machine):** after the spike, `erudition --version` prints the pinned version, `uv-receipt.toml` names PyPI (no path or git source), and `erudition doctor` passes.
- **Claude-runs (Mac):** E5 recorded in `spike.md`.
- **The verdict** is one of the two in the PRD, with the exact sequence (Install) or the process-listing method and the printed command (Check and print).

**Done when:** `spike.md` is committed on `v8/build` with a verdict, and the Windows machine is back on a PyPI install with doctor passing.
