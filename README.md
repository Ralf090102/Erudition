# Erudition

Portable memory architecture for AI agents.

Claude Code's built-in memory is local-only and opaque. Erudition is an MCP server that gives an agent structured, typed, git-portable, human-readable memory — living in a folder of plain markdown files with frontmatter, organized around a taxonomy (`user` / `feedback` / `project` / `reference`) instead of a junk drawer. The vault is the source of truth: no database underneath, human-editable in any markdown-compatible notes app, portable across devices via git.

## Status

Phase 1 (Config & Portability) in progress. The MCP server exists and runs against any vault via `ERUDITION_VAULT_PATH` (or `erudition.toml` — see `erudition.example.toml`) instead of a hardcoded path, with a configurable memory-type taxonomy and an optional git-commit-on-write. Not yet packaged for distribution — clone the repo and `pip install -e .` to try it; PyPI publishing is Phase 2.

## License

MIT — see [LICENSE](./LICENSE).
