# 11 Eru cutover

## Behaviour
In the Eru vault (Obsidian closed):
- Write `System/note-interface.toml` from `System/Note-Interface.md`; `machines.toml` gets `[notes] interface = …` and `erudition_version = "0.4.0"`.
- Untrack and ignore `CURRENT.md`, `Memory/CURRENT.md`, `Dashboard.md`, `System/Installed.md`; delete `Memory/CURRENT.md` and the Dataview `Dashboard.md`; `session_start_note = "CURRENT.md"` (user config via bootstrap, or the manifest default); add the new paths to `[checks] untracked`.
- `repo:` in `Orion.md` and `Proteus.md` → `Orion`, `Proteus`.
- Upgrade on this machine (closing sessions per ticket 09), `bootstrap`, `doctor`.

Done early (2026-12-05): `System/note-interface.toml` is written (inert until the `[notes]` key) and already exempts the pre-v2 Dailies `Daily/2026-07/`–`2026-11/` (Eru Roadmap decision, council 10). Duplicate basenames renamed and the Orion/Proteus compaction tests deleted. Cutover still checks the file against `Note-Interface.md`.

## Non-goals
Skill rewrites (Phase 6); taxonomy narrowing and `MEMORY.md` pointer (Phase 8); fixing vault-wide lint (Phase 7).

## Files
May touch: Eru vault only.
