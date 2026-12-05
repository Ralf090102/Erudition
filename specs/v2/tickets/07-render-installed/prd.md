# 07 Render Installed.md

## Behaviour
At SessionStart, writes `render.installed` (Eru: `System/Installed.md`): header with host and render time, then sections:

- **Skills:** each folder in `~/.claude/skills/`: name, description (from `SKILL.md` frontmatter), `vault` if it links into the vault's skills dir else `public`; a broken link is listed as broken.
- **MCP servers:** user scope from `~/.claude.json`: name and command + args. Never `env` or headers.
- **Plugins:** from `~/.claude/plugins/installed_plugins.json`.
- **Hooks:** event → command, from `~/.claude/settings.json` and the vault's `.claude/settings.json`.
- **CLIs:** each `[checks.commands]` entry: found/missing and `--version` first line (2 s timeout each).

A missing or unreadable source → that section says "none found". Honors `--home`-style HOME overrides used by doctor tests.

## Non-goals
Installing or fixing anything (bootstrap/doctor own that); per-project `.mcp.json`.

## Files
May touch: `erudition/render.py` (or new `erudition/installed.py`), `erudition/hooks.py`, new `tests/test_render_installed.py`.
Must not touch: anything under `~/.claude`.

## Decisions made while building
- New module `erudition/installed.py`; `render.py` stays the vault-model renderer.
- Tables, one per section; "none found" for an empty or unreadable source.
- Remote (http/sse) MCP servers show type + URL with userinfo, query and fragment stripped, since tokens hide there.
- CLI `--version` probes run in parallel and write to a temp file, not a pipe: a killed Windows `.cmd` shim leaves its child holding a pipe open.
