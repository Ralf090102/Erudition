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

## Non-goals
No installing system packages, third-party skills, or Obsidian (backlog). No uninstall command. No editing of Obsidian config.

## Files
May touch: new `erudition/bootstrap.py`, `erudition/server.py` (`main` dispatch), new `tests/test_bootstrap.py`, `README.md` (a generic section).
Must not touch: the real `~/.claude` in tests (always `--home tmp_path`).
