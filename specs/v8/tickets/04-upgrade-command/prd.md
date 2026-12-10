# 04 upgrade-command

**Goal:** `erudition upgrade` installs the version the vault pins, keeps the previous install when it fails, and shows both doctors from the new binary. It runs only when the user runs it.

## Behaviour

- **Command:** `erudition upgrade [--check] [--to <version>] [--vault <path>]`. It joins `PERSONAL_ONLY` in `cli.py`, so a work account gets the existing refusal. It is registered in `cli.main` like the other subcommands, and added to the `_utf8_output()` tuple.
- **Target:** `--to <version>` if given, else the manifest's `erudition_version`. The vault is resolved as `doctor` resolves it. `--to` must match `X.Y.Z`.
- **Current install:**
  - The version is the running `erudition.__version__`.
  - The source comes from `<uv tool dir>/erudition-mcp/uv-receipt.toml`, in the formats `spike.md` E3b recorded: `requirements = [{ name = "erudition-mcp", specifier = "==X" }]` for PyPI, `directory = "<path>"` (plus `editable = true`) or a git source otherwise.
  - The receipt can be stale: a `uv pip install` into the tool venv leaves it unchanged, which is how the Windows machine ended up with a receipt saying `==0.7.3` over a source install. When the installed dist-info's `direct_url.json` exists, it wins over the receipt and the source is `source (<its url>)`.
  - The source is `pypi`, or `source (<path or git URL>)`.
  - With no receipt (a pip install, a dev venv, `uv run`), refuse: `❌ upgrade: this erudition is not a uv tool install (<sys.executable>); install it with: uv tool install erudition-mcp==<x>`.
- **Refusals**, each one line with exit 1, and nothing installed:
  - no target: `❌ upgrade: the vault pins no erudition_version; pass --to <version>`
  - `uv` not on `PATH`: `❌ upgrade: uv not found; install it from https://docs.astral.sh/uv/`
  - target not on PyPI (JSON API 404): `❌ upgrade: erudition-mcp <x> is not on PyPI (yet?)`
  - PyPI unreachable: `❌ upgrade: PyPI unreachable (<reason>)`
  - Windows under 03's "Check and print" verdict, when other `erudition` processes are running: `❌ upgrade: <n> erudition processes are running (<pids>); close every Claude session, then run in a plain terminal: uv tool install --force erudition-mcp==<x>` (spike: the raw `uv` line, because `erudition upgrade` itself holds the shim).
    - Processes are found with `spike.md`'s E3 method:
      - walk `CreateToolhelp32Snapshot` and read each full image path with `QueryFullProcessImageNameW`
      - count `<uv tool dir --bin>\erudition.exe`, and `python.exe`/`pythonw.exe` under `<uv tool dir>\erudition-mcp\Scripts\`
      - never count the base CPython image
    - This process and its parent chain (uv's trampoline and its `python.exe`) are excluded.
    - Run from inside a Claude session, `upgrade` always refuses under this verdict, because that session's MCP server is running. The README says so (05).
- **Up to date:** if the target equals the installed version and the source is PyPI, print `✅ upgrade: <x> installed (pypi), matches the pin` and exit 0. `--check` behaves the same.
- **`--check`:** print what would happen, and exit 0 when an install would go ahead or 1 when a refusal applies. The lines are:
  - `↷ upgrade: would install <x> (installed <y>, <source>)`
  - `downgrading` or `replacing a source install`, when either applies
  - `running erudition processes: <n>`, on Windows
- **Install:**
  - Print `↷ upgrade: installing <x> (was <y>, <source>)`. If the install replaces a source install or downgrades, say so on that line.
  - **Rollback copy, every OS:** before installing, rename `<uv tool dir>/erudition-mcp` to `<uv tool dir>/../erudition-mcp.prev`.
    - It goes outside the tools folder so `uv tool list` doesn't warn about it.
    - The spike showed the rename works on Windows with servers running.
    - On macOS and Linux, also copy the bin shim aside. On Windows, leave the shim alone: it is held while any `erudition` runs, and it is byte-identical across versions (spike E2).
    - Restoring renames `.prev` back after deleting any new folder, so no network is needed and a source install comes back as it was.
    - A `.prev` left from an earlier run is deleted first. If that fails on Windows because its files are still loaded, refuse with `❌ upgrade: <path> is still in use by an old session; close it and rerun`.
    - After a good install, delete `.prev`.
  - **Install, macOS and Linux:** in-process, `uv tool install --force erudition-mcp==<x>` (spike E5: running servers keep their open files).
  - **Install, Windows:** only when no other `erudition` process runs. Even then the install cannot run in-process, because this `upgrade` holds the shim (spike E4), so it runs in a detached child:
    1. The child is the base interpreter (the venv's `pyvenv.cfg` `home`, run with `-I`) with `launch.py`'s creation flags.
    2. It waits until every pid in `upgrade`'s parent chain has exited, polling for at most 60 s, then gives up and restores nothing because nothing was touched.
    3. It renames the folder aside, installs, and checks the install as below.
    4. It restores the old folder on failure.
  - **Check (every OS):** the install is good only if uv exits 0, `<uv tool dir>/erudition-mcp/uv-receipt.toml` exists, and the tool venv's site-packages holds `erudition_mcp-<x>.dist-info`. It never runs the new binary's `--version`, because 0.8.0 and earlier have no such flag: an unknown argument starts the MCP server (spike).
  - **Failure:** if the check fails, delete the new folder and rename `.prev` back. Print `❌ upgrade: install failed (<last stderr line>); restored <y>` and exit 1. If the restore also fails, print both errors and the README's manual repair line.
  - **Detached child output (Windows):** the parent prints `↷ upgrade: finishing in the background; start no erudition or Claude session for a minute, then run erudition upgrade --check for the result` and exits 0. The child writes its result, including any restore, to `<uv tool dir>/../erudition-mcp-upgrade.log`. The next `upgrade` or `--check` prints that file's last result once, then renames it to `.seen`. On Windows the doctors don't run from `upgrade`.
  - Every subprocess has a timeout (`test_code_rules` R1): 600 s for the install, 120 s for each doctor.
- **After a good in-process install (macOS, Linux):** run the new binary (`<uv tool dir --bin>/erudition`) as subprocesses:
  - `erudition doctor`
  - `erudition doctor --scope <id>` for each non-personal account whose config folder exists on this host (`access.account_config_dir`)

  Print their output under `── doctor ──` and `── doctor --scope <id> ──` headings. If any doctor fails, exit 1; the install stays (spec-time choice). Otherwise print `✅ upgrade: <x> installed` and exit 0.
- **Never writes the pin**, the manifest or the lock.
- **Fix text** (Q12):
  - In `doctor.check_version`, the mismatch fix becomes `erudition upgrade`.
  - `hooks._upgrade_hint` returns `run erudition upgrade` on macOS and Linux.
  - On Windows, both the hint and doctor's fix keep today's raw line (`close all Claude sessions, then run uv tool install --force erudition-mcp==<x>`). The hint is shown inside a Claude session, where `upgrade` always refuses (spike). So `tests/test_portable_hooks.py:97` doesn't change.
- **`erudition --version`** (spike: the flag doesn't exist, and the argument falls through to the MCP server, which hangs on an open stdin): the CLI entry point prints `erudition <__version__>` and exits 0 for `--version` and `-V`, before the server fallback. Future versions can then be asked; `upgrade` still checks the install by dist-info.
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
