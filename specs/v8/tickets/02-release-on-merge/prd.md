# 02 release-on-merge

**Goal:** a `release/*` merge that passes Tests on `main` is published to PyPI and tagged by CI, once, with nothing for an agent or person to push. A rerun finishes whatever is missing and never publishes twice.

## Behaviour

- **Triggers.** `release.yml` runs on:
  - `workflow_run` of the `Tests` workflow, `types: [completed]`, `branches: [main]`. The first job continues only when `github.event.workflow_run.conclusion == 'success'` and `github.event.workflow_run.event == 'push'`; otherwise every job is skipped (a skipped run is not red). The commit is `github.event.workflow_run.head_sha`.
  - `workflow_dispatch` with a required `sha` input, for recovery. The run refuses (red) unless `git merge-base --is-ancestor <sha> origin/main`. Dispatch it from `main`; the `pypi` environment refuses any other ref.
  - The `push: tags` trigger is removed.
- **`concurrency: { group: release, cancel-in-progress: false }`**, so two runs queue instead of racing.
- **`decide` job** (Ubuntu, Python 3.13, `contents: read`, `pull-requests: read`): checks out the commit with `fetch-depth: 0`, then gathers four facts and passes them to `scripts/release_check.py decide`, a pure function that 01's script gains:
  - `version`: `__version__` at the commit
  - `tag_sha`: what `refs/tags/v<version>` points at on `origin`, or none
  - `on_pypi`: from the PyPI JSON API, failing closed as in 01 (unreachable → red, "rerun")
  - `pr_head`: the head ref of the merged PR from `gh api repos/{repo}/commits/{sha}/pulls` (none for a dispatch, or when the API lists no PR)
  - `trigger`: `workflow_run` or `dispatch`

  `decide` returns one action and a one-line reason, written to the job summary and as job outputs:

  | tag_sha | on_pypi | other facts | action |
  |---|---|---|---|
  | the commit | yes | – | `none`: "v<x> already released at this commit" |
  | the commit | no | – | `error`: "tag v<x> exists but PyPI has no <x>; investigate" |
  | another commit | – | `pr_head` is `release/*` | `error`: "release PR #<n> merged but v<x> already exists at <sha>; open a new release PR" |
  | another commit | – | otherwise | `none`: "no new version (v<x> at <sha>)" |
  | none | yes | – | `tag`: "<x> is on PyPI but untagged; tagging" |
  | none | no | `pr_head` is `release/*`, or `trigger` is `dispatch` | `publish`: "releasing <x>" |
  | none | no | otherwise | `error`: "v<x> is unpublished: dispatch Release on the release merge" |

  An `error` fails the run, so it shows red on `main` and notifies.
- **`build` job** (only for `publish`): `scripts/release_check.py wheel` on the commit, then uploads `dist/`.
- **`publish` job** (only for `publish`, `needs: build`): environment `pypi`, `permissions: id-token: write`, `pypa/gh-action-pypi-publish@release/v1` with its default attestations (PyPI shows provenance). Unchanged from today.
- **`tag` job** (for `publish` after `publish` succeeds, or for `tag`): `permissions: contents: write`. Creates the lightweight tag with `gh api repos/{repo}/git/refs -f ref=refs/tags/v<x> -f sha=<commit>`. If the ref already exists at the same commit it passes; at another commit it fails.
- **Header comment** of `release.yml` is rewritten to describe this flow (the old one says a pushed tag publishes).
- **Environment (Q11).** Change the `pypi` environment's deployment policy with `gh api` to the branch `main` only and delete the `v*` tag policy, then log both calls and responses under Amendments in `plan.md`. Trusted Publishing on PyPI keys on the repo, the workflow filename `release.yml` and the environment `pypi`, none of which change, so PyPI's settings are untouched.

## Non-goals

- A PAT, a GitHub App token, or a GitHub Release object.
- An approval gate (Q4).
- Publishing from an ordinary merge on top of an unpublished version (spec-time clarification in `plan.md`).

## Edge cases

- Tests on `main` fails or is cancelled: no release; the next green push decides again.
- Publish succeeds and the tag job fails: rerun (or dispatch) → `tag`.
- Publish fails after an upload began (PyPI accepted some files): a rerun sees `on_pypi` yes → `tag`. The missing file is a manual upload, documented by 05.
- Two release merges in quick succession: queued by `concurrency`, each decided on its own commit.

## Files

**May touch:** `.github/workflows/release.yml`, `scripts/release_check.py` (add `decide` and its CLI), `tests/test_release_check.py` (add the `decide` table), `specs/v8/plan.md` (Amendments only); the `pypi` environment policy.
**Must not touch:** `.github/workflows/tests.yml` (01), anything under `erudition/`.

**Depends on:** 01 (the script and its `wheel` subcommand).
