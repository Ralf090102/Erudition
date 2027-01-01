# 07 merged-dailies

After a merge of two machines' Dailies both machines' decisions hold: nothing that nobody approved stands in the Log, and nothing that was decided waits again.

## Why

`Daily/** merge=union` lets git keep both sides of lines that touch. That never conflicts, and it never lets a line go either. Of six ordinary merges tried, each went wrong in at least one order ([trial](../../evidence/trial.md)). Two machines in daily use make such merges all the time.

## When it looks

1. **After every merge of Erudition's, and at every sync that finds new ones** (D9). `.erudition/merges-looked.json` keeps the commit up to which this machine has looked. A sync looks at every merge commit since, oldest first, whoever made it: Erudition, obsidian-git, or a person's `git pull`.
2. **Where it begins:** without that file, or when its commit isn't an ancestor of the branch any more, at the branch's commit of now. Merges from before 0.32.0 aren't repaired.
3. **At most** the newest 200 merges, and in each only the Dailies that both sides changed since their common base.
4. **Before the next commit, under the writers' lock.** What it repairs goes into that sync's commit and is pushed with it.

## What holds after a merge

For each draft and Log line, known by its `^id`, or by its words where it has none. **Base, A, B:** the Daily in the merge's common base and on its two sides. The answer is the same whichever side is A.

| Base | A | B | After it |
|---|---|---|---|
| – | waits | – | waits |
| – | in the Log | – | in the Log |
| waits | waits | waits | waits; with two different texts the one that differs from the base's |
| waits or – | waits | in the Log | in the Log, with B's text |
| waits | waits | gone | gone |
| waits | gone | gone | gone |
| waits | in the Log | gone | in the Log (D10) |
| waits or – | in the Log | in the Log, same text | in the Log once |
| waits or – | in the Log | in the Log, another text | once: the one that isn't the draft's own text. If both were edited: that of the side whose commit is the later one, and with equal times the greater by its letters |
| in the Log | in the Log | gone | as git merged it: a person took it out |
| a commit line, any | count n | count m | once, with the higher count |
| a line by hand, any | there | there | as git merged it, but once |

- "Gone" is only said of a side whose Daily is there. A side that deleted the whole note decided nothing.
- Indented lines below a line go with it.
- Two approved by both machines stand in the order that git gave them; what is put back into the Log goes to its end.

## How it changes the note

1. It compares what the table says with what the merge's own commit has. Only where these two differ there is something to put right.
2. It then looks at the note as it is now. A line is changed only if the note still has for it what the merge left there. If somebody decided or changed it since, theirs stays.
3. Everything else in the note stays byte for byte: other sections, blank lines, the line ends.
4. It is the same on both machines: both reach the same text from the same merge, so that the two repairs don't conflict. Done twice, the second changes nothing.
5. **The digest hears of it:** a draft that the repair takes away counts as decided on this machine (05's first table does that by itself at the next digest).
6. **Nobody is told** (D11), with one exception: an undecided draft that it takes out of the Log waits on Home like any other.
7. **If git can't tell** (a commit is missing in a shallow clone, git fails, a side isn't UTF-8 or has the same id on lines of two projects), that Daily is left as git merged it, the merge counts as looked at, and one line goes to the log of the syncs.
8. `logline.put_right` stays for what it does today, for readers that see a merge before any sync has looked.

## Non-goals

Other notes than Dailies; a merge driver; merges of three sides; a pull that rebases, which leaves no merge commit to look at; verdicts of the other machine; putting right what a person merged by hand on purpose: a merge commit whose Daily has a text that is neither side's nor git's own union is left alone.

## Edge cases

Two merges one after the other, the second with the first one's repair in it; both machines repair and push in the same minute; a fast-forward (no merge commit, nothing to do); a criss-cross history with two bases (git's own choice, `git merge-base --octopus` isn't used: the first that `git merge-base` names); a renamed Daily; a Daily that only one side has; a pending heading missing on one side; fenced code that looks like a Log line; CRLF on one machine; a day whose Daily somebody has open in Obsidian; a kill, a held note and a moved vault at every moment of it (03's tool); 200 merges with 60 Dailies.

## Files

**May touch:** `erudition/dailymerge.py` (new), `erudition/syncing.py`, `erudition/git_utils.py`, `erudition/hook_stop.py`, `erudition/catchup.py`, `erudition/logline.py`, `tests/test_dailymerge.py` (new), `tests/operations/merges.py`, `tests/test_syncing.py`, `tests/test_git_sync.py`, `tests/test_catchup.py`, `tests/test_logline.py`, `tests/test_pending.py`, `tests/test_concurrency_accounts.py`, `specs/v26/`.
**Must not touch:** `erudition/pending.py`, `erudition/digest.py`, `erudition/state.py`, `erudition/ui_static/`, `README.md`, `specs/board.md`, `specs/backlog.md`.

## Depends on

06. Released as 0.32.0 with it.
