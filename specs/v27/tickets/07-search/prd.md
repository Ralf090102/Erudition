# 07 search

`search_notes` gives the best passages in place of every line that holds a word, and `read_note` opens a long note as an outline.

## Why

Of 256 real searches 30 found nothing, 14 of them since the query held a character that FTS5 can't read, and nobody was told; 55 gave more than 8,000 characters (`evidence/before.md`).

## Behaviour: search

1. **The answer** is the eight best passages, each with its note, lines and headings, then its text:

   ```
   8 of 31 passages for: launch OR init

   01-Projects/Web/Plan.md L41-58 · Launch > Order
   …
   ```

   Whole passages, best first, until eight or 6,000 characters in all are reached. Only a first passage that is too long by itself is cut, around the words that matched, with "…".
2. **How many more:** the last line names the other notes that match with how many passages each, best first, as far as the 6,000 reach, then counts the rest. Without an operator in the query it names those that hold all of the words, and only counts those that hold some. So no note that today's search finds is left unsaid.
3. **Which passages, in which order.** Each passage that holds at least one of the query's words is one to choose from, and all of them stand in one order by the score that 06 found (`evidence/meaning-trial.md`, "Words: the ranking for 07"). With `AND`, `OR`, `NOT`, brackets or `"phrases"` in the query, only the passages of notes that match it as today count. One note gives three passages at most before the other notes' have come.
4. **Nothing comes first because it holds more of the words,** nor because its note holds them all: that found 28 or 29 of 60 queries where the score alone finds 33.
5. **A query that FTS5 can't read as typed** is mended: each word with a character that it doesn't take gets quotes, and so does one that it would read as something else without a word (`path:launch`, `^launch`, `launch + order`, `NEAR(`); operators, phrases and brackets stay. If that still can't be read, its words are searched without any operator. The first line says what was searched: `Searched for: launch OR "1.0" OR init`. Nothing is ever searched silently in another way than it was typed.
6. **Nothing found** says so, what was searched, and that a folder or the archive was left out when one was.
7. **Accounts:** what an account may not read is taken out before anything is ranked, cut, counted or named. FTS5 only finds the candidates. Its own rank counts every row, the hidden ones too, and so changes the order of what is shown (shown on 2027-01-02; today's search has that). The score is reckoned in Python from the passages that the viewer may read: how many there are, how long, and how often each word is in them. The same for the personal account.
8. **The index** gets two tables of its own beside the old ones, with their own times of change; the old ones stay as they are, since an older version may run beside this one. Notes are cut by `passages.cut`; a passage's row has its path, headings and text, with the tokenizer `porter unicode61`. Whether a note matches a query with operators is still asked of the old table. The first search after the update fills the tables, and says so if it takes more than a second.
9. **No index** (no FTS5): a plain scan over the passages, with the same form of answer.

## Behaviour: read

10. **`read_note(path)`** gives a note of up to 6,000 characters whole, as today. A longer one comes as its outline (`passages.outline`), and after it: "This is an outline of 23,410 characters. Read a part with `section`, or all of it with `whole=true`, which you need before you rewrite the note."
11. **`read_note(path, section="Decisions")`** gives the section, as in 04's 6. Several fit: their places. None fits: that, and the outline.
12. **`read_note(path, whole=true)`** gives all of it, as today.
13. **Always whole:** a project's main note (`type: project`), which an edit most often needs, the note interface, and what gives instructions: `SKILL.md` and the files beside and below it, `CLAUDE*.md`, `AGENTS.md`, templates, memories.
14. **`write_note` with `overwrite`** is refused for a note of which this server gave an outline and not yet the whole since: "You have only seen an outline of this note. Read it with `whole=true` first." Nothing else about writing changes.
15. **The docstrings** say all of this in as few words as they have now: they are in the context of every session.

## Non-goals

Search by meaning (11); the page's own search and reader; `list_notes`; outlines for what isn't a note; a change of what an account may read.

## Edge cases

An empty query, or one of signs alone ("Nothing to search for"); `v27: plan` and `path:x`, which FTS5 takes for a column; `pre-commit`, `C++`, `a.b.c`, `#260`, `—`, emoji, a quote that is never closed, `NOT x` alone, 200 words; a word in every note; a note changed, deleted or renamed between the index and the answer; a note held by another program; an index that another program is writing; a damaged index; a note with `\r\n`; a heading with a `>` in it; a note of 1 MB; a note that only holds front matter; a section that is itself over 6,000 characters (it comes whole: it was asked for).

## Files

**May touch:** `erudition/server.py`, `erudition/search_index.py`, `erudition/find.py` (new), `tests/test_server.py`, `tests/test_server_scope.py`, `tests/test_search_index.py`, `tests/test_find.py` (new), `tests/test_canary_v6.py`, `tests/operations/find.py` (new), `tests/operations/find.seen` (new), `scripts/find_bench.py` and `tests/test_find_bench.py` (the bench reads today's form of an answer, which changes here; each passage is a result of its own), `specs/v27/`.
**Must not touch:** `erudition/passages.py` (a fault there goes back to the coordinator), `erudition/reader.py`, `erudition/ui.py`, `erudition/hooks.py`, `README.md`, `specs/board.md`.

## Depends on

04, 05, 06's ranking; v26's 04 and 06 on `main`, which change the same two files.
