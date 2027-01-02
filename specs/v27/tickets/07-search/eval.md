# 07 search: eval

## Checks

1. **Claude-runs.** The bench (05) on the 20 and, once, on the 40: more questions found than today (3 and 7, at any length 4 and 14), the right note for at least as many, with fewer characters. The same ranking found 10 and 18 in 06: whatever is fewer than that is explained, query by query on the 20. The numbers stand beside the baseline's and 06's.
2. **Claude-runs.** 3,000 queries (seeded, built from words of the vault, operators, brackets and odd characters) against the vault of the bench: none raises an error; each note that today's search finds for a query that FTS5 can read is in the answer, by a passage, by name, or in the count; each query that was mended says how.
3. **Claude-runs.** Every edge case of `prd.md`, with its expected answer.
4. **Claude-runs.** No answer is over 6,000 characters, in check 2 and with names of 200 letters.
5. **Claude-runs.** The sweep of `tests/test_canary_v6.py` with both tools in all their forms: for a work account no word, name, count or difference in order tells of a note that it may not read. Two vaults, one of them without the hidden notes, give the same bytes.
6. **Claude-runs.** An index built by 0.30.0 is used by both versions in turn, 50 times, with notes changed in between: both find what is there.
7. **Claude-runs, measured.** On the vault of the bench: a search at most 200 ms at the median and 500 at the slowest on the Mac, the first after the update at most ten seconds. `read_note` of 1 MB at most one second.
8. **Claude-runs.** `read_note`: each kind of 13 comes whole at 20,000 characters; the outline of every long text of this repo names how to get the rest.
9. **Claude-runs, sessions.** Five tasks on the vault of the bench, each done by three fresh agents with today's tools and three with the new ones: right answers at least as often, and the characters they read, side by side. An agent that is to add a line to a long note, and one that is to rewrite it, lose nothing of it that they weren't told to change.
10. **Claude-runs.** `write_note` with `overwrite` after an outline is refused, after the whole note it isn't, after a section it is, and for a note that was never read it is as today.
11. **Claude-runs.** The two docstrings together are at most 10% longer than before.

## Done when

All eleven are in `evidence/search.md` with their output.
