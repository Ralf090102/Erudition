# 04 upgrade-command: eval

- **Claude-runs: the paths.** `tests/test_upgrade.py` sets up:
  - a temp `uv tool dir` holding a receipt in each format 03 recorded
  - a fake `uv` on `PATH`, which records its argv and writes the new receipt plus an `erudition` stub in the bin dir reporting a chosen version
  - a stubbed PyPI lookup
  - a fixture vault with a pin
  - an injected process lister

  One test per case, each asserting the exact lines and exit code:
  - up to date → ✅, uv never called, and `--check` exits 0 too
  - pin 0.9.1, installed 0.9.0 → uv called with `erudition-mcp==0.9.1`, both doctors run from the bin-dir stub (not a decoy `erudition` placed earlier on `PATH`), `.prev` removed, exit 0
  - a source receipt at the same version → "replacing a source install", uv called
  - `--to 0.8.0` → "downgrading"
  - no receipt → the "not a uv tool install" refusal
  - no pin and no `--to`; uv missing; PyPI 404; PyPI unreachable → each refusal, uv never called
  - uv exits 1 → the tool dir and shim restored byte-for-byte from `.prev`, "install failed … restored", exit 1
  - uv exits 0 but the new stub reports the wrong version → restored, exit 1
  - doctor exits 1 after a good install → install kept, exit 1
  - `--check` → the plan lines, and no uv call
  - a work account (`CLAUDE_CONFIG_DIR` set to a scoped folder) → the `PERSONAL_ONLY` refusal
  - Windows (platform patched), "Check and print" verdict:
    - processes from another session running → the refusal with PIDs
    - only this process and its parent trampoline running → the install goes ahead
  - Windows, "Install" verdict → the recorded sequence; under a detached-child verdict, the parent's "finishing in the background" line, and the child's log printed by the next `--check`

  Write the tests first and show them failing before `upgrade.py` exists.
- **Claude-runs: fix text.** `doctor` on a fixture vault pinning 9.9.9 ends with `→ erudition upgrade`. The SessionStart warning says `run erudition upgrade`. The full suite passes.
- **Claude-runs: code rules.** `test_code_rules` passes, including R1 (every subprocess has a timeout).
- **Claude-runs (personal account, Mac): the real `--check`.**
  1. Install `v8/build` from source (`uv tool install --force <repo path>`). It reports 0.8.0, because `v8/build` carries no bump.
  2. `erudition upgrade --check` against the real vault (pin 0.8.0) prints "would install 0.8.0 (installed 0.8.0, source (…))" and "replacing a source install", and exits 0.
  3. `erudition upgrade --check --to 0.7.4` adds "downgrading".
  4. Restore the PyPI 0.8.0 install by hand (`uv tool install --force erudition-mcp==0.8.0`), then run `erudition doctor`. This is the only real-vault step before 06.
- **Claude-runs:** full suite, ruff, mypy.

**Done when:** the checks pass and the change is on `v8/build`.
