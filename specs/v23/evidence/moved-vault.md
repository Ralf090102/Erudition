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
  come back there.
- `ui-address.json` names it too, and outlives the server. A copy of a vault gets a server of its own, which first removes
  what came along with the copy: the first vault's server, logins, door and paired machines. The first one's go on.
- A work account's page ends while the vault is gone, as in 0.26.0: nobody can tell then what the account may see.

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
| The whole suite on the Mac | 18,884 passed, 194 skipped; 9 red by one fault of the fixes below (Home read a file that it didn't name), cured, and their files green since |
| The whole suite on GitHub's Windows (3.11) and Linux (3.15), after that cure | green but for two tests that name the trial's own workflow file |
| Page checks | 629 of 629, one of them new |
| `ruff`, `mypy` | clean |

## The reader's findings

A fresh reader found no way in which the vault is made again or a write is said that wasn't done: the vault was moved
before each file-system event of six tools, the inbox and the objectives, 162 moments. "Ship with fixes": all are fixed,
and all but the README's have a test that was red before:

1. The copy's server took over the first vault's door: the switch and the pairings had been copied, so it opened a door of
   its own for them and took the first one's entry from Tailscale. Before, a copy never had a server of its own.
2. The first page of a copy waited 20 seconds for the first server's port, and `erudition ui --link` gave up.
3. The README said that every open page goes on by itself; a work account's doesn't.
4. Signing out while the vault was gone was answered "ok", and the login came back with the next server. It is refused now.
5. R10 didn't see `mkdir(mode, True)`, and `ensure_workdir` made everything above a folder below `.erudition`.
6. Three narrow races: the memory mirror took a vault that went during the copying for an emptied one and deleted the
   copies; a search index that couldn't be opened made a tool fail whose note was saved; and an upgrade run for a copy
   stopped the first vault's server.

The line about a refusal that couldn't be logged held the vault's path, which an account could read; it no longer does.

## The first run

The first run of the suite had 89 failures and 141 errors, all of one kind: tests whose vault had never been made, and
which Erudition had made for them until now. Those tests make it themselves now. One fault of the cure showed with them:
the page's "Machines" said "VaultGone" where it now says that the vault isn't at its place.
