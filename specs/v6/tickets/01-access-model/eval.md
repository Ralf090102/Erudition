# 01 access-model: eval

- **Claude-runs:** `pytest tests/test_access.py tests/test_manifest.py` green (paste). Covers:
  - Parsing plan.md's example block; `json_schema()` validates it and rejects each invalid example below.
  - `decide` truth table for accounts `personal` and `tuncarp`: professional note r/w/log ✓; `shared/reference` file read ✓ write ✗; `02-Areas/x.md`, `Memory/user_profile.md`, a Daily path ✗ for tuncarp, ✓ for personal; `..`, absolute and backslash paths normalised; a deny entry beats a write grant; a `shared/kioku` zone with a write grant allows write.
  - Each validation error in the PRD, one test each, message names the entry.
  - **v5 parity:** every case in `tests/test_scope.py`'s readable/writable tables gives the same answer through `decide` on the v5 manifest shape (parametrised over the existing table, not copied).
  - `canonical()` is byte-identical for two manifests differing only in key order and path spelling (`a/b/` vs `a\b`).
  - Junction or symlink from a professional folder into `02-Areas` → read ✗ (skip with reason where links can't be made).
- **Claude-runs (bite):** make `decide` check grants before deny; the deny test fails (paste). Revert.
- **Claude-runs:** ruff, mypy clean; full `pytest` green (personal mode untouched).

**Done when:** all of the above pass.
