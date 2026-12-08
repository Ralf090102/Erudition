# 01 access-model: eval

- **Claude-runs:** `pytest tests/test_access.py tests/test_manifest.py` green (paste). Covers:
  - plan.md's example block parses; `json_schema()` accepts it and rejects each invalid example in the PRD (use `jsonschema` only if already a test dependency, else hand-check required keys).
  - `decide` for `personal` and `tuncarp`: professional note r/w/log ✓; `shared/reference` read ✓ write ✗; `02-Areas/x.md`, `Memory/user_profile.md`, a Daily ✗ for tuncarp, ✓ for personal; `..`, absolute, backslash paths normalised; deny beats a write grant; a granted `shared/kioku` note writable.
  - `repo_zone`: `git@github.com:Tuncarp/Amblee.git` → professional/tuncarp; `https://github.com/Ralf090102/JAT` → personal; `git@github-personal:Ralf090102/JAT.git` → personal; Kioku listed in `shared/kioku.repos` with a `Ralf090102` remote → shared/kioku; no remote inside `projects_root` → personal, outside → None; `github.com/someone/lib` → None; `github.com/tuncarpentry/x` → not professional/tuncarp; folder-name claim beats remote claim.
  - `normalise_remote` on the four URL forms gives the same owner and repo; alias resolution stubbed (`ssh -G` output fixture).
  - `decide_log`: a granted project → ✓; an ungranted personal project, a missing name and a name shared by a scope note and a personal note all return the same refusal text.
  - hard deny: a manifest granting tuncarp `write` on a `shared/x` zone is rejected if it covers `System/access.lock`; `decide(tuncarp, ".erudition/search.db", read)` ✗ whatever the grants.
  - Each validation error, one test each, message names the entry.
  - **v5 parity:** every case in `tests/test_scope.py`'s readable/writable table (lifted to a module-level list), gives the same answer through `decide` on the v5 shape; a v5 per-scope `shared` override raises with its name.
  - `canonical()` identical for two manifests differing only in key order, path spelling and remote URL form.
  - Junction or symlink from a professional folder into `02-Areas` → read ✗ (skip with reason where links can't be made).
- **Claude-runs (bite):** check grants before deny → the deny test fails (paste). Revert.
- **Claude-runs:** ruff, mypy clean; full `pytest` green.

**Done when:** all pass.
