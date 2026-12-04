# 06 Doctor

## Behaviour
`erudition doctor [--home <dir>]` is read-only. It prints one line per check, `✅` / `⚠️` (works but drifting) / `❌ … → <fix command>`, and exits 1 if any check is ❌.

Checks:
1. Each `[checks] commands` entry is on PATH.
2. `erudition.__version__` equals the manifest's `erudition_version` (⚠️ if no pin; ❌ if different, fix = `uv tool install erudition-mcp==<pin>`).
3. User config exists and its `vault_path` is this vault.
4. Current host has a manifest section (❌ → `erudition bootstrap`).
5. `claude mcp get eru` reports user scope and a command that resolves on PATH.
6. `~/.claude/CLAUDE.md` is the expected import.
7. Every skill in `[bootstrap] skills_dir` is linked to the vault copy (a real folder or a wrong target is ⚠️).
8. Each `[checks] skills` entry exists in `~/.claude/skills/` (❌ with its install hint).
9. `settings.json` contains every key of the fragment (after placeholders) with the fragment's values.
10. The vault tracks none of the derived paths listed in `[checks] untracked` (P31), via `git ls-files`.

## Non-goals
No auto-fix (bootstrap does that), no `--json` (backlog), no network calls.

## Files
May touch: new `erudition/doctor.py`, `erudition/server.py` (dispatch), new `tests/test_doctor.py`.
Must not touch: anything on disk (read-only, enforced by a test).
