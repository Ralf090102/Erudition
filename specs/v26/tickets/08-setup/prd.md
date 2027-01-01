# 08 setup

`erudition bootstrap`, the access commands and the switches for skills and servers can be interrupted anywhere, and the same command again ends what was begun.

How this ticket works, and what goes to the backlog: `plan.md`, "How 04 to 09 work" and D4.

## The operations

The table "Ticket 08" in [writes.md](../../writes.md): `bootstrap` in an empty home, in one that is set up and in one from the version before; the same with `--scope`; `scope add`, `access approve` from the page and the command line, `access export`, `access purge --apply`; a skill and a server switched off, on, and undone. `tests/operations/setup.py` holds them. `claude` is the stand-in that the tests have; that it is killed between two calls is a moment, what it does inside isn't.

Here "moved" also moves the account's config folder and not only the vault.

## What has to be true afterwards

1. **Backups** (backlog, "`bootstrap`, as in 0.24.1"). Two runs in the same second never share a backup's name: the second one's gets `-2`. A backup is written by way of a temp file, so that one of that name is always whole. A backup that is there is never overwritten.
2. **No leftovers.** `bootstrap`'s writer uses `dailynote`'s (04), for settings with the rights they had. What a killed run left beside the settings is swept by the next one after an hour. A file that is read-only leaves none at all.
3. **A read-only manifest** is told in Erudition's words: which file, that it is read-only, and how to change that, not "run it again".
4. **The MCP server's entry** is never gone because the new one couldn't be added: if `claude mcp add` fails after `remove`, the old entry is added again, and the step fails with its reason. If the program is killed in between, the next `bootstrap` adds it, as today, and doctor's line says so until then.
5. **A skill's own folder** that `bootstrap` moved aside is named by the next run, if the first one ended before it could: where it lies now, and that the link stands in its place. If the folder can only be copied and not moved, and a file in it is held, nothing is taken away, and the step says which file.
6. **`scope add` again** makes what is missing: the project's note and the inbox with its `.gitkeep`. Both are written like other notes, so that none is ever half there. An inbox that has other files and no `.gitkeep` is left alone.
7. **`access export`** writes into `<folder>.unfinished` and gives that its name as the last step. The first thing in it is a file `.erudition-export`, which goes right before the last step; by that a run knows such a folder for one of its own and begins it anew, and refuses any other. An empty folder that was there, as today's rule allows, is removed right before the renaming, which Windows asks for. A target that can't be replaced so (a mounted disk's top folder, a link) is refused before anything is written, with the advice to name a folder inside it. The folder that was asked for is there as a whole or not at all, and a second run isn't refused because the first was killed.
8. **`access purge --apply`** interrupted and run again removes what is left, and its report says how much was there this time.
9. **Undoing a switch** (`contextsettings.undo`): killed after the setting changed and before the record was marked, a second press marks it and says that it is undone. Today it says "changed since". The record is marked by what the setting is now, so that no record stands that says "on" of something that is off.
10. **A config folder that went away meanwhile** isn't made again at its old place: `dailynote.make_in`'s rule holds for the folder above it too. `bootstrap` may make `~/.claude`, and nothing above the home.
11. **Played first: a manifest** that turns out invalid when it is read back is put back, also when the program is killed in between: by the next access command, which finds the backup that was made for that. If a play shows that no valid plan can lead there, this point is struck out.

## Non-goals

What `claude` itself writes; linking the agent folders (D6); `scope remove` (backlog); a command that undoes a whole `bootstrap`.

## Edge cases

A settings file that only its owner may read, and one behind a link; CRLF; a home on another disk than the vault; `--dry-run` at every step (it writes nothing); `bootstrap` beside a running session that changes the settings; two `bootstrap` at once; a skill whose link is broken; Windows without the right to make links (junctions); an account whose folder has never been used; an export into an empty folder, into a mounted disk, and beside a `.unfinished` folder that a person made.

## Files

**May touch:** `erudition/bootstrap.py`, `erudition/access_cli.py`, `erudition/access_plan.py`, `erudition/accesspage.py`, `erudition/access.py`, `erudition/denyrules.py`, `erudition/contextsettings.py`, `tests/operations/setup.py`, `tests/operations/setup.seen`, `tests/test_bootstrap.py`, `tests/test_bootstrap_scope.py`, `tests/test_access_cli.py`, `tests/test_access_plan.py`, `tests/test_access_at_once.py`, `tests/test_access_runs.py`, `tests/test_scope_cli.py`, `tests/test_denyrules.py`, `tests/test_contextsettings.py`, `tests/test_claude_md_refresh.py`, `specs/v26/`.
**Must not touch:** `tests/moments.py`, `erudition/door.py`, `erudition/ui.py`, `erudition/upgrade.py`, `erudition/versions.py`, `erudition/dailynote.py`, `erudition/doctor.py`, `README.md`, `specs/board.md`, `specs/backlog.md`.

## Depends on

07. Released as 0.33.0 with 09.
