# 02 changes: eval

## Checks

1. **Claude-runs.** Every kind of change moves exactly the tags it should, for the personal account and `acme`, written as a table by hand: a Log line, a draft, an objective ticked, a project note edited, a transcript that grew, a thread bound, a setting saved, a sync that ends, doctor's result, the lock; an edit of a note the account can't read moves none of `acme`'s. A second question without a change: the same tags, 0 files read, 0 documents built (counters).
2. **Claude-runs.** `vaultscan` against a fresh `lint.scan_vault` over 500 random steps of write, rename, delete, same-size edit and folder moves: equal after each. Broken variants that fail it: size alone as the stamp, a deleted file kept.
3. **Claude-runs.** The stamp test: each document's builder is run with file opens recorded; every opened file is in its stamps. A read added on purpose without a stamp fails it.
4. **Claude-runs.** Clock moments: a thread that turns idle after the set hours leaves `active` within 2 s of it without any file changed; midnight moves `home`.
5. **Claude-runs.** Access: `acme` revoked between two questions → 403 at the next; the canary sweep covers `/api/changes` and the kept documents, and fails when documents are kept by topic alone.
6. **Claude-runs.** Page checks in a real browser: a thread started, a Log line written, an objective ticked in the file and a question asked in a transcript each show within 2 s in an open tab; a selection and a half-typed text survive 10 s of changes; a hidden tab asks nothing but its ping and is current within 2 s of being shown; with nothing changing, 20 s bring only questions.
7. **Claude-runs.** Load: five tabs on a built vault of 1,000 notes and 8 threads, nothing changing: the median question under 10 ms and the server under 3% of one core over 60 s, held to the machine's pace.
8. **Claude-runs.** Ten threads at once ask for one document while a file changes: one build, no error, the file's new text in the answer that follows.

## Done when

1 to 8 pass, 1 to 6 shown failing first.
