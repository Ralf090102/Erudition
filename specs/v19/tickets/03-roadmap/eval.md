# 03 roadmap: eval

## Checks

1. **Claude-runs.** `tests/test_roadmap.py` on a fixture repo with three versions (one done, one building, one planning), a version with no plan, a board table with a malformed row: the order, the open version, the goal, the waves, the amendments, "Couldn't be read" for the bad one. Fails before `roadmap.py` exists.
2. **Claude-runs.** The resolver: relative, Windows-style, URL (none) and missing (`missing`) `repo:` values; `render`'s Dashboard counts unchanged (`tests/test_render.py` passes untouched).
3. **Claude-runs.** Page check: the building version open with its waves, an earlier one opens on click, "N more" on a wave of 13, the three empty states, 400 and 1280 px.
4. **Claude-runs.** The account sweep: acme's `/api/project` for a project it can't read carries no roadmap and no repo path.
5. **Claude-runs.** Erudition's own repo read by `roadmap.py` (this repo's `specs/`), the output's version list matches `ls specs/`.

## Done when

Checks 1 to 5 pass, 1 and 3 shown failing first.
