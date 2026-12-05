# 05 Render CURRENT.md

## Behaviour
A new `erudition/render.py` builds a vault model once (projects, areas, Daily Log lines, sizes, lint counts) shared by 05–07. At SessionStart, after git sync, it writes the interface's `render.current` (Eru: `CURRENT.md`) and the hook injects that file.

Layout (from `Note-Interface.md`):
```
# Current (rendered YYYY-MM-DD HH:MM, <host>)
⚠ Action: <path> is N KB (options: spill <section>, trim, or accept)   ← one per action-tier file
Lint: N errors, M warnings (erudition lint)

## Open threads
<threads file, frontmatter stripped>

## Projects
- [[P]] building · next: <first open Now item> · N open
- [[Q]] paused · blocked: <why>
Not migrated: A, B, C

## Areas
- [[A]] next: … · last log Nd ago
Parked: X, Y

## Recent (7 days)
<up to 10 Log lines, newest first, each prefixed with MM-DD>
```
- Projects: `building` and `paused`; blocked first, then building, then paused; `done` hidden. `/ticket` projects take Next/Open from the board (ticket 06 parser).
- Areas: parked (only Someday open) go on the `Parked:` line.
- `Not migrated:` lists project folders without a typed `<P>.md`; omitted when empty.
- Fallback (P23): any render exception → keep the existing file (last render) and inject it with a ⚠ line; no existing file → inject the threads file alone.
- If the render itself is past the `CURRENT.md` action tier, that is the first ⚠ line.

As built (clarified 2026-12-05):
- A blocked project shows only its status and `blocked:`; others show `next:` (the first open `### Now` item, `📅 YYYY-MM-DD` shortened to `📅 MM-DD`, omitted when none) and `N open`. Sorting within a group is by name; an unknown status sorts after paused.
- `repo:` names a folder under this host's `projects_root`; an absolute path that exists is accepted too (lint warns on it). A repo folder with `specs/board.md` makes the project a `/ticket` project: Next is the first open ticket (`02 search`), Open the count of rows whose status doesn't start with "done", from the last `##` section that has a ticket table. A repo folder this host lacks shows `– open` (Objectives' Next still shows); a URL uses Objectives.
- An area's line: `next:` as above, then `last log Nd ago` / `last log today` / `no log yet`, matching Log lines whose link target is the area's name or path. Areas without a typed `<A>.md` aren't listed.
- Recent: today and the 6 days before; `^id` dropped from the shown line.
- Action lines come from lint's L3 rule (shared `size_findings`); `spill <largest ## section>` is offered for projects and areas only.
- Fallback warnings are appended after the injected note (the hook's existing warning lines), not placed at its top.
- Render on Eru without the Dashboard: ~165 ms, 2.4 KB (2026-12-05).

## Non-goals
Editing threads; trimming anything; rendering at Stop.

## Files
May touch: new `erudition/render.py`, `erudition/hooks.py`, new `tests/test_render_current.py`, fixtures.
Must not touch: the threads file, any authored note.
