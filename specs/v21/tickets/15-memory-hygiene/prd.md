# 15 memory-hygiene

The Memories view says which memories nearly repeat each other and which no thread has opened, and leaves the rest to the person (D14).

## Behaviour

1. **Nearly the same.** Two memories the viewer sees, in any of their places, whose texts share at least 60% of their runs of three words (letter case, punctuation, frontmatter and links' brackets aside; Jaccard), or that have the same title. A memory under 12 words is compared by title only. The mirror's own copies are no second memory, as today. Pairs that hang together form one group.
2. **Not opened.** A memory older than 60 days that no session of the viewer's accounts on this machine opened in the last 60: through the read tools, a shell command, or as something the program attached; a subagent's reads count once 14 is in. "Older" goes by its `created` date, or the file's own time without one. A copy the mirror put in a project's folder counts for the vault's memory. The index (`MEMORY.md`) naming it doesn't count.
   - Also opened (2026-12-24, counted on 280 real sessions): by a shell command that names the memory's folder without spelling out which files it read (a glob, a variable, a loop, a script), a bare listing aside; as an @ mention or a changed file that the program showed again; by a session that changed or saved it. When it can't be told, it counts as opened, since a Delete stands beside the words.
   - The configured start note and the interface's threads file are never listed: every session gets them.
   - Said only when the sessions here reach back 60 days; else the group says "This machine keeps sessions for 34 days, too few to tell."
   - The words claim only what is known: "Not known to have been opened by a thread on this machine in 60 days", and under it "A search through a whole folder, or a script, may have read one unseen."
   - **What isn't seen.** No reader of shell commands is complete, and these stay (the README takes this list over):
     - a search from a folder above that doesn't name the memory folder: `rg word notes`, `git -C notes diff`, `gci notes -Recurse | sls word`;
     - a name put together from pieces, or read from a list or a file; in PowerShell also by `[IO.Path]::Combine` with a variable, `-replace` and `-split`;
     - what `cmd /c` makes of a name itself: its loops (`for /r`, `%d`) and `^`. A plain path in one is seen;
     - another name for the folder that a container (`docker run -v`), a drive (`New-PSDrive`, `subst`) or a link made in the same command gives it;
     - a script written in one call and run in a later one.
   - What the reader can't tell apart counts as opened, so a memory can also be missing from the list: a PowerShell property or variable that hides which folder is meant counts for every folder of that name.
3. New module `memoryuse.py`: which memory each session opened, read in the background and kept by stamp, as `inputsread.Comparison` does for inputs. `POST /api/memory-tidy {}` → `{"state": "reading" | "ready", "same": [[id, …], …], "unopened": [id, …], "days": N, "kept": N}`. A group's id is the first 16 hex digits of the SHA-256 of its memories' ids, sorted. `POST /api/memory-keep {"id": <memory or group>, "keep": true | false}` → the same answer as `/api/memory-tidy`; an id the viewer has no memory or group for is a 404; `{"all": true, "keep": false}` brings every kept one back.
4. **The page.** Above the list, "To tidy" with a count, closed at first: the groups side by side, each memory with its place, its date and its text folded, and the buttons the list has (open, edit, delete with undo and the 30-day trash); then the unopened ones, with Delete and Keep. "Keep" hides that memory, or that group, from "To tidy" for 180 days or until its text changes; "N kept" brings them back.
   - Merging is by hand: edit the one, delete the other.
   - Reading: "Looking through sessions". Nothing to tidy: "Nothing to tidy." Failure: the reason, and the list below stands.
5. **Kept:** `.erudition/memory-keep/<account>/<id>.json`, one file a memory or group, dropped when it runs out.
   - **A file that another program holds** is waited for (5 s) and then called busy, never gone: Edit and Delete say so, and the list says that it couldn't look when something kept might depend on the held memory. A kept group is never shown as not kept.
6. **Accounts:** an account sees its own memories and those of the vault it may read, and only its own sessions are read for it. A group never holds, counts or hints at a memory it can't see. What it can't write has no Delete.

## Non-goals

Contradictions; a merge by a model; deleting by itself; counting other machines' sessions; a lint rule.

## Files

**May touch:** `erudition/memoryuse.py` (new), `erudition/memories.py`, `erudition/ui.py` (two routes), `erudition/ui_static/memories.js`, `views.css`, `tests/test_memoryuse.py` (new), `test_memories.py`, `scripts/ui_checks/views.py`.
**Must not touch:** `sessions.py`, `inputsread.py`, `memory_sync.py`, `lint.py`, `home.py`, `upgrade.py`.

## Depends on

06. Beside 09 and 14 it shares no product file.
