# 06 comment-pass: eval

- **Claude-runs:** R5 passes; comment count before and after reported.
- **Claude-runs (bites):** on a scratch copy, add `# TODO fix later` to any module; R5 fails with its message (paste). Revert.
- **Claude-runs:** the MCP tool list is identical before and after: dump `(name, description, inputSchema)` for every tool from the server and diff (paste an empty diff).
- **Claude-runs:** full `pytest`, `ruff`, `mypy` green.

**Done when:** R5 passes and the tool-schema diff is empty.
