# 03 eval

- [ ] Fixture session: prompts extracted (meta, tool_result, sidechain, system-reminder dropped; slash command kept as `/x args`), title, files, commits, final, timestamps.
- [ ] Heredoc commit message → first line.
- [ ] Malformed line skipped; prompt-less file → None.
- [ ] `project_for`: allowlisted → note name; vault cwd → None; outside root → None; unlisted → None; case-insensitive on win/mac.
- [ ] `record_for_llm` respects the per-prompt and total limits.
- [ ] Spike: `parse` runs over every real transcript on this machine without an exception and in < 30 s total; result noted under Amendments.

**Done when** the tests pass and the spike is noted.
