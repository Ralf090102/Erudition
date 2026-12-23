# 02 changes: eval

## Checks

1. **Claude-runs.** Every kind of change moves exactly the tags it should, for the personal account and `acme`, written as a table by hand: a Log line, a draft, an objective ticked, a project note edited, a transcript that grew, a thread bound, a setting saved, a sync that ends, doctor's result, the lock, a memory outside the vault, a project's `specs/board.md`, a server switched off in a terminal; an edit of a note the account can't read moves none of `acme`'s. A second question without a change: the same tags, 0 files read, 0 documents built (counters). A visit of Home answered from a kept document is still recorded, and the tag in its header is the one the next question gives. A thread bound to nobody, one of another account and one that isn't there get the same answer.
2. **Claude-runs.** `vaultscan` against a fresh `lint.scan_vault` over 500 random steps of write, rename, delete, same-size edit and folder moves: equal after each. Broken variants that fail it: size alone as the stamp, a deleted file kept.
3. **Claude-runs.** The stamp test: each document's builder is run with file opens recorded; every opened file, in the vault or outside it, is in its stamps. A read added on purpose without a stamp fails it.
4. **Claude-runs.** Clock moments: a thread that turns idle after the set hours leaves `active` within 2 s of it without any file changed; a thread that is no longer just started, one whose T3 word ran out and one that turned idle each move `thread:<id>`; midnight moves `home`; an hour that passes moves nothing.
5. **Claude-runs.** Access: `acme` revoked between two questions → 403 at the next; the canary sweep covers `/api/changes` and the kept documents, and fails when documents are kept by topic alone.
6. **Claude-runs.** Home after one note's change: the median of 10 under 50 ms on the user's vault as the work account, and on the built one within the machine's pace; shown failing with `vaultscan` taken out.
7. **Claude-runs.** Load: five tabs on a built vault of 1,000 notes and 8 threads, nothing changing: the median question under 10 ms and the server under 3% of one core over 60 s, held to the machine's pace.
8. **Claude-runs.** Ten threads at once ask for one document while a file changes: one build, no error, the file's new text in the answer that follows.

## Done when

1 to 8 pass, 1 to 6 shown failing first. Every page check still passes.
