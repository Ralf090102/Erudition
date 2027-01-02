# 05 questions

60 questions with known answers, and a script that says how many of them a search finds.

## Why

Whether search by meaning is worth building (D3), and whether 07 is better than today, has to be counted. Questions written by whoever builds the search would be ones that it answers.

## Behaviour

1. **What is searched:** a vault built by the script from the markdown texts of this repo, at the commit that v27 was signed off at (e5808d4c): about 690 texts, 3.7 MB. `specs/v27/` is left out, since it talks about these very searches. They are like the notes of the real vault: plans, decisions, logs, mostly by the same hands. The real one isn't used (D32).
2. **Who writes the questions:** a fresh agent that is told nothing of passages, outlines or meaning. It picks a place in a text and writes what somebody would want to know who remembers that it was settled but not in which words. For each: the question, the file, and the words that answer it, copied exactly: from one paragraph or list item, 300 characters at most. 60, from at least 45 files, at most a third from the newest three versions, at least 15 whose answer shares no longer word with the question.
3. **Who checks them:** a second fresh agent gets the question and the file, and has to find the same words. A question that it answers otherwise is replaced.
4. **Who writes the queries:** three fresh agents that see only the questions. Each writes, for every question, the query that it would type into `search_notes`, whose docstring it is given.
5. **Drawn by lot:** 40 judge, 20 tune. The 40 are opened only for a result that counts: the baseline, 06's last run, 07's last run, and 11's if it is built. Each opening is noted with its date.
6. **The script** `scripts/find_bench.py` builds the vault, plays every query through a search that is named on the command line, and prints for each set: how many questions were **found**, how many at any length, for how many the right note was, how many characters were given and how many of them in the first five results, and the time of each search (median and slowest).
7. **Found** means: for at least two of the three queries, the words that answer stand in the first five results, spaces aside, and there within the first 6,000 characters of their texts, one result after the other (D15). Each result is looked at by itself, so words split over two don't count. Without that limit a search wins by giving whole notes: two more of 20, as much as D16 asks of meaning. **Found at any length** is a row of its own beside it. The rule is the same for today's search; 07 is compared with what today's finds at any length. For today's search a result is a note with the lines it shows; for the new one, a passage. Today's shows only lines that hold a word of the query, so an answer beside them counts as not found, as it is for the agent who reads it. **The right note** in the first five is counted too, so that one sees whether a gain comes from finding or from showing.
8. **Where they lie:** in a folder of the home folder outside every repo, named by an environment variable. They would be found by the searches they judge if they lay in the repo. The evidence has numbers only.

## Non-goals

A judgement by a model of how good an answer is; questions whose answer lies in several notes; a bench that runs in CI.

## Edge cases

The folder isn't there (said, with how it is made; its test builds five questions of its own); words that stand in several files (each counts as found); words that a passage cuts in two (the evidence counts them: the cut is then 04's fault); a query that the search can't read (counts as not found, and is counted apart).

## Files

**May touch:** `scripts/find_bench.py` (new), `tests/test_find_bench.py` (new), `specs/v27/`. Outside the repo: the questions' folder.
**Must not touch:** `erudition/`, every other script, `README.md`, `specs/board.md`.

## Depends on

Nothing.
