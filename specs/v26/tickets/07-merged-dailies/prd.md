# 07 merged-dailies

After a merge of two machines' Dailies both machines' decisions hold: nothing that nobody approved stands in the Log, and nothing that was decided waits again.

## Why

`Daily/** merge=union` lets git keep both sides of lines that touch. That never conflicts, and it never lets a line go either. Of six ordinary merges tried, each went wrong in at least one order ([trial](../../evidence/trial.md)). Two machines in daily use make such merges all the time.

The rule below was played as a model before it was written down ([merges_model.py](../../evidence/merges_model.py), results in the trial). The plan's first rule compared the two sides of each merge by themselves. It lost decisions when the second machine looked at a merge that the first one had already put right, and when a later merge built on one that nobody had put right.

## What a line should be

A line is a draft or a Log line, known by its `^id`, or by its words where it has none. In a commit it **waits**, stands **in the Log** with a text, or is **gone**. As the readers have it, a line in the Log hides a waiting one with the same id.

What a line should be after a commit is worked out along the Daily's own commits, oldest first:

1. **After an ordinary commit:** what the note has, if that commit changed the line. If it didn't, what it should have been before. Other words for a waiting line are no decision: they don't bring back one that should be gone or in the Log.
2. **After a merge:** from what it should be on the two sides and at their common base.
   - Both sides say the same: that.
   - One side says what the base says: the other side's.
   - Both differ from the base: the dearest of the two (D10). First an edited text in the Log, then an approved one, then gone, then waiting. Of two that are equally dear, that of the later commit; with equal times the greater by its letters.
3. **Edited** is a text in the Log that never stood as a waiting line in that side's commits.
4. **A side whose Daily isn't there** changed nothing.
5. **Commit lines** (`auto:git`): the highest count that any side has.
6. **Lines without an id** go by how often the same words stand there, by the same rule; where both sides changed that number, the greater one.

Examples, the same whichever side merges:

| Base | One side | The other | It should be |
|---|---|---|---|
| – | waits | – | waits |
| waits | in the Log | waits | in the Log |
| waits | gone | waits, with other words | gone |
| waits | in the Log | gone | in the Log |
| waits | in the Log | in the Log, edited | once, edited |
| in the Log | gone | in the Log | gone |
| in the Log | in the Log, edited | in the Log | once, edited |
| in the Log | in the Log, edited | gone | in the Log, edited |
| in the Log, by a merge's fault | put right: waits | in the Log, by the same fault | waits |
| in the Log, by a merge's fault | put right, then approved | put right: waits | in the Log |

Two outcomes are as meant: an edit that gave way to another one doesn't come back when that other one is deleted, and who removes one of two copies of a draft from the Log has approved the one that is left.

## When it looks

1. **After every merge of Erudition's, and at every sync that finds new ones** (D9), whoever made them: Erudition, obsidian-git, or a person's `git pull`. `.erudition/merges-looked.json` keeps two commits: where this machine began, and up to where it has looked.
2. **Where it begins:** without that file, or when one of its commits isn't an ancestor of the branch any more, at the branch's commit of now. What the notes have there counts as right. Merges from before 0.32.0 aren't repaired.
3. **The order in a sync:** commit, fetch, merge, put right, push. Nothing is pushed between a merge and its look. The program behind a start fetches, merges and puts right as well, and pushes nothing, as today.
4. **At most** the newest 200 merges at a time, and of each only the Dailies that both sides changed since their common base. For those the commits are read back to where this machine began.

## How it changes the note

1. Under the writers' lock it compares each of these Dailies, as it is now, with what its lines should be after the branch's last commit. Only lines that differ are touched.
2. **What somebody changed since** stays: a line that the note has otherwise than the last commit isn't touched. The next look sees it as a decision.
3. **The repair is a commit of its own,** with these Dailies and nothing else, made before the lock is let go. So the other machine sees a later approval as a change, and doesn't undo it. It goes through the checks that a Stop's commit goes through; where one of them holds the sync, nothing is put right until it is free.
4. **Killed between the note and the commit:** before the first note is written, `merges-looked.json` gets the names of the Dailies and the sum of each one's bytes before and after. The next look finds that. A Daily with one of the two sums is put right and committed. One with any other was changed by somebody meanwhile, and stays as it is.
5. Everything else in the note stays byte for byte: other sections, blank lines, the line ends. Indented lines below a line go with it. What is put back goes to the end of its section.
6. Both machines reach the same text from the same merge, so two repairs at the same time don't conflict. Done twice, the second changes nothing.
7. **Nobody is told** (D11). A draft that is taken out of the Log waits on Home like any other, and the next digest takes each decision from the note (05).
8. **If git can't tell** (a commit is missing in a shallow clone, git fails, a side isn't UTF-8 or has the same id on lines of two projects), that Daily is left as git merged it, the merge counts as looked at, and one line goes into `.erudition/catch-up.log`.
9. `logline.put_right` stays for what it does today, for readers that see a merge before any sync has looked.

## Non-goals

Other notes than Dailies; a merge driver; merges of three sides; a pull that rebases, which leaves no merge commit to look at; verdicts of the other machine; a waiting line that one machine's digest renews while a person rewords it on the other: the later one stays, the other is in git (backlog).

## Edge cases

Two merges one after the other, the second with the first one's repair in it, and the second with the first one unrepaired on one side; both machines repair and push in the same minute; machines that got 0.32.0 on different days, and one that still has 0.31.0; a repair whose commit fails (a hook, a key that asks); a fast-forward; a criss-cross history with two bases (the first that `git merge-base` names); a renamed Daily; a Daily that only one side has; a pending heading missing on one side; two headings `## Log (pending)` after git's union merge, with lines of the Log below the first of them (10 found it without a kill; the readers look below the first alone); the same id in both sections of one side; fenced code that looks like a Log line; CRLF on one machine; something else staged by a person during the repair; a day whose Daily somebody has open in Obsidian; a kill, a held note and a moved vault at every moment of it (03's tool); 200 merges with 60 Dailies.

## Files

**May touch:** `erudition/dailymerge.py` (new), `erudition/syncing.py`, `erudition/git_utils.py`, `erudition/hook_stop.py`, `erudition/catchup.py`, `erudition/logline.py`, `tests/test_dailymerge.py` (new), `tests/operations/merges.py`, `tests/operations/merges.seen`, `tests/test_syncing.py`, `tests/test_git_sync.py`, `tests/test_catchup.py`, `tests/test_logline.py`, `tests/test_pending.py`, `tests/test_concurrency_accounts.py`, `specs/v26/`.
**Must not touch:** `erudition/pending.py`, `erudition/digest.py`, `erudition/state.py`, `erudition/ui_static/`, `README.md`, `specs/board.md`, `specs/backlog.md`.

## Depends on

06. Released as 0.32.0 with it.
