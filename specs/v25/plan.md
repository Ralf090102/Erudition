---
version: v25
status: planning
build: sequential
---

# v25: an install shows its steps (Erudition 0.27.0)

## Goal

Whoever presses Install sees in a small window which step the install is at, that it goes on, and how it ended, until the new version is in use.

**Proof from outside:** an install between two builds of this repo in a temporary home, with the page open in a real browser. A script that knows nothing of Erudition reads from the disk when each step came, and the window's steps are compared with that. After the release the owner watches one real install on each machine.

## Where it comes from

The user, 2026-12-31, after installing 0.26.2 on both machines: "installed (though it would be better if theres like a pop-up window which shows the installation progress)". Today the page says "Installing 0.26.2. This page comes back by itself." and nothing more until the new version's page says that it is in use.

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

## In scope

| Ticket | What |
|---|---|
| 01 steps-record | The run writes down which steps it has done and how long each took |
| 02 steps-document | The page's server gives those steps to whoever may see them, and what is left to do is known at the end |
| 03 window | The window, where it opens, how it ends, and its place in `DESIGN.md` |
| 04 server-away | What the page says while its server is away is true in every tab, and the same in every place |
| 05 release-27 | The proof with a real install, 0.27.0, and the first install that shows the window |

## Order

01 to 05, one at a time: 02 reads what 01 writes, 03 shows what 02 gives, and 03 and 04 share files. One pull request holds 01 to 04 and `release/0.27.0` holds 05. 0.26.3 went out first (#248, 2026-12-31), and v25 is built on top of it.

## Decisions

The user settled D1 to D10 on 2026-12-31 in two rounds ("yes to all, release 0.26.3 first"; "Accept everything").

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

## Coverage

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

## Non-goals

A percentage; Cancel; steps for an install that uv makes without the versions' folders (an Erudition from before 0.22.0); a history of installs; a window for a sync or any other work; two entries of the backlog's "Updates, rare" that have nothing to do with this (a doctor's warning that a lowered pin made untrue, and a cut `0.25.0.dev12`).

## Needed from the user

At the sign-off:

1. **The plan and the drawing** of the window in its states.
2. **Merging v25's pull requests, releasing 0.27.0 and pinning it** without asking again, once the checks and a fresh reviewer are green, as in v23 and v24. Installing stays the user's.
3. **When it is built.** The user on 2026-12-31: "just write the specs dont build it". Nothing is built before their word.

## The critic's round

A fresh critic read the plan against the code on 2026-12-31: fifteen findings, all taken. What would have gone wrong: a run with nothing to do would have erased the steps of a failure that still stood; two runs at once could have shown one's end with the other's steps; the way to know a run by its process would never have worked on Windows; and "done" was defined nowhere. Cut: a third fault of 04 that isn't one (a hidden tab does ask), and the log's lines in "Copy details", which name folders and accounts and would end up in public places.

## Amendments

None yet.
