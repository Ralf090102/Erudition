# 07 canary-concurrency

**Goal:** prove no account reaches what it isn't granted on any surface, and turn the user's concurrency claim into a test.

## Behaviour

- Build a **separate v6 canary vault** (`scripts/make_snapshot.py --canary-v6`); the v5 canary and personal snapshot vaults stay untouched so the 0.6.5 comparisons in 03 and 04 keep meaning something. The v6 vault has: `shared/reference`; `shared/kioku` granted rw+log to `tuncarp`; `professional/acme` granted to account `acme`; a deny entry; personal notes and a personal repo holding markers; an approved lock.
- Sweep every MCP tool, hook, CLI command, refusal message and written file as each of `tuncarp` and `acme`: zero personal markers, zero markers from the other professional zone, and no zone name of a path the account can't read in any refusal text; every ALLOWED marker reached. Generated `settings.json` deny entries are exempt from the marker sweep (they hold personal repo **paths** by design) and are asserted separately to hold only `Read(//…/**)`/`Edit(//…/**)` paths.
- **Bites, one per new surface:** live manifest widened without approve → sweep stays clean; live `[accounts.personal] config_dir` pointed at the work folder → tuncarp still resolves as tuncarp; lock deleted → every call refuses; lock with conflict markers → refuses; stale deny list after a revoke → regenerated on the next SessionStart; refusal text with the zone name → caught; `decide_log` on a colliding name → same refusal as missing; pre-share scan on a marker-holding repo → exit 1; work-shell `erudition access approve` (env unset) → blocked; `git remote set-url` on a personal repo → blocked; git-guard exception → exit 2; scoped Stop with a dirty `access.lock` → no commit.
- **Concurrency (the user's claim):** two MCP server processes, `personal` and `tuncarp`, each append 50 lines to one `shared/kioku` note and 50 Log lines for Kioku, interleaved, while a third process runs the Stop hook commit loop. Pass: no lost or torn line; `touched_by: [tuncarp]` present; personal lines untagged, tuncarp lines tagged. A stale `str_replace_in_note` from one account after the other changed the text returns the existing "not found" error and writes nothing. A lock replaced mid-run (revoking write) makes tuncarp's later writes refuse with no torn file.

## Non-goals

Cross-machine git push races (already present with one account; a second adds nothing at the git layer).

## Files

**May touch:** `scripts/make_snapshot.py`, `tests/test_canary.py`, new `tests/test_concurrency_accounts.py`, fixtures.
**Must not touch:** `erudition/` (a leak found here is fixed as an amendment on the ticket that owns the code).

**Depends on:** 03–06.
