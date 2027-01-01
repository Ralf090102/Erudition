# 05 drafts

A draft that was decided stays decided, one that wasn't stays there, and a summary is paid for once, whatever interrupts the digest or the decision.

How this ticket works, and what goes to the backlog: `plan.md`, "How 04 to 09 work" and D4.

## The operations

The table "Ticket 05" in [writes.md](../../writes.md): a session digested for the first time, the same one after it went on, a backfill over several sessions and commits, and a draft approved, edited and discarded, each by the tool, the page and the command line, and as a work account. `tests/operations/drafts.py` holds them. What follows an interrupted decision is the next digest of a session that went on, since nobody decides again about a draft that is gone.

## What has to be true afterwards

1. **The note decides** (D16). Before the digest drafts a session again, it looks into the Daily where that session's draft stood, by the state's `date`:

   | The state says | In the Daily | What the digest does |
   |---|---|---|
   | pending | the line waits | as today: renews it, but for 2 |
   | pending | the id stands in the Log | counts it as approved, as today |
   | pending | the Daily is there and the id is nowhere in it | **counts it as discarded, writes that down, drafts nothing** |
   | pending | the Daily isn't there | as today: drafts it again |
   | pending | the Daily can't be read | leaves the session for the next run, as today |
   | nothing | the line waits, or the id stands in the Log | takes the state from the note, and then goes on as above |

2. **What a person changed stays** (D17). The state keeps the line that the digest wrote last for each draft. Is the waiting line another one, a person changed it: it isn't renewed when the session goes on, until it is decided. The state of an older version has no such line; then it is as today.
3. **Paid for once.** The summary is on the disk before its line goes into the note, and each session's state right after it, not at the end of the whole run. A run that is ended after twenty of thirty sessions has asked for twenty summaries, or twenty-one, and the next one asks for the other ten.
4. **Commit lines** are as before: counted again after an interruption, never lowered, never twice.
5. **Files that are held** (backlog, "Files that another program holds" and the two entries after it). Each is played first:
   - `list_pending` and `erudition pending` name each Daily and each project note that they couldn't read, and that drafts may be missing for it. Today they leave them out.
   - `resolve_pending` says of an id that it can't look up now "can't be looked up now: `<note>` is in use", never "no pending line", and doesn't put it among the refusals.
   - a folder of transcripts that can't be listed is an error of that run, and its sessions are looked at by the next one
   - a repo whose `user.email` or commits couldn't be read once has its commits counted later, however long ago that was, up to the 45 days
   - a `git-counted` file that can't be read for longer than a day is named by doctor as a warning, with what to do
6. **The lock of a digest** whose program died is taken over at once when that program is gone, as today, and by the next run at the latest.

## Non-goals

Merges of two machines (07), though 1 already takes the other machine's decision from the note; verdicts that are missing after a kill (D24); another text for a draft; whether drafts go straight into the Log (backlog, "Waits for a day").

## Edge cases

A draft approved with an edited text and then deleted from the Log by hand; a line moved by hand into another day's Daily; a person who removes only the `^id`; two copies of a line after a merge; a session that goes on past midnight; one that was drafted on this machine and decided on the other; the state file deleted; the state of 0.30.1 with 1,000 sessions; a digest and a decision at the same time; an account's digest beside the personal one; 60 days after which the state forgets a session.

## Files

**May touch:** `erudition/pending.py`, `erudition/state.py`, `erudition/digest.py`, `erudition/verdicts.py`, `erudition/gitsource.py`, `erudition/hook_digest.py`, `erudition/transcript.py`, `erudition/review.py`, `erudition/doctor.py`, `tests/operations/drafts.py`, `tests/test_pending.py`, `tests/test_digest.py`, `tests/test_digest_hooks.py`, `tests/test_digest_logged.py`, `tests/test_verdicts.py`, `tests/test_gitsource.py`, `tests/test_written_back.py`, `tests/test_doctor.py`, `tests/test_ui_drafts.py`, `specs/v26/`.
**Must not touch:** `erudition/dailynote.py`, `erudition/logline.py`, `erudition/server.py`, `erudition/syncing.py`, `erudition/ui.py`, `tests/operations/notes.py`, `README.md`, `specs/board.md`, `specs/backlog.md`.

What 05 needs changed in `server.py` (the words of `resolve_pending` come from `pending.py`) it says to the coordinator.

## Depends on

03. Released as 0.31.0 with 04.
