# 04 notes

Whatever interrupts a write of a note, a Log line, a memory, a capture, an objective, a pin or a rendered view: the note is the old one or the new one, the answer is true, and doing it again ends where it should have.

How this ticket works, and what goes to the backlog: `plan.md`, "How 04 to 09 work" and D4.

## The operations

The table "Ticket 04" in [writes.md](../../writes.md), and both ways in where there are two (an agent's tool and the page). `tests/operations/notes.py` holds them, each also as a work account where one may do it. Its `NOT_PLAYED` is empty at the end, or each line says why it can't be played.

## What has to be true afterwards

1. **`save_memory` again** (D19). Called with the same type, name, description, content and sessions as a memory that is there, and without `overwrite`, it answers `Written: <path> (it was there already)` and adds the line in `MEMORY.md` if that is missing. The day in `updated:` doesn't count as a difference and isn't changed. With any other content it refuses as today. Today a kill between the note and its line leaves a memory that no index names, and each retry says "already exists".
2. **A capture sent again** isn't written twice when its note was edited meanwhile. The page repeats a capture under the same id until it has an answer. Today a kill after the note and before its second mark, and an edit of the note in between, make a second one. The list of ids keeps the second at which each was captured, and a note at the promised path with `type: capture` and that very `captured:` is this one, whatever its text is. A note that was also moved meanwhile isn't found; that goes to the backlog.
3. **Rendered views** (CURRENT, Dashboard, Installed, hotspots) are written like every other note, by `dailynote.write_atomic`. Today they go through `<note>.tmp` beside the note, which a kill leaves there and the next commit takes along. What older versions left (`CURRENT.md.tmp` and the like, by the exact names from the interface) is deleted at the next render, also when it was committed, if its text begins as that view does. Any other file of such a name stays.
4. **`.erudition/.gitignore`** is whole or is written anew: what counts is that a line of it is `*`, and not that it isn't empty.
5. **No leftovers.** `dailynote._drop_leftovers` knows every temp name that Erudition has given since 0.25, in the folders where they were made. `dailynote` also offers the writing of a file that only this user may read, with the rights from its first byte on, so that 08 and 09 can put theirs on it.
6. **A Log line with half of a character** is written with the sign for an unknown character in its place, as `logline.neutralise` does for what comes from a transcript. Today `append_log_line` ends in an encoder's error and logs nothing.
7. **A Daily is never begun without its template** because the template is held: the writer waits for it as for any file, and then says that nothing was written. A template that isn't there is no template, as today.
8. **The answers.** After any of the four interruptions that the program survives, the answer names what was done and what wasn't ("Written: …; not indexed: …"), in the words that exist. An answer never says "Written" of something that isn't there, nor "nothing was written" when a part was.

## Non-goals

Drafts and the digest (05); two people in the same note; a new check of `MEMORY.md` by lint; the way a memory is deleted and brought back, which is played at every moment today and only joins the tool.

## Edge cases

`MEMORY.md` is missing, is held, or has a line of that file already with another text; a memory folder that is a link; a vault without an interface; a vault without `.erudition/`; a note on another disk; a note that is read-only; `auto_commit` on, with git held; a capture during a move of the vault; the same capture from two tabs at once; a view that somebody has open in Obsidian.

## Files

**May touch:** `erudition/dailynote.py`, `erudition/server.py`, `erudition/capture.py`, `erudition/memories.py`, `erudition/objectives.py`, `erudition/pins.py`, `erudition/render.py`, `erudition/search_index.py`, `erudition/notewrite.py`, `erudition/logline.py`, `erudition/home.py`, `erudition/memoryuse.py`, `tests/operations/notes.py`, `tests/operations/notes.seen`, `tests/test_dailynote.py`, `tests/test_server.py`, `tests/test_capture.py`, `tests/test_memories.py`, `tests/test_objectives.py`, `tests/test_pins.py`, `tests/test_render_current.py`, `tests/test_render_dashboard.py`, `tests/test_render_installed.py`, `tests/test_search_index.py`, `tests/test_logline.py`, `tests/test_home.py`, `tests/test_memoryuse.py`, `tests/test_access_at_once.py`, `specs/v26/`.
**Must not touch:** `erudition/pending.py`, `erudition/state.py`, `erudition/digest.py`, `erudition/verdicts.py`, `erudition/gitsource.py`, `erudition/lint.py`, `erudition/ui.py`, `tests/operations/drafts.py`, `tests/test_written_back.py`, `README.md`, `specs/board.md`, `specs/backlog.md`.

## Depends on

03. Released as 0.31.0 with 05.
