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

## Clarifications while building (2026-12-05)
- **No Mac host section written.** Bootstrap asks for host values only when the section is missing, so a partial `[hosts.tuncarp001s-macbook-air]` would have left `projects_root` unset with no prompt. The Mac's bootstrap asks for every key instead.
- **New host key `vault_rule`** (`//d/GitHub/Eru` here): Claude Code's absolute-path permission rules need the `//d/...` form, which `{vault_path}` (`D:/GitHub/Eru`) can't give. The fragment uses `Read({vault_rule}/**)` / `Edit({vault_rule}/**)`.
- **Project-scope `eru` entries removed** (Eru, Orion, Erudition, Job-Application-Tracker in `~/.claude.json`): identical copies of the old user entry (`python -m erudition.server` + env). They took precedence over the user entry and would have broken once the system-Python install was gone.
- **Live `settings.json` pre-cleaned before the merge**: `hooks`, `autoMode` and `permissions.additionalDirectories` removed (backup `settings.json.bak-precutover-*`). The list-union merge would otherwise have kept the old hook commands and the backslash vault paths next to the new ones.
- Installed from PyPI (`uv tool install erudition-mcp==0.3.0`), not `-e`, since 07 had shipped. A stale editable `erudition` 0.1.0 (the pre-rename package name) was also removed from the system Python.
- `~/.claude/hooks/` moved to `hooks.bak-precutover-20261205` rather than deleted.
- The second-clone test passes every check except `required skills` (14 ❌), as expected in an empty home: public skills are installed by hand (backlog). Doctor must run outside the real vault folder for this test, because a manifest in the current folder wins over the home's user config.
- **Orion's per-project memory retired** (user's call, 2026-12-05): uninstalling the system-Python Erudition broke Orion's `python -m erudition.server` hooks, so the non-goal "Orion keeps working" no longer held. Orion's hooks were removed (Orion 44b6bfa), its gitignored `Memory/` archived to Eru `04-Archive/Orion/Project-Memory/`, and the local mirror deleted. The Orion backlog item is dropped. Eru is now the only vault with Erudition hooks.

## Non-goals
Orion's hooks (backlog); the Mac (Eru Phase 10); any other Phase 7 moves.

## Files
May touch: Eru `System/**`, `03-Resources/Claude/Global-Claude-Setup/**` (moved), `.claude/settings.json`, files that link to the moved paths, `Memory/CURRENT.md`, `00-Inbox/Eru-v2/*`; `~/.claude/CLAUDE.md`, `~/.claude/settings.json`, `~/.claude/hooks/`, `~/.claude/skills/<custom>` (become links).
Must not touch: other repos; Eru content outside the paths above.
