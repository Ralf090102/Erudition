# 07 mutation-score

**Goal:** measure, once, how many injected bugs the test suite catches in the write paths. A measurement, not a gate.

**What:** `.github/workflows/mutation.yml`, `workflow_dispatch` only, `ubuntu-latest`: install the dev extra plus `mutmut`, run mutmut over `erudition/logline.py`, `pending.py`, `git_utils.py`, `memory_sync.py` with the full suite, upload the results as an artifact. Config in `pyproject.toml` `[tool.mutmut]`.

**Record:** the killed / survived / timeout counts per module in this ticket's evidence and in `plan.md` Amendments. Survivors in a write path that look like a real gap become `backlog.md` lines; none are fixed here.

**Windows:** not run locally (mutmut on Windows is unverified; decision Q12).

**Dispatch:** GitHub only dispatches a `workflow_dispatch` workflow whose file is on the default branch, so `mutation.yml` merges to `main` and is pushed first (the user's go). The run uses `pytest -m "not stress and not smoke"` so the 60 s stress test and the smoke suite don't run once per mutant (if 04 has no `stress` marker yet, this ticket adds it to the stress test and `pyproject.toml`).

**May touch:** `.github/workflows/mutation.yml`, `pyproject.toml` (`[tool.mutmut]` only), `specs/backlog.md`. **Must not touch:** code or tests.

**Depends on:** 02–06 and 09 (measure the final suite, after 09 may have added a check).
