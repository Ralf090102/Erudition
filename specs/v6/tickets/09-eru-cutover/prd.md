# 09 eru-cutover

**Goal:** Eru runs on the v6 tables on both machines with the same effective access the work account has today, plus nothing else until the user adds a shared zone.

## Behaviour

- Pin `erudition_version = "0.7.0"` in `System/machines.toml`; `erudition access migrate` on the vault; review the diff with the user; commit.
- `erudition access approve` on each machine (personal account), then `bootstrap --scope tuncarp` and `doctor`, `doctor --scope tuncarp`.
- Vault docs: `System/Note-Interface.md` and `note-interface.toml` gain `touched_by` and the Log account tag; `CLAUDE.scope.md` names zones instead of "your slice"; `eru-session-end`, `eru-note`, `eru-catchup` read `scope_info`'s new shape.
- `Tuncarp.md` Gotchas: the onboarding line becomes `scope add` + `access approve` per machine.

## Non-goals

Creating `shared/kioku` or any other shared project zone (the user's call, later).

## Files

**May touch (vault):** `System/machines.toml`, `System/Note-Interface.md`, `System/note-interface.toml`, `System/Global-Claude-Setup/CLAUDE.scope.md`, the three skills, `01-Projects/Tuncarp/Tuncarp.md`, `01-Projects/Erudition/Erudition.md`.
**Must not touch:** personal notes' content.

**Depends on:** 08 + the user's publish.
