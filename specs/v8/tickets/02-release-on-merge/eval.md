# 02 release-on-merge: eval

- **Claude-runs: the decision table.** One test per row of the PRD's table calls `decide` with the facts and asserts the action and the exact reason. Also: an unreachable PyPI → red before `decide` runs; a dispatch `sha` not on `main` → refused. Write the tests first and show them failing before `decide` exists.
- **Claude-runs: fact gathering.** Against a temp git repo with a bare `origin`: `tag_sha` is the tag's commit, or none when there is no tag. `pr_head` parsing is tested on a recorded `commits/{sha}/pulls` JSON response, with a list holding one merged PR and with an empty list.
- **Claude-runs: workflow syntax.** `actionlint .github/workflows/release.yml` passes. A grep confirms `id-token: write` appears only in `publish`, `contents: write` only in `tag`, and there is no `push:` trigger.
- **Claude-runs: the environment.** `gh api repos/<repo>/environments/pypi/deployment-branch-policies` lists exactly one policy, `{name: main, type: branch}`.
- **Claude-runs: a no-op run on GitHub.** After `v8/build` merges, Tests on `main` passes and Release runs: `decide` says "no new version (v0.8.0 at 42c5503…)", and no other job runs. This proves the `workflow_run` wiring without publishing.
- **Proved in 06:** a real publish and tag under `workflow_run`, the duplicate red, and the dispatch rerun.
- **Claude-runs:** full suite, ruff, mypy.

**Done when:** the checks above pass and the no-op run on `main` is pasted as evidence.
