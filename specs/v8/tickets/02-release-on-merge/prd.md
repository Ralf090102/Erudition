# 02 release-on-merge

**Goal:** a `release/*` merge that passes Tests on `main` is published to PyPI and tagged by CI, once, with nothing for an agent or person to push. A rerun finishes whatever is missing and never publishes twice.

## Behaviour

- **Triggers.** `release.yml` runs on:
  - `workflow_run` of the workflow named `Tests` (the `name:` in `tests.yml`; renaming it silently breaks this trigger), `types: [completed]`, `branches: [main]`. `decide` continues only when `github.event.workflow_run.conclusion == 'success'` and `github.event.workflow_run.event == 'push'`. Otherwise every job is skipped, and a skipped run is not red. The commit is `github.event.workflow_run.head_sha`.
  - `workflow_dispatch` with a required `sha` input, for recovery. Dispatch it from `main`, because the `pypi` environment refuses any other ref.
  - The `push: tags` trigger is removed.
- **Untrusted values go through `env:`, never inline `${{ }}` in `run:`**. That covers `inputs.sha` and anything from the event payload. Every job that calls `gh` sets `GH_TOKEN: ${{ github.token }}` and addresses the repo as `repos/${{ github.repository }}/…`. `gh`'s `{repo}` placeholder is the bare name and would 404.
- **`decide` job** (Ubuntu, Python 3.13, `contents: read`, `pull-requests: read`):
  - Checks out the commit with `fetch-depth: 0` and runs `scripts/release_check.py decide`.
  - The script gathers its facts itself, so each one can be unit-tested:
    - `sha`: the `workflow_run` head SHA, or the dispatch input. The input must match `^[0-9a-f]{40}$` and satisfy `git merge-base --is-ancestor <sha> origin/main`, else `error`: "dispatch sha <s> is not a full commit on main".
    - `version`: `__version__` at the commit.
    - `tag_sha`: the commit `v<version>` points at, peeled. Use `git ls-remote origin refs/tags/v<x> refs/tags/v<x>^{}`, taking the `^{}` line when present and the plain line otherwise. Release tags since 0.5 are annotated (`v0.8.0` is tag object `cb7b0dd` → commit `42c5503`).
    - `on_pypi`: from the PyPI JSON API, failing closed as in 01 (unreachable → red, "rerun").
    - `pr_head`: from `gh api repos/${{ github.repository }}/commits/<sha>/pulls`, the head ref of the one PR with `merged_at` set, `base.ref == "main"` and `merge_commit_sha == sha`. It is none when no PR matches, and for a dispatch.
    - `trigger`: `workflow_run` or `dispatch`.
  - `release` below means `pr_head` starts with `release/`, or `trigger` is `dispatch`.
  - `decide` writes `action`, `sha`, `version` and a one-line `reason` to the job outputs and the job summary:

  | tag_sha | on_pypi | release | action and reason |
  |---|---|---|---|
  | the commit | yes | – | `none`: "v<x> already released at this commit" |
  | the commit | no | – | `error`: "tag v<x> exists but PyPI has no <x>; investigate" |
  | another commit | – | yes, and `trigger` is `workflow_run` | `error`: "release PR #<n> merged but v<x> already exists at <sha>; open a new release PR" |
  | another commit | – | otherwise | `none`: "no new version (v<x> at <sha>)" |
  | none | – | yes | `publish`: "releasing <x>" (also when PyPI already has some or all files: `skip-existing` uploads only what's missing, then the tag job runs) |
  | none | no | no | `error`: "v<x> is unpublished: dispatch Release on the release merge" |
  | none | yes | no | `error`: "<x> is on PyPI but untagged: dispatch Release on the release merge" |

  An `error` fails the run, so it shows red on `main` and notifies. An ordinary merge never publishes or tags: a missing tag is never put on a commit the release PR didn't produce.
- **`build` job** (`needs: decide`, only when `action == 'publish'`): checks out `ref: ${{ needs.decide.outputs.sha }}`, runs `pip install build`, then `scripts/release_check.py wheel`, and uploads `dist/`.
- **`publish` job** (`needs: [decide, build]`, only for `publish`):
  - Uses environment `pypi`, `permissions: id-token: write`.
  - Runs `pypa/gh-action-pypi-publish@release/v1` with `skip-existing: true` and the default attestations (PyPI shows provenance).
  - `concurrency: { group: release-publish, cancel-in-progress: false }`. No workflow-level concurrency: a group keeps one pending run, so with workflow-level concurrency a burst of ordinary merges could cancel a queued release merge.
- **`tag` job**:
  - `needs: [decide, publish]`, with `if: ${{ !cancelled() && needs.decide.outputs.action == 'publish' && needs.publish.result == 'success' }}`.
  - Uses `permissions: contents: write` and the same `concurrency` group as `publish`.
  - Creates the lightweight tag with `gh api repos/${{ github.repository }}/git/refs -f ref=refs/tags/v<x> -f sha=<sha>`. If the ref already exists at the same commit it passes; at another commit it fails.
- **Header comment** of `release.yml` is rewritten to describe this flow (the old one says a pushed tag publishes).
- **Environment (Q11):** add the `main` branch policy to the `pypi` environment alongside the existing `v*` tag policy, during the build, with `gh api`. Deleting `v*` happens at the step in `plan.md` Build, after `v8/build` merges. Log each call and response under Amendments. Trusted Publishing on PyPI keys on the repo, the workflow filename `release.yml` and the environment `pypi`, none of which change, so PyPI's settings are untouched.

## Non-goals

- A PAT, a GitHub App token, or a GitHub Release object.
- An approval gate (Q4).
- Publishing or tagging from an ordinary merge (spec-time clarification in `plan.md`).

## Edge cases

- **Tests on the release merge fails or is cancelled:** no Release. The next green push goes red with "unpublished". Rerun Tests on the merge, or dispatch Release on it.
- **A non-required Tests job blocks a release:** the trigger needs the whole Tests run to conclude `success`. That includes `compat`, which fetches 0.7.3 over the network and is not one of the required contexts, so a flake there blocks a release that branch protection allowed. Recovery is to rerun Tests on the merge.
- **Publish succeeds and tag fails:** rerun the run, or dispatch on the merge. That gives `publish`, which skips the existing files, then tags.
- **Partial upload:** the same rerun uploads the missing file.
- **PyPI's JSON lags a fresh upload by minutes:** an immediate rerun may see 404, which is harmless with `skip-existing`.

## Files

**May touch:** `.github/workflows/release.yml`, `scripts/release_check.py` (add `decide`), `tests/test_release_check.py` (add the `decide` table and fact gathering), `specs/v8/plan.md` (Amendments only); the `pypi` environment policy (add `main` only).
**Must not touch:** `.github/workflows/tests.yml` (01), anything under `erudition/`.

**Depends on:** 01 (the script, its `wheel` subcommand and its PyPI lookup).
