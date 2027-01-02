# 01 brief

A work account's session starts with the newest gotchas and decisions of its project, also when they were moved to a note of their own.

## Why

`_gotchas` and `_last_decisions` in `erudition/brief.py` read only bullets that stand in the project's note. Once a section outgrows the note, its lines go to a note beside it and the section says `Spilled to [[Shop-Gotchas]] (size rule, 2026-12-08).` From then on the brief has nothing. One project's 28 gotchas have been missing since 2026-12-16. Where gotchas do stand in the note, the brief shows the first ones, which are the oldest. Of decisions it shows the last three that stand there.

## Behaviour

1. **What counts as moved:** a line in `## Gotchas` or `## Decisions` of the project's note, outside a code fence, that begins with `Spilled to` followed by one or more links (`[[X]]`, `[[folder/X|name]]`, `[[X#heading]]`), in any case. Every such line counts. The link is resolved as everywhere else in Erudition: by path, else by name, the note beside the project's first.
2. **Only what the account may read** (`AccountView`, action `read`). A link to any other note is left out without a word: the brief names neither the note nor that something is missing. The same goes for a note that isn't there.
3. **One step.** A `Spilled to` in the other note isn't followed.
4. **The items** of the other note are its top-level bullets (`- ` or `* `) outside code fences, in every section but one named `Links`. Tasks (`- [ ]`) aren't items. Where the link names a heading, only what stands under it.
5. **Their order.** Gotchas: as they stand, those of the other notes first, in the order of the links, then the project note's own. The last is the newest, since new ones are added at the end. Decisions: by their day (`decisionline`), newest first; among equal days and for lines without a day, the later line is the newer; a line without a day is older than every one with a day.
6. **Gotchas shown:** the newest first, each clipped to 200 characters as today, as many as fit into 1,000 bytes. The first one that doesn't fit ends the list.
7. **The last line** is there when any is left out or clipped, as today: `- (47 more, and full text in [[Shop-Gotchas]])`. It links the section of the project's note when that has bullets of its own (`[[Shop#Gotchas]]`), and every note that items were taken from, separated by commas.
8. **Decisions shown:** the newest three, newest first, each clipped to 120 characters. No last line, as today.
9. **The whole brief** stays within 4,000 bytes and is cut from the bottom, as today.
10. **A note that can't be read** (held, not UTF-8) counts as not there, and its name goes into the last line all the same, since it may be read a moment later. If there are no other gotchas, the section stands with that line alone: `- (more in [[Shop-Gotchas]])`. Decisions, which have no last line, are then left out.

## What it looks like

```
Gotchas:
- The page's server takes half a core in the first five minutes after an install …
- An install is shown by the version that was there before …
- (47 more, and full text in [[Shop-Gotchas]])
```

## Non-goals

State, Objectives and `Where to look first` in notes of their own; the personal account's start, which has no such brief; choosing gotchas by what the session is about; the rule that moves a section (lint's sizes).

## Edge cases

Two notes of the same name in two folders; a link to the project's own note; a link to a note in another account's folder and in an archive; a moved section whose note is empty; 400 gotchas of 2,000 characters; a gotcha whose next lines are indented; a section with bullets before and after the `Spilled to` line; CRLF; a day that doesn't exist (`2026-02-31`).

## Files

**May touch:** `erudition/brief.py`, `tests/test_hooks_scope.py`, `tests/test_doctor_brief.py`, `tests/test_canary_v6.py`, `specs/v26/`.
**Must not touch:** `erudition/project.py`, `erudition/decisionline.py`, `erudition/threads.py`, `README.md`, `specs/board.md`.

## Depends on

Nothing. Released as 0.30.1 with 02.
