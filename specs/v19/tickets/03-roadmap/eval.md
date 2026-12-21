# 03 roadmap: eval

## Checks

1. **Claude-runs.** `tests/test_roadmap.py` on a fixture repo with v1, v2, v9, v10 (one done, one building, one planning), a version with no plan, a board row with too few cells and a plan with no `status`: the order (v10, v9, v2, v1), the open version, the goal, the waves, the amendments, "1 row couldn't be read", "Couldn't be read". Fails before `roadmap.py` exists.
2. **Claude-runs.** The resolver: `Erudition` → the repo; `../Other`, `C:\code\x`, `~/x`, `/abs/x`, `a/b`, `https://…` → none; a folder name missing on this machine → missing. The existing `tests/test_render.py` cases pass unchanged.
3. **Claude-runs.** Page check: the building version open with its waves, an earlier one opens on click, "N more" on a wave of 13, an evidence cell cut at 160 with its whole text in `title`, the three states, 400 and 1280 px.
4. **Claude-runs.** The account sweep, as acme on a project it may read: `repo:` set to `../Personal-Repo`, to an absolute path, and to a repo of another zone each give no `roadmap` key and no repo text in the answer; set to a repo of acme's own zone gives the roadmap.
5. **Claude-runs.** This repo's own `specs/` read by `roadmap.py`: the version list matches `ls specs/`.

## Done when

Checks 1 to 5 pass, 1 and 3 shown failing first.
