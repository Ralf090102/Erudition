# 08 project-data

One document a project (D9, D10, T7, T8). New module `erudition/project.py`, route `/api/project`. No drawing.

## Behaviour

1. **Asked with** a project note's vault-relative path; answered only if `AccountView` lets the account read it (else the same refusal as a path that doesn't exist, with no hint that it does).
2. **Facts:** the title and tile letter; Why and State as their first paragraph and whether more follows, State's last change date; Decisions newest first as decision, reason and the option it beat (parsed from the note interface's one-line form; a line that doesn't parse is given whole), the newest 3 and the total.
3. **Work:** the project's waiting items in 05's order with the total; objectives through `objectives.read` (open first, then done newest first, with done dates, and which open one a working thread's title contains word for word, as "in a thread now"); its threads per 05's listing function (working, waiting and idle-in-window, and the count finished in the last 30 days).
4. **Activity:** the project's Daily Log lines, objective ticks and dated decisions, newest first, 20 and the total, each with its time or date; the rest by page.
5. **Links:** first-step notes linked from or to the project note, each with kind (note, memory, daily, project, web), title, link, and its count of links; second-step notes as bare points tied to their first-step note; the 40 with most links, and the rest counted for the list. A note the account may not read is absent from nodes, edges, points and counts. Web links are listed with their text and host.
6. **Missing parts:** a note without a section gives that part as absent (not an error); a note that isn't a project by the interface is refused with a reason.
7. **Counts for the header band:** objectives done and total, waiting, threads, last touched.
8. The route and every key join `PAGE_FILTERS`; a planted personal note linked from a work project is the sweep's case.
9. The document's shape is written to `specs/v17/evidence/project-data.md` as one JSON example produced by a test; 11 and 12 read it.

## Files

**May touch:** `erudition/project.py` (new), `erudition/ui.py` (the one route), `tests/test_project.py` (new), `tests/test_canary_v6.py`, `tests/page_world.py`, `tests/fixtures/page/`, `specs/v17/evidence/project-data.md`.
**Must not touch:** `erudition/home.py`, `erudition/threadpage.py`, `erudition/sessions.py`, `erudition/objectives.py`, `erudition/ui_static/`.
