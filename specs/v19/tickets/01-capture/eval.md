# 01 capture: eval

## Checks

1. **Claude-runs.** `tests/test_capture.py`, each case failing before `capture.py` exists:
   - personal writes `00-Inbox/<date time words>.md` with the frontmatter and body and no `touched_by`;
   - acme writes under `00-Inbox/Acme/`, no `touched_by`;
   - acme that may also write a `shared/inbox` zone (`00-Inbox/Shared`) still writes under `00-Inbox/Acme/`; with only the shared one it has no inbox;
   - an account whose own zone has no inbox entry, or two, one whose folder resolves outside the vault (a link), or one with read only, is refused (403) and a refusal is logged;
   - a name clash differing only in case gives ` 2`; a text of only unsafe characters gives `… Capture.md`; `con` gives `… Capture.md`; `a:b?#[x]` is cleaned; a first word of 90 characters is cut at 60;
   - a missing inbox folder is made;
   - over 500 characters, or empty, answers 400; a newline in the request body becomes a space;
   - the same id twice writes one file and answers the same path both times;
   - a crash after the id is recorded and before the note is written (the write made to raise): the same id again writes the note once, at the recorded path, and another capture with the same words in between gets ` 2`; a crash after the write and before the mark: the same id again writes nothing;
   - a written note deleted, then the same id again: the same path, no file;
   - a written capture asks the syncer once; a repeat and a refusal don't.
2. **Claude-runs.** Concurrency: two captures with the same text and different ids at once both land (` 2`), under the vault lock; two requests with one id at once write one file.
3. **Claude-runs.** `erudition lint` on a test vault that declares note types, `capture` among them, and accounts, and already holds a note with the capture's words as its name: no new finding after a run of captures as personal and acme, no two with the same words.
4. **Claude-runs.** Page check:
   - Enter → toast with Undo → Undo puts the text back and no file exists after `UNDO_MS` + 1 s;
   - Enter → wait → the file exists;
   - Enter, type more, Undo → the held text first, a space, then the typed text;
   - Enter twice with two texts → the first file exists at once and its toast is gone;
   - text typed while a slow answer is on its way stays in the field, with the focus;
   - Enter, then close the page → the file exists, once;
   - Enter, then "Sign out of this page" → the file exists; with a 503 answer the page stays signed in, the text is back and the toast says why;
   - the first answer lost after the server wrote (the request's response dropped) → one file, no error;
   - text in the field, then the login ends → the field is empty;
   - empty Enter does nothing; the counter shows at 401 characters; put-back text that makes 600 stays whole and Enter does nothing;
   - narrow: Enter closes the sheet, Undo opens it with the focus in the field;
   - a 503 answer puts the text back and says why; Enter again sends the same id, and after an edit a new one;
   - axe passes.
5. **Claude-runs.** As acme on a vault where acme's own zone has no inbox entry: no field. The `test_canary_v6.py` sweep, as tundra (acme has no inbox in that world): its capture never names, or lands in, a path outside its zone, and acme's is refused.

## Done when

Checks 1 to 5 pass, 1 and 4 shown failing first.
