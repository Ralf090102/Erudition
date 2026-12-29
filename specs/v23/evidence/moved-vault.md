# A vault that is moved while a session is open

Built on 2026-12-29 for the small release after 0.26.0. In 0.25.0 and 0.26.0 a vault that was moved or renamed while a
session was open was made again at its old place, and the session's notes went there, outside the vault, while the tools
answered "Written".

## The rule

A vault that isn't at its place is never made again, and whoever wanted to write says that nothing was written.

- `dailynote.make_in` makes the folders of a path one by one up to the vault, and never the vault. Every write into a
  vault goes that way; the rule R10 in `tests/test_code_rules.py` finds a `mkdir(parents=True)` or `makedirs` that isn't
  listed with its reason.
- The MCP tools answer before anything else that the vault isn't at its place, and what to do.
- The page says it in place of its content, and never shows a vault that is gone as an empty one.
- `ui.json` names its vault. The server of a vault's old place ends when the vault is opened at its new one, and its tabs
  come back there. A copy of a vault gets a server of its own, and the server of the vault it was copied from goes on.

## The vault moved at every moment

A probe moved the vault at each moment in which a program makes a folder, opens a file or renames one, and looked whether
the old folder was there again afterwards. It ran on the Mac on a built vault with a remote.

| What ran | Moments | Old folder made again |
|---|---|---|
| the program behind a start | 32 | 0 |
| Stop | 60 | 0 |
| session start | 27 | 0 |
| session end | 4 | 0 |
| start in a repo | 19 | 0 |
| Stop in a repo | 42 | 0 |

Before the cure the program behind a start made it again at 6 of 11 moments. What stays in the tests is one case for each
hook and place, `test_no_hook_makes_a_vault_that_was_moved`: 24 cases, of which 8 fail on the code before.

## Checks

| Check | Result |
|---|---|
| The whole suite on the Mac | 18,882 passed, 194 skipped |
| The whole suite on GitHub's Windows (3.11) and Linux (3.15) | green but for two tests that name the trial's own workflow file |
| Page checks | 629 of 629, one of them new |
| `ruff`, `mypy` | clean |

The first run of the suite had 89 failures and 141 errors, all of one kind: tests whose vault had never been made, and
which Erudition had made for them until now. Those tests make it themselves now. One fault of the cure showed with them:
the page's "Machines" said "VaultGone" where it now says that the vault isn't at its place.
