# 06 claude-md-refresh

**Goal:** a work account's rendered `CLAUDE.md` names the zones it can actually reach, right after `access approve` on this machine, and from the next scoped SessionStart on any machine. No `bootstrap --scope` run is needed in between.

## Behaviour

- **One render.** A pure function in `bootstrap.py`, `render_scope_claude_md(vault, manifest, account) -> str | None`, returns exactly what `step_scope_claude_md` renders today:
  - It reads the approved lock (`approved_scope`), the template and the readable project list (`scope_projects_root`).
  - It returns None when the account's scope sets no `claude_md`, the template is missing, or the lock isn't valid and approved.
  - `step_scope_claude_md` calls it and keeps its own `Run.write` wrapper (dry-run, backup, `--home`), so bootstrap's behaviour doesn't change.
- **One config-folder lookup.** Approve and SessionStart find the account's config folder the way `denyrules.regenerate` does. Read the code and use the same function, so all three agree. If `bootstrap.scope_config_dir` and that lookup can disagree for a host, note it in the PR.
- **Write rule.** `refresh_scope_claude_md(vault, manifest, account) -> bool`:
  - renders, and compares the result with the file on disk
  - writes atomically only when they differ
  - returns whether it wrote

  There is no fingerprint. Comparing the render itself also catches a template edit or a new project folder that a pull brought.
- **At approve.**
  - After the deny-rule step, approve runs the refresh for every non-personal account in the new table whose config folder exists on this host.
  - It prints `CLAUDE.md: re-rendered for <account>` per write, and nothing for unchanged accounts.
  - It prints `CLAUDE.md: <account> has no template at <rel>` when the template is missing.
  - The same runs on approve's "already approved" path.
- **At scoped SessionStart.**
  - After `_refresh_deny_rules`, the hook runs the refresh for its own account.
  - On a write it adds the fixed string `CLAUDE.md re-rendered for the approved access` to the brief's status lines. Claude Code has already loaded the old file for this session, so the line tells the agent its zone list changed.
  - Fails open: an error gives no write, a fixed stderr string, and the full error in the refusal log (v6's pattern).

## Edge cases

- A hand-edited rendered CLAUDE.md is overwritten on the next refresh, as `bootstrap --scope` does today. The README says so.
- When two machines approve in turn, each renders from its own pulled lock, and SessionStart corrects any lag.
- `doctor --scope`'s `claude_md` check passes right after approve, with no bootstrap.

## Files

**May touch:** `erudition/bootstrap.py` (the render step and the two new functions), `erudition/access_cli.py` (approve only, after the deny-rule step), `erudition/hooks.py` (the scoped SessionStart path only), `tests/test_bootstrap_scope.py`, `tests/test_access_cli.py`, `tests/test_hooks_scope.py`, a new `tests/test_claude_md_refresh.py`, `README.md` (one line in the access section).
**Must not touch:** the template format or its placeholders, `erudition/denyrules.py`, `erudition/doctor.py`, the export function, `erudition/suggest.py`.

**Depends on:** 04 (`access_cli.py` approve) and 05 (`hooks.py`). Merge after both.
