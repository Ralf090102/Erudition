# 01 capture

A field in the rail that adds a note to the account's inbox (D2, D3, D4).

## Behaviour

1. Under the search field in the rail, a one-line field labelled "Add to inbox" (placeholder the same words). Like search, it is static in `index.html` (the rail body is rebuilt by `replaceChildren`; a field drawn there would lose its text and focus). It is hidden unless `/api/home`'s rail says `capture: true` (rule 6).
2. Enter with text holds the capture: the field empties and `toasts.notify("Added to inbox", "Undo", …)` shows for the page's existing `UNDO_MS`. When the window ends, the page sends `POST /api/capture` `{id, text}`, `id` a random id made when the capture was held.
   - **Undo** cancels the send and puts the held text back at the start of the field, before anything typed since, with one space between.
   - **A second Enter while one is held** sends the held one at once and holds the new one.
   - **The page closing** (`pagehide`) sends every held capture with `call(path, body, true)` (a keepalive `fetch` carrying the page's key), as `drafts.sendWaiting` does from `app.js`.
   - **Signing out** sends held captures first.
3. Enter on an empty or whitespace-only field does nothing. The field takes up to 500 characters; past 400 a muted counter shows how many are left. Pasted newlines become spaces.
4. The server (`capture.py`, new) writes one note:
   - **Folder.** Personal: `00-Inbox/`. Any other account: its zone's `notes` entry that starts with `00-Inbox/` (as `access_cli` made it, e.g. `00-Inbox/Acme`); none, or more than one, means no inbox. The folder is resolved and must lie inside the vault (as `objectives._readable` checks) and pass `view.may(<folder>/<name>.md, "write")`; a refusal goes to the refusal log (`surface="ui"`) and answers 403.
   - **Name.** `YYYY-MM-DD HHmm <words>.md`, local time, `<words>` the text's first words up to 60 characters, cut at a word. Dropped from the name (kept in the body): `\ / : * ? " < > | # ^ [ ]`, control characters, a leading dot, trailing dots and spaces. A `<words>` that is a Windows device name (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`) or empty becomes `Capture`. A name taken in the folder (compared case-insensitively) gets ` 2`, ` 3`, ….
   - **Body.** Frontmatter `type: capture` and `captured: <local ISO time with offset>`, then a blank line and the text, with any newline the server receives turned into a space. A text starting `#` or `---` stays body text. `touched_by` is whatever `notewrite.provenance(vault, "", text, view, rel)` gives: no key for personal, and none for a work account inside its own zone, which is where its inbox lies.
   - **Written** under `logline.vault_lock` with `dailynote.write_atomic`; then the search index update and `commit_write` when `auto_commit` is on, as `objectives.change` does.
   - **Repeat.** The id and the path it wrote are kept in `.erudition/captures/<account>.json` (written atomically, the newest 200 ids); a request with a known id answers that path and writes nothing.
   - **Answer:** `{path}` (vault-relative). 400 for an empty text or one over 500 characters; 403 refused; 503 "Another program is writing to the vault" as today.
5. Errors: the toast says why (the answer's message) and the text goes back in the field as Undo puts it.
6. `capture: true` in `/api/home`'s rail when the account has an inbox folder that exists and may be written (rule 4).

## States

- Sending: the field is disabled until the answer.
- Narrow (< 900 px): the field is in the rail sheet, under search.
- Night and day.

## Non-goals

Editing or deleting captures, an inbox view, tags, choosing a project.

## Files

**May touch:** `erudition/capture.py` (new), `erudition/ui.py` (the route), `erudition/home.py` (the rail flag), `erudition/ui_static/index.html`, `erudition/ui_static/rail.js`, `erudition/ui_static/app.js` (pagehide), `erudition/ui_static/style.css`, `tests/test_capture.py` (new), `tests/test_canary_v6.py` (its own section), `tests/test_ui_routes.py`, `tests/fixtures/page/*.json` (rewritten), `scripts/ui_checks/shell.py`.
**Must not touch:** `objectives.py`, `access.py`, `access_cli.py`, `notewrite.py`.

## Depends on

Nothing.
