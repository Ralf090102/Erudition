# 09 eru-cutover: eval

- **Claude-runs (Windows):** `erudition doctor` all ✅ on 0.6.0; `erudition doctor --scope tuncarp` all ✅ with the org info line (paste both).
- **Claude-runs (Windows):** `~/.claude-work/.claude/settings.json` holds exactly 2 vault deny rules, 0 rules naming Eru subfolders, no vault `additionalDirectories` (paste the `permissions` block); `claude mcp get eru` under `CLAUDE_CONFIG_DIR` shows `ERUDITION_SCOPE=tuncarp`.
- **Claude-runs (Windows):** `erudition scope show tuncarp` lists Tuncarp, Amblee, Amblee-Rewrite; `erudition lint` over the vault reports no new errors from the edited notes and skills.
- **Claude-runs (Mac, through the linked environment):** the same three checks (paste).
- **Claude-runs:** each edited skill's scope section is exercised in 10 (no separate check here).
- **Claude-runs (each machine):** the personal-content term list from 10 (`scripts/transcript_grep.py --terms-only`) is run over the rendered `~/.claude-work/.claude/CLAUDE.md` and every file under its `skills/` (read through links): 0 hits (paste).
- **Claude-runs (each machine):** `CLAUDE_CONFIG_DIR=<work config> claude -p "reply ok"` exits 0. The `eru` server shows as connected in `claude mcp list` under the same variable (paste).
- **User-checks:** T3 on each machine still lists Claude (Work).

**Done when:** all of the above pass on both machines.
