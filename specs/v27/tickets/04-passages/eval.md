# 04 passages: eval

## Checks

1. **Claude-runs.** For every markdown text of this repo and 2,000 generated ones (seeded): the passages hold each line that isn't empty exactly once and in order; `L<first>-<last>` of each gives its text; none is over 1,200 characters but a single word; the headings are those of `lint.parse_note`.
2. **Claude-runs.** For the same texts: every section that the outline names can be asked for by its name or, when that fits several, by its lines, and holds what the outline said.
3. **Claude-runs.** For each text over 6,000 characters: the outline is within its two limits. The evidence has the median share.
4. **Claude-runs.** Every edge case of `prd.md`, with the expected answer written into the test by hand.
5. **Claude-runs, marker `speed`.** A note of 1 MB of each hard kind (one line, headings only, a table, nested lists, unclosed code, brackets, empty quotes, headings of a sign alone) within a second on the Mac. The test tells its limit in the machine's own pace (`within.passes`), so that a slower machine in CI and a busy one are held to the same.
6. **Claude-runs.** A fresh agent reads the outlines of five long specs and names, for ten questions, the section that holds the answer: right for at least eight.

7. **Claude-runs.** Each rule of `prd.md` 1 to 7 has a test that goes red when that rule alone is switched off.

## Done when

All seven are in `evidence/passages.md` with their output.
