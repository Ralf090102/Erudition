# 05 questions: what was counted

2027-01-02, on the Mac. Numbers only: the questions lie outside the repo, in the folder that `ERUDITION_FIND_BENCH` names.

## The questions (checks 1, 2, 3)

The vault has 691 texts. `python scripts/find_bench.py check`:

| | counted | wanted | |
| --- | --- | --- | --- |
| questions | 60 | 60 | pass |
| answers that stand in their file, letter for letter | 60 | all | pass |
| answers from one paragraph or list item | 60 | all | pass |
| characters of the longest answer | 222 | at most 300 | pass |
| files | 60 | at least 45 | pass |
| from the newest three versions (v23 to v25) | 4 | at most a third | pass |
| no longer word shared | 27 | at least 15 | pass |
| same words found by the second reader | 60 | all | pass |

- A longer word has five letters or more. Two that begin with the same five letters count as one, so that two forms of a word are shared.
- **Written:** 120 in two rounds, by six fresh agents that each had a part of the texts. The first round gave 72, of which 54 shared no longer word with their answer, since the brief pressed for that. Alone they would have favoured a search by meaning. So 48 more were asked for in everyday words: 10 of those share none.
- **Chosen:** by lot with seed 27, before any search was played: 36 of each round for the second reader, then the first 30 of each that held.
- **Second reader:** two fresh agents read half each. Of the 72, 42 copies were the same letter for letter and in 30 one held the other. None was answered otherwise, so **0 were replaced**. Of the 60: 37 and 23. Their transcripts name none of the files with the answers.
- **Queries:** three fresh agents saw the questions and the docstring of `search_notes`. 180 queries, at the median of 4, 5 and 6 words.
- **Sets:** 20 tune and 40 judge, by lot with seed 27, after the questions were settled.

Two limits, found by the critic:

- **Queries that are the same:** two of a question's three in 4 of the 20 and 5 of the 40, and all three in one of the 40. There two writers, or one, decide.
- **Answers in other words elsewhere:** a few questions (q13 and q19 among them, both of the 20) are also answered in a second file, in other words. A search that gives that one counts as not found.

## The scorer (check 4)

`python scripts/find_bench.py prove`, over the 60:

| a search that gives | found | at any length | right note |
| --- | --- | --- | --- |
| the right passage | 60 of 60 | 60 of 60 | 60 of 60 |
| nothing | 0 of 60 | 0 of 60 | 0 of 60 |
| the right passage in sixth place | 0 of 60 | 0 of 60 | 0 of 60 |
| the right note with other lines | 0 of 60 | 0 of 60 | 60 of 60 |
| the answer after 6,000 other characters | 0 of 60 | 60 of 60 | 60 of 60 |

## The baseline (check 5)

`python scripts/find_bench.py play find_bench.search_notes --open "…"`, twice at 10:24, the score the same both times:

| today's `search_notes` | 20 that tune | 40 that judge |
| --- | --- | --- |
| found | 3 of 20 | 7 of 40 |
| found at any length | 4 of 20 | 14 of 40 |
| right note | 4 of 20 | 14 of 40 |
| single queries that found | 12 of 60 | 27 of 120 |
| queries it couldn't read | 0 | 0 |
| queries it searched otherwise than typed | 8 | 12 |
| characters in all | 8,372,556 | 14,679,260 |
| characters a search, median | 70,338 | 67,714 |
| characters of the first five, median | 17,708 | 18,892 |
| time of a search, median, first and second run | 74.5 and 71.6 ms | 76.0 and 74.1 ms |
| time of a search, slowest, first and second run | 160.6 and 223.8 ms | 198.1 and 161.3 ms |

- **Found** counts within the first 6,000 characters of the first five results' texts. The mark of D16 is read from it. 07 is compared with what today's search finds at any length.
- **An earlier baseline**, twice at 00:59, had no such limit, so that a search could win by giving whole notes. Its "found" is today's "at any length": 4 of 20 and 14 of 40 then as now, with the same characters.
- The first search of all, which loads the server and makes the index, took 3.4 and 3.1 s.
- Other builders were at work on the Mac (load 22; 19 at 00:59, when the medians were 35 to 47 ms), so the times are only good for a comparison side by side.
- **Otherwise than typed:** FTS5 can't read the query, and today's search takes it for one phrase without a word. What it finds so counts, since the agent gets to read it: a stricter count would flatter whatever is compared with it. A search that raises `Unreadable` counts as not found.
- The 40 were opened for these four runs alone, each written down with its time. The builder didn't look at which of them were found.

## Words that a passage cuts in two

Not counted yet: `erudition/passages.py` (04) isn't on this branch. Once it is: `python scripts/find_bench.py cuts erudition.passages.cut`.

## Nothing of it in the repo (check 6)

`python scripts/find_bench.py leaks v27/plan` looks for each of the 60 questions, 60 answers and 180 queries in all lines that the branch added and in its commits' messages, whatever the case and the line breaks. Found: 0.

## Rules that a test holds (check 7)

Each was switched off alone in `scripts/find_bench.py`, `tests/test_find_bench.py` was run (36 tests), and the code was put back. Every one turned at least one test red:

| switched off or changed | red tests |
| --- | --- |
| the limit of 6,000 characters | 2 |
| the limit runs on from one result to the next | 1 |
| each result looked at by itself | 1 |
| the first five results (six) | 1 |
| two of three queries (one) | 4 |
| an answer of 300 characters | 1 |
| 15 without a shared longer word | 2 |
| a third from the newest three versions | 2 |
| 45 files | 2 |
| 60 questions | 2 |
| the lot goes by its seed (another seed's; none; the first 20 ids) | 1, 1, 1 |
| today's characters (0) | 1 |
| the archive left out | 2 |
| the line `(Took …)` is no result | 1 |
| a home folder of its own | 1 |
| a working folder of its own | 1 |
| `leaks` reads the commits' messages | 1 |
| median (mean): characters, those of the first five, time | 1, 1, 1 |
| the first search isn't timed with the others | 1 |

## After the second critic

This critic passed the ticket and named four small things, cured on the merged branch: the fifth result has a test, as the sixth had; so has an answer in a result that goes on past the limit; an opening of the 40 is kept when the next one is written and when the play breaks; and a search that works only while its results are taken is timed with that work, its first call too. Each of the five rules, switched off alone, turns one test red and no other. Today's score is the same after it.

Measured besides, on the 20: one ranking of single lines finds 7 with one line to a result and 14 with many, so each passage has to be a result of its own (now in the script's docstring and in the tickets 06 and 07). The size of the passages alone moved a score by 2 of 20, as much as the mark for meaning, so every way in 06 ranks the same passages.
