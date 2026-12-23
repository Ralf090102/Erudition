# 02 changes

Every open tab learns of a change within 2 seconds, and nothing is read or sent when nothing changed (D5, D6, D7).

## Behaviour

1. **The question.** `POST /api/changes {"page", "thread", "have": {topic: tag}}` → `{"tags": {topic: tag}}`. Topics: `home` (`/api/home`), `active` (`/api/active`), `thread:<id>` (`/api/thread`), `project:<path>` (`/api/project`, its first page). An unknown topic is a 400; one the viewer may not have gets the tag `""`. At most 8 a question. It counts as the page's ping.
2. **A tag** is the first 32 hex digits of the SHA-256 of the document the viewer would get, without the fields that only say when it was built (`generated_at`). So a tag changes only when what this viewer sees changes, and tells an account nothing of what it can't see. The four routes answer with their tag in the header `X-Erudition-Tag`.
3. **Kept documents.** New module `changes.py`: one `Documents` a server keeps the last document by viewer and topic, with the stamps of what it was built from. Asked for a tag or a document whose stamps are unchanged, it answers from what it keeps. Two askers of one document wait for one build. At most 64 are kept; one unasked for 10 minutes goes.
4. **Stamps:** the vault's files (path, `mtime_ns`, size; one walk a second at most, shared by everyone); the files directly in `.erudition/` and in its folders that these documents read (each document's builder names them, and a test fails when one opens a file of `.erudition/` that no stamp covers); the viewer's bound transcripts (`mtime_ns`, size); T3 Code's kept words; the state of the sync and of doctor; the viewer's access lock.
   - A document also gets old by the clock: `active`, `home` and `project` are built again at the earliest moment a thread in them turns idle or drops off, and all of them at local midnight.
   - Building again after a clock moment reads no vault file.
5. **The vault is read once.** New module `vaultscan.py`: `Kept(vault).scan()` gives the `lint.VaultScan` of now, reading only the files whose stamp changed; a note is parsed once per version of its file. `home`, `project`, `objectives`, `reader`'s file list and `memories` in the page's process take it from there. Hooks and commands go on reading for themselves. A parsed note is never changed by its readers (a test compares the kept notes with fresh ones after every route was asked).
6. **The page.** New `live.js`: once a second, while the tab is visible and logged in, it asks for the tags of what the view shows plus `home`, one question at a time, and calls the loader of each topic whose tag differs from its document's. The timers that did this go: `thread.js`'s 5 s, `rail.js`'s 30 s, `home.js`'s follow-ups for `active`. A hidden tab pings as today and asks at once when it is shown. `sync.js`, `settings.js` and doctor's follow-up keep theirs.
   - After three failed questions 01's bar takes over.
   - What arrives is drawn with `drawSoon`: nothing moves while a person types, has text selected or holds a button.
   - A document that keeps changing is asked for at most once every 2 s.
   - Loads that follow a tag use `/api/home?poll=1`: they are no visit.
7. **Waiting threads.** T3 Code is asked about a thread at once, beside its 15 s round, when the thread's transcript shows a question opened or answered or a turn ended since T3's last word; at most once in 2 s a thread.
8. The Log, Memories, Health, Settings, search and the roadmap are read when they are opened, as today.
9. `erudition ui --stats` (hidden, personal or work) prints the running server's counters as JSON: vault files read, vault walks, documents built, documents sent, bytes sent, questions. Numbers only.

## Non-goals

Sending parts of a document; streams or sockets; live hidden tabs; hooks reading through `vaultscan`.

## Files

**May touch:** `erudition/changes.py` (new), `erudition/vaultscan.py` (new), `erudition/ui.py`, `erudition/home.py`, `erudition/project.py`, `erudition/objectives.py`, `erudition/reader.py`, `erudition/memories.py`, `erudition/threadpage.py` (what `active` and `document` say of their clock moments), `erudition/lint.py` (the walk), `erudition/ui_static/live.js` (new), `app.js`, `rail.js`, `home.js`, `thread.js`, `project.js`, `server.js`, `tests/test_changes.py` (new), `tests/test_vaultscan.py` (new), `tests/test_ui_*.py`, `tests/test_home.py`, `tests/test_threadpage.py`, `scripts/ui_check.py`, `scripts/ui_checks/*.py`.
**Must not touch:** `sessions.py`, `commands.py`, `story.js`, `inputsread.py`.

## Depends on

01 (both rewrite `ui.py`'s session and `server.js`).
