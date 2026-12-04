# 08 Eru cutover: eval

- [ ] `git ls-files | xargs grep -l -iE 'D:[\\/]+GitHub|C:[\\/]+Users|Program Files'` in Eru, excluding `System/machines.toml`, `Daily/`, `04-Archive/`, `00-Inbox/Eru-v2/` and historical project notes, finds nothing in config (`.claude/`, `System/Global-Claude-Setup/`).
- [ ] `erudition doctor` on `WinGOAT11`: all ✅.
- [ ] Second-clone test in a temp home: bootstrap and doctor both exit 0.
- [ ] Fresh Eru session: `eru` MCP tools listed, `CURRENT.md` injected, a turn ends with memory mirrored and the vault committed and pushed (`erudition: stop …` in `git log`).
- [ ] In a code repo: the ticket gate blocks an edit in a gated project and the git guard blocks a blocked command (same messages as before).
- [ ] `~/.claude/skills/eru-daily` resolves to the vault folder; `/eru-daily` still lists under its bare name.
- [ ] P24 behavior checks rerun: no worse than the Phase 1 baseline plus the attribution fix (3 of 5 expected).
- [ ] Eru Roadmap Phase 2 marked done, decision log updated (no plugin, user config file instead of `ERU_VAULT`).

**Done when** every box passes.
