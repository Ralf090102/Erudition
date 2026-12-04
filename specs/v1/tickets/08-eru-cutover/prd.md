# 08 Eru cutover

## Behaviour
The user's vault (Eru) and this machine (`WinGOAT11`) move to the new setup. All steps happen in the Eru repo and `~/.claude`, none in Erudition's code.

1. **Move** `03-Resources/Claude/Global-Claude-Setup/` → `System/Global-Claude-Setup/` in one commit with Obsidian closed, links grepped and rewritten (the Path Map rows marked done).
2. **Hooks into the vault copy:** `System/Global-Claude-Setup/hooks/` is deleted (the scripts are now Erudition commands); `ticket-gate-exempt.txt` becomes `[ticket_gate] exempt` in the manifest.
3. **Write `System/machines.toml`:** `erudition_version = "0.3.0"`; `[hosts.wingoat11]` with `projects_root = 'D:\GitHub'`, `eru_files = 'C:\Users\ralfh\OneDrive\Eru-Files'`; `[hosts.tuncarp001s-macbook-air]` with `eru_files = "/Users/ralfhernandez/OneDrive/Eru-Files"` (`projects_root` asked at its bootstrap); `[bootstrap]` (mcp, `mcp_name = "eru"` per the 2026-12-05 amendment, `claude_md_import = "System/Global-Claude-Setup/CLAUDE.md"`, `skills_dir = "System/Global-Claude-Setup/skills"`, `settings_fragment = "System/Global-Claude-Setup/settings.fragment.json"`); `[git_sync] enabled = true`; `[checks]` (commands git/uv/rtk/node/claude with hints; the public skills with their install commands from `Toolbox/Claude-Code-Tools`; `untracked` = the P31 paths).
4. **Settings fragment** replaces `settings.template.json`: attribution off; `permissions.allow` (`mcp__eru__*`, Read/Edit on `{vault_path}`); `additionalDirectories` `{vault_path}`; the `autoMode.environment` block with `{vault_path}`; PreToolUse hooks `erudition hook git-guard` (Bash), `rtk hook claude` (Bash), `erudition hook ticket-gate` (Edit|Write|NotebookEdit). Placeholders only, no machine paths.
5. **Eru's `.claude/settings.json`:** the SessionStart and Stop commands become `erudition hook session-start` / `erudition hook stop`, with no env and no interpreter path. Keep its permission list.
6. **Switch this machine:** `uv tool install -e D:\GitHub\Erudition` (then the PyPI pin once 07 is out); `erudition bootstrap`; remove the old `~/.claude/hooks/` scripts and their settings entries (now in the fragment); `pip uninstall erudition-mcp` from the system Python; `erudition doctor` all ✅.
7. **Second-clone test:** clone Eru into a temp folder, `erudition bootstrap --yes --home <tmp-home> --vault <clone>` then `erudition doctor --home <tmp-home>` passes; then delete both.
8. **README:** `System/Global-Claude-Setup/README.md` shrinks from 12 steps to: install prerequisites, `uv tool install erudition-mcp==<pin>`, clone, `erudition bootstrap`, `erudition doctor`.
9. **Global `CLAUDE.md`** (the vault copy, now the only real copy via the import): drop the "this file is mirrored" and "mirror custom skills" rules (the import and the links make both automatic); update the `ticket-gate` mention.

## Non-goals
Orion's hooks (backlog); the Mac (Eru Phase 10); any other Phase 7 moves.

## Files
May touch: Eru `System/**`, `03-Resources/Claude/Global-Claude-Setup/**` (moved), `.claude/settings.json`, files that link to the moved paths, `Memory/CURRENT.md`, `00-Inbox/Eru-v2/*`; `~/.claude/CLAUDE.md`, `~/.claude/settings.json`, `~/.claude/hooks/`, `~/.claude/skills/<custom>` (become links).
Must not touch: other repos; Eru content outside the paths above.
