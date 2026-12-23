# 26 move-and-back

A machine moves from a uv tool install to 09's folders in one upgrade, and can go back to the version before. Rule 1 is amended from 07 before the build.

## Behaviour

1. **The first move.** Any run of `erudition upgrade` by a version that has this moves a uv tool install, also when the version asked for is the one installed: that version is installed again under `versions/` and checked, `current` is written, the launcher takes the place of the uv tool's program as 07 found it, and a line says how to remove what `uv tool` still holds. A failure at any step leaves the uv tool install working and says so.
2. **`erudition upgrade --back`** switches to `state.json`'s `previous`, without the network, after 09's check. Without one, or when its folder is gone: said, exit 1.
3. **Held.** The version gone back from is `held`. The session start and doctor then say "0.23.0 is held back on this machine" in place of asking for it. It ends with a pin newer than the held one, or an `erudition upgrade` run without `--back`.
4. `--back` twice goes forward again: the two versions change places, and the one left is held.
5. Killed at any step and run again, it ends in a working `erudition`: the uv tool's, or the launcher's.

## States

No version before; the version before deleted by hand; a held version that is pinned again; Claude sessions open on Windows during the first move.

## Non-goals

Uninstalling the uv tool; going back more than one version; the page's button (10).

## Files

**May touch:** `erudition/upgrade.py`, `erudition/versions.py`, `erudition/doctor.py`, `erudition/hook_start.py`, `erudition/hook_account.py`, `tests/test_upgrade.py`, `test_versions.py`, `test_doctor*.py`, `test_hooks*.py`, `test_portable_hooks.py`, `.github/workflows/tests.yml` (09's job gets these steps).
**Must not touch:** `ui.py`, `pins.py`, `home.py`, `health.py`, `sessions.py`.

## Depends on

09.
