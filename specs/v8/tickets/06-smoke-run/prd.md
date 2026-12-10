# 06 smoke-run

**Goal:** prove v8 on the real repo, PyPI and both machines: 0.9.0 is released by merging `release/0.9.0`, the red cases are red on real PRs, and `erudition upgrade` installs on both machines.

## Preconditions

- The `v8/build` PR is merged, and 02's no-op Release run on `main` is green.
- `release-check` is a required check (01), and the `pypi` environment allows `main` only (02).

## Steps

1. **An ordinary PR that bumps the version.** On `smoke/version-bump`, set `__version__` to 0.9.0 and open a draft PR. `release-check` is red with rule 2. Close the PR and delete the branch.
2. **A release branch with no bump.** Open a draft PR from `release/0.9.0` with only a README status edit. `release-check` is red with rule 3. Keep the branch for step 3.
3. **The release.**
   1. On `release/0.9.0`, set `__version__ = "0.9.0"` and update the README status line. `release-check` goes green with "new release 0.8.0 → 0.9.0".
   2. Before merging, open a second PR from `release/0.9.0-dup` with the same bump, plus one line under Amendments in `specs/v8/plan.md` ("duplicate release PR for the smoke run"). It changes no README line, so it can't conflict. Its check is green against today's base.
   3. Merge `release/0.9.0` and wait for Tests, then Release, on its merge commit `M`.
   4. Expect:
      - `decide` says "releasing 0.9.0"
      - publish succeeds
      - `pypi.org/pypi/erudition-mcp/0.9.0/json` lists a wheel and an sdist
      - the PyPI provenance endpoint for the wheel answers 200
      - `git ls-remote --tags origin v0.9.0` prints `M`
   5. Paste the run URL. If PyPI rejects the `workflow_run` OIDC token (the open unknown from Q8), stop. Nothing was published, so record the error under Amendments and fix 02 before going on.
4. **The duplicate.** Merge the `release/0.9.0-dup` PR. Release on its merge goes red: "release PR #<n> merged but v0.9.0 already exists at `M`". PyPI still has only 0.9.0's files.
5. **The rerun.** Dispatch Release with `sha=M`. `decide` says "v0.9.0 already released at this commit", and no other job runs.
6. **The Mac** (personal account):
   1. Pin `erudition_version = "0.9.0"` in the vault manifest.
   2. Run `uv tool install --force erudition-mcp==0.9.0`. This is the documented first move.
   3. `erudition upgrade` prints "matches the pin".
   4. `erudition upgrade --to 0.8.0` installs 0.8.0. Both doctors run and fail on the version, so it exits 1 with the install kept.
   5. Run the manual line back to 0.9.0.
   6. `erudition doctor` and `doctor --scope <work account>` pass.
7. **The Windows machine:** repeat step 6's installs under 03's verdict.
   1. With Claude sessions open, `erudition upgrade --to 0.8.0` either installs (Install) or refuses with the PIDs and the command (Check and print).
   2. Return to 0.9.0.
   3. Both doctors pass.

## Files

**May touch:** `specs/` (board evidence, Amendments); `__version__` and the README status line on `release/0.9.0` only.
**Must not touch:** any other code.

**Depends on:** 05, and the settings from 01 and 02.
