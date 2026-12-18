# 04 provenance: eval

- **Claude-runs:** `pytest tests/test_provenance.py tests/test_logline.py tests/test_lint.py` green (paste): stamp added by each write tool on a `shared/kestrel` note; no stamp on a `professional/tundra` note; union not duplicated; personal write leaves bytes unchanged; tagged Log source round-trips through parse and format; a tundra Log line for Amber is tagged; lint flags `touched_by: [nobody]` and `(manual, nobody)`, and raises no L5 on `(manual, tundra)`; `append_log_line(source="manual, acme")` refused; a tagged draft approved through `resolve_pending` keeps `, tundra`; a note in a second granted professional zone is stamped.
- **Claude-runs (bite):** skip the stamp in `str_replace_in_note` → its test fails (paste). Revert.
- **Claude-runs:** personal snapshot byte-identical to 03's.
- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
