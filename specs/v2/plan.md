---
version: v2
status: done
---

# v2: generator + lint

**Goal:** Erudition renders a vault's derived views (`CURRENT.md`, `Dashboard.md`, `Installed.md`) and checks its notes against a declared interface, so the vault tracks only authored files and drift shows up without anyone looking for it.

Ships as Erudition **0.4.0**. Source of the scope: Eru `00-Inbox/Eru-v2/Roadmap.md` Phase 5 (P5, P6, P14, P23, P28, P31, W2, W3, W4) and the contract in Eru's `System/Note-Interface.md`.

## In scope

1. **Interface:** the vault declares its note interface in a TOML file named by the manifest; every feature below reads it.
2. **Search skips the archive** (`include_archive` flag).
3. **`append_log_line`** MCP tool.
4. **Lint:** `erudition lint`, also at Stop.
5. **`CURRENT.md` render** at SessionStart, with fallback.
6. **`Dashboard.md` render** at SessionStart and Stop, incl. `/ticket` counts and hot spots.
7. **`Installed.md` render** per machine.
8. **`save_memory` checks.**
9. **Upgrade fixes:** Windows pin warning, `doctor --home`.
10. **CI + 0.4.0 release.**
11. **Eru cutover.**

## Non-goals

- Hardcoding one vault's layout: the interface is data in the vault; the CURRENT/Dashboard layouts are one documented "projects + areas + daily log" layout in code.
- The redaction module (moved to v2.1: its only caller is the transcript digest).
- Auto-fixing lint findings; blocking a session or a write on any check (hooks fail open, size never refuses).
- Rewriting the vault's skills to use the new tools (Eru Phase 6); narrowing Eru's memory taxonomy (Eru Phase 8).
- Any vault name in public docs.

## Decisions (grilling, 2026-12-05)

- Interface lives in the vault (`System/note-interface.toml` in Eru), named by `[notes] interface` in the manifest. No key → lint, render, log tool and memory checks are off and say so in one line. Beat: hardcoding Eru's interface; a separate private package.
- Rendered `CURRENT.md` at the vault root, untracked; `session_start_note = "CURRENT.md"`. `Memory/` stays authored-only. Beat: an untracked `Memory/CURRENT.md`.
- `CURRENT.md`: building/paused projects (blocked first, done hidden), active areas, one `Parked:` line, one `Not migrated:` line for project folders without a typed `<P>.md`.
- `repo:` is a folder name under this host's `projects_root`; a URL is allowed without counts; a missing folder shows `–`. Absolute paths are an L1 finding. Beat: GitHub URL lookup; per-host overrides.
- `/ticket` projects: Open and Next from the newest version table in `specs/board.md`; Done (30d) is `–`.
- Stop re-renders the Dashboard only when a vault `.md` is newer than the last render; hot spots cached daily in `.erudition/`. Targets: SessionStart < 1 s on Eru, a no-op Stop < 200 ms.
- Lint at Stop writes `.erudition/lint.json` and shows a `systemMessage` only for new findings in files changed since the last run; `CURRENT.md` carries one count line. Beat: stderr only; exit 2.
- Location → type map in the interface; a typeless note in a mapped location is an L1 warn during migration; new L13 (project folder without `<P>.md`, warn). Exempt: `00-Inbox/`, `Templates/`, `System/Global-Claude-Setup/`, `Memory/` (L10).
- `save_memory`: keeps `metadata.type`, adds top-level `sessions` and `updated`; refuses a missing `sessions` or a body with no `(stated|adopted YYYY-MM-DD)` tag (both switchable in the interface); over the tier writes and warns.
- `append_log_line(project, what, outcome="", source="manual", id="", date="")`; creates the Daily from the template, inserts `## Log`, `^id` dedup, per-machine lock; refuses an unknown source or an `auto:` line without an id; an unresolved link writes and warns.
- `Installed.md`: skills, MCP servers (name + command, never `env`), plugins, hooks, CLI versions; SessionStart only.
- Windows pin warning: "close all Claude sessions, then `uv tool install --force erudition-mcp==X`"; README gets the `uv pip install --python …` fallback.

## Amendments

- 2026-12-05 (ticket 04): the interface gains `folders.attachments` (default `Attachments`, for L9) and `memory.types` (allowed memory `type` values for L10; empty = any). Both were implied by L9/L10 but missing from ticket 01's key list.
- 2026-12-05 (ticket 11): Eru's `CLAUDE.md` and `eru-session-end` step 2/3 stop pointing at `Memory/CURRENT.md` (read it; hand-edit it). A Phase 6 skill change pulled forward because deleting the file would otherwise leave the skill recreating a stale copy every session end.
- 2026-12-05 (user, after 10): git-guard lets plain pushes through and blocks only history-losing ones (force, `+refspec`, deletes, `--mirror`, `--prune`); it now parses each git invocation, so `git -C <path> …` no longer slips past every rule (it did for push, branch -D, clean, checkout). Ships as 0.4.1; ticket 11 installs 0.4.1 instead of 0.4.0.
- 2026-12-05 (user override, after the Mac setup failed on `{vault_rule}`): 0.4.2. Bootstrap fills `{vault_rule}` itself (permission-rule form of the vault path, per OS; a host value still wins), asks a known host for fragment keys it lacks and writes them into its section, shows another host's value as an example, and refuses a blank for a key the fragment needs.

## Post-release

- 2026-12-05 (polish, Eru v2 Phase 9): `CURRENT.md` Recent shows up to 5 Log lines (was 10), each cut at a word to 120 characters with `…`; the full line stays in its Daily. Eru's render was 4.6 KB against its 3 KB tier, Recent 2.5 KB of it.
