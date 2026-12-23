# 08 pins

The version a vault wants moves to a file the work account can write, and no version is taken on that file's word alone (D10, D11).

## Behaviour

1. **The file.** `System/pins.toml` in the vault:

   ```toml
   [erudition]
   version = "0.22.0"
   ```
   Other tables and keys are kept and not read. It is an ordinary vault file: synced at Stop like a note, not an access file.
2. **The pin.** New module `pins.py`; `Vault.pin -> Pin(version, source, problem)`. The machine manifest's `erudition_version` is the **floor**: the pin is the file's version when that is `X.Y.Z` and not below the floor, else the floor, with `problem` saying why the file didn't count. Without the file it is the manifest's, as today. Without both, none.
3. **Its readers:** `doctor`, `upgrade`, the session start (personal and work), `health`, and Home's two. Each takes `Vault.pin`; no other code reads `erudition_version` (a code rule in `tests/test_code_rules.py`).
   - `doctor`'s version line: installed equals the pin → ok; installed above it → ok, "0.23.0 installed, the vault pins 0.22.0"; below → fail as today. A `problem` is a warning on that line.
   - The session start speaks only when the installed version is below the pin.
   - The pin is read after the session start's own pull, not before.
4. **Who published it.** `pins.published(version) -> None | <why not>` asks PyPI: the version is there, it isn't yanked, and for each of its files the integrity API names one publisher: GitHub, this repository, `release.yml`, environment `pypi` (constants in the module). Any other answer, and no answer, is a reason not to. It relies on HTTPS and PyPI's word; the signature itself isn't checked, and the README says so. The request holds the package's name and version and nothing of the user.
5. **`erudition pin <x.y.z>`** (`--check` only says what it would do): refuses a version that isn't `X.Y.Z`, is below the current pin, or that rule 4 turns down; then writes the file under the vault's lock, keeping the rest of it, and commits it as the other writers do. The same version again: "already pinned", exit 0. An account needs write on the path; without it, the usual refusal.
6. **`erudition upgrade`** asks rule 4 before every install from PyPI, `--to` included, and refuses with its reason. What is installed is what was judged: the wheel comes from the address PyPI gave, its SHA-256 is compared with PyPI's, and that file is installed, its dependencies from PyPI alone, whatever index uv's settings or environment name. Who published the dependencies isn't asked (README). A version below the installed one needs `--back` (26) or, until then, `--to` with `--older`.
7. `erudition pin` alone prints the pin, its source, the floor and the installed version.
8. **Turning it on** (the personal account, once; in the README): a shared zone `shared/pins` whose notes are `System/pins.toml`, read and write for the work account, `erudition access approve`; the manifest's `erudition_version` set to the release that first reads the file; pushed. Until then everything works from the manifest.

## Non-goals

Pins of other projects; a pin written by CI (it has no way to the vault); checking the signature.

## Files

**May touch:** `erudition/pins.py` (new), `erudition/vault.py`, `erudition/manifest.py` (docstrings), `erudition/doctor.py`, `erudition/upgrade.py`, `erudition/hook_start.py`, `erudition/hook_account.py`, `erudition/health.py`, `erudition/home.py`, `erudition/cli.py`, `tests/test_pins.py` (new), `tests/test_code_rules.py`, `tests/test_upgrade.py`, `test_doctor*.py`, `test_health.py`, `test_home.py`, `test_hooks*.py`, `test_portable_hooks.py`, `test_doctor_brief.py`, `test_git_sync.py`, `test_syncing.py`.
**Must not touch:** `access.py`, `access_cli.py`, `sessions.py`, `ui.py`, `ui_static/`.

## Depends on

06.
