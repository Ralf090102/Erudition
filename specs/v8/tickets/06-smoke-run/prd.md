# 06 smoke-run

**Goal:** prove v8 on the real repo, PyPI and both machines:
- 0.9.0 is released by merging `release/0.9.0`
- the red cases are red on real PRs
- `erudition upgrade` installs on both machines

## Preconditions

- Steps (a)–(c) of `plan.md` Build are done:
  - `v8/build` is merged
  - 02's no-op Release run on `main` is green
  - `release-check` is required
  - the `pypi` environment allows `main` only
- Read `B`, the current version, from `erudition/__init__.py` on `main`. It is 0.8.0 unless a hotfix shipped meanwhile, in which case every "0.9.0" below still holds and "0.8.0" means `B`.

## Steps

1. **An ordinary PR that bumps the version.** On `smoke/version-bump`, set `__version__` to 0.9.0 and open a draft PR. `release-check` is red with rule 2. Close the PR and delete the branch.
2. **A release branch with no bump.** Open a draft PR from `release/0.9.0` with only a README status edit. `release-check` is red with rule 3. Keep the PR open for step 3.
3. **The release.**
   1. Before the merge, `git ls-remote --tags origin 'v0.9.0*'` prints nothing.
   2. On `release/0.9.0`, set `__version__ = "0.9.0"`. `release-check` goes green with "new release B → 0.9.0".
   3. Merge and wait for Tests, then Release, on the merge commit `M`. Expect:
      - `decide` says "releasing 0.9.0"
      - `build`, `publish` and `tag` are green
      - `pypi.org/pypi/erudition-mcp/0.9.0/json` lists a wheel and an sdist
      - the PyPI provenance endpoint for the wheel answers 200
      - `git ls-remote --tags origin v0.9.0` prints `M`
      - the tag job's log shows the `git/refs` call creating it
   4. Paste the run URL.
   5. **If PyPI rejects the `workflow_run` OIDC token** (the open unknown from Q8), nothing was published.
      1. Record the error under Amendments.
      2. Merge a fix to 02 through an ordinary PR. Its own Release run goes red with "unpublished", as designed.
      3. Dispatch Release with `sha=M`.
      4. Note that a dispatch is a different OIDC trigger, so if only `workflow_run` is refused, the dispatch is the path that works. Record that in Amendments and in 05's docs.
4. **The rerun.** Dispatch Release with `sha=M`. `decide` says "v0.9.0 already released at this commit", and no other job runs.
5. **The Mac** (personal account):
   1. Pin `erudition_version = "0.9.0"` in the vault manifest.
   2. Run `uv tool install --force erudition-mcp==0.9.0`, the documented first move.
   3. Run `erudition upgrade`. It prints "matches the pin".
   4. Run `erudition upgrade --to 0.8.0`. It installs 0.8.0; the doctors fail only on the version, so it ends with "⚠️ upgrade: 0.8.0 installed; the vault pins 0.9.0, so doctor's version check fails until the pin changes" and exits 0 with the install kept (bug-sweep amendment).
   5. Run `uv tool install --force erudition-mcp==0.9.0` to go back.
   6. `erudition doctor` and `doctor --scope <work account>` pass.
6. **The Windows machine,** under 03's verdict. Run every install command from a plain terminal.
   1. With a Claude session open, run `erudition upgrade --to 0.8.0` from the plain terminal. It either installs (Install) or refuses with the session's PIDs and the command (Check and print).
   2. Close every Claude session.
   3. If 0.8.0 is installed, run `uv tool install --force erudition-mcp==0.9.0`. Otherwise run `erudition upgrade`.
   4. Run both doctors; they pass.
   5. The in-use probe: with a Claude session open and a leftover `erudition-mcp.prev` that the session's server runs from (after an E2-style rename), `erudition upgrade --check` prints `leftover … (in use: will refuse)` and exits 1. With the session closed it prints `(will be removed)`.

The duplicate-release red (Q9) is proved by 02's table tests only. A real duplicate needs a second branch named exactly `release/0.9.0`, which 01's rule 4 rightly forbids anywhere but a fork.

## Files

**May touch:** `specs/` (board evidence, Amendments); `__version__` and the README status line on `release/0.9.0` only.
**Must not touch:** any other code.

**Depends on:** 05, and steps (a)–(c) of `plan.md` Build.
