# 06 Render Dashboard.md

## Behaviour
Writes `render.dashboard` (Eru: `Dashboard.md`) at SessionStart and at Stop (W2).

Hub table, one row per project and area:

| Name | Status | Next | Open | Done (30d) | Milestones | Blocked | Last activity | Log (7d) |

- Next = first open `### Now` item. Open / Done count `## Objectives` checkboxes; Done = `✅` dates in the last 30 days. Milestones = checked/total.
- `/ticket` projects (`repo:` resolves and has `specs/board.md`): Open and Next from the newest version table (status not starting `done`); Done (30d) `–`.
- `repo:` = folder name under this host's `projects_root` (manifest); a URL → no counts or hot spots; folder missing → `–`.
- Last activity = newest Log line linking the note; Log (7d) = count of such lines.
- Order: blocked, then stale (Now/Later open and no Log line 14+ days), then by last activity; parked areas last, never stale. `⚠` after a name past caution size.
- **Hot spots:** per project with a resolvable repo, the 5 most-changed files in the last 30 days (`git log --since=30.days --name-only`, `specs/` and deleted files excluded), cached in `.erudition/hotspots.json` for the day.
- **Stop throttle:** skip unless a vault `.md` (outside `.erudition/`, the archive and the render outputs) is newer than the last Dashboard render.

As built (clarified 2026-12-05):
- One table for projects and areas. Status is the project's `status`, or `area` / `parked` for areas. Empty cells are `–`; `|` in a cell is escaped. Untyped project folders get a `Not migrated:` line, as in `CURRENT.md`.
- A Log line counts as activity for a note only when its leading link (`- [[P]] …`) is that note (W3); a mid-line mention doesn't. `CURRENT.md`'s "last log" uses the same rule.
- Done (30d) is `✅` dates from today back 29 days (30 days inclusive); Log (7d) is today back 6 days. Milestones is checked/total.
- Stale: Now/Later open, no Log line for 14+ days, not parked, not done, and **not blocked** (a block explains the silence; it sorts first anyway). Shown as `(stale)` after the name. Within a group, newest activity first, never-logged last, then by name.
- `⚠` after the name at caution size or more (lint's L3).
- Hot spots: files git still tracks (`git ls-files`), so files untracked since (e.g. `.obsidian/workspace.json`) drop out; repos queried in parallel; the day's cache is keyed by repo path, and a failure caches `–`.
- A project with a repo this host lacks shows Done `–`, like a `/ticket` project.
- Lint's no-op Stop now compares mtimes with a stat-only walk before reading any file (part of the < 200 ms no-op Stop).
- Eru (2026-12-05): CURRENT + Dashboard 312 ms with a cold hot-spot cache, 166 ms warm; no-op Stop checks ~10 ms.

## Non-goals
Dataview; counts inside notes; Done (30d) for spec projects.

## Files
May touch: `erudition/render.py`, `erudition/git_utils.py`, `erudition/hooks.py`, new `tests/test_render_dashboard.py`.
Must not touch: authored notes; repos (read-only git).
