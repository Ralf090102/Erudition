# 03 append_log_line: eval

- [x] Line format for: manual without outcome; with outcome; `auto:git` with id.
- [x] Missing Daily created from the template with the date filled; missing `## Log` inserted; `-` placeholder replaced.
- [x] Line lands at the end of the Log, before `## AI News`.
- [x] Refusals: unknown source, `auto:` without id, empty project/what; file untouched.
- [x] Duplicate `^id` → no write.
- [x] Unresolved project → written + ⚠.
- [x] Two threads appending at once → both lines present, none lost.
- [x] No interface → the tool says it's off.

**Done when** every box passes on the CI matrix.
