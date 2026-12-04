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

## Clarifications while building (2026-12-05)
- Vault: `--vault`, else the current folder if it holds a manifest, else the user config's `vault_path` (same `--vault` flag as bootstrap).
- A check whose manifest key is unset prints ✅ "not set up by this manifest" / "none listed", so every run shows all ten lines.
- Check 7: a vault skill with no link at all is ❌ → `erudition bootstrap` (the ⚠️ cases stay a real folder or a link elsewhere).
- Check 9 uses bootstrap's own merge: it passes when merging the fragment would change nothing, so extra keys and extra list entries in `settings.json` are fine.
- Check 5 runs `claude mcp get eru` from the home folder (with `--home`, HOME/USERPROFILE point there, as in bootstrap) and reads its `Scope:` and `Command:` lines.
- To share one definition of "expected", `bootstrap.py` now exposes `claude_md_text`, `filled_fragment` (+ `FragmentError`) and `settings_include`; behaviour unchanged, its 25 tests pass.
- Dispatch lives in `erudition/cli.py`, as for bootstrap.
- Live run on `wingoat11` before the cutover: `user config` and `host` ❌ (no manifest yet, as expected until ticket 08), the rest ✅/⚠️.

## Non-goals
No auto-fix (bootstrap does that), no `--json` (backlog), no network calls.

## Files
May touch: new `erudition/doctor.py`, `erudition/cli.py` (dispatch), `erudition/bootstrap.py` (shared helpers only), new `tests/test_doctor.py`.
Must not touch: anything on disk (read-only, enforced by a test).
