# 07 canary-concurrency

**Goal:** prove no account reaches what it isn't granted on any surface, and turn the user's concurrency claim into a test.

## Behaviour

- Extend the v5 canary vault (`scripts/make_snapshot.py --canary`) with: a `shared/reference` zone, a `shared/kioku` zone granted rw to `tuncarp`, a second professional zone `professional/acme` granted to account `acme`, a deny entry, and a personal note holding canary markers.
- Sweep every MCP tool, hook, CLI command and written file as each of `tuncarp` and `acme`: zero personal markers, zero markers from the other professional zone; every ALLOWED marker reached.
- Tamper bites: widen the live manifest without approving → the sweep stays clean; delete the snapshot → every call refuses.
- **Concurrency (the user's claim):** two MCP server processes, one as `personal` and one as `tuncarp`, each append 50 lines to the same `shared/kioku` note and 50 Log lines for Kioku, interleaved, while a third process runs the Stop hook commit loop. Pass: no lost or torn line, `touched_by` correct, both accounts' Log lines present with the right tags. Also a stale `str_replace_in_note` from one account after the other changed the target text returns the existing "not found" error and writes nothing.

## Non-goals

Cross-machine git push races (the Mac and Windows already push one `main` from the personal account; a second account adds nothing at the git layer).

## Files

**May touch:** `scripts/make_snapshot.py`, `tests/test_canary.py`, new `tests/test_concurrency_accounts.py`, fixtures.
**Must not touch:** `erudition/` (a leak found here is fixed in a new amendment on the ticket that owns the code).

**Depends on:** 03–06.
