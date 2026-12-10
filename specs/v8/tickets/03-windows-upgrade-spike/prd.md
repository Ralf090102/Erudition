# 03 windows-upgrade-spike (prototype)

**Goal:** learn, on the real Windows machine, what an installer can do while `erudition` processes run, so 04 is built on observed behaviour. Findings only; no code ships from this ticket.

## Why

Today, `uv tool install --force` failed with "Access denied" while MCP servers ran, and left the tool venv broken until it was repaired by hand. Every open Claude session holds an `erudition` MCP server, hooks start short-lived `erudition` processes, and `erudition upgrade` is itself an `erudition` process, so 04 runs into this on every Windows upgrade.

## Setup

- On the Windows machine. Record `uv --version`, `uv tool dir`, `uv tool dir --bin`, `erudition --version`, and the content of the tool's `uv-receipt.toml`. It shows whether the tool is a PyPI or a source install, and 04 reads it.
- Copy the whole `<uv tool dir>/erudition-mcp` folder and the bin shim aside first. The last step restores the machine to a PyPI install of the pinned version, and `erudition doctor` must pass.
- Use two published versions (0.7.4 and 0.8.0) so every install is a real change.
- Keep one Claude session open with its `eru` MCP server running for E1–E4, as the lock holder only. Run every experiment command from a plain terminal (PowerShell or Git Bash) outside Claude, because that session's own hooks break when the venv does. A Claude session on the machine may write up the results afterwards.

## Experiments

Each records the commands, exit codes, full error text, and the state afterwards (`erudition --version`, whether a new session's MCP server starts).

- **E1, the known failure.** With the server running, run `uv tool install --force erudition-mcp==<other>`. Is the venv left broken? Which file was locked: the bin shim, `python.exe`, or a `.pyd`? Which repair works?
- **E2, rename aside.** With the server running:
  1. Rename `<tool dir>/erudition-mcp` to `erudition-mcp.old-<timestamp>`. Does it succeed with loaded DLLs inside?
  2. Try the bin shim the same way.
  3. If both renames work, run `uv tool install erudition-mcp==<other>`.
  4. Do new sessions get the new version while the old server keeps running?
  5. Can the `.old` folder be deleted once the session closes?
  6. Does renaming it back restore the old version (rollback)?
- **E3, finding the processes.** List running `erudition` processes in a way that matches both MCP servers and hooks, using only the standard library and ctypes (no psutil). Candidates are `CreateToolhelp32Snapshot` over image names `erudition.exe` and `python.exe` with the tool's venv path, or `tasklist`. Record which method finds the MCP server and excludes unrelated Python. Also record the process tree of one `erudition` call: uv's `erudition.exe` trampoline starting a child `python.exe`. 04 must exclude its own parent chain when counting.
- **E3b, receipts.** Run `uv tool install --force <path to an Erudition checkout>` (a source install) and record its `uv-receipt.toml`. Then return to the PyPI install and record that receipt too. Also record what `uv tool dir` holds when the tool was installed with pip instead (no receipt), if a pip install is present; otherwise say so.
- **E4, self-replacement.** Run E2's sequence from inside a running `erudition` process, the way `erudition upgrade` would (for example `<tool python> -c` with the rename and install). Does a process replace its own installation? If not, does handing the install to a detached child that waits for the parent to exit (`launch.py`'s creation flags) work?
- **E5, the Mac re-check.** On the Mac, with a session open, `uv tool install erudition-mcp==<other>` succeeds and the running server keeps working (as it did on 2026-12-10). One run, recorded.

## Verdict

Write it in `specs/v8/spike.md` as one of:

- **Install:** E2 works, run from the `upgrade` process itself (E4) or from a detached child. Name the exact sequence and its rollback, and say which of the two it is. 04 implements it.
- **Check and print:** no safe sequence. 04 lists the processes from E3, installs only when none run, and otherwise prints the exact command to run from a plain terminal with every Claude session closed.

## Files

**May touch:** `specs/v8/spike.md` (new).
**Must not touch:** any code, workflow or test.

**Depends on:** v7 closed and `v8/plan` merged (Q2).
