# v21/23: 0.24.0, released and installed

2026-12-25, on the Mac this is built on (macOS, Python 3.15). The user's word on the access page (ticket 20) came the same day, before the merge.

## Before the merge

| Check | Result |
|---|---|
| the sweep, and a review of access, plans and lint as a whole | both failed the branch, each on points that are fixed with tests that failed first: 0.23.0 would have refused this version beside a work account, two offers taken at once let an account read a file it wasn't named for, the first commit of a new folder wasn't searched |
| `scripts/attack.py` | three runs as a work account looks for more than it may see: nothing found. Three with one protection taken away: the planted text found each time, so the test can see a leak. With a shell: files found by reading them, the limit that the README names |
| CI, five rounds | the first ran on three systems for the first time with tickets 27 and 30 in it. Wrong in the tests: a folder in other letters than its own (Linux tells them apart), `//` and `/tmp`, which mean something else on Windows, and a Ctrl-C raised where Python drops errors. Wrong in the code: on Windows `tar -C / … .` was let through, since the guard knew no folder that an option names from the drive's root. The last round: all 36 checks green |

## The release

| Check | Result |
|---|---|
| the release | run "Release 4918d76" on the merge's commit: decide ("releasing 0.24.0"), build, publish and tag green; on PyPI; the wheel's 133 files are the source's, byte for byte; tag `v0.24.0` made by the run on that commit |
| the pin | `erudition pin 0.24.0` by the work account: "0.24.0 is pinned (was 0.23.0)", above the floor of 0.22.0 |
| the button | a real page in a browser of its own, as the work account, beside an account that 0.23.0 had set up: ready, Install, yes. 0.2 s later "Installing 0.24.0. This page comes back by itself.", after 7 s the page was there in 0.24.0 at the same address and view, after 10 s it said "0.24.0, up to date." and, once, "Erudition 0.24.0 is in use now." No other step |
| a commit with a made-up token (ticket 27), in a scratch repo, from a session that was open before the install | refused: "the commit would add what looks like a token: deploy.py:3 (github-token)", without the token |
| commands that only read (ticket 21) | an `awk` and a `grep` that name an access file run |
| a search over the home folder | refused, with what to do instead |
| lint as the work account | 137 notes: 2 errors, 11 warnings, 210 lines to know |
| `page_speed.py` | nothing changes for a look's time: no file read, no document sent. Home 8 ms in the middle. The largest of 7 project pages 41.0 KB (limit 45). Inputs of the project with most sessions 54 ms (limit 200 ms) |
| Windows | a session of the personal account there: `erudition upgrade` 16.9 s, back 9.2 s, forward 9.6 s; 0.24.0 in PowerShell, `cmd` and Git Bash; the page answers in 0.24.0 at the port it had. The vault's pin had arrived by itself. No other session was open there this time |
| the new hook, Windows | `erudition bootstrap`, once for each of the two accounts: the dry run plans only the `settings.json`, the run adds one entry (git-guard on `PowerShell`) and takes nothing away, a second dry run has nothing to do. Before it `doctor` warned for both accounts and ended with 0; after it the warning is gone |
| back and forward, this Mac | a session of the personal account: `erudition upgrade --back` 4.6 s, `erudition upgrade` 8.4 s, `--check` "0.24.0 installed (pypi), matches the pin". Both accounts' doctors end with 0 before and after, with the same lines. The programs of open sessions ran on |
| the new hook, this Mac | as on Windows: one entry for each account, nothing taken away, the warnings gone |
| `erudition lint --accept-rules`, once | "accepted: 206 rule lines without a check", in one file that the vault's sync committed. 207 lines of L18 before it (two have the same text), 0 after it; the other rules as before |

## The access page, on the real vault

Looked at by a session of the personal account, nothing applied. It shows the other account with its 8 zones and a box each for Read, Write and Log. For a right to write in a zone that the account only read, the plan named the old and new rights and each of the 7 notes that the account could then change, in 0.3 s. "Not now" and "Undo the ticks" put every box back, and what is approved stayed as it was.

## What a person would find unclear

Once the plan shows, nothing beside "Apply" says that nothing has changed yet; a line above the plan had said so before. A box for Log can be ticked for a zone without a project, where it does nothing, and the plan doesn't say that. A zone's row ends its list with "and 1 more", and the plan then counts the notes in a folder that the row counts as one. For a work account the dry run of `bootstrap` doesn't say what it would change in the settings, and the run ends with how to log in, also for an account that is set up. All are in the backlog.
