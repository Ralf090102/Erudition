# 09 project-page

A project's page leads with one panel, and everything under it is one line until it is opened. Released as 0.30.0.

```
┌ panel ─────────────────────────────────────────────────────────────┐
│ NEXT · DUE 30 DEC                          ▂ ▅▁  ▃▇▅▂▁▆█▇▃▅▇▆▄▇█▆ │
│ Compare a week of real use with            62 ENTRIES IN 28 DAYS   │
│ the one before                                                     │
└────────────────────────────────────────────────────────────────────┘
 ■ STATE  OPEN THE NOTE ■ OBJECTIVES         20 OPEN   ■ ACTIVITY  480
 The first paragraph,   NOW                        4   TODAY
 as today.              □ Look at the hints  due 30 Dec  0.2 checked on…
                          on real prompts, …           MERGED …
 ■ WHY                  □ Did hints change…     6 Jan  30 DEC
 One line and More      □ The menu's words…      More  0.1 released …
                        LATER                     11
 ■ DECISIONS     ALL 85 □ An install shows…      More  …
 30 Dec Tests run once… □ Halve the text…        More
 29 Dec Small steps, …  5 more
```

The drawing: [views.html](../../design/views.html).

## Behaviour

1. **The panel** stands over all three columns. Left is the one thing that leads, right the last 28 days.
   - Something waits on you: that, as the card "Waiting on you" shows it today, with everything one can do there (answer in T3 Code; keep, change or discard a draft) and "and 2 more". The card in the middle column goes.
   - Else **Next**: "NEXT", its date when it has one, and the objective's whole text (three lines, then More). It can't be ticked here but in its row.
   - Neither: the 28 days alone, over the whole width. Without those too there is no panel.
2. **Next** is the first of these: an objective whose day is today or past, the earliest first; the first one without a day; the one with the earliest day to come. None of them takes one that is done, in a thread, under another objective, or in the groups Later or Someday (Home's own rule, `_NOT_NEXT`). Today it is the first open one that isn't in a thread.
3. **An objective's day** is a date at the very start of its text, "2026-12-30: look at …". The row shows the text without it, and at the right "due 30 Dec" (today or past) or "6 Jan". A date anywhere else is text. Other views show the text as the note has it.
4. **The last 28 days:** a bar for each, its height by the number of the day's entries (what the Activity list holds: Log lines, ticked objectives, dated decisions), today at the right. The fullest day has the whole height, the others their share of it, and at least 2 px. A day without an entry has a line at the foot. Under them "62 entries in 28 days". A bar has a tip with its day and number.
5. **Objectives** stand in the note's own groups (`### Now`, `### Later`, …), each with its name and the number open. Those above the first group come first, without a name. In a group those with a day come first, the earliest at the top, then the others in the note's order; what stands under an objective goes with it. A group shows 6, then "5 more".
6. **An objective is one line.** One that is longer ends in "…" with "More" at its right, and a press on either opens the text in place. In full from the start are those that are due and those in a thread. On this page only the box ticks an objective, with an area of 32 px to hit: decisions and entries open at a press on their text, and the same press must not change a note here. Ticked ones stay where they are until the view is left, as today; adding one stays as it is.
7. **State** stands first, as it is. **Why** comes under it with one line and "More". "Open the note" stands on the first part there is. **Decisions** are the newest 6, each its day and what was decided on one line; pressing one opens its whole text, its why and what it beat in place. "All 85" as today.
8. **Activity** has the days as heads, and under each its entries on one line, a timed one with its time before it; pressing one opens its whole text and outcome in place. 20 at first, and "460 earlier" as today.
9. **Threads, Roadmap, Inputs and Links** stay where and as they are.
10. **Under 980 px** the order is: panel (the 28 days under the text), State, Why, Decisions, Objectives and the rest of the middle column, Activity, Links. Everything of 1 to 8 holds there too, at 400 px as well.

## Data

`project.py` gives, beside what it gives today: for each objective `due` (a date or null) and, only when it has one, `shown` (the text without it). `text`, `before` and `after` stay whole, since a tick names the line by them and threads and entries are matched by them. The objectives come in the order of 5; `next`, the place of the one that is next; `activity.days`, 28 numbers up to today. They are counted from the same entries that the list has, so an account counts only what it may read. That a day ends is named on `changes.Sources`.

## Look

The panel is the view's one panel, with `panel` roles for everything in it, the draft's field and buttons included. Bars in `panel-text`, days without an entry in `panel-muted`; nothing in them is red. "Next" isn't red either: red marks what waits. Between the parts the rulers of today, no cards. `DESIGN.md` gets the component "Day bars" and the panel's measures, `DIRECTION.md` its line under "Settled (the user, 2026-12-31)".

## Keyboard and screen reader

Each opened line is a button with `aria-expanded`. "More" is named by its objective ("More: Look at the hints"). The bars are one picture with a text ("62 entries in 28 days, most on 24 December: 9"), one stop of Tab, in which Left and Right move from day to day with its tip. The headings are: the view's title, the panel's, one for each part, one for each group and day.

## Non-goals

A board or a time ruler (the other two drawings); moving objectives between groups here (the Objectives view has it); a click on a bar; reminders; a date anywhere but at the start; a share of what is done; another look for Home's list of projects.

## Edge cases

No objectives; all done; 60 in one group; groups without an open one (they aren't there); a day that isn't one ("2026-02-31:" is text); a date alone, without words; the same objective twice; an objective under another in a group that is cut at 6 (parents and children stay together, so a group may show a few more); one ticked while it is Next (the panel keeps it until the view is left, as the row does); a draft being changed in the panel when a question comes (the draft keeps the panel, as the card does today); a note that an account may read but not write; an account that may not log to the project (no Log lines, so its bars count the rest); a project with no entry in 28 days; the clock passing midnight on an open page; a summer-time day; a note with State, but no Why; an entry of 3,000 characters; a page on another machine.

## Files

**May touch:** `erudition/project.py`, `erudition/ui_static/` (`project.js`, `project.css`, `style.css`, `waiting.js`, `drafts.js`, `dom.js`, `daybars.js` new), `erudition/ui.py` (the list of the page's files), `erudition/__init__.py`, `tests/`, `scripts/ui_checks/`, `scripts/walks/`, `DESIGN.md`, `DIRECTION.md`, `README.md`, `CLAUDE.md`, `specs/`.
**Must not touch:** `erudition/objectives.py` (what may be changed in a note and how), `objectives.js` (the Objectives view), `erudition/home.py`, `erudition/themes.py`, `tokens.css`.

## Depends on

08 (the split of a decision).
