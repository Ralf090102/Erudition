# 06 meaning-trial: does a search that compares meaning find more?

Numbers only: the questions lie outside the repo.

**Not passed.** Of the 40, words alone find 18 and words together with meaning 19: one more, where D16 asks for at least four. Recommendation: don't build it, and strike 11.

- **Settled** 2027-01-02 22:00 (UTC+8), on the 20 questions that tune, before the 40 were opened. Into the last run go:
  - **Words:** BM25 over passages, reckoned in Python: `k1` 1.5, `b` 0.75, FTS5's tokenizer `porter unicode61`; a word in the note's path or in a heading counts as one in the text (weights 1, 1, 1), and a passage's length is that of its text. All passages in one order, whether they hold all of the words or some. One note gives three passages, the rest of it comes after all others. 10 of 20.
  - **Meaning:** `MongoDB/mdbr-leaf-ir` at 4262131b32c3, its 8-bit form for onnxruntime; it gets a passage's headings and then its text. Together with these words by places: 0.5 / (20 + place by words) + 0.5 / (20 + place by meaning), of the first 200 by each. 11 of 20.
- **Opened** 2027-01-02 22:00 (UTC+8), once, in one go for both ways, after the commit that wrote down the above (c54a6b5).

## Found

Each way ranks the same 5,548 passages of `erudition.passages.cut` and gives each whole, as a result of its own. None is over 1,200 characters, so the first five never reach the limit of 6,000: "found" and "found at any length" are the same for every way here.

| | 20 that tune | 40 that judge | single queries of the 40 |
| --- | --- | --- | --- |
| today's `search_notes` (found / at any length) | 3 / 4 | 7 / 14 | 27 of 120 |
| **words alone** | 10 | **18** | 51 of 120 |
| **words with meaning** (leaf-ir, 8-bit) | 11 | **19** | 52 of 120 |
| that model alone | 8 | 15 | |

The other models, on the 20 alone (words alone: 10, and 33 of 60 single queries):

| | alone | with words | single queries of 60, alone and with words |
| --- | --- | --- | --- |
| blink-8M (fixed vectors) | 6 | 10 | 20, 28 |
| potion-retrieval-32M (fixed vectors) | 8 | 10 | 24, 29 |
| blink-multilingual-64M (fixed vectors, 8-bit) | 7 | 11 | 21, 30 |
| leaf-ir, 8-bit | 8 | 11 | 24, 33 |
| leaf-ir, full | 8 | 11 | 24, 33 |
| multilingual-e5-small, 8-bit | 8 | 10 | 24, 29 |
| granite-97m-multilingual-r2, 8-bit | 8 | 10 | 22, 30 |
| granite-97m-multilingual-r2, full | 7 | 10 | 22, 28 |

The 20 hardly tell the models apart: of about 200 combinations of model, text and mixture none found more than 12. leaf-ir was taken since it gave 11 in nearly all mixtures, and its 8-bit form since it finds the same and is smaller.

## The 40, one by one

| | | |
| --- | --- | --- |
| won | 4 | q40 q47 q48 q60 |
| lost | 3 | q28 q49 q50 |
| the same, found | 15 | q01 q04 q08 q10 q11 q14 q21 q27 q30 q33 q43 q44 q51 q56 q57 |
| the same, not found | 18 | q02 q03 q06 q07 q09 q15 q20 q23 q25 q29 q34 q36 q37 q38 q39 q46 q55 q59 |

- No question is both won and lost. **All four won hang on their second query:** two of three found it, none did before. Of the lost, two went from three queries to none and to one, one from two to none.
- **Won:** words had the passage close already, at the places 6 to 8 for two of the queries in three of the four. It holds 3 to 5 of the query's 5 or 6 stems, and others scored higher by the same words. Meaning has it at the places 1 to 5 and lifts it over the edge. In the fourth (q40) words have it beyond place 200 for two of the three queries.
- **Lost:** words had it at the places 1 to 5 for the queries that found it, since it holds most or all of their stems. Meaning has it between 10 and 80, or not among its first 200, and pulls it out of the first five.
- **Found by neither:** in 9 of these 18 neither way has the passage among its first 20 for two of the queries. In six of the nine the passage holds about half of the query's stems or fewer, and the model doesn't bridge that either.
- **The ceiling:** a search that knew for each question whether to trust words or meaning would find 22 of the 40, just the mark. A real mixture pays for what it wins, as here.
- On the 20: won q19 q41 q53, lost q26 q35.

## Words: the ranking for 07

For each stem of the query, over the passages that the viewer may read (`N` of them, `n` with the stem):

    idf   = ln(1 + (N - n + 0.5) / (n + 0.5))
    tf    = times in the text + times in the headings above it + times in the note's path
    score = sum of idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * stems in the text / mean stems in a text))

- A passage's row in FTS5 has the columns `path` (without `.md`), `headings`, `text`, with `tokenize='porter unicode61'`. `fts5vocab(<table>, instance)` gives passage and column for each stem, so Python can reckon this for one viewer (D33).
- The query's stems come from the same tokenizer, each once. `AND`, `OR`, `NOT`, quotes and brackets don't count here. `wid*` takes all stems that begin so, as one.
- All passages in one order, no more than three of a note before the other notes' have come. Equal scores: in the vault's order.

What the 20 say, as questions of 20 and single queries of 60:

| setting | found |
| --- | --- |
| `k1` 1.2 to 1.5 with `b` 0.6 to 0.9 | 10, and 30 to 33: flat |
| `k1` 2 or 3, or `b` 1 | 8 to 10, and 25 to 31 |
| headings count 0, 1, 2, 3 times | 10 each, 31 to 33; 6 times: 9 and 29 |
| path counts 0, 0.5, 1 times | 10 each, 31 to 33 |
| passages of one note: 2, 3, any number | 10 each, 33; on average over 576 settings 1 gives 1.6 questions fewer |
| whole words in place of stems | 11, and 33 to 34: one query more, within chance. Stems stay, since a plain word then finds its other forms |
| **passages that hold more of the words first** (07's 3) | 10, and 29 |
| **notes that hold all words first** (07's 3 and 4) | 10, and 28 |
| more weight for the share of the words that a passage holds | fewer with each step |
| a phrase counted again, closeness of words, the note's own score, `OR` taken as the best of its words, words of the best passages added | 9 to 11, none better over a range |

So 07's order by how many of the words a passage holds costs single queries, and one order by this score is better.

## What a model costs

On the Mac (M4, 16 GB), twice each, each model in a process of its own, words alone timed in turn with it, query by query. **The Mac wasn't quiet: the load was 6.0 to 6.6**, so the times are an upper bound and good for a comparison side by side. `costs.py` plays it again in 75 s.

| | blink-8M | potion-retrieval-32M | blink-multi-64M | **leaf-ir, 8-bit** | leaf-ir | e5-small, 8-bit | granite-97m, 8-bit | granite-97m |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a search by words alone, median | 3.5, 3.2 ms | 3.2, 3.0 | 3.1, 3.0 | 3.6, 4.6 | 5.5, 3.9 | 3.5, 3.4 | 2.7, 3.6 | 3.4, 2.9 |
| a search with meaning, median | 4.0, 4.1 ms | 3.7, 3.3 | 3.4, 3.2 | 6.3, 5.3 | 9.4, 6.4 | 7.3, 5.5 | 5.2, 5.9 | 8.5, 6.7 |
| slowest of 20 | 10 ms | 10 | 9 | 14 | 17 | 14 | 12 | 17 |
| more for the first one after the start | 0.1, 0.2 s | 0.1, 0.4 | 0.4, 0.4 | 0.2, 0.1 | 0.3, 0.1 | 0.5, 0.5 | 0.5, 0.6 | 0.7, 0.6 |
| vectors of one changed note (5 passages) | 2 ms | 1 | 1 | 96, 85 | 92, 75 | 170, 153 | 149, 157 | 177, 134 |
| vectors of the whole vault (691 texts) | 1 s | 1 | 1 | 80, 81 | 77, 75 | 176, 186 | 268, 198 | 198, 177 |
| download of the model | 31 MB | 131 | 76 | 24 | 92 | 135 | 124 | 415 |
| its packages, installed | 50 MB | 50 | 50 | 131 | 131 | 131 | 131 | 131 |
| vectors on the disk, 16-bit | 2.8 MB | 5.7 | 2.8 | 8.5 | 8.5 | 4.3 | 4.3 | 4.3 |
| memory after a search (words alone: 66 MB) | 154 MB | 313 | 344 | 157 | 235 | 606 | 523 | 1,276 |
| memory at most, going through the vault | 155 MB | 313 | 344 | 384 | 417 | 923 | 658 | 1,276 |
| licence | MIT | MIT | MIT | Apache 2.0 | Apache 2.0 | MIT | Apache 2.0 | Apache 2.0 |
| languages | English | English | many | English | English | many | many | many |

- The whole vault is reckoned from every 30th passage by length. Going through it all took leaf-ir's 8-bit form 86 s at a load of 10 to 19.
- "First after the start" leaves out Python's own start and the index of the words. Erudition with its packages is 28 MB.
- Every search stays far below D16's one second.
- A third and fourth look, at a load of 5.7 to 7.7, gave the same picture: words alone 3.0 to 5.6 ms, with meaning 3.2 to 9.7 ms, slowest 29 ms, and leaf-ir's 8-bit form 79 and 84 s for the vault.

**Wheels** (PyPI on 2027-01-02, resolved by uv from wheels alone, for 3.11 to 3.15):

| | fixed vectors: numpy, tokenizers, safetensors | transformers: numpy, tokenizers, onnxruntime |
| --- | --- | --- |
| macOS, arm | all five | not 3.15; onnxruntime wants macOS 14 |
| macOS, Intel | all five | 3.11 to 3.13, with onnxruntime 1.23.2 alone; none later |
| Windows, x64 | all five | not 3.15 |
| Windows, arm | not 3.11 (numpy) | not 3.11, not 3.15 |
| Linux, glibc (x64, arm) | all five | not 3.15 |
| Linux, musl (x64) | all five | none |

Erudition's texts and CI name no musl system. The trial itself ran with tokenizers 0.23.3, not with the 1.0.1 that is resolved here.

So onnxruntime has no wheel for Python 3.15, which Erudition's own install on this Mac uses and CI tests.

**onnxruntime sends usage data to Microsoft, and that is on by default** in its released wheels (seen in 1.30.0, 1.31.1 and 1.32.0, not in 1.28.0). It also leaves an id and a queue of unsent events in the home folder. `ORT_DISABLE_TELEMETRY=1`, set before it is loaded, ends both. Whoever takes up a transformer later has to set it, or "nothing leaves the machine" (D3) is untrue.

## The network (check 3)

- Each run was played under `sandbox-exec` with the network denied. In the last run onnxruntime's telemetry was still on, and what it tried was refused; nothing got out. No search of this trial's own code tries.
- Afterwards, with the telemetry off and a sandbox that kills a process at its first attempt, also one of a library's machine code: all eight models search, and none dies. The control, a planted attempt, dies, and so does leaf-ir with the telemetry on.
- The 20 played again so give the same score, question by question.

## What else was tried with meaning

On the 20, and none of it better: the passage without its headings, or with the note's name too; scores mixed in place of places; places with 5 and 60 in place of 20; a share for meaning of 0.3 and 0.7; each passage by its best piece of 300 characters (11 at most, three times the vectors); `shimmer`, which weighs words by learnt numbers (9 or 10 alone, 9 to 11 with words). Fetched and not played on the questions: `snowflake-arctic-embed-s`, whose larger sister leaf-ir is distilled from.

Each model here gives the numbers of its card or its own library (leaf-ir, arctic-s, the fixed vectors). For e5 and granite, whose cards name none, a question in English and one in German each found its right passage. Granite's 8-bit form is made for other processors and differs from the full one here (0.955 alike at the mean), so both were played.

## Limits

- 40 questions: one more or less is chance. But four more is far off in every view: single queries 51 and 52, won 4 and lost 3.
- All questions, queries and texts are in English, so what a model for several languages is worth across languages wasn't measured.
- The queries were written for a search by words: three to six words, with `*` and `AND`. Whole sentences could suit a model better.

## Played again

In the trial's folder (its `README.md` has the rest): `./run.sh --gb 2 --seconds 120 last.py --open "why"`. It takes ten seconds and writes two lines into `openings.md`.
