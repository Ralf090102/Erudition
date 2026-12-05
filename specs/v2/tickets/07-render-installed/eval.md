# 07 Render Installed.md: eval

- [x] Fixture home with each source → expected sections.
- [x] An MCP server with `env` secrets → none of the values appear in the output (also `headers`, and a token in a URL's userinfo/query/fragment).
- [x] Missing/corrupt JSON → "none found", no crash.
- [x] Vault-linked vs public vs broken skill.
- [x] A hanging `--version` is cut at 2 s (a `.cmd` shim on Windows, whose grandchild outlives the kill).
- [x] Rendered at SessionStart only; a render failure is a ⚠️ line, CURRENT.md still injected.

Live on Eru: 0.43 s, the five `[checks.commands]` probed in parallel.

**Done when** every box passes on the CI matrix.
