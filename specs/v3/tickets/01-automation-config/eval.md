# 01 eval

- [ ] No `[automation]` → `enabled` False, empty projects, defaults for summarizer/transcripts_dir/backfill_days/quiet_minutes.
- [ ] Full table parses; `project_for("job-application-tracker")` → "JAT" on win/mac semantics, None for an unlisted folder.
- [ ] Each wrong type raises `ManifestError` naming the key.
- [ ] Host `transcripts_dir` overrides the table's; `~` expands.
- [ ] Existing manifest tests still pass.

**Done when** all checks pass in `tests/test_manifest.py`.
