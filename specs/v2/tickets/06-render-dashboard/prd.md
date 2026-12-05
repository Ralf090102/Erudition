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

## Non-goals
Dataview; counts inside notes; Done (30d) for spec projects.

## Files
May touch: `erudition/render.py`, `erudition/git_utils.py`, `erudition/hooks.py`, new `tests/test_render_dashboard.py`.
Must not touch: authored notes; repos (read-only git).
