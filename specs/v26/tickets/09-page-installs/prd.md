# 09 page-installs

What the page's server keeps for itself, a pairing of two machines, and an install: each is whole or not there, and nothing secret stays behind.

How this ticket works, and what goes to the backlog: `plan.md`, "How 04 to 09 work" and D4.

## The operations

The table "Ticket 09" in [writes.md](../../writes.md): a server that starts, one that takes over, a login made and ended, the switch for other machines on and off, a pairing from both sides, one that is ended, each of the page's settings, a thread bound to an account, doctor's run, an install forward, one back, one that fails, a version taken away, and an old install of uv's (from before 0.22) moved over. `tests/operations/page.py` holds them. The installs' own tests kill at every named step already; they join the tool where it can stop them more finely, and uv itself stays a stand-in.

## What has to be true afterwards

1. **A pairing is whole or can be made whole.** The visitor keeps the new secret before it sends the code, beside the old one and in a form that 0.32.0 passes over. Once the host has said yes, the new one takes the old one's place. Killed in between, the next press on the machine's name tries both, and keeps the one that the host knows. So no machine stands in the host's list that can't come in, and none that could come in before is locked out.
2. **Nothing secret is left behind.** `door.write_private` uses the writer of 04 for files that only this user may read. The temp files of older versions (`.ui-*-<number>.tmp` in `.erudition/`) are deleted by the server's next start, if the process of that number is gone or didn't make them. The list in `ui._begin_as_a_copy` also names these temp files, so that a copied vault doesn't keep them.
3. **The log of an upgrade** isn't lost when its file is held: the line is added at the end, and the earlier ones aren't written again. What the page reads stays in the same form.
4. **Files that are held** (backlog, as in 05), each played first:
   - a server that starts while the list of logins is held waits for it, and never writes one anew without the others
   - a second server doesn't start on another port while `ui.json` is held: the start waits, and then says which file is in use
   - the page says "can't be read now" of its settings while their file is held, in place of showing the defaults as if they were set; nothing is saved over them
   - "no looks for new versions" holds while its file can't be read
5. **The other machines' logins** don't end because the switch's file was held for more than five seconds (backlog, "A switch's file that is held just after it changed"): what the server knew last counts until the file can be read, but for a switch that was turned off at this very machine, which ends them at once, as today.
6. **Small files that are made again** (the cache of context splits, the sizes, doctor's last result, the steps of an install): a damaged or half one counts as none, and no temp file of theirs is left for good.
7. **An install of uv's from before 0.22** that was ended while the old folder stood aside: `erudition` may not start then, so the way out is the one line of `upgrade.MEND`. That line works from that state; if a play shows that it doesn't, it is cured.

## Non-goals

How the page looks; a pairing that is ended by a stranger's "no" (backlog, "Another machine's page"); two machines switched at the same second; uv, Tailscale and the browser themselves; going back to a version before 0.25.

## Edge cases

A server of 0.32.0 on the other machine, for each step of 1; the pairing's code used up; two tabs that pair at once; the home on a disk that is full; a vault that is moved in the middle of an install; an install beside an open page on Windows; a second user of the same computer, who mustn't be able to read any of these files at any moment.

## Files

**May touch:** `erudition/door.py`, `erudition/ui.py`, `erudition/threadpage.py`, `erudition/sessions.py`, `erudition/updates.py`, `erudition/upgrade.py`, `erudition/versions.py`, `erudition/installsteps.py`, `erudition/doctor.py`, `erudition/ui_static/`, `tests/operations/page.py`, `tests/operations/page.seen`, `tests/test_door.py`, `tests/test_ui_accounts.py`, `tests/test_ui_server.py`, `tests/test_ui_routes.py`, `tests/test_ui_static.py`, `tests/test_page_data.py`, `tests/test_threadpage.py`, `tests/test_sessions.py`, `tests/test_updates.py`, `tests/test_upgrade.py`, `tests/test_versions.py`, `tests/test_doctor.py`, `tests/test_canary_v6.py`, `scripts/ui_checks/`, `specs/v26/`.
**Must not touch:** `tests/moments.py`, `erudition/bootstrap.py`, `erudition/access_cli.py`, `erudition/access_plan.py`, `erudition/contextsettings.py`, `erudition/dailynote.py`, `erudition/launcher/`, `README.md`, `specs/board.md`, `specs/backlog.md`.

In `erudition/ui_static/` only the words of 4's third point change.

## Depends on

07. Released as 0.33.0 with 08.
