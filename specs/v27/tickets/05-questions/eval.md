# 05 questions: eval

## Checks

1. **Claude-runs.** For each of the 60: the answer's words stand in the file it names, letter for letter, in the built vault.
2. **Claude-runs.** The shares of 2 in `prd.md` hold, counted by the script.
3. **Claude-runs.** The second agent found the same words for each that stayed; how many were replaced is written down.
4. **Claude-runs.** A search that always gives the right passage scores 60 of 60, one that gives nothing 0, one that gives it in sixth place 0, and one that gives the right note with other lines 0 found and 60 right notes. One that gives the answer only after 6,000 other characters scores 0 found and 60 at any length.
5. **Claude-runs.** The baseline: today's `search_notes` on both sets, with its characters and times, twice, with the same score.
6. **Claude-runs.** No question, query or answer is in the repo: a search for each of them over the branch's diff finds nothing but the texts they were taken from.

7. **Claude-runs.** Each rule of `prd.md` that the script holds (the limits of 2, of 5 and of 7, the lot, today's characters, the archive left out) has a test that goes red when that rule alone is switched off.

## Done when

All seven are in `evidence/questions.md`, as numbers.
