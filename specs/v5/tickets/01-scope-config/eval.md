# 01 scope-config: eval

- **Claude-runs:** `pytest tests/test_scope.py tests/test_manifest.py` green (paste). The tests cover:
  - Parsing the example block above, and inheriting defaults vs a per-scope override.
  - `readable` / `writable` truth tables:
    - a notes file is readable and writable;
    - a shared file is readable but not writable;
    - `02-Areas/x.md`, `Memory/user_profile.md`, `Daily/2026-12-07.md` and the vault root are neither;
    - `..` and absolute paths are neither;
    - a backslash path normalises to the same answer.
  - Each validation error in the PRD, each in its own test that asserts the message names the scope.
  - A symlink (POSIX) or junction (Windows) inside `01-Projects/Tuncarp/` pointing at `02-Areas/` makes a path through it neither readable nor writable. On a platform where the link can't be created in CI, skip with a reason.
  - `covers_folder`: `01-Projects` → contains; `01-Projects/Tuncarp/Amblee` → inside; `02-Areas` → outside.
  - `Scope.projects` on a fixture with `01-Projects/Tuncarp/Tuncarp.md`, `Tuncarp/Amblee/Amblee.md` and `Tuncarp/Amblee-Rewrite/Amblee-Rewrite.md` returns those three. A non-project note (`type: resource`) in the folder is excluded.
  - `resolve_scope`: unset → `None`; unknown → `ScopeError` listing known names; empty string → `None`.
  - Host override wins over `config_dir`, and `~` expands.
- **Claude-runs (bite):** make `writable` return `readable`. The shared-file test fails (paste). Revert.
- **Claude-runs:** `ruff` and `mypy` clean. The full `pytest` run stays green, so personal mode is untouched.

**Done when:** all of the above pass.
