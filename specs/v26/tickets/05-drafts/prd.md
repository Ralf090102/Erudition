# 05 drafts

A draft that was decided stays decided, one that wasn't stays there, and a summary is paid for once, whatever interrupts the digest or the decision.

How this ticket works, and what goes to the backlog: `plan.md`, "How 04 to 09 work" and D4.

## The operations

The table "Ticket 05" in [writes.md](../../writes.md): a session digested for the first time, the same one after it went on, a backfill over several sessions and commits, and a draft approved, edited and discarded, each by the tool, the page and the command line, and as a work account. `tests/operations/drafts.py` holds them. What follows an interrupted decision is the next digest of a session that went on, since nobody decides again about a draft that is gone.

## What has to be true afterwards

1. **The note decides** (D16). The digest looks into the Daily where that session's draft stood, by the state's `date` or, where the state has nothing yet, by the day that is kept with the summary that is owed (3). It looks twice: before it asks for a summary, and again under the writers' lock right before it writes, since asking takes half a minute in which somebody may decide:

   | The state says | In the Daily | What the digest does |
   |---|---|---|
   | pending | the line waits | as today: renews it, but for 2 |
   | pending | the id stands in the Log | counts it as approved, as today |
   | pending | the Daily is there and the id is nowhere in it | **counts it as discarded, writes that down, drafts nothing**, if nothing is under way (below) |
   | pending | the Daily isn't there | as today: drafts it again |
   | pending | the Daily can't be read | leaves the session for the next run, as today |
   | nothing | the line waits, or the id stands in the Log | takes the state from the note, and then goes on as above |
   | nothing | neither | as today: drafts it |
   | approved or discarded | the line waits (a merge was put right, 07) | takes the state from the note: pending again |

   **Under way** is a merge or anything else of git's: `.erudition/merge-running.json` is there, an operation of git's is open, or `index.lock` lies there. Then a Daily may be half written, so nothing is concluded from it, and the session waits for the next run.
2. **What a person changed stays** (D17). The state keeps the line that the digest wrote last for each draft, and the owed summary (3) the one that it is about to write, before the note gets it. Is the waiting line neither of the two, a person changed it: it isn't renewed when the session goes on, until it is decided. So a renewal that was killed halfway isn't taken for a person's words. The state of an older version has no such line; then it is as today.
3. **Paid for once.** The summary is on the disk before its line goes into the note, with the day of the Daily that it is for, and each session's state right after it, not at the end of the whole run. A session that was drafted before midnight, killed there and goes on after it stays in the first day's Daily. A run that is ended after twenty of thirty sessions has asked for twenty summaries, or twenty-one, and the next one asks for the other ten.
4. **Commit lines** are as before: counted again after an interruption, never lowered, never twice.
5. **Files that are held** (backlog, "Files that another program holds" and the two entries after it). Each is played first:
   - a folder of transcripts that can't be listed is an error of that run, and its sessions are looked at by the next one
   - a repo whose `user.email` or commits couldn't be read once has its commits counted later, however long ago that was, up to the 45 days
   - a `git-counted` file that can't be read for longer than a day is named by doctor as a warning, with what to do

   What `list_pending` and `resolve_pending` say of held notes lies in `server.py` and `home.py` and belongs to 06.
6. **The lock of a digest** has its holder's name in it from the first moment on: it is written beside and then takes its place, if none is there. Today a run that is killed between making the file and writing its name blocks the runs of the next ten minutes. The file's form stays, so that an older version on the same machine reads it. A lock whose program is gone is taken over at once, as today.

## Non-goals

Merges of two machines (07), though 1 already takes the other machine's decision from the note; verdicts that are missing after a kill (D24); another text for a draft; whether drafts go straight into the Log (backlog, "Waits for a day").

## Edge cases

A draft approved with an edited text and then deleted from the Log by hand; a line moved by hand into another day's Daily; a person who removes only the `^id`; two copies of a line after a merge; a session that goes on past midnight; one that was drafted on this machine and decided on the other; a draft discarded while its session is being summarised again; a Daily that git is just writing; the state file deleted; the state of 0.30.1 with 1,000 sessions; a digest and a decision at the same time; an account's digest beside the personal one; 60 days after which the state forgets a session.

## Files

**May touch:** `erudition/pending.py`, `erudition/state.py`, `erudition/digest.py`, `erudition/verdicts.py`, `erudition/gitsource.py`, `erudition/hook_digest.py`, `erudition/transcript.py`, `erudition/review.py`, `erudition/doctor.py`, `tests/operations/drafts.py`, `tests/operations/drafts.seen`, `tests/test_pending.py`, `tests/test_digest.py`, `tests/test_digest_hooks.py`, `tests/test_digest_logged.py`, `tests/test_verdicts.py`, `tests/test_gitsource.py`, `tests/test_written_back.py`, `tests/test_doctor.py`, `tests/test_ui_drafts.py`, `specs/v26/`.
**Must not touch:** `erudition/dailynote.py`, `erudition/logline.py`, `erudition/server.py`, `erudition/syncing.py`, `erudition/ui.py`, `tests/operations/notes.py`, `README.md`, `specs/board.md`, `specs/backlog.md`.

## Depends on

03. Released as 0.31.0 with 04.
