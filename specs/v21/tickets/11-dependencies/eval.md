# 11 dependencies: eval

## Checks

1. **Claude-runs.** `dependency_check.py` on recorded lock changes: a patch with a publisher; the same without one; one whose repository changed; a minor of a 0.x; a major; a new package that came in with another; a removed one; an action by GitHub and one by someone else.
2. **Claude-runs.** The workflow files parse; each job's rights are listed in a test; no job that can write checks out the PR's head.
3. **Claude-runs, live.** Dependabot's first PRs: one goes through by itself on green or, when none qualifies, the comment names the reason; main's Tests are green after it and Release says it isn't a release.

## Done when

1 to 3 pass. If Dependabot opens nothing within two days, 3 is run on a PR made by hand with a stand-in author check and noted as such.
