# 11 read-only-deny: eval

- **Claude-runs:** `pytest tests/test_denyrules.py` green; the new tests fail on 0.7.1 (paste): read-only grant → `Edit` rule and no `Read` rule; read+write grant → no rule; a 0.7.1 record with the same lock gains the `Edit` rule on refresh, and a second refresh changes nothing.
- **Claude-runs:** full suite, ruff, mypy.
- **User-checks:** after installing 0.7.2, `erudition doctor --scope tuncarp` shows the deny rules matching (rerun `bootstrap --scope tuncarp` if not).

**Done when:** merged and in 0.7.2.
