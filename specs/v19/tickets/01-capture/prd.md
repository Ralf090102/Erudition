# 01 capture

A field in the rail that adds a note to the account's inbox (D2, D3, D4).

## Behaviour

1. Under the search field in the rail, a one-line field labelled "Add to inbox" (placeholder the same words). It shows only when the account has a writable inbox (rule 5).
2. Enter with text holds the capture: the field empties and a toast says "Added to inbox" with **Undo**, for the page's existing `UNDO_MS`. Undo puts the text back in the field and writes nothing. When the window ends, the page sends `POST /api/capture` `{text}`. A page hidden or closed while a capture is held sends it at once (`pagehide`, `sendBeacon`, as drafts do if they do; otherwise the same mechanism drafts use).
3. Enter on an empty or whitespace-only field does nothing. The field takes up to 500 characters; past 400 a muted counter shows how many are left.
4. The server (`capture.py`, new) writes one note:
   - Folder: personal `00-Inbox/`; a work account its own inbox folder, `00-Inbox/<Name>/` as `access_cli` made it. The folder is checked with `view.may(path, "write")`; a refusal goes to the refusal log (`surface="ui"`) and answers 403.
   - Name: the first words of the text up to 60 characters, cut at a word, with characters a filename can't hold on Windows, macOS or Linux (`\ / : * ? " < > |`, control characters, a leading dot, trailing dots and spaces) dropped; empty after that → `Capture`. A name taken → `<name> 2.md`, `3`, ….
   - Body: frontmatter `type: capture`, `captured: <local ISO time with offset>`, `touched_by: [<account>]` (the shape other written notes use), then a blank line and the text as given. A text starting `#` or `---` stays body text (it follows the frontmatter).
   - Written under `logline.vault_lock` with `dailynote.write_atomic`; then the search index update and `commit_write` when `auto_commit` is on, as `objectives.change` does.
   - Answer: `{path}` (vault-relative).
5. "Writable inbox": personal always; a work account when its inbox folder exists and `view.may` allows write. `/api/home`'s rail gives `capture: true|false`.
6. Errors: the toast says why (the route's message; a 503 "Another program is writing to the vault" as today) and the text goes back in the field.

## States

- Sending: the field is disabled until the answer.
- Narrow (< 900 px): the field is in the rail sheet like search.
- Night and day.

## Non-goals

Editing or deleting captures, an inbox view, tags, choosing a project.

## Files

**May touch:** `erudition/capture.py` (new), `erudition/ui.py` (the route, the rail flag), `erudition/home.py` (the rail flag), `erudition/ui_static/rail.js`, `erudition/ui_static/style.css`, `tests/test_capture.py` (new), `tests/test_canary_v6.py`, `tests/test_ui_routes.py`, `tests/fixtures/page/*.json` (rewritten), `scripts/ui_checks/shell.py`.
**Must not touch:** `objectives.py`, `access.py`, `access_cli.py`.

## Depends on

Nothing.
