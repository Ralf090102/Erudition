# 04 upgrade-command

**Goal:** `erudition upgrade` installs the version the vault pins, keeps the previous install when it fails, and shows both doctors from the new binary. It runs only when the user runs it.

## Behaviour

- **Command:** `erudition upgrade [--check] [--to <version>] [--vault <path>]`. It joins `PERSONAL_ONLY` in `cli.py`, so a work account gets the existing refusal. It is registered in `cli.main` like the other subcommands, and added to the `_utf8_output()` tuple.
- **Target:** `--to <version>` if given, else the manifest's `erudition_version`. The vault is resolved as `doctor` resolves it. `--to` must match `X.Y.Z`.
- **Current install:** the running `erudition.__version__`, and its source read from the tool's `uv-receipt.toml` under `uv tool dir`. The receipt format is taken from 03's recorded receipts, not assumed. The source is `pypi`, or `source (<path or git URL>)`.
- **Refusals**, each one line with exit 1, and nothing installed:
  - no target: `❌ upgrade: the vault pins no erudition_version; pass --to <version>`
  - `uv` not on `PATH`: `❌ upgrade: uv not found; install it from https://docs.astral.sh/uv/`
  - target not on PyPI (JSON API 404): `❌ upgrade: erudition-mcp <x> is not on PyPI (yet?)`
  - PyPI unreachable: `❌ upgrade: PyPI unreachable (<reason>)`
  - Windows, when 03's verdict is "Check and print" and `erudition` processes other than this one are running: `❌ upgrade: <n> erudition processes are running (<pids>); close every Claude session, then run in a plain terminal: uv tool install --force erudition-mcp==<x>`
- **Up to date:** if the target equals the installed version and the source is PyPI, print `✅ upgrade: <x> installed (pypi), matches the pin` and exit 0.
- **`--check`:** print what would happen, and exit 0 when an install would go ahead or 1 when a refusal applies. The lines are:
  - `↷ upgrade: would install <x> (installed <y>, <source>)`
  - `downgrading` or `replacing a source install`, when either applies
  - `running erudition processes: <n>`, on Windows
- **Install:**
  - Print `↷ upgrade: installing <x> (was <y>, <source>)`. If the install replaces a source install or downgrades, say so on that line.
  - On macOS and Linux, run `uv tool install --force erudition-mcp==<x>`.
  - On Windows, follow 03's verdict exactly.
  - Before installing, keep what's needed to roll back: the previous version and source, or the renamed folder from 03's sequence.
  - If the install exits non-zero, or the new `erudition --version` doesn't print `<x>`, restore the previous install. Then print `❌ upgrade: install failed (<last stderr line>); restored <y>` and exit 1.
  - If the restore also fails, print both errors and the README's manual repair line.
- **After a good install:** run the new binary, located on `PATH` after the install, as subprocesses:
  - `erudition doctor`
  - `erudition doctor --scope <id>` for each non-personal account whose config folder exists on this host (`access.account_config_dir`)

  Print their output under `── doctor ──` and `── doctor --scope <id> ──` headings. If any doctor fails, exit 1; the install stays (spec-time choice). Otherwise print `✅ upgrade: <x> installed` and exit 0.
- **Never writes the pin**, the manifest or the lock.
- **Fix text** (Q12):
  - In `doctor.check_version`, the mismatch fix becomes `erudition upgrade`.
  - `hooks._upgrade_hint` returns `run erudition upgrade`. On Windows under "Check and print", it returns `close all Claude sessions, then run erudition upgrade`.
  - The README keeps the raw `uv` line as the fallback (05).
  - Update the doctor golden files and the tests that assert the old text (`tests/test_doctor.py`, `tests/test_portable_hooks.py`).
- **Comments** follow the repo rule: only `# platform:` comments, so for example the Windows lock behaviour is a `# platform:` line.

## Non-goals

- Writing the pin; installing from a hook or from doctor; a work-account path.
- Concurrent `upgrade` runs: `uv` locks its tool directory.

## Files

**May touch:** `erudition/upgrade.py` (new), `erudition/cli.py`, `erudition/doctor.py` (`check_version`'s fix text only), `erudition/hooks.py` (`_upgrade_hint` only), `tests/test_upgrade.py` (new), `tests/test_doctor.py`, `tests/test_portable_hooks.py`, `tests/fixtures/doctor_golden/`, `tests/test_canary*.py` and `tests/test_bug_sweep*.py` only where they enumerate `PERSONAL_ONLY` commands.
**Must not touch:** `.github/workflows/`, `scripts/`, `erudition/bootstrap.py`, `erudition/access*.py`, `erudition/manifest.py`.

**Depends on:** 03 (the Windows verdict and the receipt format).
