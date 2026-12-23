# 13 compaction

After a compaction, Story lists the notes and files that were in the context and that the summary doesn't name (D12).

Facts (2026-12-22 and 23, this account's transcripts): the transcript keeps everything from before; a `compact_boundary` record has the sizes and mostly `preservedMessages`; the summary comes as a user record with `isCompactSummary`. Of 52 notes that were in a context, the summary named 38, and 24 were read again later.

## Behaviour

1. **What was in it.** At a compaction the reader has the items since the one before (`record.steps`, `waiting`). Of those it keeps each file or note that was read (`target` of kind path, `files`) once, with its characters and how often, the 200 largest; not what the program itself loads again (instructions, memory files, skills' lists).
2. **What is left out of the list:** what the summary names, and what is in a message that was kept (`preservedMessages`).
   - A file counts as named when its name with its ending stands in the summary as a whole word, or without `.md` inside a link or backticks, or, when the name has a hyphen or a digit, anywhere; letter case aside. So "the plan" doesn't name `plan.md`. When two of the files share a name, the folder before it must stand there too. (Only where those folders' names differ: one file read in two checkouts of a repo is one name.)
   - Added 2026-12-24, from reading 20 random entries of real compactions: braces are spelled out first (`{prd,eval}.md` names both), and a name all in capitals, three letters or more, counts as a plain word in capitals ("README").
   - Until the summary's record has come, nothing is said.
3. The `compacted` event gets `unnamed`: how many. `POST /api/unnamed {"thread", "at"}` → `{"items": [{"path", "folder", "tokens", "times", "again"}], "more"}`, the largest 40; `again` when it was read again after that compaction.
4. **The page.** Under "Compacted": "12 notes and files aren't named in the summary", which opens on the list: name and folder as in Story (04), tokens (≈), "read again since" in muted text. A vault note opens the peek. Zero: no line.
5. Accounts: a path goes through `filesight` (04). What the viewer may not see is left out and not counted.
6. `clear` and a session resumed from another are no compaction.

## Non-goals

Loading anything again; saying before a compaction what would go; images, replies and prompts; a judgement of the summary.

## Files

**May touch:** `erudition/sessions.py`, `erudition/threadpage.py`, `erudition/ui.py` (one route), `erudition/ui_static/story.js`, `thread.css`, `tests/test_sessions*.py`, `test_threadpage.py`, `scripts/ui_checks/thread.py`.
**Must not touch:** `loadtree.py`, `inputsread.py`, `transcript.py`, `upgrade.py`, `home.py`.

## Depends on

06 (04's `filesight` and event form).
