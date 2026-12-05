# 03 append_log_line: eval

- [ ] Line format for: manual without outcome; with outcome; `auto:git` with id.
- [ ] Missing Daily created from the template with the date filled; missing `## Log` inserted; `-` placeholder replaced.
- [ ] Line lands at the end of the Log, before `## AI News`.
- [ ] Refusals: unknown source, `auto:` without id, empty project/what; file untouched.
- [ ] Duplicate `^id` → no write.
- [ ] Unresolved project → written + ⚠.
- [ ] Two threads appending at once → both lines present, none lost.
- [ ] No interface → the tool says it's off.

**Done when** every box passes on the CI matrix.
