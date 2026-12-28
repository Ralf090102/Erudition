# 07 real-run

The new checks are met by real work, and the goal is counted.

## Behaviour

1. **At once:** the next ordinary pull request of Erudition and the next one of Dependabot's go through the new checks as they come. What each check said is written into `evidence/real-run.md`.
2. **The next release pull request**, of whatever version, is the first that `Speed` can block. What it said is written down, with the run on the user's Mac before it.
3. **The count:** the first 40 finished runs of Tests that started after 06 was merged, on pull requests and `main`. Each red one is put down as real or as a false alarm, with the line that says why. A run that was cancelled doesn't count. The red runs of `Speed` in the same days are judged and counted with them, so that a false alarm which only moved is seen. The daily runs of 16 and 17 are listed beside them, with what they found, and don't count; nor do the runs that those tickets make red on purpose.
4. **At most one false alarm:** the goal is met. More than one: the list goes to the user with the cause of each.
5. **What the report found:** each test it named in those pull requests, flaky or not. With that the user decides whether it blocks from then on (D6).
6. `scripts/` gets nothing for this: the count is made with `gh` and written down.

From 12-22 to 12-24 there were 148 finished runs, so the count takes a day or two of such work; on quiet days longer. The version stays open until then.

## Files

**May touch:** `specs/v23/`, `specs/board.md`, `specs/backlog.md`.

## Depends on

01 to 06.
