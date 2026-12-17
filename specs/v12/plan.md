---
version: v12
status: done
signed_off: 2026-12-14
build: sequential
---

# v12: fast CI, same proof (no release)

**Goal:** a PR's Tests run finishes in 5 minutes or less, with every test still running on every OS and Python version of the matrix.

Scope source: the user's ask ("With 1,800+ tests a small change runs a 12-min CI job"), the council's verdict and the planning thread, 2026-12-14 (round 1 Q1–Q9 and round 2 Q1–Q8, every recommendation accepted). Planned as "v11.1" and named v12 because the ticket gate orders versions by their digits only (`erudition/gate.py` `plan_statuses`): `v11.1` would read as 111 and outrank every later `v12`, `v13`.

## Baseline (two green `main` runs of `.github/workflows/tests.yml`, before v12)

| Job | Duration |
|---|---|
| test, windows (3.11, 3.13) | 761–856 s (pytest alone ~700 s) |
| test, macos | 229–384 s |
| test, ubuntu | 129–152 s |
| smoke ×3 | 21–58 s |
| lint / bootstrap-smoke / release-check | ~20 / ~17 / ~16 s |
| **PR wall clock** | **~13–14 min**, set by the two Windows jobs |

Locally (Mac, 10 cores, 2026-12-14): serial ~225 s; `pytest -n auto` three runs in a row `2034 passed, 8 skipped` in 49.8 / 44.4 / 50.5 s, no failure. 2,042 tests collected.

## Decisions (the user's, 2026-12-14)

| # | Decision |
|---|---|
| D1 | Every test runs on every matrix cell, on PRs and on `main`: no test-impact selection, no cell dropped, no test removed. The test-count cut (v11 ticket 13) is not this version's lever. |
| D2 | No PyPI release. `__version__` doesn't change; new tools go only into the `dev` dependency group, which the wheel doesn't carry. |
| D3 | Version number v12, not v11.1 (the gate's digit sort above). The dotted-version sort goes to the backlog. |
| D4 | Install with `astral-sh/setup-uv` (cache on) and `uv pip install --system -e . --group dev`, which resolves fresh dependencies as pip does today. Not `uv sync --locked`: CI keeps proving the package against what a fresh install gets. `bootstrap-smoke` and `release-check` stay on pip because they prove a plain pip install. |
| D5 | A Dev Drive or `TEMP` on `D:\` for Windows is kept only if measure-windows shows it saves at least 15% of pytest time. |
| D6 | Flake rule (into `CLAUDE.md` Conventions): a red run under xdist blocks the merge; a flaky test is fixed or pinned to the `serial` xdist group in the same PR; no automatic reruns (`pytest-rerunfailures` stays out); `--max-worker-restart 0`, so a crashed worker fails the run. |
| D7 | `-n auto --dist loadgroup --max-worker-restart 0 --timeout 300` go on the CI command line only; `addopts` is unchanged, so `mutation.yml` and a plain `uv run pytest` behave as before. `CLAUDE.md` names `uv run pytest -q -n auto` for local runs. |
| D8 | The `serial` group starts with `test_model_concurrency`, `test_concurrency_accounts`, `test_single_lock`, `test_stress`; a test joins it only on evidence of a flake under xdist. If the group runs longer than half the parallel pytest time, that is fixed before the merge. |
| D9 | Cancel superseded runs with `concurrency`, cancel-in-progress on `pull_request` events only. A `main` run is never cancelled: Release waits for it. Every test-running job gets `timeout-minutes: 20`. |
| D10 | Ticket 04 runs only if a Windows test job is still over 5 minutes (median of 3 PR runs) after 03; otherwise it closes "not needed" with the numbers. If it runs: `pytest-split` with a committed `.test_durations` refreshed by hand, 2 shards per Windows cell (3 only if a shard is still over 5 minutes), and a `Tests summary` job that needs every shard and fails unless the union of their test IDs equals `--collect-only` on that cell. |
| D11 | One PR per ticket (02, 03, 04), merged in order through the merge gate after the user's "ship"; each PR's own CI run is its ticket's evidence. Measure-windows runs from a draft PR on `v12/measure` that is closed unmerged (the user approved that push and draft PR in round 2). |
| D12 | Evidence is GitHub's own timings (jobs API): each job's duration, the PR wall clock (run created → completed), passed/skipped per cell, against the baseline above. |

Facts these rest on: Release triggers on the `Tests` workflow's push run by name and reads it by path (`scripts/release_check.py` `TESTS_WORKFLOW`), so jobs added inside `tests.yml` change nothing for it; the workflow keeps its `name: Tests` and its path. The merge gate (`merge_gate.py`) needs every check run on the head commit green, so every new job counts automatically. `tests/conftest.py` already keeps tests out of the real home and git's background maintenance, and no test opens a network port, so xdist's processes share nothing but CPU.

## In scope

| # | Ticket | Wave |
|---|---|---|
| 01 | measure-windows: where Windows' 700 s goes, what flakes under xdist, whether TEMP/Dev Drive helps | 1 |
| 02 | cheap-wins: uv + cache, PR-only cancel, timeouts, the 01-proven Windows disk step | 2 |
| 03 | xdist on every OS, the `serial` group, the flake rule | 3 |
| 04 | shard-windows (conditional, D10) | 4 |
| 05 | smoke: the target met on real PR runs, `main` green, Release says none | 5 |

## Non-goals

- Fewer tests, test-impact selection, a smaller matrix on PRs (D1).
- Template git fixtures, Windows hook import time, a `pytest -n auto --lf` pre-push habit (backlog).
- Larger or self-hosted runners.
- Any change under `erudition/`, to `release.yml`, or to the workflow's name or path.

## Known limits

- GitHub's runner speed varies from run to run; the target is a median over 5 runs, not every run.
- Fresh dependency resolution (D4) can still turn CI red on an upstream release; that is the proof CI keeps on purpose.

## Spec critic (2026-12-14)

One fresh-context critic (Opus) read the plan and every ticket: 13 findings, all fixed in the tickets.
- 05, 03: a rerun is a new attempt of the same run, so timings come from the attempts API, `run_started_at` → `updated_at`.
- 04: shard as a real matrix axis with `exclude`, since `include` would overwrite `shard: 1`; `Tests summary` runs on `!cancelled()`, not `always()`; node IDs come from `pytest-reportlog`, not junitxml; `pytest-split` is proven with xdist locally first, with `pytest-split-ng` as the named fallback and the user's call if neither works.
- 02: no job-level `if` that is false on PRs, since a `skipped` check run blocks the merge gate; what a Windows timeout looks like (thread method, crashed worker) is checked.
- 03, 05: passed and skipped counts are compared separately, and against a collect-only count printed in the same job, so a test turning skipped or a stale baseline can't hide a loss; xdist's `N workers [M items]` line is the worker check; `--durations=25` added to the CI line (print only).
- 01: no `D:` drive is a recorded verdict; `measure.md` is committed in 02's PR.
- 03: `test_stress.py` has no `pytestmark`; the shared `.hypothesis/` folder under xdist is accepted (only the serial-group model test uses it).

## Amendments

- 2026-12-14: `v12/measure` branches from the signed-off plan commit, not `main`, so the ticket gate in its checkout sees `status: building`; its draft PR therefore also shows `specs/` (closed unmerged either way).
- 2026-12-14 (02): the Windows temp paths are written with forward slashes (`D:/t`, `--basetemp=D:/t/pt`). The first PR run passed `--basetemp=D:\t\pt` through `PYTEST_ADDOPTS`, which pytest splits like a shell line, so it became the relative `D:tpt` inside the checkout and 8 not-a-git-repo tests failed on windows 3.13 (run 49214817206).
- 2026-12-14 (02, the user's call: option 1 of three): the second PR run's one Windows failure (`test_two_accounts_and_the_stop_loop_lose_nothing`, a valid log line refused) is a product bug the faster `D:` timing exposed: `access._is_project` read a note mid-replace as "not a project". Fixed outside v12 in PR #101 (`erudition/access.py`, test-first), merged before #100, which then merges `main` in. D2 holds for v12 itself; the fix ships in a later release (0.12.1 or the next).
- 2026-12-14 (03): the one `serial` group of D8 starts split into three, as 03's step 5 allows, because 01 measured it at ~112 s against a ~170 s parallel Windows run: `serial-model` (`test_model_concurrency`, 65 s serially on Windows), `serial-accounts` (`test_concurrency_accounts`, ~31 s), `serial-locks` (`test_single_lock`, `test_stress`). Each runs one test at a time; the three may run beside each other. The flake rule in `CLAUDE.md` names `xdist_group` rather than one group.
- 2026-12-14 (04, the user's call: shard as planned): 03's Windows median was 5 m 22–29 s over 3 attempts, so 04 runs. Locally, `--report-log <path>` with a space let pytest take the path for a test argument while it looked for its config, moved the rootdir off the repo, and so dropped `addopts`: the smoke test ran in a shard. The union check caught it (`not collected: tests/test_smoke.py::…`). Plugin options with a value are written with `=` in CI. `.test_durations` comes from a serial Mac run (2043 tests, 226 s).
- 2026-12-14 (04, the user's call): `main`'s branch protection required the six `test (<os>, <python>)` checks by name, and 04's shard axis renamed them (`test (<os>, <python>, <shard>)`), so GitHub refused #103's merge ("6 of 12 required status checks are expected"). The required checks are now lint, bootstrap-smoke, the three smoke jobs, release-check and `Tests summary`, which fails unless every test job passed (`strict` unchanged, off). One stable name now covers the whole test matrix. 02's prd said job names stay; 04 had to change them.
- 2026-12-14 (05, the flake rule): `main`'s run for #104's merge (`950926f`, run 49241547442) went red on macos 3.11: `test_stress.py::test_real_processes_lose_nothing` found `.erudition/log.lock` left behind. The test's race, not Erudition's: the victim takes the lock after its own five appends, and on a busy runner the eight workers can all finish first, so nobody is left to take over the dead holder's lock (reproduced locally by delaying the victim 8 s). Fixed in the test, in its own PR: one late worker starts after the kill and must take the lock over. No rerun of the red run.
- 2026-12-14 (bug sweep, `/code-review` high over `94af856..7212b4d`, 7 findings, all fixed in one PR):
  - important, confirmed: #101 made `_is_project` retry any `PermissionError` for 5 s, so one project note that can never be read made every log decision wait 5 s (test: a mode-000 note, `assert 5.003 < 1.0` failed). Now only Windows retries, for at most 1 s (`dailynote.read_text(within=)`); elsewhere an unreadable note is "not a project" at once.
  - pre-existing, confirmed: `test_stress` left its background loops running forever when it failed part-way (2 processes left on the old code, 0 now); it now stops every process it started.
  - `pytest-xdist>=3.7`: 3.5.0–3.6.1 add `@<group>` to grouped tests' node IDs (checked), which would turn `Tests summary` red on a correct run.
  - Every CI option with a value takes `=` (`--numprocesses=auto`, `--splits=2`, …), as the `# platform:` comment says.
  - macOS and Ubuntu cells now check their own run with `shard_union.py collected.txt run.jsonl` (one shard), so D1 holds on every cell, not only Windows.
  - `Tests summary` finds the Windows Python versions from the uploaded shards instead of a hard-coded list.
  - `test_stress`'s docstring says what the late worker guarantees, no more.
- 2026-12-17 (after close, the user's call; replaces D1 for macOS): macOS test and smoke jobs run on pushes to `main` and on `release/*` PRs, not on every PR. GitHub left at least one macOS job waiting 5 minutes or more for a runner in 10 of the last 14 runs, so no PR time under 2 minutes was reachable with them. Release still waits for `main`'s full run. `smoke (macos-latest)` leaves `main`'s required checks before the merge, since an ordinary PR never reports it; `Tests summary` now needs every smoke job too.
- 2026-12-17 (same change): Windows runs four shards per Python version, and `test_model_concurrency` runs its 50 examples as five tests of 10, each outside any `xdist_group` (each has its own vault). In one piece it took 87 s on Windows (median of 10 cells), a floor no shard count could beat. With the lock removed from one writer at a time (six of the seven), the old and the split test both failed in every completed run. `.test_durations` now holds medians from Windows runners.
- 2026-12-17 (same change, the user's call; amends D1 for Windows too): the PR's first five runs (4 shards, both Pythons) took 2 m 11 s to 2 m 35 s, median 2 m 23 s: a PR waits for the slowest of 8 Windows runners, and the same shard took 49 s on one and 99 s on another. So an ordinary PR runs Windows on 3.11 only (the oldest supported), in 8 shards; `main` and `release/*` PRs run both Pythons in 4. The newest tested Python moves from 3.13 to 3.15.
