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

## Non-goals
Editing threads; trimming anything; rendering at Stop.

## Files
May touch: new `erudition/render.py`, `erudition/hooks.py`, new `tests/test_render_current.py`, fixtures.
Must not touch: the threads file, any authored note.
