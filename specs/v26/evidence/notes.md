# Notes, Log lines, memories, captures, objectives, pins and views, interrupted

Ticket 04, on 2027-01-02, on the Mac (10 cores, 16 GB, macOS 27.3, Python 3.15.2). Each play runs in a made-up home and vault. The numbers of the checks are those of `tickets/04-notes/eval.md`.

## 1. Before the change

`uv run pytest tests/test_moments.py --moments all -n 2`, the operations of `tests/operations/notes.py` in parts, on 0.30.1's `erudition/`: 39 operations, 1,435 plays, 19 minutes of play time. Nobody interrupting them, all 39 do what they should.

A moment is named as `--moment` takes it: `killed/6` is the kill before the sixth event, `+half` and `+50%` are in the middle of it, `r4` is a file held at its fourth opening, `+read` one held for longer.

| Operation | Moments | What happened | What should have |
|---|---|---|---|
| save a memory, and the first one | killed 5, 7 to 11, and the half of 8; moved 5 to 11; held 6, 11, r5; full 7 to 9 | the memory is there, no line of `MEMORY.md` names it, and each retry says "Note already exists" | the retry says "Written" and adds the line |
| the same | killed 12, 14 | all is there, and the retry refuses | "it was there already" |
| save a memory, all three ways | full 7 to 9 | "Error executing tool save_memory: File too large", though the memory is written | "Written: …; not indexed: …" |
| add to the inbox, edit the note, send it again | killed 9, 11, 12; moved 9 to 12; held 12; full 10 | a second note "… 2.md" | the note, once |
| begin a Daily | held r4 (the template), and longer | the Daily is begun without the template's sections, and the answer is "Logged" | it waits, then says that nothing was written |
| write the first note of a vault | killed in the half of 2; full 2 | `.erudition/.gitignore` is there and empty or cut, so `.erudition/` is open to git | whole or not there |
| a Stop with a remote (03's) | at the rename of `Dashboard.md`, all four ways | `Dashboard.md.tmp` stays in the vault, and lint takes it for a note | no temp file beside a note |
| delete a memory | moved 14, 15 | the page says "done" while the memory is in the vault that was moved | "the vault isn't at its place" |
| bring a memory back | moved 10, 11 | "done", and the trash still holds what was brought back | the same |
| keep a memory; keep nothing any longer | moved 7, 8; moved 3 | the page answers with an empty list, as if nothing were kept | the same |
| append a Log line without an id; append to a note | killed 6, 8, and before the answer | the same call again writes it a second time | see "Not cured" |
| write a note that is committed | moved 6 to 11; full 8, 10, 11 | the note is written and not committed, and the answer says both ("auto-commit skipped: …") | as it is |
| the same | killed in the half of 11 | git's `index.lock` stays | ticket 06 |
| bring a memory back | killed, moved, held 12 | the trash keeps the copy without its record, until its 30 days are over | nothing |
| accept the rules | held r1, r2 | a traceback; nothing is written | one sentence |
| a Log line after a killed writer; delete, bring back; empty the trash | killed, moved, held at the removal of a lock of their own | `log.lock.takeover`, `memory-trash.lock` or `mirror-*.lock` stays | as it is: whoever needs it next takes it, since its holder is gone |

No fault in any play: a Log line with an id and one by the second account, a note written new, written over, and changed by words (both accounts), an inbox note (both), all four of objectives, a changed memory (both), the pin (both), the search index anew, the views, what is new, and what is marked as seen.
