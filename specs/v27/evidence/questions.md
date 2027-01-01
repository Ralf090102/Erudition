# 05 questions: what was counted

2027-01-02, on the Mac. Numbers only: the questions lie outside the repo, in the folder that `ERUDITION_FIND_BENCH` names.

## The questions (checks 1, 2, 3)

The vault has 691 texts. `python scripts/find_bench.py check`:

| | counted | wanted |
| --- | --- | --- |
| questions | 60 | 60 |
| answers that stand in their file, letter for letter | 60 | all |
| files | 60 | at least 45 |
| from the newest three versions (v23 to v25) | 4 | at most a third |
| no longer word shared | 27 | at least 15 |
| same words found by the second reader | 60 | all |

- A longer word has five letters or more. Two that begin with the same five letters count as one, so that two forms of a word are shared.
- **Written:** 120 in two rounds, by six fresh agents that each had a part of the texts. The first round gave 72, of which 54 shared no longer word with their answer, since the brief pressed for that. Alone they would have favoured a search by meaning. So 48 more were asked for in everyday words: 10 of those share none.
- **Chosen:** by lot with seed 27, before any search was played: 36 of each round for the second reader, then the first 30 of each that held.
- **Second reader:** two fresh agents read half each. Of the 72, 42 copies were the same letter for letter and in 30 one held the other. None was answered otherwise, so **0 were replaced**. Of the 60: 37 and 23. Their transcripts name none of the files with the answers.
- **Queries:** three fresh agents saw the questions and the docstring of `search_notes`. 180 queries, at the median of 4, 5 and 6 words.
- **Sets:** 20 tune and 40 judge, by lot with seed 27, after the questions were settled.

## The scorer (check 4)

`python scripts/find_bench.py prove`, over the 60:

| a search that gives | found | right note |
| --- | --- | --- |
| the right passage | 60 of 60 | 60 of 60 |
| nothing | 0 of 60 | 0 of 60 |
| the right passage in sixth place | 0 of 60 | 0 of 60 |
| the right note with other lines | 0 of 60 | 60 of 60 |

## The baseline (check 5)

`python scripts/find_bench.py play find_bench.search_notes --open "…"`, twice at 00:59, the score the same both times:

| today's `search_notes` | 20 that tune | 40 that judge |
| --- | --- | --- |
| found | 4 of 20 | 14 of 40 |
| right note | 4 of 20 | 14 of 40 |
| single queries that found | 16 of 60 | 42 of 120 |
| queries it couldn't read | 0 | 0 |
| queries it searched otherwise than typed | 8 | 12 |
| characters in all | 8,372,556 | 14,679,260 |
| characters a search, median | 70,338 | 67,714 |
| time of a search, median, first and second run | 34.9 and 46.2 ms | 37.3 and 46.8 ms |
| time of a search, slowest, first and second run | 83.6 and 103.4 ms | 60.3 and 92.1 ms |

- The first search of all, which loads the server and makes the index, took 1.5 and 1.8 s.
- Other builders were at work on the Mac (load 19), so the times are only good for a comparison side by side.
- **Otherwise than typed:** FTS5 can't read the query, and today's search takes it for one phrase without a word. What it finds so counts, since the agent gets to read it: a stricter count would flatter whatever is compared with it. A search that raises `Unreadable` counts as not found.
- These two runs are the first opening of the 40. Nobody looked at which of them were found.

## Words that a passage cuts in two

Not counted yet: `erudition/passages.py` (04) isn't on this branch. Once it is: `python scripts/find_bench.py cuts erudition.passages.cut`.

## Nothing of it in the repo (check 6)

`python scripts/find_bench.py leaks v27/plan` looks for each of the 60 questions, 60 answers and 180 queries in all lines that the branch added and in its commits' messages, whatever the case and the line breaks. Found: 0.
