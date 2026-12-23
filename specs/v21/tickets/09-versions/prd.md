# 09 versions

Each version in a folder of its own, one small launcher, and a way back (the user's decision of 2026-12-21). Rules 2 to 5 and 8 are amended from 07 before the build.

## Behaviour

1. **Where.** `~/.local/share/erudition/` on macOS and Linux, `%LOCALAPPDATA%\erudition\` on Windows: `versions/<x.y.z>/`, `current` (one line, the version), `state.json` (what the last run did). `ERUDITION_HOME` moves it, for tests.
2. **The launcher** is the `erudition` on the PATH. It reads `current` and runs that version's `erudition` with the same arguments, input, output and exit code. It is installed once and changes only when its own form does. A `current` that is missing, empty or names no whole version: the newest whole one, with a line on stderr. It adds at most 40 ms on the Mac and 80 ms on Windows.
3. **`erudition upgrade`**: the target as in 08 → who published it → installed into `versions/.<x>-<random>` and renamed when whole → **checked** → `current` replaced by rename → the page's server stopped and started (01).
4. **The check**, with the new version's own program: `--version` says it; its MCP server answers `initialize` and lists its tools; `doctor --json` for each account here fails nothing that the old version's didn't, the version line aside. At most 120 s. A check that fails leaves `current` as it was, deletes the new folder and says which check it was, exit 1.
5. **Nothing has to be closed.** Running sessions keep their version until they end; the next one gets the new. This holds on Windows too, where `upgrade` no longer refuses because of running copies.
6. **`erudition upgrade --back`** switches to the version that was in use before, without the network, after the same check. It is remembered in `state.json` as held: the session start and the page then say "0.23.0 is held back on this machine" once in place of asking for it, until a pin newer than the one held, or `erudition upgrade` run by a person.
7. **Kept:** the current version and the two before it. Older ones are deleted at the end of an upgrade; one that can't be, because something still runs from it, stays and goes the next time.
8. **The first move** from a uv tool install happens in the first `erudition upgrade` of a version that has this, as 07 found it: the present version is installed again under `versions/`, the launcher takes the place of the uv tool's program, and what `uv tool` holds is left to a line that says how to remove it. A failure at any step leaves the uv tool install working.
9. A source install, an editable one or `uvx` stays outside all this and is told so, as today.
10. Killed at any step and run again, it ends in a whole old or a whole new version; two runs at once: the second waits 10 s, then says one is running.

## Non-goals

Installing from a hook or without a person; other packages; a GUI installer; Linux beyond CI.

## Files

**May touch:** `erudition/upgrade.py`, `erudition/versions.py` (new), `erudition/launcher/` (new, if 07 says so), `erudition/doctor.py` (install lines), `erudition/bootstrap.py` (only if the program's path is written anywhere), `erudition/hook_start.py`, `pyproject.toml`, `tests/test_upgrade.py`, `tests/test_versions.py` (new), `tests/test_doctor*.py`, `scripts/release_check.py` (the wheel's smoke), `.github/workflows/tests.yml` (one job that upgrades between two built wheels on each system).
**Must not touch:** `ui.py`, `sessions.py`, `pins.py`.

## Depends on

07, 08.
