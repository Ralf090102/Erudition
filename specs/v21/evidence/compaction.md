# v21/13 compaction: the numbers

Measured 2026-12-24 on macOS, Python 3.15.2. Before is the merge this branch started from (f0f5bab), first round is the branch at its first review (ab6ab58), now is the branch after its second round. Only numbers left the transcripts.

## Time (eval 3)

Other work ran on the machine, so the counts are of instructions a process retired (macOS keeps them), in billions. Runs beside each other repeat to about a hundredth, runs hours apart to about 7 in a hundred, so before and now were measured together; the first round's column was measured an hour earlier.

The transcripts are built, 52 MB with 20 compactions, and harder than the first round's: 310 files and 10 notes read before each compaction, 45 of the commands over two files, 60 of the files in a repo the work account may not know of. The files make no events, so the page counts for all 20 compactions, where the first round's transcript had it count for two or three. "45 folders" has the files of every span in the same ones. "900 folders" has new ones for each span; the most a real session had is 96.

| | Before | First round | Now | |
|---|---|---|---|---|
| **45 folders** | | | | |
| The answer after one more step, personal account | 2.02 | 5.05 | 2.14 | 1.06 times |
| The answer after one more step, a work account | 2.04 | 4.94 | 2.14 | 1.05 times |
| "Has anything changed?", either | 0.008 | 0.02 | 0.03 | |
| The page's first answer, personal account | 11.5 | 16.2 | 14.5 | 1.26 times |
| The page's first answer, a work account | 11.7 | 16.2 | 14.7 | 1.26 times |
| **45 folders, 60 notes a compaction** | | | | |
| The answer after one more step, personal account | 2.10 | 2.95 | 2.14 | 1.02 times |
| The answer after one more step, a work account | 2.15 | 4.64 | 2.23 | 1.04 times |
| **900 folders** | | | | |
| The answer after one more step, personal account | 2.03 | 5.25 | 2.37 | 1.17 times |
| The answer after one more step, a work account | 2.03 | 5.35 | 2.39 | 1.18 times |
| "Has anything changed?", either | 0.008 | 0.23 | 0.28 | |
| **All of them** | | | | |
| Reading the transcript | 8.00 | 8.47 | 8.58 | 1.07 times |
| The list, when it is opened | | 0.22 to 0.28 | 0.18 to 0.27 | |

- The limit of 1.1 is met for reading and for the answer after a step, up to several hundred folders. With 900 it is not: each look asks for every folder whether a link in it leads elsewhere by now.
- What a build found out is kept for the next one, while the vault and all it asked are as they were. A note saved in the vault makes the next answer count again: 1.19 to 1.21 times with 45 folders, 1.4 to 1.7 with 900.
- The first answer is over the limit in these transcripts, once for each time a page is opened: about half of what counting takes is working out which files each shell command surely read.
- One file asked for the first time takes about 0.05 million instructions. It took about 0.7 in the first round, where the vault's side and the account's side each followed the path.

The four largest real transcripts with a compaction, against before:

| | Compactions | Reading | With its Story and counts |
|---|---|---|---|
| 93 MB | 4 | 1.03 times | 1.11 times |
| 72 MB | 10 | 1.07 times | 1.07 times |
| 58 MB | 4 | 1.04 times | 1.06 times |
| 48 MB | 12 | 1.08 times | 1.09 times |

## Memory (eval 3)

Every file read before a compaction is kept, since a cut would have to know who looks. In the built transcript that is 6,420 entries of 456 bytes, 2.9 MB of the reader's 21.3 MB. Before, the reader took 18.4 MB; the first round's 200 a compaction took 1.4 MB. No bound by number is needed: an entry takes a read that has its own record in the transcript, and the reader already kept each path of the whole session (`Record.reads`). The most a real compaction had is 86.

A summary is another program's text. Fifteen made to be slow (100,000 characters of open braces, of pairs of braces, of `_`, of a name inside a longer one) take less than two tenths of a second, with 400 files to look for.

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

### After the second round

The first round and now, over the same transcripts: 148 compactions by then.

| | First round | Now |
|---|---|---|
| Files and notes surely read before a compaction | 4,004 | 4,004 |
| not named | 1,613 | 1,613 |
| of them read again later | 261 | 261 |
| Not named, and the name with its ending stands somewhere in the summary | 134 (8.3%) | 134 (8.3%) |
| of them a file that shares its name with one of another folder | 106 | 106 |
| of them only inside a longer name (`test_x.py` for `x.py`) | 28 | 28 |

- The ways to write a name that the second round added (beside a script without capitals, in emphasis, escaped, in a link's target) don't occur in this account's summaries for a file that was listed, and none of the 106 lies at the top of the vault or of its session's folder. So they change no real list here. The tests hold them.
- 20 more entries at random, read by hand: none is named in its summary.
- A reader who knows which of two files was meant would call at most the 106 named, 6.6% of the entries.

### Known limits

- 104 of the 1,504 (7%) have a name that stands in the summary, while files of that name were read from different folders. They are listed, unless their folder is said with the name or they lie at the top.
- 162 of the 1,504 (11%) are files in which Claude Code itself put the long output of a tool or of a background command, read back later. No summary names those.
- `{prd, eval}.md` with a space after the comma is not spelled out, as a shell wouldn't.
