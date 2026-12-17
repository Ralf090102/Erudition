# 05 file-rules

The stopgap (D11) becomes part of the deny rules Erudition writes for every non-personal account on every machine.

## Behaviour

1. `denyrules.deny_rules` also denies `Read` and `Edit` on:
   - for every other account in the lock, the personal one included: the conversation entries of its Claude config folder on this host (`projects/`, `history.jsonl`, `file-history/`, `plans/`, `tasks/`, `todos/`, `paste-cache/`, `image-cache/`, `debug/`);
   - in T3 Code's home (`~/.t3`): `userdata/*.sqlite*`, `userdata/logs/`, `userdata/db-backup/`, `userdata/browser-artifacts/`, and each folder in `worktrees/` of a repo the account can't read;
   - the folder the personal account's `local_memory_dir` names, when set: it is a copy of the vault's memories.
2. An account keeps its own config folder. The rest of another account's folder (skills, settings) stays readable: shared skills are linked from there.
3. T3 Code's `attachments/` stays readable: pasted images are opened from it. Other threads' images are in there too; listed as a limit.
4. The T3 Code rules are always written for its default folder, so two hook processes with different environments never undo each other. A folder set by variable is added when seen and not dropped.
5. `RULES_VERSION` goes to 3, so the rules are written once on upgrade, at the next hook run or `bootstrap`.
6. A rule already there with the same text is the user's: not written twice, never removed. The stopgap's spelling may stand beside the generated one; harmless.

## Non-goals

Shell reads (D2). T3 Code's `secrets/` and other settings: not notes.

## Edge cases

- A worktree of a personal repo lives outside `projects_root`, so no rule covers it today; `worktrees/<folder>` is judged by its origin like any repo. The account's own worktrees stay open.
- An account folder that doesn't exist yet: the rule is written anyway; it costs nothing.
- Two accounts sharing a config folder: no rule on it.
- Windows paths take the form the existing rules use (`vault_rule`).
- `~/.claude` is a prefix of `~/.claude-work` as text: rules end in `/`, so it doesn't match.
- T3 Code isn't installed: the rule is still written for its default folder.

## Files

**May touch:** `erudition/denyrules.py`, `tests/test_denyrules*.py`, `tests/test_canary_v6.py`.

## Depends on

01.
