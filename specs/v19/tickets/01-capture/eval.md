# 01 capture: eval

## Checks

1. **Claude-runs.** `tests/test_capture.py`: personal writes `00-Inbox/<name>.md` with the frontmatter and body; acme writes under its own inbox folder; an account with no inbox, or with read only, is refused (403) and a refusal is logged; a name clash gives `… 2.md`; a text of only unsafe characters gives `Capture.md`; a Windows-invalid name (`a:b?.md`) is cleaned; a text over 500 characters is refused (400). Each fails before `capture.py` exists.
2. **Claude-runs.** Concurrency: two captures with the same text at once both land (`… .md` and `… 2.md`), under the vault lock.
3. **Claude-runs.** `erudition lint` on the test vault after a run of captures: no new findings.
4. **Claude-runs.** Page check: Enter → toast with Undo → Undo puts the text back and no file exists after `UNDO_MS` + 1 s; Enter → wait → the file exists; empty Enter does nothing; the counter shows at 401 characters; a 500 answer puts the text back and says why; axe passes.
5. **Claude-runs.** Page check as acme on a vault where acme has no inbox: no field. `test_canary_v6.py` sweep: acme's capture never names or lands in a personal path.

## Edge cases

- A held capture when the tab is closed (check 4 closes the page and finds the file).
- A text with a newline pasted in: newlines become spaces (one-line field).

## Done when

Checks 1 to 5 pass, 1 and 4 shown failing first.
