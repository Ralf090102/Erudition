# 01 export-scope

**Goal:** `erudition access export <zone>` carries the zone's own data and the notes its accounts touched, but never a note that another non-personal zone claims.

Found in the v6 smoke run (backlog "From the v6 smoke run"). An account granted on several zones made one zone's export carry another zone's project note. Export is how a client's data leaves at offboarding, so that is a leak to the client.

## Behaviour

- The copy rule in `access_cli.py` (today about lines 819–832) keeps three parts. It copies:
  - every file under the zone's `notes`
  - the zone's Log lines
  - every note outside the zone whose `touched_by` names an account granted on the zone
- New: the third part skips any note whose path `access.zone_of` places in a non-personal zone other than the one being exported.
- Personal notes (no zone claims them) that a granted account touched are still copied, as today.
- Nothing else about export changes: the command, its output format, refusing an export into the vault, skipping links out of the zone, the non-UTF-8 handling.

## Edge cases

- A note can't belong to two zones: `_validate` rejects that, so the rule needs no tie-break.
- A note in the exported zone that also has `touched_by` is copied once.
- The zone being exported is `personal`: unchanged (export of personal isn't a v6 feature; keep whatever it does today).

## Files

**May touch:** `erudition/access_cli.py` (the export function only), `tests/test_access_cli.py` (or a new `tests/test_export_scope.py`).
**Must not touch:** `erudition/access.py`, approve, `zone grant`, `show` (04 and 06 change those).

**Depends on:** none.
