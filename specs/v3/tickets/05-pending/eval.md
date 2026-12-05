# 05 eval

- [ ] add to a Daily without Log → Log + pending sections created in order; with an existing pending line of the same id → replaced; id already in Log → duplicate.
- [ ] list across 3 Dailies, newest first; overflow message past 50.
- [ ] approve (with and without edit, with a project change) moves to the end of `## Log`; discard removes and records `discarded`; empty section removed; unknown id reported.
- [ ] CRLF preserved; `_find_heading("Log")` does not match `Log (pending)`.
- [ ] MCP tools return the same text the CLI prints; existing `append_log_line` tests pass unchanged.

**Done when** the tests pass.
