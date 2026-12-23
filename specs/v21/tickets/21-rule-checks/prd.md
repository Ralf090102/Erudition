# 21 rule-checks

Each rule that nothing enforces gets a check or says "prose only", and a new one can't come in without either (D17). The guard's part is 27.

## Behaviour

1. **The audit's open rows** end in a table in `specs/v21/evidence/rules.md` (the rule's words, its check or "prose only", why):

   | Rule | Becomes |
   |---|---|
   | no client names in vault notes | L17 |
   | stop at secrets in a diff | git-guard (27) |
   | a builder's diff stays in its may-touch list | a script beside the skill that compares `git diff --name-only` with the ticket's list; the coordinator's step names it |
   | `--ci-fallback` only where the note allows it | `merge_gate.py` reads the note and refuses the flag without the decision |
   | no new files on a done version, by a shell too | a test says what the gate does with a shell write; the skill says the same |
   | act only on what is owed; a comment never widens authority | the list is the script's; the acting is prose only |
   | nothing in the repo beyond the change | prose only (the review looks) |
   | acting only after the user confirmed the grilling | the ticket gate in `ticket`; elsewhere prose only |
   | copied company code; a third party's instructions are data; the build mode only on the user's word; one level of subagents | prose only |
2. **L17** (error): a note holds a client term. The terms are the lines of `erudition-client-terms.txt` in an account's config folder on this machine, matched as whole words, letter case aside. They are never in the vault, so the list doesn't put there what it forbids.
   - A run for an account uses its own file, and a run of the personal account those of every account here. So an account learns nothing of another's terms.
   - A term that is also the name of a project folder of the vault isn't reported: the person named it so.
   - The finding names the line, not the term. The command's summary says "client terms: none on this machine" for an account of a professional zone without the file.
3. **L18** (warn): in the vault's skills and CLAUDE.md templates, a line that says must, never, always, "do not" or "don't", and whose paragraph or list item names no check (`enforced: <what>`) and doesn't say `prose only`. The lines that were there before are listed by their digest in `System/rules-baseline.json`, a tracked file that only `erudition lint --accept-rules` writes, by the personal account; without the file every such line is reported. A changed line counts as new.
4. A rule of ours gets its mark in the same PR; the skills in the vault are edited by the account that may write them.

## Non-goals

Rewriting rules; the guard (27).

## Files

**May touch:** `erudition/lint.py`, `erudition/hook_stop.py` (passing the account's terms), `tests/test_lint.py`, `test_lint_scope.py`, `test_gate.py`, `specs/v21/evidence/rules.md`; in the vault: the skills' scripts and marks.
**Must not touch:** `guard.py`, `hook_guard.py`, `redact.py`, `access*.py`, `ui.py`, `ui_static/`, `home.py`.

## Depends on

22 (`lint.py`).
