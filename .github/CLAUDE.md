# Rules for `.github/`

Which red job may be rerun, and how a version goes out: the root's `CLAUDE.md`.

## What a run tests

- The same files are never tested twice. The job `look` of `Tests` and of `Speed` asks `scripts/what_to_test.py` what is left: for a PR everything, or `texts`; for a push to `main` also `nothing` or `the rest`, when the merged PR's last run was green for these very files. What can't be read runs everything.
- `Moments` plays daily the interrupted operations that a PR leaves out.
- Texts are `specs/**/*.md`, the `.md` files at the root and each folder's `CLAUDE.md`.
- The parts on Linux with Python 3.11 install what `uv.lock` names, so they test an update of it; every other job takes the newest that `pyproject.toml` allows.
- `Daily Mac` runs the whole suite on macOS: on each release's tag, each day that `main` changed, and by hand (`gh workflow run daily-mac.yml`), for a branch on a commit that is no PR's head, since the jobs it leaves out would stand there as skipped checks. Its last job tells of a red run on `main` or a tag in a public issue here (`scripts/mac_report.py`): names of tests, the version and a link, nothing else.

## A new or changed job

- In `Tests` it goes by `look`'s answer, joins `ENDS` in `scripts/what_to_test.py` when the summary needs it, and `EVENTS` and `JOBS` in `tests/test_release_workflow.py`. An `if` says whether it is for the Macs, since `Daily Mac` calls `tests.yml` with `only-macos`.
- One that `main` requires is never skipped by an `if`: it reports always and leaves its steps out. New or renamed, it also changes `REQUIRED_CHECKS` in `scripts/dependency_check.py`.
- `tests/test_release_workflow.py` lists each job's rights: add a new one's. A job whose token can write holds `main`'s copy only (`ref: main`). No `${{ }}` stands inside a `run:` but a matrix value or `env.SHARDS`.
- Pin an action to a full commit, with the version in a comment.

## Dependencies

- `scripts/dependency_check.py` holds the rules for Dependabot's PRs; `dependencies.yml` runs it daily from `main`. What it can't read or look up counts as a no.
- A dev package whose releases name no publisher on PyPI goes into the group `no-publisher` in `dependabot.yml`.
