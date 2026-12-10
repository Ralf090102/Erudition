# 04 upgrade-command: eval

- **Claude-runs: the paths.** `tests/test_upgrade.py` sets up:
  - a temp `uv tool dir` holding a receipt in each format 03 recorded
  - a fake `uv` on `PATH`, which records its argv and writes the new receipt plus an `erudition` stub in the bin dir reporting a chosen version
  - a stubbed PyPI lookup
  - a fixture vault with a pin
  - an injected process lister

  One test per case, each asserting the exact lines and exit code:
  - up to date → ✅, uv never called, and `--check` exits 0 too
  - pin 0.9.1, installed 0.9.0 (POSIX) → the tool folder renamed to `../erudition-mcp.prev`, uv called with `erudition-mcp==0.9.1`, the install accepted only once the receipt and `erudition_mcp-0.9.1.dist-info` exist, both doctors run from the bin-dir stub (not a decoy `erudition` placed earlier on `PATH`), `.prev` removed, exit 0
  - a source receipt at the same version → "replacing a source install", uv called
  - a stale PyPI receipt (`==0.7.3`) whose dist-info has a `direct_url.json` pointing at a folder → source is `source (<that url>)` (the Windows machine's real state, `spike.md` E3b)
  - `--to 0.8.0` → "downgrading"
  - no receipt → the "not a uv tool install" refusal
  - no pin and no `--to`; uv missing; PyPI 404; PyPI unreachable → each refusal, uv never called
  - uv exits 1 → the tool dir and shim restored byte-for-byte from `.prev`, "install failed … restored", exit 1
  - uv exits 0 but no receipt is written, or the dist-info names another version → the new folder deleted, `.prev` renamed back, exit 1
  - a leftover `.prev` that can't be deleted (Windows, patched) → the "still in use by an old session" refusal, uv never called
  - doctor exits 1 after a good install → install kept, exit 1
  - `--check` → the plan lines, and no uv call
  - a work account (`CLAUDE_CONFIG_DIR` set to a scoped folder) → the `PERSONAL_ONLY` refusal
  - Windows (platform patched; the process lister and the child launcher injected):
    - processes from another session running → the refusal with PIDs and the raw `uv tool install --force erudition-mcp==<x>` line, uv never called
    - only this process and its parent chain running → the parent starts the detached child (asserted: base interpreter, `-I`, `launch.py`'s creation flags, the parent-chain pids passed), prints "finishing in the background" and exits 0 without calling uv itself
    - the child's routine, called directly → waits until the injected pids are gone, renames aside, installs, checks and writes the log line. A failing install restores the folder. A pid that never exits makes it give up after the timeout with nothing touched.
    - the next `--check` prints the child's log result once, and a second `--check` doesn't
  - `erudition --version` and `-V` → `erudition <version>`, exit 0, and the MCP server never starts (subprocess with stdin open and a timeout)

  Write the tests first and show them failing before `upgrade.py` exists.
- **Claude-runs: fix text.** On macOS and Linux, `doctor` on a fixture vault pinning 9.9.9 ends with `→ erudition upgrade`, and the SessionStart warning says `run erudition upgrade`. With Windows patched, both keep the raw `uv tool install --force` line (`tests/test_portable_hooks.py:97` unchanged). The full suite passes.
- **Claude-runs: code rules.** `test_code_rules` passes, including R1 (every subprocess has a timeout).
- **User-checks (Windows machine, plain terminal, every Claude session closed; 06 step 6 covers it):** the real detached install.
- **Claude-runs (personal account, Mac): the real `--check`.**
  1. Install `v8/build` from source (`uv tool install --force <repo path>`). It reports 0.8.0, because `v8/build` carries no bump.
  2. `erudition upgrade --check` against the real vault (pin 0.8.0) prints "would install 0.8.0 (installed 0.8.0, source (…))" and "replacing a source install", and exits 0.
  3. `erudition upgrade --check --to 0.7.4` adds "downgrading".
  4. Restore the PyPI 0.8.0 install by hand (`uv tool install --force erudition-mcp==0.8.0`), then run `erudition doctor`. This is the only real-vault step before 06.
- **Claude-runs:** full suite, ruff, mypy.

**Done when:** the checks pass and the change is on `v8/build`.
