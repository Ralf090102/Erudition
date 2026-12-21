# 01 capture: eval

## Checks

1. **Claude-runs.** `tests/test_capture.py`, each case failing before `capture.py` exists:
   - personal writes `00-Inbox/<date time words>.md` with the frontmatter and body and no `touched_by`;
   - acme writes under `00-Inbox/Acme/`, no `touched_by`;
   - an account with no inbox entry, with two, with a folder that resolves outside the vault (a link), or with read only, is refused (403) and a refusal is logged;
   - a name clash differing only in case gives ` 2`; a text of only unsafe characters gives `… Capture.md`; `con` gives `… Capture.md`; `a:b?#[x]` is cleaned;
   - over 500 characters, or empty, answers 400; a newline in the request body becomes a space;
   - the same id twice writes one file and answers the same path both times.
2. **Claude-runs.** Concurrency: two captures with the same text and different ids at once both land (` 2`), under the vault lock.
3. **Claude-runs.** `erudition lint` on a test vault that declares note types and accounts and already holds a note with the capture's words as its name: no new finding after a run of captures as personal and acme.
4. **Claude-runs.** Page check:
   - Enter → toast with Undo → Undo puts the text back and no file exists after `UNDO_MS` + 1 s;
   - Enter → wait → the file exists;
   - Enter, type more, Undo → the held text first, a space, then the typed text;
   - Enter twice with two texts → the first file exists at once;
   - Enter, then close the page → the file exists;
   - empty Enter does nothing; the counter shows at 401 characters;
   - a 503 answer puts the text back and says why;
   - axe passes.
5. **Claude-runs.** As acme on a vault where acme has no inbox entry: no field. The `test_canary_v6.py` sweep: acme's capture never names, or lands in, a path outside its zone.

## Done when

Checks 1 to 5 pass, 1 and 4 shown failing first.
