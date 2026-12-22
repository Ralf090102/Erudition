# 03 roadmap: eval

## Checks

1. **Claude-runs.** `tests/test_roadmap.py` on a fixture repo with v1, v2, v9, v10 (one done, one building, one planning), a version with no plan and a plan with no `status`: the order (v10, v9, v2, v1), the open version, the waves, "Couldn't be read". Fails before `roadmap.py` exists. Its boards and plans hold the shapes found in real ones on 2026-12-22, each a case:
   - a table without `Wave`; one with `Ticket | Status | Depends on | Wave | Evidence` and no `#`; a heading `## v1 — building (orchestrated)`;
   - statuses `done: …`, `done.`, `built, …`, `GitHub half done 2026-12-10: …`, `steps 1–4 done …`, `ready`;
   - a status text holding a `|`, one holding `\|`, and a row with too few cells ("1 row couldn't be read");
   - a `Wave` cell `2 (steps 1–2), 4 (step 3)`;
   - a goal as `## Goal` and as `**Goal:**`; amendments as bullets, as paragraphs, and both with a table between.
2. **Claude-runs.** The resolver: `Erudition` → the repo; `../Other`, `C:\code\x`, `~/x`, `/abs/x`, `a/b`, `.`, `https://…` → none; a folder name missing on this machine → missing; a repo folder that links outside `projects_root` → none; a `specs/board.md` that links outside the repo isn't read. The existing `tests/test_render_dashboard.py` cases (`test_repo_forms` among them) pass unchanged.
3. **Claude-runs.** Page check: the building version open with its waves, an earlier one opens on click, "N more" on a wave of 13, an evidence cell cut at 160 with its whole text in `title`, the four states, 400 and 1280 px; `/api/roadmap` is asked once while the home poll runs twice and an older Activity page is opened.
4. **Claude-runs.** The account sweep, as acme on a project it may read: `repo:` set to `../Personal-Repo`, to an absolute path, to a repo of another zone and to a folder that doesn't exist each give the same answer, no roadmap and no repo text; set to a repo of acme's own zone gives the roadmap; a project acme may not read is refused as `/api/project` refuses it.
5. **Claude-runs.** This repo's own `specs/` read by `roadmap.py`: the version list matches `ls specs/`, no row is skipped, every version has a goal.

## Done when

Checks 1 to 5 pass, 1 and 3 shown failing first.
