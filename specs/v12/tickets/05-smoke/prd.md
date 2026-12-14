# 05 smoke

The target on the real setup: PR runs on GitHub after 02–04 are merged, a `main` run, and Release reading it. No code.

## Behaviour

1. On a branch `v12/close` carrying the board evidence (the version-close specs change), open the PR and let its Tests run finish; rerun the workflow until there are 5 complete attempts of the same head (`gh run rerun <id>`; a rerun is a new attempt of the same run ID, not a new run). These are not blind reruns of a red: any red stops the ticket (step 4).
2. From `GET /repos/{owner}/{repo}/actions/runs/{id}/attempts/{n}` and its `/jobs` for attempts 1–5, write the table into `specs/v12/evidence/smoke.md`: per attempt the wall clock (`run_started_at` → `updated_at`; `created_at` stays at the first attempt), the slowest job and its duration, and each `test` job's passed/skipped line. Medians at the bottom, beside the baseline.
3. Pass: median PR wall clock ≤ 5 min; median slowest job ≤ 5 min; every `test` cell's passed count and skipped count each equal that cell's own collect-only count split the same way as 01's baseline (a difference explained only by a named test added or removed on `main`); 0 red runs out of 5.
4. Any red: stop, record it, fix under D6 in a new PR (back through the ticket that owns the cause), then restart step 1.
5. After the merge: the `main` push Tests run for the merge SHA is `success` and not cancelled; the Release run it triggers ends with `decide` reporting `none` (an ordinary merge publishes nothing), and no tag or PyPI version appears.

## Non-goals

No release. No new tests or workflow changes.

## Data, state, persistence

`specs/v12/evidence/smoke.md`, board evidence.

## UI states

n/a: CI only.

## Edge cases

- A run cancelled by the PR's own new push: not one of the 5; only runs of the final head count.
- Runner speed varies: the target is the median (Known limits); one slow run is recorded, not discarded.
- If the median misses 5 minutes: record the numbers and put the next lever to the user (04 at 3 shards, or a backlog item); the version doesn't close on a miss without the user's word.

## Files

**May touch:** `specs/v12/evidence/smoke.md`, `specs/board.md`, `specs/v12/plan.md`.

**Must not touch:** everything else.

## Depends on

02, 03, 04 (merged or `not needed`).
