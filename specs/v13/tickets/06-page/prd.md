# 06 page

Layout A of 01 (one column, plan A1), on real data, read-only. A first version: no visual work beyond the prototype.

## Behaviour

1. `ui_static/index.html`, `app.js`, `style.css`: plain files, no framework, no request to another host.
2. **Needs you** first, with its count in the heading and in the tab title (`(3) Erudition`). Each item shows what it is, why, and its next step: a command with a copy button, or the note. Drafts show date, project, what, outcome and account tag; their buttons arrive in 07.
3. **Activity** by day, then project: lines, a "new" mark, the account tag, "22 commits". The heading shows how many are new.
4. **Health** in one line ("Both machines fine", "my-laptop: 1 check failed"); opened: each machine's accounts, version against the pin, age of the report, warnings, lint counts with their age. A failed check says when it was checked.
5. **Access** in one line ("2 accounts, nothing to approve"); opened: who can do what on which zone, and the change waiting.
6. **Projects:** name, status, up to 3 next objectives, open count.
7. A project or a Log line links to `obsidian://open?path=<encoded absolute path>`.
8. It loads on open, when the tab becomes visible again, and from a Refresh button (`/api/refresh`). While `doctor_running` is true it asks again every 5 s. A refresh keeps the scroll position, what is opened and what has focus.
9. It pings on load, on `pageshow` and every 30 s, and sends bye on `pagehide`. Without the ping on load, a reload's bye would stop the server.

## Non-goals

Draft actions. Settings. Remembering opened panels between visits.

## Data, state, persistence

None in the browser.

## UI states

- **Loading:** panel outlines, no spinner over the page. A refresh leaves the old content in place.
- **Empty:** "Nothing needs you." Activity: "No activity in the last 14 days."
- **Off / error:** the panel's message and its fix; the other panels work.
- **Overflow:** 8 items per panel (12 lines in Activity), then "Show all (n)". Text over 3 lines is cut, with "more".
- **Server gone:** a bar saying "Erudition has stopped. Run `erudition ui` again." The content stays, marked with the time it is from.

## Edge cases

- Note text is always inserted as text, never as HTML.
- `[[links]]`, backticks and `**bold**` in Log lines show as plain text without the marks.
- Times are shown in local time.
- 900 px wide and 200% zoom: no horizontal scrolling. Colour is never the only sign of a state. Text contrast is at least 4.5:1 in both modes.

## Files

**May touch:** `erudition/ui_static/`, `erudition/ui.py` (the list of file names), `scripts/ui_check.py` (new: the browser checks, run by hand, not in CI), `tests/test_ui_static.py` (new).

**Must not touch:** `erudition/home.py` (a missing field goes back to 04 as an amendment).

## Depends on

01 (the pick), 05.
