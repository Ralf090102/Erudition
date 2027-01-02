# 06 meaning-trial: does a search that compares meaning find more?

Numbers only: the questions lie outside the repo.

- **Settled** 2027-01-02 22:00 (UTC+8), on the 20 questions that tune, before the 40 were opened. Into the last run go:
  - **Words:** BM25 over passages, reckoned in Python: `k1` 1.5, `b` 0.75, FTS5's tokenizer `porter unicode61`; a word in the note's path or in a heading counts as one in the text (weights 1, 1, 1), and a passage's length is that of its text. All passages in one order, whether they hold all of the words or some. One note gives three passages, the rest of it comes after all others. 10 of 20.
  - **Meaning:** `MongoDB/mdbr-leaf-ir` at 4262131b32c3, its 8-bit form for onnxruntime; it gets a passage's headings and then its text. Together with these words by places: 0.5 / (20 + place by words) + 0.5 / (20 + place by meaning), of the first 200 by each. 11 of 20.
