# 02 release-on-merge: eval

- **Claude-runs: the decision table.** One test per row of the PRD's table calls `decide`'s pure core with the facts, and asserts the action and the exact reason. Also covered:
  - unreachable PyPI → red before deciding
  - a dispatch `sha` that is short, malformed, or not an ancestor of `main` → refused
  - a `workflow_run` with `pr_head` none and no tag → "unpublished" error, not publish

  Write the tests first and show them failing before `decide` exists.
- **Claude-runs: fact gathering**, against a temp git repo with a bare `origin`:
  - `tag_sha` for a lightweight tag, for an annotated tag (must be the peeled commit), and with no tag
  - `pr_head` parsed from recorded `commits/{sha}/pulls` responses: one merged PR; two PRs where only one has `merged_at` and `merge_commit_sha == sha`; an empty list
- **Claude-runs: workflow shape.**
  - `actionlint .github/workflows/release.yml` passes.
  - Grep confirms:
    - `id-token: write` appears only in `publish`
    - `contents: write` appears only in `tag`
    - there is no `push:` trigger and no workflow-level `concurrency`
    - every checkout outside `decide` uses `needs.decide.outputs.sha`
    - no `run:` line interpolates `inputs.` or `github.event.`
    - `skip-existing: true` is set
- **Claude-runs: the environment.** `gh api repos/<repo>/environments/pypi/deployment-branch-policies` lists `v*` (tag) and `main` (branch) during the build. After step (c) in `plan.md` Build it lists `main` only.
- **Claude-runs: a no-op run on GitHub.** After `v8/build` merges, Tests on `main` passes and Release runs. `decide` says "no new version (v0.8.0 at 42c5503…)" (peeled), or "v0.8.0 already released at this commit" if `main` is still `42c5503`. No other job runs. This proves the `workflow_run` wiring without publishing.
- **Proved in 06:** a real publish and tag under `workflow_run`, and the dispatch rerun.
- **Claude-runs:** full suite, ruff, mypy.

**Done when:** the checks above pass and the no-op run on `main` is pasted as evidence.
