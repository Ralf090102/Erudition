# 13 compaction

After a compaction, Story lists the notes and files that were in the context and that the summary doesn't name (D12).

Facts (2026-12-22 and 23, this account's transcripts): the transcript keeps everything from before; a `compact_boundary` record has the sizes and mostly `preservedMessages`; the summary comes as a user record with `isCompactSummary`. Of 52 notes that were in a context, the summary named 38, and 24 were read again later.

## Behaviour

1. **What was in it.** At a compaction the reader has the items since the one before (`record.steps`, `waiting`). Of those it keeps each file or note that was read (`target` of kind path, `files`) once, with its characters and how often; not what the program itself loads again (instructions, memory files, skills' lists). A list has the 200 largest not named, of those the viewer may know of [2026-12-24: cut after the viewer's filter, so that a hidden file changes nobody's list].
2. **What is left out of the list:** what the summary names, and what is in a message that was kept (`preservedMessages`).
   - A file counts as named when its name with its ending stands in the summary as a whole word, or without `.md` inside a link or backticks, or, when the name has a hyphen or a digit, anywhere; letter case aside. So "the plan" doesn't name `plan.md`.
   - Several names in braces count as a shell spells them out: `{prd,eval}.md`, one level, at most 100 names a word [2026-12-24].
   - A name all in capitals counts without its ending where it stands in capitals: "the README" names `README.md`, "the readme" doesn't [2026-12-24].
   - A name counts beside a letter of a script without capitals (`请读plan.md。`), in Markdown's emphasis (`_a.py_`), with its `_` escaped (`a\_b.py`), and with `%20` in a link's target [2026-12-24].
   - When two of the files share a name, the folder before it must stand there too. Where their folders have the same name (two checkouts), the name is enough. A file at the top of the vault, or right in the folder the session started in, has no folder to say: the name without one means it [2026-12-24].
   - One file is one entry, by whatever way it was read: a link to it, a path with `..`. What names or keeps one of its ways settles the file [2026-12-24].
   - Limits [2026-12-24]. These are listed though a reader sees the name: a file that shares its name, when its folder is said apart from it (a table, a tree, "In v2/: plan.md"); a name written with a non-breaking hyphen or space; braces with a space in them (`{prd, eval}.md`); a name that is part of 1,000 longer ones before it stands alone.
   - Until the summary's record has come, nothing is said.
3. The `compacted` event gets `unnamed`: how many. `POST /api/unnamed {"thread", "at"}` → `{"items": [{"path", "folder", "tokens", "times", "again"}], "more"}`, the largest 40; `again` when it was read again after that compaction.
4. **The page.** Under "Compacted": "12 notes and files aren't named in the summary", which opens on the list: name and folder as in Story (04), tokens (≈), "read again since" in muted text. A vault note opens the peek. Zero: no line.
5. Accounts: a path goes through `filesight` (04). What the viewer may not see is left out and not counted.
   - For an account, the whole way to a file is asked about: the path as it is written, the folder of each link followed on it (those before a `..` too), and where it ends. If the account may not know of one of them, the list and the count are as if the file was never read that way [2026-12-24].
   - So the list may omit a file that Story says was read. A note read through a link of the person's own to the vault is omitted too: the settings know the vault only by its real path [2026-12-24].
   - A link above the folders an account's work lies in (its code, its projects, its Claude folder) hides nothing: every path there goes through it [2026-12-24].
6. `clear` and a session resumed from another are no compaction.

## Non-goals

Loading anything again; saying before a compaction what would go; images, replies and prompts; a judgement of the summary.

## Files

**May touch:** `erudition/sessions.py`, `erudition/threadpage.py`, `erudition/ui.py` (one route), `erudition/ui_static/story.js`, `thread.css`, `tests/test_sessions*.py`, `test_threadpage.py`, `scripts/ui_checks/thread.py`.
**Must not touch:** `loadtree.py`, `inputsread.py`, `transcript.py`, `upgrade.py`, `home.py`.

## Depends on

06 (04's `filesight` and event form).
