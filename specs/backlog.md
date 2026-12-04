# Backlog

- `erudition doctor --json`: machine-readable output. Deferred from v1: nothing consumes it yet.
- Automatic install of third-party skills from the manifest. Deferred from v1: `doctor` lists missing ones with their install command; installing other people's code unattended needs its own review.
- Obsidian install/verification in `bootstrap`. Deferred from v1: done twice per machine lifetime, by hand.
- Migrate Orion's per-project hooks to the portable `erudition hook …` commands. Deferred from v1: Orion keeps working (env vars still win), and it's a separate repo.
- Generator/lint version (Eru v2 Phase 5): `CURRENT.md`/`Dashboard.md` render, lint CLI, `save_memory` checks, `append_log_line` + redaction. Planned as v2.
