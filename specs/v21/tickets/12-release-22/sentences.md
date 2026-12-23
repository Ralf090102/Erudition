# Sentences the tickets hand to this release

Each builder returns what README, DESIGN and CLAUDE.md need; the release ticket edits them in.

## 11 dependencies

**README** (development)

- Dependabot opens PRs for `uv.lock` and for the actions once a week, with versions at least 7 days old. The Dependencies workflow looks at them once a day, and by hand with `gh workflow run dependencies.yml`. It merges an update of `uv.lock` when each changed package is a patch or minor update (for 0.x a patch only), PyPI names the same publishing repository for the new version and the one before it, the new version is at least 7 days old and not withdrawn, every commit is Dependabot's own, and the required checks are green on that very commit. Anything else gets one comment with the reasons and waits for a person.
- A run merges one PR at most, because the next one's checks ran on the lock before it. That PR merges after Dependabot has rebased it; its `rebase` command asks for that.
- An update of an action always waits, since GitHub lets no workflow's own token change a workflow. The comment says whether the new pin is the commit its tag names, and whether the action is GitHub's own.
- A merged update releases nothing, and starts no run on `main`: the next merge's run covers it.
- GitHub turns the daily run off after 60 days without activity in the repository. The workflow's page under Actions then says so; "Enable workflow" or `gh workflow enable dependencies.yml` turns it on again.

**CLAUDE.md**

- Dependencies: `scripts/dependency_check.py` holds the rules for Dependabot's PRs, and `.github/workflows/dependencies.yml` runs it daily from `main`. What it can't read or look up counts as a no.
- A workflow job whose token can write holds `main`'s copy only (`ref: main`), and no `${{ }}` stands inside a `run:` except a matrix value or `env.SHARDS`. `tests/test_release_workflow.py` lists each job's rights; a new job is added there.
- Actions are pinned to a full commit with the version in a comment.
- A new or renamed required check also changes `REQUIRED_CHECKS` in `scripts/dependency_check.py`.
- A dev package whose releases name no publisher on PyPI goes into the `no-publisher` group in `.github/dependabot.yml`.

**The coordinator's steps on GitHub, at 11's merge:** look that merge commits are allowed, that `main` asks for no review and not for "up to date before merging". Nothing else is needed.
