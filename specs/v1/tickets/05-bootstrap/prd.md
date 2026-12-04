# 05 Bootstrap

## Behaviour
`erudition bootstrap [--vault <path>] [--dry-run] [--yes] [--home <dir>]` turns a fresh clone into a working Claude Code setup. Each step prints one line (`✅ done`, `↷ already set`, `❌ <reason> → <fix>`); the run continues past a failed step and exits non-zero if any failed.

Steps, in order:
1. **Vault:** `--vault`, else the current directory if it contains the manifest, else ask. Load the manifest (ticket 01).
2. **Prerequisites:** check each command in `[checks] commands` (for example `git`, `uv`, `rtk`, `node`, `claude`) with `shutil.which`; a missing one prints the install hint from the manifest. No installing.
3. **Host:** if the current host key has no `[hosts.<key>]` section, ask for each key the other hosts define (`eru_files`, `projects_root`) and append a section to `System/machines.toml` (skipped under `--yes`; unknown host is then a ❌).
4. **User config:** write `<home>/.config/erudition/erudition.toml` with `vault_path`.
5. **MCP:** if `[bootstrap] mcp`, run `claude mcp add -s user eru -- erudition` (no env block); if `eru` already exists with a different command, remove and re-add.
6. **CLAUDE.md:** if `[bootstrap] claude_md_import` is set, back up an existing `<home>/.claude/CLAUDE.md` to `CLAUDE.md.bak-<YYYYMMDD-HHMMSS>` unless it already equals the target, then write `@<absolute vault path>/<claude_md_import>` followed by an `@RTK.md` line if `<home>/.claude/RTK.md` exists.
7. **Skills:** for each folder in `[bootstrap] skills_dir`, link `<home>/.claude/skills/<name>` → the vault folder: a directory junction on Windows (`mklink /J`, no admin), a symlink elsewhere. An existing real folder is moved to `<home>/.claude/skills/.bak/<name>-<stamp>` first; a correct link is left alone.
8. **Settings:** if `[bootstrap] settings_fragment` is set, read it, replace `{vault_path}`, `{home}`, `{projects_root}`, and deep-merge it into `<home>/.claude/settings.json` (backup first): objects merge recursively, fragment scalars win, `permissions.allow` and other string lists are unioned, and hook lists are deduplicated by `command`.
9. **Summary:** what changed, where the backups are, then "run `erudition doctor`".

**Options**
- `--dry-run` prints every step's planned action and changes nothing.
- `--yes` never prompts.
- `--home <dir>` redirects every `~` path, and makes `claude mcp add` write there by running it with `HOME`/`USERPROFILE` set to `<dir>` (used for the second-clone test and CI).

Re-running on a set-up machine changes nothing and prints only `↷` lines.

## Clarifications while building (2026-12-04)
- Steps that only check (vault, prerequisites, a known host) print `↷` when fine, so a second run is all `↷`; `--dry-run` prints `• <step>: would …`.
- "Already set" for MCP is read from `<home>/.claude.json` (`mcpServers.eru`, where Claude Code keeps user-scope servers): command `erudition`, no args, no env.
- `CLAUDE.md` import target missing from the vault is a ❌ and nothing is written.
- The user config keeps any other keys already in it; only `vault_path` is set.
- Placeholders are `{vault_path}`, `{home}`, and any key of this host's section, filled inside parsed JSON strings (never raw text) with forward slashes. Only lowercase `{name}` counts, so `${HOME}` in a hook command is left alone.
- Hook groups with the same `matcher` merge their hook lists (dedupe by `command`).
- A link pointing somewhere else is repointed (the old target is untouched); links are detected by `realpath`, which sees junctions too.
- Dispatch lives in `erudition/cli.py` (ticket 02's entry point), not `server.main`.
- Found by the live dry run: piped output on Windows is cp1252 and crashed on ✅/⚠️. `erudition hook …` and `erudition bootstrap` now write UTF-8. This also fixes ticket 03's stderr warnings, which would have crashed the Stop hook. README's hook section updated for tickets 02 to 04.

## Non-goals
No installing system packages, third-party skills, or Obsidian (backlog). No uninstall command. No editing of Obsidian config.

## Files
May touch: new `erudition/bootstrap.py`, `erudition/server.py` (`main` dispatch), new `tests/test_bootstrap.py`, `README.md` (a generic section).
Must not touch: the real `~/.claude` in tests (always `--home tmp_path`).
