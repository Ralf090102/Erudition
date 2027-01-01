---
version: v25
status: done
signed_off: 2026-12-31
build: orchestrated
---

# v25: an install shows its steps, and a full window is used (Erudition 0.27.0 to 0.30.0)

## Goal

Whoever presses Install sees which step the install is at until the new version is in use, and in a full window a thread, the memories and a project show what matters first and use the room they have.

**Proof from outside:** for the install, one between two builds of this repo in a temporary home, with the page open in a real browser: a script that knows nothing of Erudition reads from the disk when each step came, and the window's steps are compared with that. For the three views, the owner on their own two windows and their own data, with one question for each view.

## Where it comes from

The user, 2026-12-31, after installing 0.26.2 on both machines: "installed (though it would be better if theres like a pop-up window which shows the installation progress)". Today the page says "Installing 0.26.2. This page comes back by itself." and nothing more until the new version's page says that it is in use.

The same day, with screenshots of a full window: "the thread view in full screen has a lot of deadspace. The mobile view (dimensions) are correct though", "memories as well, maybe we can do more with the right side?", "projects view is really just a wall of text so we might need to get creative on that", and "tackle remaining objectives that you can do automatically that wouldn't take a lot of time. Sort of a cleanup". Of nine drawings, three for each view, the user picked one each.

## What is known

| | Mac | Windows |
|---|---|---|
| `erudition upgrade`, whole | 8 to 10 s | 23 to 25 s |
| From Install until the page is back (0.23.0, then 0.24.0) | 15 s, then 7 s | not measured |
| From Install until the page says "up to date" (0.23.0, then 0.24.0) | 24 s, then 10 s | not measured |

- `erudition/versions.py` already calls `step(name)` after each step, for the tests that end a run there. Nobody else listens.
- The page's server answers during most of the run. It is usually away only between `page stopped` and `page started`, near the end. Two rare runs restart it earlier too: one that first finishes a run that was cut short, and a first move whose target is damaged.
- **The version in use does the installing.** 0.26.x writes no steps, so the install of 0.27.0 itself looks as it does today. The window is first seen in full at the install after it.
- What the old version wrote is read by the new version's page, so the record's form has to hold from one version to the next.
- The thread view ends at 1120 px and Memories at 880, while the user's windows are 1680 and 1916 px wide. The space under a thread's right column is empty too: it ends after about 480 px, and the story goes on for thousands.
- Memories shows new decisions whole, with their reasons run into them. The project's page already takes a decision apart.
- "0 of 20" stays near 0 on every project, since done objectives are moved out of the note.

## In scope

| Ticket | What |
|---|---|
| 01 steps-record | The run writes down which steps it has done and how long each took |
| 02 steps-document | The page's server gives those steps to whoever may see them, and what is left to do is known at the end |
| 03 window | The window, where it opens, how it ends, and its place in `DESIGN.md` |
| 04 server-away | What the page says while its server is away is true in every tab, and the same in every place |
| 05 release-27 | The proof with a real install, 0.27.0, and the first install that shows the window |
| 06 small-fixes | "20 open" where "0 of 20" stood, one face in the heads of sections, six small faults |
| 07 thread-wide | A thread in a full window: the chart across, under it the story and, always in sight, what fills the context |
| 08 memories-reader | Memories as a list and a reader |
| 09 project-page | A project led by one panel: what waits or comes next, and the last 28 days. The rest is one line until it is opened |
| 10 hints | The look at the hints on real prompts, due since 2026-12-30 (texts of the vault) |
| 11 look-ups | Whether Claude Code has a memory of its own that moves, and whether one slow test still is |
| 12 shorter-claude-md | Half of what every session in this repo loads |
| 13 smoke-run | The installed version on the real vault |

## Order

One at a time: 02 reads what 01 writes, 03 shows what 02 gives, 03 and 04 share files, and 06 to 09 all change the page. 0.26.3 went out first (#248, 2026-12-31), and v25 is built on top of it.

| Release | Tickets | Pull requests |
|---|---|---|
| 0.27.0 | 01 to 05 | one for 01 to 04, then `release/0.27.0` |
| 0.27.1 | 06 | `release/0.27.1` |
| 0.28.0 | 07 | `release/0.28.0` |
| 0.29.0 | 08 | `release/0.29.0` |
| 0.30.0 | 09 | `release/0.30.0` |
| none | 11 and 12 | one |
| none | 10 and 13 | 10 changes the vault alone and may be done at any time |

If another thread takes one of these numbers, the later ones move up.

### What each release needs

CI doesn't run the page checks, the walks or the speed on a Mac, so each release's own checks are these, in this order:

1. The ticket's Claude-runs checks, with their output in `specs/v25/evidence/`.
2. On the Mac: the tests of the modules that changed, `pytest -m speed -n 0` while it is quiet, and each new test that waits with three seeds of `stalls`. The whole suite runs there before 0.27.0 alone, which changes how a version is installed. For the others the pull request runs all of it on Linux and Windows, and `Daily Mac` on the tag (v24's D1).
3. All page checks, and the screenshots of every view looked at, not only of the one that changed.
4. The walks: each new control in `maps/`, `run.py --saved` green, and before 0.28.0, 0.29.0 and 0.30.0 a new walk of 20 minutes with two walkers, beside the other work.
5. The changed view seen from another machine (the stand-in for Tailscale), as an account with fewer rights, and with the old version's page open while the new one's server answers.
6. A fresh reviewer who gets the diff, the ticket and nothing of what was thought, with the limits for this Mac in the brief. Their findings are cured, and a finding above the bar gets a second look by another fresh one.
7. The pull request's checks, the merge, the Release run, the pin, and the look at `Daily Mac` 80 minutes later (`CLAUDE.md`, "Releasing").

## Decisions

The user settled D1 to D10 on 2026-12-31 in two rounds ("yes to all, release 0.26.3 first"; "Accept everything"), and D14 to D20 the same day in a third ("T2 because in T1 the space under the graph will be empty, unless you can address that, then T1 is good. Go with M1 and P1. Q14 - accept. Q15 - accept. Q16 - accept").

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | A small window in the lower right corner. It can be hidden and opened again from the line "Installing …" | the page stays usable, and nobody who is typing is interrupted | a window in the middle over a dimmed page; steps that unfold in place |
| D2 | Named steps with a tick and the time each took, and the time so far. No percentage | nobody knows beforehand how long a step takes, so a percentage would be made up | a bar with a percentage |
| D3 | It opens by itself only in the tab where Install or "Go back" was pressed. Every other tab, a work account's page, a page seen from another machine, and a run started in a terminal keep the line, with "Show steps" beside it | nothing pops up that a person didn't start there | a window in every tab |
| D4 | A work account sees the same steps, and no folder, no log and no other account | as the line about an install does today | the window for the owner alone |
| D5 | When it worked, the window comes back after the reload with every step ticked, and closes by itself after 6 seconds. It stays while the pointer or the focus is in it, and while something is left to do | it replaces today's message at the foot of the page | closing at once; staying until it is closed |
| D6 | When it failed, the window stays with the failed step, the reason, "Try again" and "Copy details". If it was hidden, it stays hidden, and a message at the foot offers "Show steps" | a failure is when one needs it most, and hiding it was a choice | opening it again by itself |
| D7 | No Cancel | an install takes 10 to 25 seconds, the version in use stays until the new one has passed its checks, and "Go back" undoes it | a stop that is a new way to end half installed |
| D8 | The page still waits with its reload while a typed text isn't saved, and the window says that it waits for that | as today | – |
| D9 | After 90 seconds without a server the window, the bar and Home say the same, with what to do | today the bar and Home contradict each other | – |
| D10 | Existing colours, faces and spacing only. Red for a failure alone | `DESIGN.md`, `DIRECTION.md` | – |
| D11 | The record is a file of its own, `steps.json` beside `state.json`. Writing it never fails, stops or holds up an install | `state.json` decides what is in use and what a cut-short run is finished to; a display must not touch it | more keys in `state.json` |
| D12 | The record holds only what was done. Whether a run goes on, failed or was cut short is read from `state.json` and the run, as today | a killed run can't write that it was killed | a result in the record |
| D13 | The page gets the steps as a document of its own, not inside Home's | it changes about ten times in ten seconds, and Home is the dearest document of the page | steps inside `home.update` |
| D14 | A thread: the panel with the chart over the whole width, the story under it, and what fills the context in a column that stays in sight (drawing T2) | the space under a chart in a column could only be hidden: a taller chart fills it on one window and leaves it on a higher one | three columns with the panel at the left (T1); a column of the thread's files (T3) |
| D15 | Memories: a list and a reader (M1) | a decision is read in two seconds, and its reason when one wants it | a column for each project (M2); two halves of the old list (M3) |
| D16 | A project: one panel with what waits or comes next, beside the last 28 days (P1) | the page has one thing that leads, as `DESIGN.md` asks of each view | a time ruler (P2); a board (P3) |
| D17 | Under 1100 px a thread and Memories stay as they are | the user calls a thread's narrow form right, and beside a chat there is no second half to use | one new form for every width |
| D18 | Each part is released when it is finished and its own checks are green | a fault is found beside one change, and nobody waits for the slowest part | one release at the end |
| D19 | Of the open objectives, those are done that need nobody else: 06, 10, 11 and 12. Calibrating the skill `fallback-audit` waits | the user's "a sort of cleanup"; that one needs an answer key that somebody else writes | all of them |
| D20 | "Whatever writes is tested with an interruption halfway", which was agreed as the next version, comes right after v25 | it is large, and the page's faults are met every day | inside v25; before it |
| D21 | In the thread's right column the drafts and the project's card stand under "What fills it", and the column stays while the story scrolls (mine, from the user's reason for D14) | the same empty space would else come back beside a long story | a right column that ends after 480 px |
| D22 | On a project's page only the box ticks an objective; a press on a text opens it (mine, on the third critic's word) | decisions and entries beside it open at a press, and the same press must not change a note | the whole line ticks, as today and as in the Objectives view |

## Coverage

### The install (01 to 04)

| | 01 steps-record | 02 steps-document | 03 window | 04 server-away |
|---|---|---|---|---|
| What one sees and does | n/a: nothing is shown | n/a: nothing is shown | "Behaviour" 1 to 9 | the words of the bar, Home and the window |
| Non-goals | a log of all installs | a push from the server | percentage, Cancel, sound, a system notification | telling a hidden tab why |
| Data and state | `steps.json`, one run, replaced at each step | made from three files, nothing kept | per tab: the version it saw begin, whether the window is open | none |
| Empty | no record: the page has today's line | `steps` is null | no "Show steps" | n/a |
| Loading | n/a | n/a | the last steps known stay | the words while the server is away |
| Error | a write that fails is left out | a record that can't be read counts as none | failed step, reason, two buttons | the words after 90 seconds |
| Overflow | n/a | a reason of any length | 400 px wide, 200 % zoom, a long reason | 400 px wide |
| Edge cases | its own section | its own section | its own section | its own section |
| Checks | `eval.md` | `eval.md` | `eval.md` | `eval.md` |
| Files | `prd.md` | `prd.md` | `prd.md` | `prd.md` |
| Depends on | – | 01 | 02 | 03 |

### The page's views (06 to 09)

| | 06 small-fixes | 07 thread-wide | 08 memories-reader | 09 project-page |
|---|---|---|---|---|
| What one sees and does | the table and 2 to 8 | the drawing and 1 to 8 | the drawing and 1 to 11 | the drawing and 1 to 10 |
| Non-goals | its own section | its own section | its own section | its own section |
| Data and state | nothing new | what each large step added | up to 200 new ones, a decision's parts, what is chosen in the address | `due`, the order, `next`, 28 numbers |
| Empty | 0 open, no objectives | no chart, no context, no project | nothing at all, nothing new, no hit | no objectives, no entry in 28 days |
| Loading, error | as today | as today | the table "States" | as today |
| Overflow | a name of 60 letters, 3 digits | 300 events, 60 rows, 2200 px | 250 new, 40 KB, 200 letters | 60 objectives, 480 entries, 3,000 characters |
| Edge cases | its own section | its own section | its own section | its own section |
| Checks, files | `eval.md`, `prd.md` | `eval.md`, `prd.md` | `eval.md`, `prd.md` | `eval.md`, `prd.md` |
| Depends on | 05 | 06 | 07 | 08 |

05, 10, 11, 12 and 13 show nothing on the page: their behaviour, non-goals, checks and files are in their `prd.md` and `eval.md`, and the states of a page are n/a.

## Non-goals

A percentage; Cancel; steps for an install that uv makes without the versions' folders (an Erudition from before 0.22.0); a history of installs; a window for a sync or any other work; two entries of the backlog's "Updates, rare" that have nothing to do with this (a doctor's warning that a lowered pin made untrue, and a cut `0.25.0.dev12`).

For the views: another content or look beside a chat; wider forms of Log, Health, Search, Settings and a note; new colours, faces or dividers; reminders. Of the open objectives: `erudition verify`, the skill `codebase-audit`, what waits for 2027-01-06 and 2027-02-01, and what only the user can do.

## Signed off, not begun

The user signed the plan off on 2026-12-31 ("dont build yet but let me know if the plan is finalized. Accept all"):

1. **The plan and the drawings:** the install's window in its states, and the three views, with "only the box ticks" (D22): [window](design/window.html) and [views](design/views.html). They show what stands where; what a ticket says binds. Built one ticket at a time.
2. **Merging v25's pull requests, releasing 0.27.0 to 0.30.0 and pinning each** without asking again, once a release has what "What each release needs" lists, as in v23 and v24: yes. Installing stays the user's.
3. **When it is built:** not yet. `status` stays `planning` until the user says to begin. (The ticket gate alone doesn't hold anybody back: v22 and v23 are still `building`, and one such plan opens it.) That word sets it to `building`, and nothing else is asked again. It holds for 10 and 11 too, which change no code.

Whoever begins looks first at what `main` got since 0.26.3 (`c54ce292`), and holds the statements about today's code in a ticket against it before building that ticket.

## The critics' rounds

A fresh critic read 01 to 05 against the code on 2026-12-31: fifteen findings, all taken. What would have gone wrong: a run with nothing to do would have erased the steps of a failure that still stood; two runs at once could have shown one's end with the other's steps; the way to know a run by its process would never have worked on Windows; and "done" was defined nowhere. Cut: a third fault of 04 that isn't one (a hidden tab does ask), and the log's lines in "Copy details", which name folders and accounts and would end up in public places.

A second one read the three views and the cleanup before the user chose, and their points went into the drawings and the tickets.

A third read 05 to 13 against the code: 25 findings, 24 taken, some in another form. What would have gone wrong: a press on an objective's text would have ticked it where the same press beside it opens a text; a day taken off an objective's text would have broken the tick, which names the note's line; "+18k" would have stood beside a file of 6k; two of the comparisons with today were made at widths that today's page never has; and the reader of 08 would have left the same empty strip that it was drawn to fill. Not taken: that "Next" would disagree with Home, since Home shows no "Next".

## Amendments

- **2026-12-31, begun and built in parallel where nothing is shared.** The user: "lets start with v25 try to oneshot it feel free to spin up other threads, use multi-agent orchestration, etc." `build` goes from `sequential` to `orchestrated`. The order of the releases stays as it was signed off. What runs side by side: 06 (the page's files alone) beside 01 and 02 (the server's files alone), 10 and 11 beside everything, and later parts are begun while an earlier one waits for its release. Each part is brought up to `main` before its own release, and is checked on that.
- **2026-12-31, 11 goes out with the first pull request,** not with 12's: its one change of a test makes the checks of every release after it quicker.
- **2027-01-01, closed.** 0.30.0 is installed on both machines and was looked at ([smoke](evidence/smoke.md)); the user: "Yes". The four questions to the user (05 to 09) stay open: what they find in use is polish of those tickets.
