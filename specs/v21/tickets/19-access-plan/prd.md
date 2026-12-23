# 19 access-plan

Approve, grant and revoke become a plan that is shown and an apply that does exactly that plan. The commands say and do what they did.

## Behaviour

1. New module `access_plan.py`, without a prompt or a print:
   - `plan_approve(vault)`, `plan_grant(vault, account, zone, allow)`, `plan_revoke(vault, account, zone, allow)` → `Plan`: the kind; `before`, the digests of the manifest and of the lock as read; the manifest's new text; `lines`, the diff as `diff_lines` gives it, from the lock to what the plan would approve; `gains` and `losses`, by account and action the notes that become or stop being reachable (a count and the first 200 paths); `hits`, what the content scan found in what is gained; `offers`, the linked files `suggest` finds, each with its kind. It writes nothing.
   - `with_offers(plan, chosen)` → a new plan with those files added.
   - `apply(plan, approve: bool)` → `Outcome`: under the vault's lock, both files are read again; other digests than `before` → `Changed`, nothing written. Then the manifest, the lock, the deny rules, the CLAUDE.md files, in today's order; a failure after the lock is reported and not undone, as today.
2. The three commands are built on it: the same words, prompts, order of questions, exit codes and files, `--yes` and a refusal half-way included. `zone_add` and `scope_add` keep their words and results.
3. **Two writers.** Every manifest write, those of `zone_add` and `scope_add` too, goes through one function that takes the vault's lock and compares with what was read; a second one that lost says "The manifest changed meanwhile; look again."
4. **Who may.** `apply` and the plans ask `_require_personal` as the commands do. `guard.py`'s `_ADMIN_CODE` gets `access_plan` and 20's `accesspage`, so the work account's guard refuses Python that names them.
5. Killed between the manifest and the lock: the next `approve` shows the difference and finishes it, as today.
6. (Added 2026-12-24, from the first review.) `plan_grants(vault, wanted)` sets each grant it is given, by account and zone, to exactly the actions given, in one plan: a row of 20's page may add one and take another away.
7. (Added 2026-12-24, from the first review.) A first approval killed between an account's settings and the record of which deny rules are Erudition's left rules there that nobody owned, so a later grant didn't take effect. The record is written first, with what is about to be added.

## Non-goals

The page (20); new access rules; zones.

## Files

**May touch:** `erudition/access_plan.py` (new), `erudition/access_cli.py`, `erudition/access.py` (only what moves), `erudition/guard.py` (`_ADMIN_CODE`), `erudition/denyrules.py` (rule 7), `erudition/dailynote.py` (the line end of `.erudition/.gitignore`), `tests/test_denyrules.py`, `tests/test_access_plan.py` (new), `test_access*.py`, `test_suggest.py`, `test_prescan.py`, `test_scope_cli.py`, `test_guard*.py`.
**Must not touch:** `ui.py`, `ui_static/`, `home.py`, `lint.py`.

## Depends on

18, or the last release before it.
