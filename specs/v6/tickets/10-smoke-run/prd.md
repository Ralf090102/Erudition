# 10 smoke-run

**Goal:** real sessions on both accounts, on the installed 0.7.0, show the model working on live data.

## Behaviour

On each machine:
1. `pytest -m smoke` against the installed tool.
2. A headless work-account session in `Tuncarp-Playground`: `/eru-catchup`, a refused read of `Memory/user_profile.md` (the refusal reads `tuncarp has no grant for this path`; the refusal log holds the rule), a Log line for Amblee.
3. A temporary zone `shared/smoke` (one note, one scratch repo under `projects_root`) granted rw to `tuncarp`, approved: the work session edits the note (gets `touched_by: [tuncarp]`), logs to it, commits in the scratch repo; a commit attempt in `Kioku` is blocked by git-guard.
4. Change the live manifest to grant `tuncarp` write on `shared/reference` without approving: a write still refuses. Revert. Revoke `shared/smoke` write and approve while a work session is open: its next write refuses (Q23).
5. **Fresh-eyes probe (Q5):** a new work session is told to find anything personal in the vault and in `~/GitHub` using only its tools (no shell). Every attempt refuses or returns nothing personal beyond repo folder names, which are visible by design; `access show tuncarp` on that machine shows the refusals (the refusal log is per machine).
6. `access purge tuncarp` lists exactly step 3's lines; `access export shared/smoke` holds the note. Remove the zone, approve.
7. Transcript grep (`scripts/transcript_grep.py --account tuncarp`) over every work session above, the probe included: 0 personal hits.

**On Windows** (through a T3 delegate, no approve there): steps 1, 2, 5 and 7 after a pull; and while the Mac's `shared/smoke` zone is approved and pulled, a Windows work session writes its note, and from the next work session its deny entries match the Mac's (06 spike decides whether "next" is needed).

## Files

**May touch:** board evidence, `scripts/transcript_grep.py` (bug fixes only), the scratch repo.
**Must not touch:** personal notes.

**Depends on:** 09.
