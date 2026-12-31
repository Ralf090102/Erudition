# 08 memories-reader

Memories gets two halves: a list at the left, and at the right what is chosen in it, in full. Released as 0.29.0.

```
 [ Only those with…              ]     DECISION · MY-PROJECT · 30 DEC
 ■ NEW IN 7 DAYS    33 · MARK SEEN     Tests run once a night, and before
▌Tests run once a night, and before…   each release.
   Decision · My-project · 30 Dec      Why
 The menu is written in one file       They took half of each change's hour.
   Decision · Kitchen · 29 Dec         What it beat
 One key for both machines             Running them at every change.
   Memory · My-project · 25 Dec
 … All 33                              [ Open the project ]  [ Next ]
 ■ TO TIDY                       3
 ■ IN YOUR NOTES                 6
 …
```

## Behaviour

1. **From 1100 px of room** the view has two halves and grows with the window up to 1760 px. The list takes 38 %, the reader the rest, with lines of at most 820 px. Below 1100 px it stays as it is today, folds and all; only 7, 9 and 10 change it.
2. **The list,** from top to bottom:
   - the field "Only those with…". It narrows what is new and all memories, by title, description and text (for a decision by its whole line). A heading with nothing left under it goes
   - **New in the last 7 days** (or "since …"), the number and "Mark seen" as today. The first 12, then "All 33"
   - **To tidy**, one row with its number, when there is something
   - the memories by project, as today, each group with its number
   - **Deleted in the last 30 days**, one row with its number, when there are some
3. **A row** has the title on at most two lines, and under it what it is, its project and its day. A decision's title is what was decided, without its reason. The chosen row is marked as the sidebar marks where you are.
4. **The reader** shows the chosen one:
   - a decision: kind, project and day; what was decided; "Why" and "What it beat", each only when the line has it. A line that isn't written in that form is there whole. Under it "Open the project" ("Open the note" for one from a note beside the project's), and "Next"
   - a memory: kind, project and day; its title; where else it is; its text as today; then Edit and Delete with their question, or "Only the personal account can change this one."; and "Next"
   - To tidy and Deleted: what stands under these folds today, all of it
5. **A row is chosen** by a click or Enter. Up and Down go to the row above or below and choose it. "Next" chooses the next one and keeps the focus. What is chosen stands in the address (`?open=`), which is replaced and not added to, so Back leaves Memories at once.
6. **When the view opens** without an address that names one, the first row is chosen: the newest of what is new, else the newest memory. Opening, choosing and reading mark nothing as seen: only "Mark seen" does.
7. **Every new one can be reached.** The server names up to 200 (50 today), and "and n more" says what goes beyond.
8. **An edit** goes on in the reader. Whoever chooses another row finds the text as it was when they come back, and the row says "Being changed". One whose memory is gone stands above what is chosen, with its text to copy, as today.
9. **The word in the field stays** when the page loads itself anew (`R1-4`), and on the way back from another view.
10. **A decision's parts are split at one place** for this view and the project's. A word in brackets right after the day ("2026-12-31 (user): …") is no part of the title and stands beside the day.
11. **When the chosen one goes** (deleted here or elsewhere, marked as seen, its project taken from the account) the row that came after it is chosen, else the one before. An account's lost memory leaves the reader within the second in which it leaves the list.

## States

| | List | Reader |
|---|---|---|
| Loading | "Loading" over the whole width, as today | – |
| Nothing at all | today's words over the whole width | – |
| Nothing new | begins with To tidy or the memories | the newest memory |
| The word fits nothing | "No memory holds this text." | what was chosen stays |
| Couldn't be loaded, or only in part | today's words above both halves | what was known stays |
| `?open=` names one that isn't there | – | "This one isn't there any more.", and nothing is chosen |

## Look

No card and no box around the halves: between them stands the upright ruler of the project's page. Colours, faces and spacing as they are; the decided sentence in the size of a card's title. No filled button but Save and the Delete that confirms.

## Keyboard and screen reader

The list is one list with a heading for each group. The chosen row has `aria-current`. The reader is a region named by its title, and a change of what is chosen is told once, by that title. Tab goes from the list's row into the reader and on. Up and Down do nothing while a field has the focus.

## Non-goals

A mark for each single one as seen; editing or deleting a decision (it is a line of a note); opening several at once; a search in the notes; other places for memories; new content for the narrow form.

## Edge cases

A decision without "Why:"; one of 2,000 characters; one whose text has "Why:" twice; two word for word the same on one day; 0, 1, 12, 13, 50, 51 and 250 new; a memory of 40 KB; a title of one word with 200 letters; the chosen one not in what the word narrows (it stays in the reader, its row isn't there); a memory that is new and stands under its project too (choosing it marks the row that was pressed); Undo of a delete; To tidy with a group side by side in 600 px; a window drawn over the 1100 px and back while something is chosen (it is the open fold below, and chosen again above) and while something is edited; Mark seen while a new one is chosen; a page on another machine; an old page that asks a new server and the other way round.

## Files

**May touch:** `erudition/ui_static/` (`memories.js`, `memories.css` new, `views.css`, `style.css`, `state.js`, `app.js`, `server.js`, `index.html`), `erudition/ui.py` (the list of the page's files), `erudition/home.py`, `erudition/project.py`, `erudition/decisionline.py` (new: the split), `erudition/__init__.py`, `tests/`, `scripts/ui_checks/`, `scripts/walks/`, `DESIGN.md`, `README.md`, `CLAUDE.md`, `specs/`.
**Must not touch:** `erudition/memories.py`, `erudition/memoryuse.py`, `erudition/themes.py`, `tokens.css`.

## Depends on

07.
