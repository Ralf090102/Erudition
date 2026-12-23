# 02 changes

The server can say "has anything changed?" in a few milliseconds, and reads the vault once for every tab (D6, D7). The page uses it in 25.

## Behaviour

1. **The question.** `POST /api/changes {"page", "thread", "have": {topic: tag}}` → `{"tags": {topic: tag}}`. Topics: `home` (`/api/home`), `active` (`/api/active`), `thread:<id>` (`/api/thread`), `project:<path>` (`/api/project`, its first page). `settings:<id>` (`/api/context-settings` of a thread). An unknown topic is a 400. The tag `""` means there is nothing to load; it is given alike for what the viewer may not have, for what isn't there and for a thread bound to nobody. At most 8 a question. It counts as the page's ping.
2. **A tag** is the first 32 hex digits of the SHA-256 of the document the viewer would get, without `generated_at`. No document holds an age: it holds the time, and the page says how long ago that was (doctor's and lint's age in hours go this way). So a tag changes only when what this viewer sees changes, and tells an account nothing of what it can't see. The routes answer with their tag in the header `X-Erudition-Tag`, and that is the tag the next question gives when nothing changed, for a visit of Home as well.
3. **Kept documents.** New module `changes.py`: one `Documents` a server keeps the last document by viewer and topic, with the stamps of what it was built from. Asked for a tag or a document whose stamps are unchanged, it answers from what it keeps. Two askers of one document wait for one build. At most 64 are kept; one unasked for 10 minutes goes. Home asked for without `poll=1` is a visit: it is always recorded, whatever is kept.
4. **Stamps** cover every file a document is built from; each document's builder names them, and a test fails when one opens a file that no stamp covers. They are: the vault's files (path, `mtime_ns`, size; one walk a second at most, shared by everyone); the files of `.erudition/` that are read; memories in config folders outside the vault; the `specs/` files of the projects' repos; the settings files of a thread's account; the viewer's bound transcripts; T3 Code's kept words; the state of the sync and of doctor; the viewer's access lock.
   - A document also gets old by the clock: `active`, `home`, `project` and `thread:<id>` are built again at the earliest moment a thread in them changes state by time alone (idle, dropped off, no longer just started, a word of T3 Code's that ran out), and all of them at local midnight.
   - Building again after a clock moment reads no vault file.
5. **The vault is read once.** New module `vaultscan.py`: `Kept(vault).scan()` gives the `lint.VaultScan` of now, reading only the files whose stamp changed; a note is parsed once per version of its file. `home`, `project`, `objectives`, `reader`'s file list and `memories` in the page's process take it from there. Hooks and commands go on reading for themselves. A parsed note is never changed by its readers (a test compares the kept notes with fresh ones after every route was asked).
6. **Home answers in under 50 ms** after one note's change, on the user's vault and, held to the machine's pace, on a built one of 1,000 notes (D7).
7. Until 25 the page asks as it does today and gets the same documents faster.
8. `erudition ui --stats` (hidden, personal or work) prints the running server's counters as JSON: vault files read, vault walks, documents built, documents sent, bytes sent, questions. Numbers only.

## Non-goals

The page's side (25); sending parts of a document; streams or sockets; hooks reading through `vaultscan`.

## Files

**May touch:** `erudition/changes.py` (new), `erudition/vaultscan.py` (new), `erudition/ui.py`, `erudition/home.py`, `erudition/project.py`, `erudition/objectives.py`, `erudition/reader.py`, `erudition/memories.py`, `erudition/threadpage.py` (what `active` and `document` say of their clock moments), `erudition/lint.py`, `erudition/logline.py`, `erudition/pending.py`, `erudition/render.py`, `erudition/access.py` (each: only to take the notes it reads from its caller), `erudition/ui_static/health.js`, `home.js` (saying an age), `tests/test_changes.py` (new), `tests/test_vaultscan.py` (new), `tests/test_ui_*.py`, `tests/test_home.py`, `tests/test_threadpage.py`, `scripts/ui_check.py`.
**Must not touch:** `sessions.py`, `commands.py`, `inputsread.py`, the other files of `ui_static/`. What access decides stays as it is.

## Depends on

01 (both change `ui.py`'s session).
