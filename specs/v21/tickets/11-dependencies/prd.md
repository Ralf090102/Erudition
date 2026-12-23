# 11 dependencies

Small dependency updates merge by themselves once the checks are green (the user's decision of 2026-12-21).

## Behaviour

1. `.github/dependabot.yml`: `uv` and `github-actions`, weekly, versions at least 7 days old, small updates grouped into one PR per ecosystem, at most 5 open.
2. `.github/workflows/dependencies.yml`, on Dependabot's PRs only, with the least rights each job needs: `scripts/dependency_check.py` reads the change of `uv.lock` and of the workflows' `uses:` lines and says, for each changed package, whether
   - it is a patch or minor update (for 0.x a patch only), and
   - PyPI names a publisher for the new version, and the same repository published the version before it.
   All yes, and the PR and each of its commits are Dependabot's: auto-merge is turned on for that head commit (`--match-head-commit`, a merge commit), and the required checks decide. Each new commit turns it off first and is judged again. Any no: a comment says which and why, and the PR waits for a person.
3. The workflow runs from `main`'s copy and never runs code of the PR with a token that can write.
4. Actions are pinned to a commit with the version in a comment, `pypa/gh-action-pypi-publish` first of all. An action's update merges by itself only for GitHub's own (`actions/*`); any other waits.
5. **The checks test the update.** The test jobs install from `pyproject.toml`'s ranges, not from `uv.lock`. One new job, on Linux with the oldest Python, runs the suite from the lock (`uv sync --locked`), and `Tests summary` needs it.
   - `# platform:` a merge made with the workflow's own token starts no run on `main`; the next merge's run covers it. No other token is made for this.
6. A merged update releases nothing: `release-check` and the Release run treat it as any PR.
7. The check's words are in the README's development section (12).

## Non-goals

Other repos; major updates; removing the version ranges in `pyproject.toml`.

## Files

**May touch:** `.github/dependabot.yml` (new), `.github/workflows/*.yml` (the pins of actions, the new file), `scripts/dependency_check.py` (new), `tests/test_dependency_check.py` (new), `tests/test_release_workflow.py`.
**Must not touch:** `erudition/`, the names of the workflows `Tests` and `Release` and of the required checks.

## Depends on

06.
