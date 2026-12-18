# 06 settings

A module with no HTTP, `erudition/contextsettings.py`, that reads and changes one account's context settings in that account's own `settings.json` (D11). What it writes follows 01's facts and T1.

## Behaviour

1. **State.** `state(config_dir) -> {"servers": {key: "on"|"off"|"when used"}, "skills": {key: "on"|"off"|"name-only"}, "changed": [Change]}` derived from `<config_dir>/settings.json` every call (`config_dir` from `access.account_config_dir`; the personal account's is `~/.claude`). Keys written by Claude Code or by hand show too (D13).
2. **Change.** `set_server(config_dir, key, state)` and `set_skill(config_dir, key, state)`. Read the file, change only the keys 01 found work (T1, at user level: the server key 01 found works there, else a bare `permissions.deny` `mcp__<key>`; `skillOverrides`). Never touch a key or list entry `bootstrap` writes (its fragment and deny rules): a deny entry the page adds is recorded, and only a recorded one is removed, keep every other key and its order, write a temp file, rename it into place. If the file changed between read and rename, read again and retry up to 3 times, then fail with "changed elsewhere". Invalid JSON: refuse, change nothing, say so.
3. **Protected (D12).** The protected list is derived at run time from the `bootstrap`/`doctor` functions 01 fact 5 names, never a copy; an item on it can't be set off or "when used": `refused`.
   **"When used"** exists only if 01 found a settings key for it; otherwise servers have two states and the module has no `when used`.
4. Items are addressed by their `key` (02), never by display name.
5. **Undo.** Each change is a file under the vault's `.erudition/sessions/changes/<account>/` (T4): `{at, account, item, kind, before, after, thread}`. `undo(change)` puts `before` back only if the setting still equals `after`; otherwise `refused: changed since`. If the change created a key that is empty after undo (`skillOverrides: {}`), undo removes the key.
6. **Accounts.** The caller passes the account and the module resolves its config folder itself; it never takes a path from the page. A page changes its own account only (D12): the personal page's threads of a work account get no controls.
7. **Idempotent:** setting the current state writes nothing and records nothing.

## Edge cases

No `settings.json` (created with only our key); a file with comments or trailing commas (refused); a `bootstrap` run between two changes (its merge keeps our keys: tested with the real `_merge`); Windows; a symlinked settings file (refused, nothing written); two pages changing one file at once; a crash between write and record (state wins: the next `state` call shows the truth, the record is missing so no undo).

## Files

**May touch:** `erudition/contextsettings.py` (new; comments follow R5, so Claude Code's behaviour is a `# platform:` comment), `tests/test_contextsettings.py` (new).
**Must not touch:** anything else, in particular `erudition/sessions.py` (03, same wave).
