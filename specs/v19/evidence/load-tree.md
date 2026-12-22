# Spike: what real transcripts give a context load tree

Input to v20's plan. Measured 2026-12-22 on one Mac and one work account: 214 transcripts since 2026-12-07 and 423 subagent files, Claude Code 2.1.353 at the time. Read-only, throwaway scripts, counts only: no command, prompt or note text was printed, and other repos are numbered. Nothing in `erudition/` changed.

The tree as decided on 2026-12-21: each item of a thread's context has a parent and a cause; a cause is marked inferred unless a hook loaded the item; a project note's `### Inputs` declare what a session should read, and that is compared with what it read.

| Question | Answer | § |
|---|---|---|
| Who put an item into the context? | exact for every item | 1 |
| Why did the model choose to read it? | a guess for most reads: several earlier items name it | 2 |
| Can the reads be listed at all? | not from the Read tool alone: most files come in through shell commands | 3 |
| Do declared inputs match what sessions read? | the planning and release lines do; `always:` and broad triggers don't | 4 |
| Can a hook hint at a declared input? | yes, and the transcript records it | 5 |
| Can the page show what a compaction dropped, and a subagent's own window? | yes, both | 6 |

## 1. The direct cause is recorded

- All 15,826 tool results name their call, and the answer that made it (`tool_use_id`, `sourceToolAssistantUUID`).
- Every one belongs to a turn whose start is in the file (`promptId`): 13,580 a prompt, 2,246 a background task's report.
- 4,971 calls (31%) carry `attributionSkill`: Claude Code itself says which skill the answer was following.
- A hook's text names its event (`hookEvent`). `instructions` lists each `CLAUDE.md` with its path. 137 of 308 system-written records name the call they came from, such as a skill's body.

So the tree can be **turn → answer → call → result**, with one exact cause for each item: Claude Code, a hook, a prompt, a skill, a call the model made, or a subagent.

## 2. Why the model read it is a guess

For each first read, the earlier items that name the target by path or wikilink, or by its bare file name when none does:

| | First reads | Named by nothing earlier | Named by 2 or more kinds of item |
|---|---|---|---|
| Notes (`read_note`) | 144 | 1% | 70% |
| Files (Read tool) | 569 | 21% | 9% |

- The item that named a note last is another note (24%), another tool's answer (22%), a folder listing (18%), `CLAUDE.md` (12%) or a search (9%). The one that named it first is most often the session-start hook or a listing (26% each).
- **Rule for v20:** show the latest item that names it, other than the model's own words, always as inferred. Show no parent when nothing names it.

## 3. Most reading goes through the shell

- Shell output is 47% of all characters in the main context. Files read with the Read tool are 7%, notes 4%.
- 6,394 of 10,419 shell calls (61%), with 82% of the shell's characters, run a reading or searching program (`cat`, `sed -n`, `grep`, `git show` and the like) on a named file. They name files 14,547 times (at most 8 counted per call), against 641 reads with the Read tool.
- Today the page shows these as "Bash · cat". A tree without them would call most declared repo files unread.
- 2,832 of those calls name one file, so their size is that file's. For the rest the size can't be split between files.
- The match is a list of programs and a pattern for paths. It wasn't checked call by call.

## 4. The approved example against 109 sessions of this repo

Each `when` was matched as a few words against the session's prompts:

| Input | Sessions matched | Of the matched, read it | Of those that read it, matched |
|---|---|---|---|
| planning: the version's `plan.md` | 60 | 63% | 90% |
| planning: `board.md`, `backlog.md` | 60 | 35%, 32% | 88%, 83% |
| releasing: `README.md` | 17 | 65% | 52% |
| the design: `WHY.md` | 13 | 31% | 33% |
| an earlier choice: the decisions note | 20 | 25% | 50% |
| accounts, zones: `access.py` | 47 | 19% | 75% |
| always: the gotchas note | 109 | 7% | – |

- `CLAUDE.md` needs no line: Claude Code loads it in every session.
- **Undeclared isn't wrong.** 80% of the notes and docs these sessions read weren't declared, and most distinct ones were read in one session only (282 of 393 here; 102 of 124, 8 of 12, 32 of 54 and 39 of 45 in the four other repos with five sessions or more). They are the work itself, such as a ticket. Counting each against the note, as the proposal does, would fail every session.
- What the example misses shows up by recurring: `DIRECTION.md` (16 sessions) and `DESIGN.md` (15).
- The 8 docs a repo's other sessions read most cover 20%, 24%, 44% and 81% of a session's reads in the four repos with 19 sessions or more. The list helps a session start; in most repos it can't bound what the session loads.

## 5. A hint at prompt time works

One small live session with a `UserPromptSubmit` hook that added a line naming a file: the model read that file, and the transcript holds the line as `hook_additional_context` with `hookEvent: UserPromptSubmit`. The hook is given `prompt` and `prompt_id`. So a hinted read has a recorded cause. One run shows that it is recorded, not how often a model follows such a hint.

## 6. Compactions and subagents

- **Compactions (63):** the transcript keeps everything from before, and `compactMetadata` has the sizes before and after and the messages kept. The summary names 38 of the 52 notes that were in the context and 65 of the 310 files. 24 of the 52 notes were read again later.
- **Subagents (423):** every file has token counts, and 407 name the call that started them (`toolUseId`). The largest context of each is 48,000 tokens at the median and over 204,000 in one of ten.
- **Expiry:** this account keeps transcripts for 365 days, so the ones from early December don't expire in January. The personal account wasn't checked.

## What v20's plan should take from this

1. Build the tree on the direct cause. Keep "named by" as a second, inferred line.
2. Read file names out of shell commands first; the comparison with declared inputs depends on it.
3. Write `always:` only for what neither Claude Code nor a hook loads already.
4. Let the note's author write the words a trigger matches, and show how often each line was followed, so a line like "accounts" can be narrowed or dropped.
5. Score a declared input that is never read, and an undeclared one that keeps coming back (three sessions or more). Don't score the rest.
6. Leave a subagent's window and what a compaction dropped to later tickets; both are ready to build.
