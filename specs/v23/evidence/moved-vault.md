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
- A program that stays (the MCP server, the page's server) remembers the vault's folder from its start. Another folder at
  that place that has neither the manifest nor git, where the vault had them, isn't the vault.
- The page says it in place of its content, and never shows a vault that is gone as an empty one.
- `ui.json` names its vault. The server of a vault's old place ends when the vault is opened at its new one, and its tabs
  come back there.
- `ui-address.json` names it too, and outlives the server. A copy of a vault gets a server of its own, which first removes
  what came along with the copy: the first vault's server, logins, door and paired machines. The first one's go on. A
  vault is a copy only of one whose own page names that place; any other folder there stands where the vault was.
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

## The second reader

A second fresh reader, on 2026-12-30 before the pull request, found no way in which a note is lost or an account sees more.
"Ship with fixes":

1. **A moved vault was taken for a copy when any folder stood at its old place**, such as one that a session of an older
   version made again: its logins, its door and its paired machines were removed, and the server of the old place went on
   with an empty vault. 0.26.0 doesn't remove them. Cured with a test for an empty folder, Obsidian's and a note, each with
   the old server running and not: all six were red.
2. **With a folder at the old place the tools still answered "Written"**, as in 0.26.0. Cured for programs that were open
   at the move and vaults with a manifest or git; the rest is in the backlog.
3. **Two kinds of copy begin with the first vault's page**: one whose first vault isn't there at that moment, and one made
   before the first vault's page had run with this version. A path alone can't tell the first from a move. The README says
   both.
4. A linked folder in the vault is made again when its target is gone, as in 0.26.0: backlog.
5. **Declined:** the inbox can say "Not added" of a line that was added, when the vault goes in the milliseconds between
   the note and the record of its id. Asked again with the same id, it adds no second one.
6. **Left open, read and not run:** a vault reached by two mounts with different device numbers counts as a copy of itself.
   No note is touched, but the page's logins and pairings go. It is rare (one machine, one share, two mounts in use) and
   stands in the backlog.
7. Four of the reader's 18 deliberate breaks turned no test red. They do now, as do seven breaks of the new code.

## The third reader

A third fresh reader read the release itself on 2026-12-30, after the cures above were on `main`. "Ship with fixes": two
faults had come in with the second reader's cures, neither of them in a released version.

1. **A file at the vault's old place kept the page from opening at the new one** (an error of the system in place of the
   link). Now only a page's file that is there is read, and one that can't be read for a reason of its own (a mount whose
   server is gone) says nothing.
2. **An old place that can't be looked into counted as the vault that this one was copied from**, so the logins and the
   paired machines went. Only a page's file that is there and held by another program counts so now.
3. **A stray folder that got the old folder's number counted as the vault**, also when it was empty. Some file systems
   give a number again at once. Its `.erudition/` has to be the vault's own as well now, by its number (see the fourth
   reader).
4. A manifest outside the vault (`manifest_path` absolute or with `..`) counted as a sign of the vault wherever that was.
   It is no sign now.
5. The README said "whatever was open at the move" where only the MCP servers and the page look. It names both now, and
   what a page that is started on a stray folder costs the moved vault.
6. Five of the reader's breaks turned no test red: the config's own manifest path in the server and in the page, a `.git`
   that is a file, a file at the vault's place, a tool that fails halfway with another folder there, and the number of the
   disk. Each has a test now. Of 16 breaks of the new code each is caught.

Nine tests were red before the cure.

A fourth reader read that cure on 2026-12-30 (17 breaks, link loops, dead links, long and odd paths): "ship with fixes",
and no way left in which a vault that was only moved loses its logins. All four findings are fixed:

1. **A copy could keep the first vault's logins and paired machines for good**, when another program held the copy's own
   `ui-address.json` at the moment of its first start: the start took the file for empty and then wrote the copy's name into
   it. It waits for the file now.
2. The page made `.erudition/` in a stray folder itself: by a sync, by a login from a thread's link, and at its
   server's end by the lock for `ui.json`. With it a stray folder of the same number passed for the vault. None of the
   three does so now. The report on new tests then found a fourth way, in five of five copies: a sync that runs at the
   move writes how it ended (played again with a slow sync: 10 of 10 red, and with the cured test 10 of 10 green).
   Both cures had taken for granted that nothing of ours writes into a stray folder, which no list of writers can
   promise, so the sign is no longer that a `.erudition/` is there but that it is the vault's own, by its number.
3. A stray folder whose page's file names no vault, as 0.26.0 writes it, had no test. It has one.
4. A sentence of the README spoke of "the folder" after several about another one.

Three cases were red before, and each of twelve breaks of this code turns one red.

## The first run

The first run of the suite had 89 failures and 141 errors, all of one kind: tests whose vault had never been made, and
which Erudition had made for them until now. Those tests make it themselves now. One fault of the cure showed with them:
the page's "Machines" said "VaultGone" where it now says that the vault isn't at its place.

## The release, 0.26.1

What the release rules ask for, on `main` at fc2bfa2c, the merge of #238. The release differs from it in its version, two
sentences of the README, three tests (finds 5 and 6 below), and in `specs/`.

| Check | Result |
|---|---|
| the pull requests' own checks | #234 to #238: all green. The report on new tests played their cases in five copies at once; in #235 it found the sync that wrote into a stray folder (above) |
| `Daily Mac` | [52717671769](https://github.com/Ralf090102/Erudition/actions/runs/52717671769): green, all 12 parts and `upgrade`, on a commit with the files of that merge. GitHub lost the Mac of one part (3.11, 6): `cancelled` after 35 minutes, its step without a result, no log. GitHub's own note on it names the job's limit of 30 minutes; a job that is ended for that on a Mac that still answers has its step marked and a log. It alone was started again and passed in 16 minutes |
| `Tests` and `Speed` | [52720526649](https://github.com/Ralf090102/Erudition/actions/runs/52720526649) and [52720526684](https://github.com/Ralf090102/Erudition/actions/runs/52720526684): green |
| `pytest -m speed -n 0` on the Mac | 385 pass, none misses |
| every page check on the Mac | 629 of 629 on the merge of #237, and the six whose made-up server #238 changed once more |
| `pytest -m wheels tests/test_versions.py` | 12 pass, one skipped: 0.26.0 as it is on PyPI upgrades to this build beside an account that it set up, and back |

A fresh reader of the release read it on 2026-12-30, ran upgrades and downgrades between 0.25.0, 0.26.0 and 0.26.1, also
with a move in between, and said "ship with fixes": a session that was opened before the update still makes the old folder
again, which the README now says. Two small finds in Erudition went to the backlog.

Six finds on the way there were all in the tests and their tools, none in Erudition. Each was cured at its cause; no limit
was raised, and nothing that had failed was run again to be green.

1. **`Daily Mac` on `main` at ca2e3d2e was red in one part of twelve:** on a slow Mac the report on new tests had no time
   left for its copies and gave no warning (#237).
2. **`Daily Mac` on the files of f02cf267 was red in one part:** a test that had taken 51 to 60 s of its 60 in every run
   looked at. 35 of them were Python's HTTP server looking up its own name, which nobody answers on GitHub's Macs. The
   made-up servers of the tests no longer ask, and R11 holds them to it (#238). Erudition's own never asked; a test holds
   it to that now.
3. **Two speed tests of the guard missed their limit here** while the guard was the same: a garbage collection in the
   tests' own process fell into the measured time (#237).
4. **Six page checks pressed what the page may take away before the press**, once it hears of the change that the check
   just made (#237).
5. **The release PR's first macOS run was red in two parts of twelve** (52730476724; GitHub lost the Mac of a third). In
   the first a test shuts a file "for good", but its helper opened it again after half a second. On a slow Mac that ran
   out between an upgrade's two looks at the file, so the upgrade found a whole version and took it, as it should. Played
   again with a pause of 0.6 s there: red, and green once the file stays shut until the upgrade has ended.
6. **In the second a test waited in vain for T3 Code's word on its 98 threads and for its lists.** T3 Code is asked about
   the threads as long as a page is open, and for its lists only while one wanted something in the last 15 seconds. The
   test waited for both, and its page asked once and then only waited. It had taken 8 to 14.5 s
   on GitHub's Macs before. Played again with answers that take 2 s: red after 60 s, though each answer had come; green
   when the page goes on asking, as a real one does. The canary's sweep waited in the same way and is cured too. Both
   finds are cured in the release PR itself.
