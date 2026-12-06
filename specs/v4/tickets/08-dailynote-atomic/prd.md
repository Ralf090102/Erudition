# 08 dailynote-atomic (conditional)

**Built only if** one of these fails after 02: 03's reader-during-write invariant (a reader sees an incomplete Daily note), or 04's kill-mid-write assertion (a Daily note no longer parses after a worker is killed). Otherwise the ticket is marked `skipped` on the board with that evidence, and the item stays in `backlog.md`.

**Goal (if built):** a `DailyNote` module owns the section rule, the lock, newline handling and an atomic write (temp file + `os.replace`) for every Daily reader and writer: `logline`, `pending`, and the server's writes to Daily notes. This is the 2026-12-05 architecture review's top deepening candidate.

**Open question it must settle:** `os.replace` changes the file identity Obsidian holds open. A User-check on Windows with the note open decides whether atomic replace is safe; if Obsidian shows a conflict or drops an unsaved edit, fall back to write-in-place under the lock plus fsync, and record why.

**May touch:** `erudition/logline.py`, `pending.py`, `server.py`, a new `erudition/dailynote.py`, their tests. **Must not touch:** `hooks.py`, `git_utils.py`.

**Depends on:** 03, 04.
