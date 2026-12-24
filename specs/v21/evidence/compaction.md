# v21/13 compaction: the numbers

Measured 2026-12-24 on macOS, Python 3.15.2. Before is the merge this branch started from (f0f5bab), now is the branch. Only numbers left the transcripts.

## Time and memory (eval 3)

Other work ran on the machine: the same code took between 0.9 and 1.4 s from one run to the next. So the counts are of instructions a process retired (macOS keeps them), in billions. They repeat to about a tenth of a percent.

A built transcript of 49 MB: 22,060 records, 20 compactions, 250 files and 60 notes read before each, 120 commands over several files, summaries that name 80 of them.

| | Before | Now | |
|---|---|---|---|
| Reading it | 7.28 | 7.86 | 1.08 times |
| Its first Story | 3.72 | 3.73 | 1.00 times |
| Reading and first Story | | | 1.05 times |
| The page's first answer, personal account | 12.89 | 13.80 | 1.07 times |
| The page's first answer, a work account | 13.17 | 14.31 | 1.09 times |
| The answer after one more step, personal account | 2.95 | 3.18 | 1.08 times |
| The answer after one more step, a work account | 3.18 | 3.54 | 1.11 times |
| "Has anything changed?" | 0.16 | 0.16 | 1.00 times |
| The list, when it is opened | | 0.18 to 0.21 | |

- The limit of 1.1 is met for reading and for the first answer. The answer after a step is a hundredth above it for a work account, in this worst case: every compaction with 200 files kept and about 140 of them not named. The largest real one kept 82.
- Kept for a compaction: 200 paths at most, in the built one exactly 200.
- The four largest real transcripts with a compaction (93, 72, 58 and 46 MB; 4 to 10 compactions): reading takes 1.03 to 1.06 times as much. With the first Story and its counts it is 1.07 for three of them and 1.12 for the largest, whose commands are worked out then, once.

What the first version took, and what changed:

| | First | Now |
|---|---|---|
| Reading, in processor time | 1.14 to 1.16 times | |
| Reading, in instructions | 1.06 once names were ruled out by the summary's words | 1.08 with braces and capitals |
| The first Story | 1.31 times | 1.00 |
| The page's first answer | 1.18 times | 1.07 to 1.09 |
| The answer after one more step | 1.32 to 1.33 times | 1.08 to 1.11 |

The Story had counted for all 20 compactions, while the page shows only its newest 300 events, two or three compactions here. Now it counts for those.

A summary is another program's text. Nine made to be slow (100,000 characters of open braces, of pairs of braces, of lists of 100 in a row) take a tenth of a second at most, with 200 files to look for.

## Real compactions (eval 4)

Every compaction in the transcripts of one work account on this machine: 138. No vault was opened for it: each path counts as it stands.

| | |
|---|---|
| Files and notes surely read before a compaction | 3,723 |
| of them still in the context after it | 90 |
| of the rest, named in the summary | 2,129 of 3,633 (59%) |
| not named | 1,504, of which 223 were read again later |
| Not named, a compaction | median 10, most 33, none in 14 of 138 |
| Kept, a compaction | 82 at most |

The spike found 38 of 52 named (73%). It had looked at notes. The difference is what shell commands read, nine tenths of all entries here, which a summary names less often:

| Brought in by | Named |
|---|---|
| a read tool | 256 of 328 (78%) |
| of them notes | 75 of 106 (71%) |
| of them other files | 181 of 222 (82%) |
| only a shell command | 1,873 of 3,305 (57%) |

### Read by hand

Three times 20 entries at random, each looked up in its summary:

1. One of 20 was named: a file read in two checkouts of one repo, where the prd's rule asked for a folder that both share. 42 entries were like that. The folder is now asked for only where the folders' names differ.
2. Three of 20 were named in a way the prd's rule didn't know: one in braces (`{a,b}.json`), two as "README". Both ways count now.
3. None of 20. Two have a name that stands in the summary, there for a file of another folder.

### Known limits

- 104 of the 1,504 (7%) have a name that stands in the summary without a folder, while files of that name were read from different folders. They are listed, since nobody can tell which was meant.
- 162 of the 1,504 (11%) are files in which Claude Code itself put the long output of a tool or of a background command, read back later. No summary names those.
- `{prd, eval}.md` with a space after the comma is not spelled out, as a shell wouldn't.
