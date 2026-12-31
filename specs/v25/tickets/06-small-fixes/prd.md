# 06 small-fixes

Numbers that say something, one face in the heads of sections, and six small faults of the page. Released as 0.27.1, which is also the first install that shows the window of 03.

## Behaviour

1. **How many are open, where today "done of all" stands.** Done objectives are moved out of a note after a while, so "0 of 20" stays near 0 whatever is done.

   | Where | Today | Then |
   |---|---|---|
   | Sidebar, head over the projects | Done | Open |
   | Sidebar, each project | "0/20" and a small bar | "20", no bar. "0" when all are done, nothing without objectives |
   | A project's band | "Done: 0 of 20" | "Open: 20" (said "Open objectives"), "None" without objectives |
   | A project's head "Objectives" | "0 of 20" and a long bar | "20 open", no bar |

   The done ones keep their place below the open ones, with "Show all (n)". The sidebar's bare "20" is told to a screen reader as "20 open".
2. **One face for the small labels.** What is a mono label is set in DM Mono when it is a button or a link too, in every view: "HOW IT GOT HERE", "HIDE COMMANDS" and "ALL 85" in the heads of sections, "5 more" and "460 earlier" under lists. Today the buttons among them are in Montserrat (`button.text` and `button.head-link` take the face of the text around them).
3. **Home's band at 900 px.** With the sidebar open no figure or word of the band reaches into the next one, from 400 px to a full window.
4. **A group's name in Home's panel** of up to 60 characters is there whole, on two lines where one is too short. (Today one of 30 characters loses its end.)
5. **A folded group that waits** names the thread that waits, with that thread's fullness. If several wait, it is the fullest of those. Today "Waiting on you" stands under the title of the fullest thread, whichever waits.
6. **Back from one of "3 more open"**: the list is unfolded as it was left, and the focus is on the thread's name.
7. **Two objectives ticked at once** on a project's page: each box keeps its tick from the press until its own answer is there, also when the list is read in between, and when the view was left and opened again.
8. **An objective that couldn't be saved** says why once: beside it when it is drawn, else at the foot, never both.

## Non-goals

A share of what was done, counted from the history notes; another look for the sidebar; the other entries of `specs/backlog.md` about groups. The two faults of Memories (`R1-4`, and the missing check for Back to `?open=`) belong to 08, which rebuilds that view.

## Edge cases

A project with 0 open and 30 done; one with no `## Objectives`; three digits in the sidebar; a sidebar as narrow as it gets; a name of a group in one word of 60 letters; a group whose waiting thread is the one Home's panel shows; a thread of "3 more open" that began to work while its page was open (it is a card then, which takes the focus); a tick whose answer is lost; Undo of the first tick while the second has no answer.

## Files

**May touch:** `erudition/ui_static/` (`rail.js`, `project.js`, `project.css`, `home.js`, `home.css`, `style.css`, `thread.css`, `views.css`, `groups.js`, `ridge.js`, `objectives.js`, `state.js`), `erudition/__init__.py` (`__version__`), `tests/test_ui_static.py`, `scripts/ui_checks/`, `scripts/walks/`, `README.md`, `DESIGN.md`, `CLAUDE.md`, `specs/`.
**Must not touch:** `erudition/home.py`, `erudition/project.py` (`done` and `total` stay in the documents), `erudition/themes.py`, `tokens.css`, `DIRECTION.md`.

## Depends on

05.
