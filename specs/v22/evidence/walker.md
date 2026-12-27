# What the walker found (2026-12-25 to 27)

`scripts/walks/` goes through the page at random and holds it to four rules after each step: typed text is never lost (R1), "done" is never false and harms nothing else (R2), no account sees what it may not (R3), an open tab shows what a new one shows and comes to rest (R4). What it found on 0.24.1 stands here. 27 of these faults are cured by now (tickets 08 and 09, below); each of the others has its path in `scripts/walks/paths/open/`, which plays the fault again. `scripts/walks/known.json` is the one list of what is open, and of the held paths that pass over something open on their way:

    env -u CLAUDE_CONFIG_DIR uv run --with playwright==1.66.1 python scripts/walks/run.py --path scripts/walks/paths/open/R2-1.json --shots <folder>

## Its hours

These six were walked with the walker as it was first handed in. It came back once, since a new fault could hide behind a known one's name; what it finds since is below the table.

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

**Since it came back** (`--minutes 30 --walkers 2 --seed round-2-end`, with other work beside it): 7,761 steps on the page in 181 walks (146 a minute for each walker) and 1,687 of the server alone in 119. No walk broke off, 2.4 GB at most. Known faults were met 431 times, by 30 of the 49 open paths. Five finds were new: one is true (`R4-28`), four were flaws of the oracle, each cured and held by a path in `paths/`:

- a memory that is changed from the list of what to tidy has a row in the list of all as well (`memory-edited-from-the-tidy-list`),
- a project's inputs were asked for in the same moment as they changed (`inputs-asked-as-sessions-read`),
- an access that couldn't be read was approved anew in the page (`broken-access-is-approved-anew`),
- a page whose net was back had not yet caught up (`late-news-once-the-net-is-back`).

The map had 260 ways then.

**The third round** (2026-12-27). A fresh reader had found five faults that the walker walked past, and that half of its new finds were flaws of the oracle. Its claims and rights were made narrower, and five hunts followed on the page as it was before 08 and 09 (`--page --minutes 15 --walkers 2`, each with a seed of its own and other work beside it). Every new find was played three times and judged by hand:

| Seed | Steps (a minute for each walker) | Walks | Known faults met | New | Of these true |
|---|---|---|---|---|---|
| `round-3-one` | 1,945 (65) | 40 | 88 | 5 | 1: `R2-2` with another button, "Bring back" |
| `round-3-two` | 1,200 (36) | 25 | 64 | 2 | 0: one was `R2-7` under a second name |
| `round-3-three` | 2,721 (90) | 62 | 149 | 2 | 0 |
| `round-3-four` | 3,064 (102) | 70 | 172 | 0 | |
| `round-3-five` | 1,704 (53) | 39 | 80 | 2 | 0: one was `R2-7` under a second name |

So 10 of these 11 were flaws of the oracle, nearly all in what was new in this round. The bar of one in ten was missed in four of the five hunts. Each flaw is cured and held by a path. Since random walking meets such cases rarely, 665 short walks were played as well: a change, something in its way, and at once a second change or another view. They brought two flaws more, cured as well.

THE HOUR

The map has 262 ways now (158 controls, 14 moves, 90 things around the page).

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
| `R2-2` | 5 | The server did it and its answer got lost: the page says "Not saved". Tried again it says "This changed meanwhile." So for each kind of change: approve, discard, reword, add (a line or an objective), tick, move, save, keep, bring back, delete, restore, and an account's settings. | no |
| `R2-3` | 6 | "Discarded." for several drafts, the person goes to another view, and the server refuses one of them because its words changed, or can't be reached: nobody is told. The same when the draft itself is gone by then, as its Daily was deleted or another program handled it: the refusal is only written beside the draft. | no |
| `R2-4` | 5 | "Discarded.", the net is away for a few seconds so that the bar says "Erudition has stopped", and the person reloads: the discard is lost and the browser doesn't ask. | no |
| `R2-5` | 6 | The page says "This changed meanwhile." about its own save, as long as the slow answer to it is on its way; also when Save is pressed twice. | no |
| `R2-6` | 5 | A draft is changed to begin with `[[Project]]` and approved, and the person reloads: the server refuses it, the page that would say so is gone, and with it the text. | no |
| `R2-7` | 3 | A work account approves a draft while another program holds the project's note: the page says "Already handled elsewhere.", the draft waits as before, and this tab leaves it out until it is loaded anew. A discard ends the same way without a word. | no |
| `R2-8` | 4 | "Discarded.", "Approved." or "Added to inbox." with its Undo, the net goes away, and the tab is reloaded within that time: nothing was done, and nobody is told. The same with a line for the inbox, which is lost. | no |
| `R2-9` | 4 | The same with a server that is gone, when the tab is closed or reloaded within that time. | no |
| `R2-10` | 3 | Day or night is chosen in the rail, and the save fails: the page says nothing. The same when it is chosen while the page takes the server for gone, and the server is back a moment later. The same choice in Settings says "Not saved". | no |
| `R2-11` | 5 | **Settings are lost.** Another program holds the file of the page's settings for a moment (a virus scanner on Windows does), and a setting is saved: "Saved" is true, and the settings of every other account are gone. `read_json` takes a file that it can't open for an empty one, and the save writes that back. | no |
| `R2-12` | 7 | A memory is being edited while another program holds its file: the list leaves the memory out, so Save says "This is gone. Your text is still here to copy.", and the memory is there. | no |
| `R2-13` | 5 | A draft is approved beside its thread, and its words changed a moment before: "Saving…" goes, and the refusal stands beside the draft, which is now behind "Show all". Nobody sees either. | no |
| `R2-14` | 6 | The owner deletes a memory of an account whose access was just taken away: "Not deleted: There is no such memory.", and it is there. | no |
| `R2-15` | 4 | What is left of `R2-7`: a draft is approved or discarded while another program holds its Daily note. The page says "Already handled elsewhere.", the draft waits as before, and this tab leaves it out. | no |

### What an account may not see (R3)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R3-1` | 4 | An account loses a folder while the person types in a form: what it showed of that folder stays until the person stops typing. | no |
| `R3-2` | 3 | The same with the objectives, a note or a search open: these stay until the tab is shown again. | no |
| `R3-3` | 5 | The approved access can't be read any more, and the person goes to what waits on them: the view shows what it kept of all folders and doesn't say that it is old. The memories stay as well. | no |
| `R3-4` | 5 | A note is open beside the view, and the account loses its folder: the note stays until the person closes it. | no |
| `R3-5` | 3 | "How it got here" is open, and the account loses a folder: the list keeps the names of that folder's notes, since it isn't asked for again. | no |

### An open tab that is old (R4)

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `R4-1` `R4-2` `R4-3` `R4-4` `R4-8` | 3–4 | A note, the objectives, the memories, a search and Settings stay as they were until their tab is shown again. By design so far (`follows` is false for them), and listed because a person can't tell. | no |
| `R4-5` | 3 | A project's Inputs are read when the view is entered, and never again. | no |
| `R4-6` | 2 | A transcript is deleted: the running server goes on telling the thread from its memory, a new one doesn't know it. The same with its list of how it got here, its split and what it left unnamed (the server's `R4-6`). | no |
| `R4-7` | 7 | An objective is reworded and another one is added before the answer is here: the list keeps the older of the two answers. | no |
| `R4-9` | 5 | Day or night is chosen in Settings and again in the rail before the first answer: Settings shows the first choice. | no |
| `R4-10` | 3 | "How it got here" keeps saying "declared" of a note that was deleted, or misses it for a new one. | no |
| `R4-11` | 5 | The number of tokens beside a compaction's summary stays as it was when it was asked for. | no |
| `R4-12` | 4 | A thread of an account that lost its access: the server gives its document no tag, so the open tab is never told that it changed (`R4-25` in `server/open/` is the server's side of it). | no |
| `R4-13` | 4 | Two drafts wait, one of them is selected, and the other goes, as its Daily was deleted: the selected one is still there and its tick box is gone, as one draft alone has none, while the bar goes on saying "1 selected". | no |
| `R4-14` | 3 | "Changed by this thread" stands only in a tab that showed that thread before. | no |
| `R4-15` | 6 | A note says "changed yesterday" after the person changed it in this very view, and has the old words of the objective in the text below. | no |
| `R4-16` | 4 | Home stays open over a night in which nothing of it changed: it goes on showing the day before, and that day's lines as "Yesterday". | no |
| `R4-17` | 5 | A thread begins a new session with as many routine commands as the last one had: the open list keeps the old ones. | no |
| `R4-18` | 5 | A project's note is deleted while the objectives are open in a hidden tab: shown again, the view says "Couldn't be read" of the project and still counts its objectives and the project itself. | no |
| `R4-19` | 4 | A project's decisions are opened while the server can't be reached: "The decisions couldn't be read: Erudition has stopped." stays when the server is long back, and nothing offers to read them again. | no |
| `R4-21` | 3 | A question that stays without an answer is waited for for ever, in 32 places: "Loading" stays, or a button stays off. Only the question for news and the loads that follow from it give up. | no |
| `R4-22` | 3 | The server answers once with an error and is well again: "Couldn't be loaded" with "Try again" stays in 12 places until somebody presses it or something else changes. | no |
| `R4-23` | 3 | Any view but Home is open, and the server answers the question for Home's document once with an error: the numbers in the tab's title and in the rail stay as they were until something else changes, and the page doesn't say so. | no |
| `R4-24` | 4 | A project, or "How it got here", is opened while the server is gone: once the server is back the view loads again, and its Inputs and the list go on saying that they couldn't be read. The same with three tabs of Settings. | no |
| `R4-25` (the server's) | 5 | The server's side of `R4-12`: it goes on giving the thread's document as it was. | no |
| `R4-26` | 3 | A project is opened while another program holds its note: the view heals by itself, and its Objectives stay without "Add an objective" until it is loaded anew. | no |
| `R4-27` | 4 | Health stays open over a night in which nothing of it changed: "checked 20 hours ago" stays, and a new tab says 44. | no |
| `R4-28` | 6 | What waits for approval is taken back and comes again within the second in which a person presses "See what changes": "Nothing: access is this way already" stays, and nothing says that something waits. | no |
| `R4-29` | 3 | What is left of `R4-21`: a change that a person asked for and that is never answered is waited for for ever, in 15 places: its button stays off. | no |
| `R4-30` | 7 | A draft is being edited, a new version comes, and the draft is handled elsewhere: "This page reloads once your text is saved." stays for good, as nothing takes that text any more. It can only be copied or dropped, which the bar doesn't say. | no |
| `R4-31` | 4 | "How it got here" is opened while another program holds the project's note: the list has that note without "declared: always", and nobody asks again (`askTree` in `thread.js`). | no |

### Errors

| Path | Steps | What happens | Bombadil |
|---|---|---|---|
| `errors-1` | 3 | A Daily note is held by another program as Home is read: a script fails (`unlinked` or `asDay` in `format.js`), and part of Home isn't drawn. | yes |
| `errors-2` (the server's) | 4 | A setting is saved while another program holds the file of the settings: the server answers 500 with the error's own text, which names the file, instead of saying that it is busy. | no |
| `errors-3` | 3 | A note is opened while another program holds it: the server answers 500 with the error's own text (`_read` in `vaultscan.py`), which names the note, instead of saying that it is held. The page asks again and shows the note once it can be read. | no |

### Cured since

By 08 and 09, on the page that ships. Each path moved up and holds now:

| Path | Held by |
|---|---|
| `R1-2` | `objective-typed-as-its-note-is-renamed` |
| `R2-7` | `draft-approved-while-its-projects-note-is-held` (the rest is `R2-15`) |
| `R2-11`, `errors-2` | `setting-saved-while-its-file-is-held`, on the page and on the server alone |
| `R2-12` | `memory-saved-while-its-file-is-held` |
| `R3-1` | `part-of-the-access-goes-while-a-draft-is-edited` |
| `R3-2` | `objectives-of-a-project-no-longer-lent` |
| `R3-3` | `access-that-cannot-be-read-after-a-restart` |
| `R3-4` | `access-goes-while-a-note-is-open-beside-the-view` |
| `R3-5` | `access-goes-while-how-it-got-here-is-open` |
| `R4-1` | `state-changes-in-an-open-note` |
| `R4-2` | `objective-reworded-by-a-program` |
| `R4-3` | `memory-written-while-the-list-is-open` |
| `R4-5` | `inputs-counted-as-sessions-read` |
| `R4-8` | `access-asked-for-while-settings-are-open` |
| `R4-11` | `what-fills-a-thread-is-heard-beside-how-it-got-here` |
| `R4-15` | `note-changed-from-its-own-page` |
| `R4-16` | `home-over-a-quiet-night` |
| `R4-18` | `project-deleted-while-its-objectives-are-open` |
| `R4-19` | `decisions-asked-for-without-a-server` |
| `R4-21` | `question-never-answered` (the rest is `R4-29`) |
| `R4-22` | `note-refused-once` |
| `R4-23` | `home-fails-once-beside-a-thread` |
| `R4-24` | `project-opened-while-the-server-is-gone` |
| `R4-26` | `objectives-while-the-projects-note-is-held` |
| `R4-27` | `health-over-a-quiet-night` |
| `errors-1` | `daily-held-beside-a-thread` |

29 paths are open: 27 of the page and 2 of the server alone.

## How the walker is held to its rules

- `run.py --teeth` plays 124 small walks against a page or a server that is broken on purpose, one for each kind of claim, for each rule, and one with nothing broken. Each has to be found by the name that stands beside it. A claim that goes blind to its broken page turns the job red; one without a broken page can go blind unseen.
- `run.py --saved` plays every path. An open one that holds is a failure ("it holds now, so it can move up"), and so are an empty folder, a path that `known.json` doesn't list, a step that can't be taken any more, and a held path that passes over something else than the list says.
- `tests/test_walks.py` holds the names over `paths/open/`: no `*` for a view, none at all for R3, and a cause only from a list of causes that `oracle.py` checks.

Faults that were put into a copy of the product one at a time, with one walker left alone with each for 9 to 15 minutes:

| Fault | Found after | As |
|---|---|---|
| No thread's document is ever tagged | 13 s | R4 |
| No project's document is ever tagged | 27 s | R4 |
| Signing out forgets a line for the inbox | 63 s | R1 |
| The page takes a lost access for a stopped server | 61 s | R1 |
| A reworded objective is cut at 40 characters | 111 s | R1 |
| A line for the inbox is cut at 60 characters | 164 s | R2 |
| Saving a memory drops the rest of it | 331 s | R2 |
| Approving a draft removes the one beside it | 14 s | R2 |
| The owner's line lands in another account's inbox | 44 s | R2 |
| A tick ticks a second objective | 18 s | R2 |
| A tick carries yesterday's day | 42 s | R2 |
| A new objective lands in another section | 42 s | R2 |
| A setting drops those of the other accounts | 276 s | R2 |
| A memory that comes back is missing from its list | 88 s | R2 |
| A draft is approved in its old words | 50 s | R2 |
| A question of the page is never answered | 85 s | R4 |
| "Erudition has stopped" stays when it is back | 39 s | R4 |
| What failed once is never asked for again | 162 s | R4 |
| Midnight changes no document | 43 s | R4 |
| The page doesn't draw anew at midnight | 130 s | R4 |
| A note that another program holds is read as empty | 32 s | R4 |
| A refusal of the server is taken for done | 72 s | R2 |
| The same, only for the second try | 315 s | R2 |
| Discards that are sent as the tab goes are refused | 223 s | R2 |
| Names of files that the account may not know | 13 s | R3 |
| Search shows notes of every folder | 62 s | R3 |
| The rail names every project | 6 s | R3 |
| A draft that is being changed goes, and its text with it | 453 s | R1 |
| The page loads itself anew over a text that isn't saved | 299 s | R1 |

A fresh reader planted 17 faults on 2026-12-26 and led the walker to each by hand. It walked past five of them, which are these. It is told of all 17 now, each played once by the same way with the walker as it is; whether it comes to them by itself wasn't tried.

| Fault | Told as |
|---|---|
| An approved draft is logged under another project | R2 approve |
| An approved draft of an earlier day lands in today's Log | R2 approve, with harm to a Daily |
| Ticking an objective deletes a heading | R2 tick, with harm to a project's note |
| A reworded objective lands at another place in its list | R2 reword, with harm to a project's note |
| An account is given the title of a deleted memory that it may not see | R3 memories, in the answer |

One stays unfound after 30 minutes: an older answer to a view that is drawn over a newer one. It also couldn't be brought about by hand. Seen only when the walker was led there by hand: a deleted memory takes the next line of the list with it (one walk of 9 minutes deleted a single memory), and "Signed out" is said when no server heard it (two of 17 times that it was pressed no server was there, and each time something else came first).

## What it can't see

The walker finds what breaks one of its claims, on a way that it takes: a word of the page that isn't so on the disk, a line of a file that nobody had a right to change, a mark that an account may not see, a tab that shows something else than a new one. It has no claim for anything else, and an hour takes only a part of the ways. So a run without a find says that these claims held on the steps it took, and nothing about the page beyond them. A fresh reader planted five faults that it walked past until 2026-12-27, and there will be more. These are the blind spots that are known. Each is an exemption in `oracle.py`, `ledger.py` or `play.py`, or a thing that the walked world doesn't have.

**Not judged at all**

- Text that was typed when the account loses its access: the page forgets it with the login, and the walker doesn't call that a loss.
- What a tab sent as it went, when the server is killed right after that: whether the server still did it is luck.
- What the page said that it did, once another program changed the same thing: from then on the disk says nothing about the page.
- A button that does nothing and says nothing, when what it does is so already or its view went meanwhile. Else that is a finding.
- A button that does nothing and says nothing while the page says at its top that Erudition has stopped, or as long as another question of its tab has no answer.
- Enter in a form that shows no Save: nothing is expected of it, and its text has to stay.
- What another tab or another program changed on the same thing at the same time: then only "done" is judged, not a refusal ("nothing of it was done").
- A tab that is hidden: it is looked at when it is shown again, or at the walk's end.
- A word that an account may no longer see and that flickers up between two looks. One that it may never see is caught in every frame.
- What an account may not see and has no mark. Every hidden title, name and text of the built world has one, and a test holds them to it. Without a mark are: the path of the folder that is lent and then isn't, the lines of its own project that an account saw before it lost all access, and the name of a zone in a change of access that nobody approved yet.
- What an account may no longer see, as long as the approved access can't be read and the view says "Not up to date".
- A second press of the same thing that is refused in the same words: that nothing new is said is no finding.
- An "Add an objective" that is done while its form holds other text by then: that nothing says so is no finding. That the first text is in the note is held.
- A tab that was shut out for a reason: when the access is given back, or can be read again, it isn't looked at any more.
- "Sync now" and "Try again" that do nothing and say nothing. Every other button that writes has a claim. After a sync only "Synced" is judged, and only when nothing else was done since it was pressed.
- A tab that didn't come to rest, or that was told as such: it isn't judged there again until the person does something in it.

**Not held on the disk**

- Blank lines, spaces at the end of a line, and which line ending a file has.
- The hour that is noted with a line for the inbox, a decided draft, a deleted memory, an approval or what was marked as seen. The day of a tick is held.
- What the server keeps for itself under `.erudition`: logins, addresses, counts, the results of the doctor and of a sync, everything about a session that can be made again. Held are the settings, the trash, what was kept, what was decided, what was seen and whose a thread is.
- Files that are no `.md`, `.json`, `.jsonl`, `.toml` or `.lock`, and what a commit says.
- Of a transcript only that it changed.
- Of the rules in an account's settings that an approval writes: that the vault and the owner's transcripts are closed, the account's own repo just when it may not read its zone, and that no other rule goes. Whether the list of the other places is whole isn't judged.

**Not compared with a new tab (R4)**

- A view while a form is open in it, a text is selected or an Undo runs: it is compared once that is over, or at the walk's end. The same with "Try again" and "Syncing…" while a person types.
- Home while a text for a compaction stands in it, and "Who may do what" with ticks that nobody applied: both are this tab's own.
- What stands below "Not up to date: …": the page says itself that it is old.
- A note that is open beside the view.
- A page that says that it "reloads once your text is saved", as long as there is such a text.
- A view that is late: by 2 seconds everywhere, by 6 in Settings and for day or night, by 11 in Health's notes, by 16 in "How it got here", by 62 in a project's Inputs and Roadmap. Once the net or the server is back, by 5 more.
- What the map lists under `alone`: things that only the tab itself knows, once it asked for them.
- "Synced a minute ago", "As of", toasts and what a tab says in a status line of its own doing: `PASSING` in `oracle.py` and in `page.js` lists them. A status line that says something wrong is found only where R2 has a claim for it.

**Not told as an error**

- What the browser itself logs about an answer that says no or a server that is gone, and about sizes that changed while they were measured (`EXPECTED` in `stage.py`).
- What the page does with an answer that this server never gives. The walker answers a question in the server's place only as the server does (busy, broken, gone, or no answer).

**Not in the walked world**

- A real Windows, a real T3 Code, a browser other than Chromium, a phone, a screen reader, two machines that sync at the same time.
- How it looks: overlap, contrast, a control that is there and can't be reached. `scripts/ui_check.py` looks at that.
- How fast it is. Time is the walker's own, so a view that takes a real second too long is as good as one that doesn't.
- Installing another version from the page, and pairing another machine: the page only offers them here.
- A race inside the server within one look, and a view that is old and heals at its next question a second later.
- What a status line tells a screen reader about the view before this one.
- Files of a real size: the built vault has 3 projects and 3 threads.

**Known by a wide name**

- "…, until its tab is shown again" (`R4-4`, a search) stands for all of a view that isn't told of changes: the walker shows the tab again and looks whether that cures it. A second fault in such a view that is also cured by showing the tab goes by the same name.
- "…, as it is never answered" (`R4-29`) is named by question.
- "…, as its draft was taken for handled" (`R2-15`) stands for all that a view shows of what waits.
- "…, before its answer came" (`R2-2`) and "…, while its answer was on its way" (`R2-5`) are named by what was asked for, whatever the page said wrong about it.
- One failure of a step ends its walk's judging of that step: what else broke in the same look is found by another walk.

## Left for 09

- **No hour without a new find yet.** The hours above were walked before the names were narrowed, so they say nothing about what the wide names hid. The 30 minutes with the names as they are now found one true fault and four flaws of the oracle, the true one near the end.
- **`R4-20`, not judged** (6 steps, `--seed lambda --page --walks 8 --walkers 1` with the walker as it was first handed in): "How it got here" is open, the thread compacts and asks, and then changes a note. The list stays at 3 items, a new tab shows 4. The page asks for the list again when the thread's tokens, compactions, state or subagents change (`askTree` in `thread.js`), and none did. Whether a real transcript can grow by an edit and keep its number of tokens has to be looked up: if it can't, the built vault has to raise it.
- **39 of the ways stayed under 20 for one of the two accounts** in the sixth hour, none under 16. The map has grown since.
- **Rare ways take long.** What needs three things in a row (typed, put down, and a new version comes) came up about once in ten minutes for each walker.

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
