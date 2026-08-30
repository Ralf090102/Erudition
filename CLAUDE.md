# CLAUDE.md

This file orients a fresh Claude Code session working in this repository.

## What this repo is

Erudition is a from-scratch generalization of a personal MCP server pattern (`eru-mcp`) into a real, installable, documented open-source tool for portable AI-agent memory. Phases 0-5 of the original roadmap are complete, plus a Claude Code hook integration added outside that roadmap — ten MCP tools, an FTS5 search index, a real pytest suite, and full README/WHY.md documentation. Published to PyPI as `erudition-mcp` since 2026-08-10. See `01-Projects/Erudition/Overview.md` in the Eru vault for the authoritative current state.

## Where the real context lives

All planning, roadmap, and decision history for this project live in a private Obsidian vault called Eru, accessible via the `eru` MCP server (already configured for this project — tools are `mcp__eru__read_note`, `list_notes`, `search_notes`, `write_note`). At the start of a session, read:

- `01-Projects/Erudition/Overview.md` — full roadmap, architecture decisions, phased plan
- `01-Projects/Erudition/Competitor-Landscape.md` — research behind the architecture and naming decisions
- `Memory/CURRENT.md` — rolling "where we left off" checkpoint, updated each session

## Naming

This project was originally named "Mnemos," renamed to "Erudition" on 2026-08-01 after a Phase 0 name-availability check found severe collisions on PyPI/GitHub (multiple near-identical `mnemos`-named agent-memory projects, plus the bare PyPI name already taken). Full reasoning in the Overview note above.

**Important:** "Erudition" and the private vault "Eru" are related on purpose — "Eru" is short for "Erudition" — but they are not the same thing. Eru is the private, personal vault this tool currently dogfoods against. Never use "Eru" as the example/demo vault name in this project's public-facing docs (README, etc.) — a stranger reading them has no context to disambiguate the two names. Use a generic example vault name instead.

## Conventions

- Write access to the Eru vault via `mcp__eru__write_note` should follow the vault's own taxonomy and write discipline — see `01-Projects/Erudition/Overview.md` Section 1 for the memory taxonomy this project is built around.
- When making significant progress or decisions in this repo, update `Memory/CURRENT.md` in the Eru vault via the `eru` MCP tools so the next session can resume from context, not from scratch.
