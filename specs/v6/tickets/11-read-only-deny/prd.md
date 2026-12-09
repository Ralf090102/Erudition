# 11 read-only-deny (0.7.2)

**Goal:** a repo the account may read but not write gets an `Edit(<repo>/**)` deny rule, so Claude Code's file-editing tools refuse there, as git-guard already refuses commits and pushes.

Added 2026-12-09 (user, after an llm-council on the 0.7.2 scope). Through 0.7.1 a readable repo got no rule at all, so Edit, Write and NotebookEdit changed files in a read-only repo; commits and pushes were already blocked by git-guard and the vault's MCP write tools by the access decision, so the exposure was uncommitted working-tree edits.

## Behaviour

- `deny_rules` per repo under `projects_root`:
  - personal, or a zone without `read` → `Read(<repo>/**)` and `Edit(<repo>/**)` (unchanged);
  - a zone with `read` and without `write` → `Edit(<repo>/**)` only;
  - a zone with `write`, or unclaimed → nothing (unchanged).
- The record's fingerprint carries a rules version, so an install upgraded from 0.7.1 with an unchanged lock still gains the new rule at its next hook or `bootstrap --scope`; a second run changes nothing.
- `doctor --scope` compares against the same rules (it already calls `deny_rules`).
- README says what read-only means: the account can open the repo's files, not edit or commit them; Bash stays outside the deny rules by design (accidental exposure, not a sandbox).

## Files

**May touch:** `erudition/denyrules.py`, `tests/test_denyrules.py`, `README.md`.
**Must not touch:** the lock format, `access.py`'s decisions, git-guard.

**Depends on:** 06.
