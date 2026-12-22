# 01 capture

A field in the rail that adds a note to the account's inbox (D2, D3, D4, D15).

## Behaviour

1. Under the search field in the rail, a one-line field labelled "Add to inbox" (placeholder the same words). Like search, it is static in `index.html` (the rail body is rebuilt by `replaceChildren`; a field drawn there would lose its text and focus). It is hidden unless `/api/home`'s rail says `capture: true` (rule 7); while that answer is an error, it stays as it was.
2. Enter with text holds the capture: the field empties and `toasts.notify("Added to inbox", "Undo", …)` shows for the page's existing `UNDO_MS`. When the window ends, the page sends `POST /api/capture` `{id, text}`, `id` a random id made when the capture was held. Whatever sends a capture, its toast goes at that moment: one that was sent can't be undone (`toasts.js` learns to withdraw a toast by its key).
   - **Undo** cancels the send and puts the held text back at the start of the field, before anything typed since, with one space between.
   - **A second Enter while one is held** sends the held one at once and holds the new one.
   - **The page closing** (`pagehide`), and a new login link opened in the tab (`hashchange`), send every capture that is held or not yet answered with `call(path, body, true)` (a keepalive `fetch` carrying the page's key), as `drafts.sendWaiting` does from `app.js`. A capture sent twice this way carries the same id (rule 5).
   - **Signing out** sends held captures and waits for their answers before the key ends. If one fails, one entered meanwhile included, the sign-out stops, the text goes back in the field and the toast says why. Once all have arrived the field takes no more.
   - **A login that ended, or an account that lost its access**, drops held captures with everything else typed. `server.js` `startOver` blanks this field as it blanks search: another login's words may not stay.
3. Enter on an empty or whitespace-only field does nothing. The field takes up to 500 characters; past 400 a muted counter shows how many are left. Pasted newlines become spaces. Text put back (Undo, rule 6) that makes the field longer than 500 is kept whole, and Enter does nothing until it fits.
4. The server (`capture.py`, new) writes one note:
   - **Folder.** Personal: `00-Inbox/`. Any other account: the entry that starts with `00-Inbox/` in the `notes` of its own zone, `professional/<account>` (as `access_cli` made it, e.g. `00-Inbox/Acme`); no such zone, no such entry, or more than one means no inbox (an entry for a single `.md` note isn't a folder and doesn't count). An inbox in a zone it shares is never used (D15). A folder that doesn't exist is made. The folder is resolved and must lie inside the vault (as `objectives._readable` checks), for an account still in its own zone (a link to the shared inbox is a shared inbox), and pass `view.may(<folder>/<name>.md, "write")`; a refusal goes to the refusal log (`surface="ui"`) and answers 403.
   - **Name.** `YYYY-MM-DD HHmm <words>.md`, local time, `<words>` the text's first words up to 60 characters, cut at a word; a longer first word, such as an address, is cut at 60. Dropped from the name (kept in the body): `\ / : * ? " < > | # ^ [ ]`, control characters, a leading dot, trailing dots and spaces. A `<words>` that is a Windows device name (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`) or empty becomes `Capture`. A name taken in the folder (compared case-insensitively), or recorded for a capture not yet written (rule 5), gets ` 2`, ` 3`, …. Two accounts that capture the same words in the same minute make two notes of one name, which lint L6 reports; that is accepted, since avoiding it means looking at notes the account can't see (D2).
   - **Body.** Frontmatter `type: capture` and `captured: <local ISO time with offset>`, then a blank line and the text, with any newline the server receives turned into a space. A text starting `#` or `---` stays body text. `touched_by` is whatever `notewrite.provenance(vault, "", text, view, rel)` gives: no key for personal, and none for a work account inside its own zone, which is where its inbox lies.
   - **Written** under `logline.vault_lock` with `dailynote.write_atomic`; then the search index update and `commit_write` when `auto_commit` is on, as `objectives.change` does. A capture that was written then asks the syncer, as `ui.py` `_changed` does for every other change.
   - **Answer:** `{state, path, warnings}`, as every other change answers: `state` is `done`, or `kept` for a repeat (rule 5), `path` vault-relative, `warnings` what failed after the write (index, commit; fixed sentences for an account). The page says the warnings in a toast, as it does for every other change. 400 for an empty text or one over 500 characters; 403 refused; 503 "Another program is writing to the vault" as today.
5. **Repeat** (D12). `.erudition/captures/<account>.json` (`personal.json` for personal; written atomically, the newest 200 ids) maps an id to its path and whether it was written. Under the vault lock, an unknown id picks its name, records the id and the path as unwritten, writes the note, then marks it written. A repeat of a written id answers its path and writes nothing, even when the note was moved or deleted since. A repeat of an unwritten id, left by a crash, finds its note there and marks it, or writes it at the recorded path; a note there that holds another text came from elsewhere since, so the capture gets a new name.
6. Errors. When no answer came at all, the note may have been written, so the page sends the same id and text once more before it gives up. After that, or when the answer is an error, the toast says why (the answer's message) and the text goes back in the field as Undo puts it. Sent again unchanged, it goes with the same id; once edited, with a new one. Accepted: a page that closes while another program holds the vault for longer than the lock's wait loses its capture, since nobody is left to read the 503.
7. `capture: true` in `/api/home`'s rail when the account has an inbox entry it may write to (rule 4), whether or not the folder exists yet.

## States

- Sending: nothing changes; the field stays free for the next capture.
- Narrow (< 900 px): the field is in the rail sheet, under search. Enter closes the sheet, as search does, so the toast can be reached; Undo opens it again with the focus in this field.
- Night and day.

## Non-goals

Editing or deleting captures, an inbox view, tags, choosing a project. Captures are read where the inbox is read today: in Obsidian, and by the vault's own skills.

## Files

**May touch:** `erudition/capture.py` (new), `erudition/ui.py` (the route), `erudition/home.py` (the rail flag), `erudition/ui_static/index.html`, `erudition/ui_static/capture.js` (new: the field, what is held and what is on its way), `erudition/ui_static/rail.js` (the flag, and the sheet others may open), `erudition/ui_static/app.js` (`pagehide`, `hashchange`), `erudition/ui_static/server.js` (`startOver` blanks the field), `erudition/ui_static/settings.js` (`signOut` sends first), `erudition/ui_static/toasts.js` (withdraw a toast), `erudition/ui_static/style.css`, `tests/test_capture.py` (new), `tests/test_canary_v6.py` (its own section), `tests/test_ui_routes.py`, `tests/fixtures/page/*.json` and the examples in `specs/v17/evidence/page-data.md` (rewritten), `scripts/ui_checks/shell.py`.
**Must not touch:** `objectives.py`, `access.py`, `access_cli.py`, `notewrite.py`, `tests/access_world.py` (many suites count its zones; `test_capture.py` adds the shared inbox zone to its own table).

## Depends on

Nothing.
