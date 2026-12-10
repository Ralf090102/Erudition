# 04 upgrade-command

**Goal:** `erudition upgrade` installs the version the vault pins, keeps the previous install when it fails, and shows both doctors from the new binary. It runs only when the user runs it.

## Behaviour

- **Command:** `erudition upgrade [--check] [--to <version>] [--vault <path>]`. It joins `PERSONAL_ONLY` in `cli.py`, so a work account gets the existing refusal. It is registered in `cli.main` like the other subcommands, and added to the `_utf8_output()` tuple.
- **Target:** `--to <version>` if given, else the manifest's `erudition_version`. The vault is resolved as `doctor` resolves it. `--to` must match `X.Y.Z`.
- **Current install:**
  - The version is the running `erudition.__version__`.
  - The source comes from `<uv tool dir>/erudition-mcp/uv-receipt.toml`, parsed in the format 03 recorded for each install kind (not assumed). It is `pypi` when the requirement is a PyPI name with or without a specifier, or `source (<path or git URL>)` otherwise.
  - With no receipt (a pip install, a dev venv, `uv run`), refuse: `❌ upgrade: this erudition is not a uv tool install (<sys.executable>); install it with: uv tool install erudition-mcp==<x>`.
- **Refusals**, each one line with exit 1, and nothing installed:
  - no target: `❌ upgrade: the vault pins no erudition_version; pass --to <version>`
  - `uv` not on `PATH`: `❌ upgrade: uv not found; install it from https://docs.astral.sh/uv/`
  - target not on PyPI (JSON API 404): `❌ upgrade: erudition-mcp <x> is not on PyPI (yet?)`
  - PyPI unreachable: `❌ upgrade: PyPI unreachable (<reason>)`
  - Windows under 03's "Check and print" verdict, when other `erudition` processes are running: `❌ upgrade: <n> erudition processes are running (<pids>); close every Claude session, then run in a plain terminal: erudition upgrade`.
    - Processes are found with 03's E3 method.
    - This process and its parent chain (uv's trampoline and its `python.exe`) are excluded.
    - Run from inside a Claude session, `upgrade` always refuses under this verdict, because that session's MCP server is running. The README says so (05).
- **Up to date:** if the target equals the installed version and the source is PyPI, print `✅ upgrade: <x> installed (pypi), matches the pin` and exit 0. `--check` behaves the same.
- **`--check`:** print what would happen, and exit 0 when an install would go ahead or 1 when a refusal applies. The lines are:
  - `↷ upgrade: would install <x> (installed <y>, <source>)`
  - `downgrading` or `replacing a source install`, when either applies
  - `running erudition processes: <n>`, on Windows
- **Install:**
  - Print `↷ upgrade: installing <x> (was <y>, <source>)`. If the install replaces a source install or downgrades, say so on that line.
  - **Rollback copy, every OS:** before installing, move or copy `<uv tool dir>/erudition-mcp` aside to `erudition-mcp.prev`.
    - On Windows, use whichever of rename or copy 03 showed works with loaded files.
    - Copy the bin shim too.
    - Restoring puts both back, so no network is needed and a source install comes back as it was.
    - A `.prev` left from an earlier run is replaced.
    - After a good install, delete `.prev`. On Windows, a delete that fails because the old files are still loaded is left for the next run, and says so.
  - **Install:** on macOS and Linux, run `uv tool install --force erudition-mcp==<x>`. On Windows, follow 03's verdict exactly.
  - **Check:** the new binary is `<uv tool dir --bin>/erudition` (`erudition.exe` on Windows), never a `PATH` lookup, which may find a pip or dev copy.
  - **Failure:** if the install exits non-zero, or the new binary's `--version` doesn't print `<x>`, restore the copy. Print `❌ upgrade: install failed (<last stderr line>); restored <y>` and exit 1. If the restore also fails, print both errors and the README's manual repair line.
  - **Detached child:** if 03's Install verdict needs a child that waits for this process to exit, the parent prints `↷ upgrade: finishing in the background; open a new terminal and run erudition doctor` and exits 0. The child writes its result, including any restore, to `<uv tool dir>/erudition-mcp-upgrade.log`, and the next `upgrade` or `--check` prints that file's last result once.
  - Every subprocess has a timeout (`test_code_rules` R1): 600 s for the install, 120 s for each doctor.
- **After a good install:** run the new binary (`<uv tool dir --bin>/erudition`) as subprocesses:
  - `erudition doctor`
  - `erudition doctor --scope <id>` for each non-personal account whose config folder exists on this host (`access.account_config_dir`)

  Print their output under `── doctor ──` and `── doctor --scope <id> ──` headings. If any doctor fails, exit 1; the install stays (spec-time choice). Otherwise print `✅ upgrade: <x> installed` and exit 0.
- **Never writes the pin**, the manifest or the lock.
- **Fix text** (Q12):
  - In `doctor.check_version`, the mismatch fix becomes `erudition upgrade`.
  - `hooks._upgrade_hint` returns `run erudition upgrade`. On Windows under "Check and print", it returns `close all Claude sessions, then run erudition upgrade`.
  - The README keeps the raw `uv` line as the fallback (05).
  - Update the tests that assert the old text: `tests/test_doctor.py:174` and `tests/test_portable_hooks.py:84,97`. The doctor golden files hold only `✅ version: <version>` and don't change.
- **Comments** follow the repo rule: only `# platform:` comments, so for example the Windows lock behaviour is a `# platform:` line.

## Non-goals

- Writing the pin; installing from a hook or from doctor; a work-account path.
- Concurrent `upgrade` runs: `uv` locks its tool directory.

## Files

**May touch:** `erudition/upgrade.py` (new), `erudition/cli.py`, `erudition/doctor.py` (`check_version`'s fix text only), `erudition/hooks.py` (`_upgrade_hint` only), `tests/test_upgrade.py` (new), `tests/test_doctor.py`, `tests/test_portable_hooks.py`, `tests/test_canary*.py` and `tests/test_bug_sweep*.py` only where they enumerate `PERSONAL_ONLY` commands.
**Must not touch:** `.github/workflows/`, `scripts/`, `erudition/bootstrap.py`, `erudition/access*.py`, `erudition/manifest.py`.

**Depends on:** 03 (the Windows verdict and the receipt format).
