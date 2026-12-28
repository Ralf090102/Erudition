# 02 canary-first-leak

A canary test that switches a filter off and wants to see a leak stops asking once it has seen one.

## Why

40 cases ask every route in five states of the vault and then want at least one leak. Most show it in the first state ([measured](../../evidence/measured.md), "The canary").

## Behaviour

1. `sweep_page` takes `until_leak`. With it, before each further state of the vault it looks at what was answered so far (`page_leaks`), and stops when something leaked. What it puts back at its end is put back as before.
2. Without it, `sweep_page` does what it does today: every route in every state.
3. The tests that only want a leak to be there (`page_leaks(…) != []`) use it: `test_a_route_without_its_filter_is_caught`, `test_the_page_without_one_of_its_filters_is_caught`, and any other whose assertion after the sweep is only that.
4. A test that says **which** surface leaks, or that nothing does, keeps the full sweep. So do all that say an account sees nothing it may not.
5. What v22 added to the sweep (the door for other machines) follows the same two rules.

## Non-goals

Fewer routes, states or filters; a world shared between tests; other canary tests.

## Files

**May touch:** `tests/test_canary_v6.py`, `.test_durations`.
**Must not touch:** `erudition/`, `scripts/make_snapshot.py`, other tests.

## Depends on

01 (they share a pull request and `.test_durations`).
