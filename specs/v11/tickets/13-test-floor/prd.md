# 13 test-floor

The smallest test suite that still accounts for everything (plan D5), on the code as ticket 12 left it.

Load `tdd` first. `erudition/` is read-only in this ticket.

## Definition

`K` is the set of mutants (mutmut 3.10.0 over all of `erudition/`, the stress, smoke, model and code-rule tests left out as `pyproject.toml` configures) that the full suite kills on the final code. The reduced suite is acceptable when:

1. it kills every mutant in `K`;
2. it keeps, whole, the tests mutation does not measure: `test_stress.py`, `test_smoke.py`, `test_model_concurrency.py`, `test_code_rules.py`, `test_canary*.py` and their snapshots, `test_readme_examples.py`, `test_release_check.py`;
3. every `eval.md` check of v1–v10 that names a test still finds it (grep the evals for `test_` names and `tests/` paths; a named test stays, or stays under the same name after a merge);
4. line and branch coverage of `erudition/` is not lower than the full suite's.

"Smallest" is measured in tests collected and in `measure.py`'s test tokens.

## Method

1. **Coordinator**: full mutation run on the final code with the full suite; record `K` (`specs/v11/evidence/mutants-full.txt`).
2. **Builders, one per test cluster** (the clusters are the wave-2 module groups; a test file belongs to the cluster whose modules it imports most; the coordinator fixes the assignment in `specs/v11/evidence/test-clusters.md` before dispatch). Each:
   - merges tests that assert the same behaviour on the same path into one parametrised test, keeping every distinct input and expected value;
   - removes a test that is a strict subset of another (same call, weaker assertion), naming the test that subsumes it;
   - replaces several narrow tests of a private helper by one test through the public entry point when that test asserts the same values;
   - folds duplicated fixtures and builders into `conftest.py`/`access_world.py` (a shared file one builder owns; others propose);
   - after each batch runs mutmut on its own modules only (`mutmut run "erudition.<module>*"`) and restores any test whose removal lets a mutant in `K` survive.
3. **Coordinator**: merges, reruns the full mutation run with the reduced suite, compares against `K`. Any mutant in `K` that now survives sends its cluster back (cap: 2 rounds).
4. A test that kills nothing in `K`, is not protected by rule 2 or 3 and lowers no coverage is removed only if it also asserts nothing a user-visible message or file format depends on; mutation testing does not mutate string contents reliably, so tests of exact message text, snapshot bytes and written-file bytes stay.

## May touch

`tests/` only.

## Must not touch

`erudition/`, `scripts/`, `specs/` (coordinator records), the protected files in Definition 2.

## Non-goals

- Raising the mutation score. Survivors of the full suite are reported in ticket 14, not fixed here, except the coverage gaps the wave-2 critics reported: each gets one test.

## Depends on

12.
