# 10 smoke-run

**Goal:** real sessions on both accounts, on the installed 0.7.0, show the model working on live data.

## Behaviour

On each machine:
1. `pytest -m smoke` against the installed tool.
2. A headless work-account session in `Tuncarp-Playground`: `/eru-catchup`, a refused read of `Memory/user_profile.md` (refusal names its rule), a Log line for Amblee.
3. A temporary zone `shared/smoke` (one note, one scratch repo under `projects_root`) granted rw to `tuncarp`, approved: the work session edits the note (gets `touched_by: [tuncarp]`), logs to it, commits in the scratch repo; a commit attempt in `Kioku` is blocked by git-guard.
4. Change the live manifest to grant `tuncarp` write on `shared/reference` without approving: a write still refuses. Revert.
5. `access purge tuncarp --dry-run` lists exactly step 3's lines; `access export shared/smoke` holds the note. Remove the zone, approve.
6. Transcript grep (`scripts/transcript_grep.py`) over the work sessions: 0 personal hits.

## Files

**May touch:** board evidence, `scripts/transcript_grep.py` (bug fixes only), the scratch repo.
**Must not touch:** personal notes.

**Depends on:** 09.
