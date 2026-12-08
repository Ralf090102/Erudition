# 06 repo-guard: eval

- **Claude-runs:** `pytest tests/test_guard.py tests/test_guard_repos.py` green (paste): as `tuncarp`, `git push` in `<root>/Kioku` blocked without a grant, allowed with `shared/kioku:write`; `git -C <root>/JAT commit -m x` blocked; `git push` in `<root>/Tuncarp-Playground` allowed; as personal, all allowed; an unresolvable `cd $X && git push` blocked for `tuncarp` only; existing destructive cases unchanged.
- **Claude-runs (bite):** treat every repo as granted; the Kioku block test fails (paste). Revert.
- **Claude-runs:** `doctor --scope tuncarp` on this Mac prints the identity lines (paste); **User-checks:** they match what the user expects for the work account.
- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
