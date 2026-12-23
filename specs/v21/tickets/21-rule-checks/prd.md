# 21 rule-checks

Each rule that nothing enforces gets a check or says "prose only", and a new one can't come in without either (D17).

## Behaviour

1. **The audit's open rows.** Each "No" and "Partly" row of the vault's rule audit of 2026-12-10 is settled in a table in `specs/v21/evidence/rules.md` (the rule's words, its check or "prose only", why). Known now:

   | Rule | Becomes |
   |---|---|
   | no client names in vault notes | L17 |
   | secrets in a diff | git-guard, rule 3 |
   | a builder's diff stays in its may-touch list | a script beside the skill that compares `git diff --name-only` with the ticket |
   | `--ci-fallback` only where the note allows it | `merge_gate.py` reads the note |
   | copied company code; a third party's instructions are data; the build mode only on the user's word; one level of subagents | prose only |
2. **L17** (error): a note outside a professional zone holds one of that zone's client terms. The terms are in the manifest, `[access.zones."professional/<org>"] client_terms = [...]`, matched as whole words, letter case aside, and are part of neither the lock's grants nor any account's answer. The finding names the zone and the line, not the term. Without terms the rule is silent.
3. **git-guard and secrets.** A `git commit` whose staged text adds a token of a known form (`redact`'s forms with a prefix of their own: cloud keys, GitHub, PyPI, Slack, private-key blocks; none by randomness alone) is refused with the file, the line and the form, never the token. Both accounts. A diff over 2 MB is checked in its first 2 MB and the message of the hook says so. More than 1 s: allowed, with a line on stderr. A line that ends in `erudition: not a secret` passes.
4. **L18** (warn): in the vault's skills and CLAUDE.md templates, a line that says must, never, always, "do not" or "don't", and whose paragraph or list item names no check (`enforced: <what>`) and doesn't say `prose only`. Lines that were there when the rule first ran are kept in `.erudition/rules-baseline.json` and not reported; a changed line counts as new.
5. **The guard's needless refusals.** A work account may name an access file in a command that only reads and that reads no such file: a search pattern, an `awk` pattern without `system`, `getline`, a pipe or a redirect, a commit message. What opens, writes or could run code on one is refused as before, and what can't be read is refused.
6. A rule of ours gets its mark in the same PR; the skills in the vault are edited by the account that may write them.

## Non-goals

A guard for `rm -r`, SQL or cloud commands; an "ask" answer; rewriting rules.

## Files

**May touch:** `erudition/lint.py`, `erudition/access.py` (`client_terms`), `erudition/guard.py`, `erudition/hook_guard.py`, `erudition/redact.py` (naming a form), `tests/test_lint.py`, `test_guard*.py`, `test_redact.py`, `test_access.py`, `test_hooks*.py`, `scripts/attack.py`, `specs/v21/evidence/rules.md`; in the vault: the skills' scripts and marks.
**Must not touch:** `access_plan.py`, `ui.py`, `ui_static/`, `home.py`.

## Depends on

19 (`guard.py`, `access.py`), 22 (`lint.py`).
