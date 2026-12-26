# What the walker found (2026-12-25 and 26)

`scripts/walks/` goes through the page at random and holds it to four rules after each step: typed text is never lost (R1), "done" is never false (R2), no account sees what it may not (R3), an open tab shows what a new one shows (R4). What it found on 0.24.1 stands here. Nothing of it is cured; each has its path in `scripts/walks/paths/open/`, which plays the fault again:

    env -u CLAUDE_CONFIG_DIR uv run --with playwright==1.66.1 python scripts/walks/run.py --path scripts/walks/paths/open/R2-1.json --shots <folder>

## Its hours

`run.py --minutes 60 --walkers 4`, on a Mac with 10 cores and 16 GB. In all but the first, other work ran beside it, so it took fewer steps.

| Hour | Steps on the page (a minute for each walker) | Steps of the server alone | Known faults met | New | Of these true | Most memory |
|---|---|---|---|---|---|---|
| 1 | 30,487 (135) | 2,045 | 667 | 18 | 6 | 4.8 GB |
| 2 | 22,161 (97) | 1,573 | 612 | 8 | 4 | 4.5 GB |
| 3 | 20,686 (92) | 1,454 | 530 | 8 | 3 | 4.5 GB |
| 4 | 22,801 (101) | 1,555 | 577 | 6 | 3 | 4.5 GB |
| 5 | 20,127 (88) | 1,599 | 701 | 10 | 5 | 4.6 GB |
| 6 | 27,920 (124) | 1,909 | 816 | 3 | 1 | 4.7 GB |

"New" is what failed three times of three and has no path in `paths/open/` under its name. Most were flaws of the oracle: a message read as an answer to another change, a view that the page itself had narrowed, a login that had ended. Each was cured in the oracle and played again. The true ones have a path below, or are named beside the path that has the same cause (`also`).

The walker itself was changed between the hours, so that it finds more: before the fifth it learned to let a change be when something stands in its way, to write on while a text is saved, and to try the plainest trouble first. That is why the fifth found more again.

In the sixth hour each of the map's 238 ways (148 controls, 14 moves of a person, 76 things around the page) was walked at least 20 times, and at least 16 times by each of the two accounts where both can. 39 of them stayed under 20 for one of the two: at 124 steps a minute an hour holds 58 steps for each way and account, and a way takes three to eight. In the fifth, which was slower, four ways had ended at 17 to 19; since then a long run catches up on what it walked least.

No walker had to begin again, and nothing was left after the end. In hours 1, 2 and 4 one walk broke off by a flaw of the walker; the one of hours 2 and 4 is cured, and none broke off since.

## The faults

Steps are the path's own, with the one that opens the tab. "Bombadil" says whether the other tool found it as well (below).

### Text that is lost (R1)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R1-1` | 3 | What stands in the inbox field is gone after a reload or after the tab closes, and the browser doesn't ask. | yes |
| `R1-2` | 7 | An objective is being reworded, or text is being added to a note, while another program renames or deletes the note: the text stands in no view any more. | no |
| `R1-3` | 4 | "Compact" was pressed and its answer takes a few seconds. What is typed for the compaction meanwhile is cleared by the answer. | no |

### "Done" that is false (R2)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R2-1` | 4 | "Approved.", "Discarded." or "Added to inbox." with its Undo, and within that time the account loses its access: nothing was done, and the page that says so before never says otherwise. | no |
| `R2-2` | 5 | The server did it and its answer got lost: the page says "Not saved". Tried again it says "This changed meanwhile." So for each kind of change: approve, discard, reword, add, tick, move, delete, restore, and an account's settings. | no |
| `R2-3` | 6 | "Discarded." for several drafts, the person goes to another view, and the server refuses one of them because its words changed, or can't be reached: nobody is told. The same when the draft itself is gone by then, as its Daily was deleted or another program handled it: the refusal is only written beside the draft. | no |
| `R2-4` | 5 | "Discarded.", the net is away for a few seconds so that the bar says "Erudition has stopped", and the person reloads: the discard is lost and the browser doesn't ask. | no |
| `R2-5` | 6 | The page says "This changed meanwhile." about its own save, as long as the slow answer to it is on its way; also when Save is pressed twice. | no |
| `R2-6` | 5 | A draft is changed to begin with `[[Project]]` and approved, and the person reloads: the server refuses it, the page that would say so is gone, and with it the text. | no |
| `R2-7` | 3 | A work account approves a draft while another program holds the project's note: the page says "Already handled elsewhere.", the draft waits as before, and this tab leaves it out until it is loaded anew. | no |

### What an account may not see (R3)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R3-1` | 4 | An account loses a folder while the person types in a form: what it showed of that folder stays until the person stops typing. | no |
| `R3-2` | 3 | The same with the objectives, a note or a search open: these stay until the tab is shown again. | no |
| `R3-3` | 5 | The approved access can't be read any more, and the person goes to what waits on them: the view shows what it kept of all folders and doesn't say that it is old. The memories stay as well. | no |
| `R3-4` | 5 | A note is open beside the view, and the account loses its folder: the note stays until the person closes it. | no |

### An open tab that is old (R4)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R4-1` `R4-2` `R4-3` `R4-4` `R4-8` | 3–4 | A note, the objectives, the memories, a search and Settings stay as they were until their tab is shown again. By design so far (`follows` is false for them), and listed because a person can't tell. | no |
| `R4-5` | 3 | A project's Inputs are read when the view is entered, and never again. | no |
| `R4-6` | 2 | A transcript is deleted: the running server goes on telling the thread from its memory, a new one doesn't know it. | no |
| `R4-7` | 7 | An objective is reworded and another one is added before the answer is here: the list keeps the older of the two answers. | no |
| `R4-9` | 5 | Day or night is chosen in Settings and again in the rail before the first answer: Settings shows the first choice. | no |
| `R4-10` | 3 | "How it got here" keeps saying "declared" of a note that was deleted, or misses it for a new one. | no |
| `R4-11` | 5 | The number of tokens beside a compaction's summary stays as it was when it was asked for. | no |
| `R4-12` | 4 | A thread of an account that lost its access: the server gives its document no tag, so the open tab is never told that it changed. | no |
| `R4-13` | 4 | A draft is selected and then goes, as its Daily was deleted: the bar still says "1 selected". | no |
| `R4-14` | 3 | "Changed by this thread" stands only in a tab that showed that thread before. | no |
| `R4-15` | 6 | A note says "changed yesterday" after the person changed it in this very view. | no |
| `R4-16` | 4 | Home stays open over a night in which nothing of it changed: it goes on showing the day before, and that day's lines as "Yesterday". | no |
| `R4-17` | 5 | A thread begins a new session with as many routine commands as the last one had: the open list keeps the old ones. | no |
| `R4-18` | 5 | A project's note is deleted while the objectives are open in a hidden tab: shown again, the view says "Couldn't be read" of the project and still counts its objectives and the project itself. | no |
| `R4-19` | 4 | A project's decisions are opened while the server can't be reached: "The decisions couldn't be read: Erudition has stopped." stays when the server is long back, and nothing offers to read them again. | no |

### Errors

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `errors-1` | 2 | A Daily note is held by another program as Home is read: a script fails (`unlinked` or `asDay` in `format.js`), and part of Home isn't drawn. | yes |

## Left for 09

- **No hour without a new find yet.** The sixth found one (`R2-7`). After it, 14 minutes with three walkers (`--seed after-the-sync`, 3,367 steps on the page) met the known faults 100 times and one flaw of the oracle, which is cured (`paths/compaction-beside-an-old-refusal.json`). No whole hour was walked with the code as it is now: after the sixth came the wait for the vault's sync, the pressing of "Sync now" for changed access files, and the rule that "Syncing…" ends.
- **`R4-20`, not judged** (6 steps, `--seed lambda --page --walks 8 --walkers 1`; it failed each time it was played): "How it got here" is open, the thread compacts and asks, and then changes a note. The list stays at 3 items, a new tab shows 4. The page asks for the list again when the thread's tokens, compactions, state or subagents change (`askTree` in `thread.js`), and none did. Whether a real transcript can grow by an edit and keep its number of tokens has to be looked up: if it can't, the built vault has to raise it.
- **39 of the 238 ways stayed under 20 for one of the two accounts** in the sixth hour, none under 16.
- **One walk of the first hour broke off** by a flaw of the walker that wasn't found. None broke off since the cure in the fourth hour, which had another cause.
- **Two faults that were planted by hand aren't found**: a view that is old and heals at its next question, a second later, and a race inside the server within one look.
- **What no rule judges**: a note that is open beside the view may get old; a view is not compared with a new one while a form is open in it or a text is selected; "Saved" of the colours, "Keep" of two memories that say the same and "seen" of a thread are not looked up on the disk; "copy" is only tried by the owner; a message that names only the number of several drafts isn't held to each of them.

## Bombadil beside it

Bombadil 0.9.0, tried once on the same built vault, in a sandbox without a network and in a folder that is gone again: 12 runs of 60 s, 12,855 actions (about 1,070 a minute in one browser), with four properties of our own written for it (typed text stays, no other host, no error, no marker of another account).

| | Bombadil | the walker |
|---|---|---|
| Actions a minute | about 1,070 | 92 to 206 for each walker |
| Faults found | 2 (`R1-1` in every run, first after 2 to 37 s; `errors-1` in one run of twelve) | all of the above |
| Found by it alone | none | all but those two |
| Can tell R1 | what leaves a field, yes; what became of it on the disk, no | yes |
| Can tell R2 | no: it sees the page and not the disk | yes |
| Can tell R3 | only by words that are given to it | yes, also in storage, history and answers |
| Can tell R4 | no: it has one tab and no new server to compare with | yes |
| Things beside the page (another program, a second account, the clock, the net) | no | 76 kinds |
| The way to a fault | the whole run | cut to its shortest, played again from a new world |

It is five to ten times as fast because it waits for nothing and compares nothing. It can't put the vault back between two tries, and the page's login is good once, so a run can't be repeated or shortened. It joins nothing of ours.
