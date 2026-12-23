# 16 correction-count

Do the user's corrections repeat often enough to build anything on them (D15)? A count; no product code.

## Behaviour

1. `scripts/corrections.py`, read-only: over an account's transcripts since 2026-11-06, the prompts a person typed (as `transcript.py` tells them from relayed ones, task reports and commands), the two messages before each, everything through `redact`. A word list picks the candidates ("no", "wrong", "again", "I said", "not what", "stop", "instead", "still", …), which go to a file in the scratch folder, never into the repo or the vault.
2. An agent reads every candidate and gives it a cause in a few words, or "no correction". Two passes on 40 random ones by a second agent: at least 80% the same, else the causes are defined better and it starts again.
3. The work account's are counted here. The personal account's by the same script in a personal-account thread, which hands back only causes, days and counts. Without the user's word for that thread before 2027-01-04, the bar is judged on the work account alone, and the evidence says so.
4. **The bar:** at least three causes, each on three different days or more, that no rule, skill, lint or guard covers today. What is covered and still comes back is listed apart, as a rule that doesn't work.
5. `specs/v21/evidence/corrections.md`: totals, causes with days and counts, which are covered and by what, pass or fail. No quote, no project name.
6. Passed: 17 is planned with the user. Failed: 17 is closed, and the objective in the project's note with it.
7. Beside it: how far back each account's transcripts reach and its `cleanupPeriodDays`, so that the deadline of early January is settled.

## Files

**May touch:** `scripts/corrections.py` (new), `tests/test_corrections.py` (new), `specs/v21/evidence/corrections.md`.

## Depends on

Nothing. Done before 2027-01-04.
