# Before v27: what was counted

On the Mac, 2027-01-01 and 02, by scripts that read the work account's transcripts and print counts only. Characters divided by four stand for tokens.

## What long sessions read again

355 recorded sessions of this repo with five turns or more, mostly Opus. A text counts at every turn in which it stands in the context, until a compaction.

| Part of all text read over all turns | Share |
|---|---|
| What stands there at the first reply (52,000 tokens at the median) | 25.0% |
| Shell results over 8,000 characters | 14.0% |
| Smaller shell results | 9.6% |
| What Claude wrote into its tools | 6.0% |
| Results of Read over 8,000 characters | 1.6% |
| Other tools, and replies | 1.8% |
| Not told apart (thinking, hints, prompts) | 42% |

Cut down to 2,500 characters each, the shell results over 8,000 would save 11.5%, and 10.2% in the 58 sessions of 100 turns and more, which hold 82% of all that is read.

## Searches

`search_notes` in real sessions: 256 calls, 30 without a match, 55 answers over 8,000 characters. 25 queries held a character that FTS5 doesn't take outside quotes; 14 of them found nothing. Not counted: 212 calls of trial and test sessions, which looked for planted words.

## Leftovers in this repo

40 worktrees beside the main folder: 26 merged, clean and pushed; 5 clean and pushed, not merged; 4 clean with unpushed commits; 5 with changes. 636 local branches: 512 in `origin/main`'s history; of the other 127 (counted a little later), 44 end at the head of a merged pull request, 40 have the files of some commit of `main` (37 of them among the 44), and `git merge-tree` calls 3 empty. Two worktrees hold ignored files that no build made.
