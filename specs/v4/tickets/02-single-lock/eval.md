# 02 single-lock: eval

- **Claude-runs:** the three new interleaving tests fail on the pre-change code (paste the failure) and pass after.
- **Claude-runs:** `rg -n "\blogline\._lock\b|from erudition.logline import _lock" erudition` returns nothing.
- **Claude-runs:** a held lock makes each of the three writers return the exact timeout string and leaves the note unchanged (test, with the timeout patched short).
- **Claude-runs:** full `pytest`, `ruff check erudition tests`, `mypy erudition` green.

**Done when:** no Erudition note writer writes outside `vault_lock`.
