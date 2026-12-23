# 03 page-speed

The project page and Inputs meet their targets, and a script says so on the real vault (D7).

## Behaviour

1. **Decisions on demand.** `/api/project` gives `decisions: {"items": <the newest DECISIONS_SHOWN>, "total"}` without `all`. "All N" asks `POST /api/decisions {"path"}` → `{"items": [...]}`, everything, under the same access rule as the project; while it loads the button reads "Loading", and a failure says so in place and leaves the short list. Activity goes on using every decision.
2. **Inputs asked again.** An answer is kept by viewer and note with the stamps of the note, the manifest, the lock and the listed transcripts; when they are unchanged it is given again. When some transcripts changed, only those are read. What takes the 650 ms today is measured first and written into the ticket's evidence.
3. **`scripts/page_speed.py`**: gets a link from `erudition ui --link`, logs in, measures, signs out, prints one line a target with its number, and exits 1 when one is missed:
   - 20 s of questions with nothing changed: 0 vault files read, 0 documents sent (`erudition ui --stats`). A run in which something did change says so and starts again, at most 5 times;
   - Home after one note's change (02's target, again) on a built vault only, with `--built`, since the script writes nothing to a real one; on a real one it prints the median of ten polls without a limit;
   - the project page, the largest of the viewer's projects: under 45 KB;
   - Inputs of the project with most sessions, second question: under 200 ms.
   It prints no note, thread or project name.
4. The same four on a built vault of 1,000 notes and 60 sessions run as tests, held to the machine's pace.

## Non-goals

Compression; caching on disk; splitting the thread's document; the roadmap's 229 KB (opened rarely, 34 ms).

## Files

**May touch:** `erudition/project.py`, `erudition/inputsread.py`, `erudition/ui.py`, `erudition/ui_static/project.js`, `scripts/page_speed.py` (new), `tests/test_project.py`, `tests/test_inputsread.py`, `tests/test_page_speed.py` (new), `scripts/ui_checks/project.py`, `specs/v21/evidence/page-speed.md`.
**Must not touch:** `sessions.py`, `threadpage.py`, `changes.py`, `vaultscan.py`, `thread.js`.

## Depends on

25.
