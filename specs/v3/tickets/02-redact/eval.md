# 02 eval

- [ ] Each rule: one positive and one near-miss negative test.
- [ ] Fixtures: every planted fake secret redacted; the expected text after redaction matches a golden file.
- [ ] shas, UUIDs, `^ids`, placeholders untouched.
- [ ] `scan` returns rule names only, never matched text.
- [ ] Idempotent.
- [ ] Calibration spike run against the real local transcripts; result (per-rule counts, false positives fixed) noted under Amendments in `plan.md`.

**Done when** `tests/test_redact.py` passes and the calibration note is written.
