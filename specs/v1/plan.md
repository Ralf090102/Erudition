---
version: v1
status: done
---

# v1: portability

**Goal:** a fresh clone of the user's vault on any machine becomes a working Claude Code setup with one `erudition bootstrap`, and no tracked file holds a machine path. (Mac verification is Eru v2 Phase 10, not this version.)

Ships as Erudition **0.3.0**. Source of the scope: Eru `00-Inbox/Eru-v2/Roadmap.md`, Phase 2 (P26, P32, W1, W6, W9) and the Phase 1 machine-path audit.

## In scope

1. **Config:** user-level config file + vault manifest (`System/machines.toml`).
2. **Session hooks:** portable SessionStart/Stop, memory-folder discovery, sync guard, version warning, fail open.
3. **Git sync:** pull at SessionStart, commit + push at Stop, conflict-marker guard (opt-in).
4. **Gate + guard hooks:** `erudition hook ticket-gate` and `erudition hook git-guard`.
5. **Bootstrap:** `erudition bootstrap`.
6. **Doctor:** `erudition doctor`.
7. **CI matrix + 0.3.0 release.**
8. **Eru cutover:** the vault and this machine (`WinGOAT11`) move to the new setup.

## Non-goals

- Installing system prerequisites (git, uv, rtk, node): verified and reported only.
- A Claude Code plugin: skills are linked from the vault into `~/.claude/skills/` instead (decided 2026-12-04: plugin skills get namespaced names, `/eru:eru-daily`, and plugins can't ship `CLAUDE.md` or settings).
- Mac onboarding (Eru v2 Phase 10); Orion's hooks (backlog).
- Any `Eru` naming in Erudition's public docs: the manifest is "a per-vault machine manifest".

## Decisions (grilling, 2026-12-04)

- The vault is found through a user-level config file `~/.config/erudition/erudition.toml` written by `bootstrap`, not an `ERU_VAULT` environment variable (GUI-launched apps on macOS don't see shell-profile variables; `ERU_` would leak the vault's name into a public package). Amends Eru P32.
- Resolution order for `vault_path`: `ERUDITION_VAULT_PATH` env > `$CLAUDE_PROJECT_DIR` (hooks only) > `ERUDITION_CONFIG` file > `./erudition.toml` > user config file.
- One manifest file `System/machines.toml` in the vault: `erudition_version`, `[hosts.<key>]`, `[bootstrap]`, `[git_sync]`, `[ticket_gate]`, `[checks]`.
- Host key = short hostname, lowercased, `.local` stripped; `ERUDITION_HOST` overrides. Known hosts: `wingoat11` (Windows PC), `tuncarp001s-macbook-air` (Mac). Only `bootstrap` prompts for an unknown host; hooks warn once and use defaults.
- Local memory folder = `dirname(transcript_path)/memory` in hooks; Claude Code's slug rule (non-alphanumerics → `-`) only as fallback; `ERUDITION_LOCAL_MEMORY_DIR` overrides both.
- Sync refuses only when the vault's memory folder is missing (user, 2026-12-04: many deletions may just be cleanup). Missing local folder is created.
- Git sync: `pull --no-rebase`, abort on conflict; Stop commits `erudition: stop <YYYY-MM-DD HH:MM:SS>` with an `index.lock` retry and pushes; both skip when conflict markers exist; opt-in via the manifest.
- Hooks never block a session: every failure prints to stderr and returns an empty envelope.
- `bootstrap` verifies prerequisites and prints install commands; it only performs Erudition-owned steps. Backups before replacing `~/.claude/CLAUDE.md` and `settings.json`; idempotent; `--dry-run`, `--yes`, `--home <dir>`.
- Skills: the vault folder is the only copy; `bootstrap` links each into `~/.claude/skills/<name>` (junction on Windows, symlink on macOS).
- Settings fragment `System/Global-Claude-Setup/settings.fragment.json` (placeholders `{vault_path}`, `{home}`, `{projects_root}`), deep-merged: fragment keys win, permission lists unioned.
- Version check: `erudition.__version__` (not package metadata) vs the manifest's `erudition_version`; SessionStart warns, `doctor` fails.
- Dev install `uv tool install -e D:\GitHub\Erudition`; release 0.3.0 to PyPI as ticket 07.
- CI matrix windows/macos/ubuntu moves forward from Eru Phase 5 into v1.

## Amendments

- 2026-12-05 (ticket 07): the MCP server's name is no longer hardcoded as `eru`. New `[bootstrap] mcp_name` (default `erudition`) is used by bootstrap and doctor, so the public package carries no vault name. Eru's manifest sets `mcp_name = "eru"` at the cutover (08), keeping the `mcp__eru__*` tool names its skills and CLAUDE.md use.

## Post-release

- 2026-12-05: the conflict-marker check skips `.obsidian/plugins/`. obsidian-git's bundled `main.js` holds example markers in a help string, so on a real Obsidian vault both SessionStart and Stop skipped git sync every time. Test: `test_markers_inside_obsidian_plugin_bundles_are_ignored`.
