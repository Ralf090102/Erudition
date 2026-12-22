# 01 capture

A field in the rail that adds a note to the account's inbox (D2, D3, D4, D15).

## Behaviour

1. Under the search field in the rail, a one-line field labelled "Add to inbox" (placeholder the same words). Like search, it is static in `index.html` (the rail body is rebuilt by `replaceChildren`; a field drawn there would lose its text and focus). It is hidden unless `/api/home`'s rail says `capture: true` (rule 7).
2. Enter with text holds the capture: the field empties and `toasts.notify("Added to inbox", "Undo", …)` shows for the page's existing `UNDO_MS`. When the window ends, the page sends `POST /api/capture` `{id, text}`, `id` a random id made when the capture was held.
   - **Undo** cancels the send and puts the held text back at the start of the field, before anything typed since, with one space between.
   - **A second Enter while one is held** sends the held one at once and holds the new one.
   - **The page closing** (`pagehide`), and a new login link opened in the tab (`hashchange`), send every capture that is held or not yet answered with `call(path, body, true)` (a keepalive `fetch` carrying the page's key), as `drafts.sendWaiting` does from `app.js`. A capture sent twice this way carries the same id (rule 5).
   - **Signing out** sends held captures and waits for their answers before the key ends.
   - **A login that ended, or an account that lost its access**, drops held captures with everything else typed. `server.js` `startOver` blanks this field as it blanks search: another login's words may not stay.
3. Enter on an empty or whitespace-only field does nothing. The field takes up to 500 characters; past 400 a muted counter shows how many are left. Pasted newlines become spaces.
4. The server (`capture.py`, new) writes one note:
   - **Folder.** Personal: `00-Inbox/`. Any other account: the entry that starts with `00-Inbox/` in the `notes` of its own zone, `professional/<account>` (as `access_cli` made it, e.g. `00-Inbox/Acme`); no such zone, no such entry, or more than one means no inbox. An inbox in a zone it shares is never used (D15). The folder is resolved and must lie inside the vault (as `objectives._readable` checks) and pass `view.may(<folder>/<name>.md, "write")`; a refusal goes to the refusal log (`surface="ui"`) and answers 403.
   - **Name.** `YYYY-MM-DD HHmm <words>.md`, local time, `<words>` the text's first words up to 60 characters, cut at a word. Dropped from the name (kept in the body): `\ / : * ? " < > | # ^ [ ]`, control characters, a leading dot, trailing dots and spaces. A `<words>` that is a Windows device name (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`) or empty becomes `Capture`. A name taken in the folder (compared case-insensitively) gets ` 2`, ` 3`, ….
   - **Body.** Frontmatter `type: capture` and `captured: <local ISO time with offset>`, then a blank line and the text, with any newline the server receives turned into a space. A text starting `#` or `---` stays body text. `touched_by` is whatever `notewrite.provenance(vault, "", text, view, rel)` gives: no key for personal, and none for a work account inside its own zone, which is where its inbox lies.
   - **Written** under `logline.vault_lock` with `dailynote.write_atomic`; then the search index update and `commit_write` when `auto_commit` is on, as `objectives.change` does.
   - **Answer:** `{path}` (vault-relative). 400 for an empty text or one over 500 characters; 403 refused; 503 "Another program is writing to the vault" as today.
5. **Repeat** (D12). `.erudition/captures/<account>.json` (`personal.json` for personal; written atomically, the newest 200 ids) maps an id to its path. Under the vault lock: a known id whose note exists answers that path and writes nothing; a known id whose note is missing writes it at that path; an unknown id picks its name, records the id and the path, then writes the note. A crash between those two steps leaves an id without a note, which the next request with that id repairs; it never leaves a note that a repeat would write again.
6. Errors: the toast says why (the answer's message) and the text goes back in the field as Undo puts it. It keeps its id: sent again unchanged, it goes with the same one, since the note may have been written and only the answer lost. Once edited, it gets a new id.
7. `capture: true` in `/api/home`'s rail when the account has an inbox folder that exists and may be written (rule 4).

## States

- Sending: nothing changes; the field stays free for the next capture.
- Narrow (< 900 px): the field is in the rail sheet, under search.
- Night and day.

## Non-goals

Editing or deleting captures, an inbox view, tags, choosing a project. Captures are read where the inbox is read today: in Obsidian, and by the vault's own skills.

## Files

**May touch:** `erudition/capture.py` (new), `erudition/ui.py` (the route), `erudition/home.py` (the rail flag), `erudition/ui_static/index.html`, `erudition/ui_static/rail.js`, `erudition/ui_static/app.js` (`pagehide`, `hashchange`), `erudition/ui_static/server.js` (`startOver` blanks the field), `erudition/ui_static/settings.js` (`signOut` sends first), `erudition/ui_static/style.css`, `tests/test_capture.py` (new), `tests/test_canary_v6.py` (its own section), `tests/test_ui_routes.py`, `tests/fixtures/page/*.json` (rewritten), `scripts/ui_checks/shell.py`.
**Must not touch:** `objectives.py`, `access.py`, `access_cli.py`, `notewrite.py`, `tests/access_world.py` (many suites count its zones; `test_capture.py` adds the shared inbox zone to its own table).

## Depends on

Nothing.
