# 04 upgrade-command: eval

- **Claude-runs: the paths.** `tests/test_upgrade.py` uses a fake `uv` on `PATH` (a script that records its argv and writes a receipt and an `erudition` stub reporting a chosen version), a stubbed PyPI lookup, a fixture vault with a pin, and an injected process lister. One test per case, each asserting the exact lines and exit code:
  - up to date → ✅, uv never called
  - pin 0.9.1, installed 0.9.0 → uv called with `erudition-mcp==0.9.1`, both doctors run from the new stub, exit 0
  - a source receipt at the same version → "replacing a source install", uv called
  - `--to 0.8.0` → "downgrading"
  - no pin and no `--to`; uv missing; PyPI 404; PyPI unreachable → each refusal, uv never called
  - uv exits 1 → the previous version restored, "install failed … restored", exit 1
  - uv exits 0 but the new binary reports the wrong version → restored, exit 1
  - doctor exits 1 after a good install → install kept, exit 1
  - `--check` → the plan lines and no uv call
  - a work account (`CLAUDE_CONFIG_DIR` set to a scoped folder) → the `PERSONAL_ONLY` refusal
  - Windows path (platform patched) under 03's verdict: "Install" → the recorded sequence; "Check and print" → with other processes running, the refusal with PIDs and the command; with none, the install.

  Write the tests first and show them failing before `upgrade.py` exists.
- **Claude-runs: fix text.** `doctor` on a fixture vault pinning 9.9.9 ends with `→ erudition upgrade`. The SessionStart warning says `run erudition upgrade`. The golden files are updated, and the full suite passes.
- **Claude-runs (personal account, Mac): the real `--check`.** Install `v8/build` from source (`uv tool install --force <repo path>`), then run `erudition upgrade --check` against the real vault (pin 0.8.0). It prints "would install 0.8.0 (installed 0.9.0, source (…))", downgrading and replacing a source install, and exits 0. Then restore the PyPI 0.8.0 install by hand. This is the only real-vault step before 06.
- **Claude-runs:** full suite, ruff, mypy, `test_code_rules`.

**Done when:** the checks pass and the change is on `v8/build`.
