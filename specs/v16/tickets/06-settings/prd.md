# 06 settings

A module with no HTTP, `erudition/contextsettings.py`, that reads and changes the context settings of one repo for one account. What it writes follows 01's facts and T1.

## Behaviour

1. **State.** `state(repo, account) -> {"servers": {name: "on"|"off"|"when used"}, "skills": {name: "on"|"off"|"name-only"}, "changed": [Change]}` derived from `<repo>/.claude/settings.local.json` every call. Keys written by Claude Code or by hand show too (D13).
2. **Change.** `set_server(repo, account, name, state)` and `set_skill(repo, account, name, state)`. Read the file, change only the keys 01 found work (T1: `disabledMcpServers`/`enabledMcpServers`, else a bare `permissions.deny` `mcp__<name>`; `skillOverrides`), keep every other key and its order, write a temp file, rename it into place. If the file changed between read and rename, read again and retry up to 3 times, then fail with "changed elsewhere". Invalid JSON: refuse, change nothing, say so.
3. **Protected (D12).** The protected list is derived at run time from the `bootstrap`/`doctor` functions 01 fact 5 names, never a copy; an item on it can't be set off or "when used": `refused`.
   **"When used"** exists only if 01 found a settings key for it; otherwise servers have two states and the module has no `when used`.
4. Items are addressed by their `key` (02), never by display name.
5. **Undo.** Each change is a file under the vault's `.erudition/sessions/changes/<account>/` (T4): `{at, repo, account, item, kind, before, after, thread}`. `undo(change)` puts `before` back only if the setting still equals `after`; otherwise `refused: changed since`. If the change created the file or the `.claude/` folder and nothing else is in it after undo, undo removes them.
6. **Accounts.** The caller passes the account; the module refuses a repo outside that account's projects (the manifest's `projects_root` and the view's repos), and the personal account only its own (not scoped) repos (D12).
7. **Idempotent:** setting the current state writes nothing and records nothing.

## Edge cases

No `.claude/` folder (created); a file with comments or trailing commas (refused, per Claude Code's own parse); a repo that is the vault (refused: the vault's settings are bootstrap's); Windows; a symlinked settings file (refused, nothing written); two pages changing one file at once; a crash between write and record (state wins: the next `state` call shows the truth, the record is missing so no undo).

## Files

**May touch:** `erudition/contextsettings.py` (new; comments follow R5, so Claude Code's behaviour is a `# platform:` comment), `tests/test_contextsettings.py` (new).
**Must not touch:** anything else, in particular `erudition/sessions.py` (03, same wave).
