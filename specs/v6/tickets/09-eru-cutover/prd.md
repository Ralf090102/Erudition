# 09 eru-cutover

**Goal:** Eru runs on the v6 tables on both machines with the same effective access the work account has today, plus nothing else until the user adds a shared zone.

## Behaviour

**Order (no v5 fallback; the work account refuses from install until the first approve, a few minutes, plan.md Decisions):**
1. Install 0.7.0 on both machines (close Claude sessions first); pin `erudition_version = "0.7.0"`.
2. On the Mac, personal account: `erudition access migrate`; review the diff with the user; add the lines below; `erudition access approve`; commit `machines.toml` and `System/access.lock` together.
3. Windows: pull, then `bootstrap --scope tuncarp` (re-renders the changed `CLAUDE.scope.md`; no approve there). Mac: `bootstrap --scope tuncarp`.
- Lines added in step 2: `github = ["Ralf090102"]` in `[accounts.personal]`; `remotes = ["github.com/Tuncarp/"]` in `professional/tuncarp`, plus `repos` entries for any current Tuncarp clone whose origin is not under the org (checked with `access show tuncarp`).
- Vault docs: `System/Note-Interface.md` and `note-interface.toml` gain `touched_by` and the Log account tag; `CLAUDE.scope.md` names zones instead of "your slice"; `eru-session-end`, `eru-note`, `eru-catchup` read `scope_info`'s new shape.
- `Tuncarp.md` Gotchas: the onboarding line becomes `scope add <Name>`, `access approve` once (any machine), then `bootstrap --scope <name>` on each machine.

## Non-goals

Creating `shared/kioku` or any other shared project zone (the user's call, later).

## Files

**May touch (vault):** `System/machines.toml`, `System/access.lock`, `System/Note-Interface.md`, `System/note-interface.toml`, `System/Global-Claude-Setup/CLAUDE.scope.md`, the three skills, `01-Projects/Tuncarp/Tuncarp.md`, `01-Projects/Erudition/Erudition.md`.
**Must not touch:** personal notes' content.

**Depends on:** 08 + the user's publish.
