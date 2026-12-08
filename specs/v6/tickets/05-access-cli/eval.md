# 05 access-cli: eval

- **Claude-runs:** `pytest tests/test_access_cli.py` as subprocesses, green (paste): `migrate` on a copy of Eru's real v5 manifest gives a table whose `decide` answers match v5 on the v5 truth table; `scope add Acme` output validates against `json_schema()`; `access show tuncarp --path Memory/user_profile.md` prints read ✗ with its rule; `approve` from a work `CLAUDE_CONFIG_DIR` refuses; `export professional/tuncarp` includes a `touched_by: [tuncarp]` note outside the zone; `purge tuncarp --dry-run` lists exactly the fixture's tagged lines and changes nothing.
- **Claude-runs (bite):** make `purge --dry-run` write; the unchanged-tree assertion fails (paste). Revert.
- **Claude-runs:** on a copy of the real vault, `access migrate --dry-run` then `access show tuncarp` (paste).
- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
