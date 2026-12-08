# 04 provenance: eval

- **Claude-runs:** `pytest tests/test_provenance.py tests/test_logline.py tests/test_lint.py` green (paste): stamp added on create and on each edit tool; union not duplicated; personal write leaves bytes unchanged; Log tag round-trips through `logline` parse and format; lint flags `touched_by: [nobody]`.
- **Claude-runs (bite):** skip the stamp in `str_replace_in_note`; its test fails (paste). Revert.
- **Claude-runs:** personal snapshot byte-identical to 03's.
- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
