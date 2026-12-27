# 05 backlog-sort

Every entry of `specs/backlog.md` is judged, so that the file holds only what is open and worth it. Nothing is deleted before the user has said yes to the list (D18).

## Behaviour

1. **Every entry of the file,** v21's and the older ones, and within an entry that holds several points each point, gets one of:
   - **gone:** it was done, taken into a version or dropped long since. Shown by the commit, the ticket or the code that did it, looked up now, not taken from the entry's own words.
   - **fix:** it is still so in the code of today, and it is lost data, an account that sees too much, a "done" that isn't true, or an annoyance that somebody meets in ordinary use (D16). With the size (small, a day, more) and the files.
   - **keep:** still so, rarer, or waiting for something it names. In one or two sentences, shorter than now where it can be.
   - **delete:** nobody would ever meet it, or nobody wants it any more. With the reason in a few words.
2. A **fix** or a **delete** rests on a look at the code or a run, not on the entry alone; a rare fault that costs less to fix than to keep describing is a fix.
3. **The list for the user** (`specs/v22/backlog-list.md`): first what would be deleted, one plain line each, readable without knowing the code; then the fixes for 08 in the order they would be taken; then how many are gone and how many stay. Outdated parts of Erudition's own project notes in the vault that this work account may write stand in the same list, under a heading of their own, by what they are and without quoting personal notes.
4. **The user's answer** is recorded in the list with its day: yes, or which ones stay. Then, and not before, the backlog is rewritten, from the file as it is at that moment, with every line that 08 or 09 added since the list: gone and deleted entries out (git keeps them), kept ones by theme instead of by the version that found them, each once. Notes in the vault are changed by the vault's own tools.
5. While the answer is out, 08 may start on the fixes; nothing waits but the deletions.

## Non-goals

Fixing (08); new ideas; notes of other projects; anything in the vault that this account may not write.

## Files

**May touch:** `specs/backlog.md`, `specs/v22/backlog-list.md` (new), `specs/v22/backlog-judged.md` (new, the evidence for each verdict).
**Must not touch:** everything else in the repo.

## Depends on

None.
