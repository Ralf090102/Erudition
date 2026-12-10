---
version: v8
status: done
signed_off: 2026-12-10
build: orchestrated
---

# v8: release on merge and `erudition upgrade` (Erudition 0.9.0)

**Goal:** merging a `release/*` PR is the only action that publishes a version. CI builds, publishes and tags it, and no agent or person pushes a tag. Installing the pinned version on a machine is one command.

Grilled 2026-12-10 (Q1–Q14, user, work-account thread on `v8/plan`) after a council on release automation. Scope source: the council's recommendation; no backlog item covered it.

## In scope

| # | Ticket | Grill |
|---|---|---|
| 01 | pr-release-check: `scripts/release_check.py` (`pr`, `wheel`) and a required `release-check` PR job; the tag path leaves `tests.yml` | Q3, Q10 |
| 02 | release-on-merge: `release.yml` runs after Tests passes on `main`, publishes and tags idempotently, goes red on a duplicate release PR; the `pypi` environment allows `main` only | Q3, Q8, Q9, Q11 |
| 03 | windows-upgrade-spike: what an installer can do on Windows while `erudition` processes run (prototype; findings only) | Q5, Q13 |
| 04 | upgrade-command: `erudition upgrade` (`--check`, `--to`), shaped by 03's verdict; doctor and SessionStart point at it | Q5, Q12 |
| 05 | release-docs: the repo CLAUDE.md release section, README Releasing, Upgrading and Recovery | Q3 |
| 06 | smoke-run: 0.9.0 released by merging `release/0.9.0`, plus the red cases and the upgrade round trip on both machines | Q7, Q14 |

## Non-goals

- A human approval gate on the `pypi` environment (Q4). The planned extra check is a second-model reviewer on release PRs, in the backlog.
- Required checks in `strict` mode (Q9). The duplicate release PR is caught after merge instead.
- Path rules for a release PR beyond the version rule (Q10).
- Installing from a hook, or any install `upgrade` runs without being invoked (Q3, Q5). `upgrade` never writes the pin.
- `upgrade` from a work account: it joins `PERSONAL_ONLY` (Q12).
- A GitHub Release object, a changelog, hash-pinned installs, a `bootstrap --project` template (Q3; backlog).
- A PAT or any stored token: publishing stays Trusted Publishing, and the tag is created with the run's `GITHUB_TOKEN`.
- The `test_stress` flake: it has not recurred since v7/03 (Q6; checked over the last 40 Tests runs).
- No v8 spec, fixture or doc names the maintainer's vault, its notes or its machines' private paths. The repo is public.

## Decisions

- Q1: the goal above.
- Q2: v8 is planned now on `v8/plan`; its `specs/` merge to `main` only after v7 closes (v7/08 needs the personal account and the Windows machine). Signing off before v7 closed lost: the gate reads the latest plan, so a `planning` v8 would block v7's fixes.
- Q3: five tickets plus the smoke run. Out: self-install from a hook, `bootstrap --project`, hash-pinned installs, GitHub Releases with a changelog.
- Q4: no human gate before publish (user: the 2026-12-08 decision that the required checks replace a merge word stands; a Codex-account reviewer is the planned addition). A required reviewer on the `pypi` environment lost.
- Q5: `erudition upgrade` ships in v8, preceded by a Windows spike. If the spike finds no safe install sequence while `erudition` processes run, `upgrade` on Windows lists those processes and prints the exact command instead of installing. Backlogging the command lost: the CI half alone leaves the install step as prose.
- Q6: no backlog item joins v8.
- Q7: the outside proof is PyPI and GitHub: 0.9.0 on PyPI with provenance, `v0.9.0` on the release merge commit created by the Release run, and real PRs showing the check red.
- Q8: `release.yml` runs on `workflow_run` after Tests completes successfully on a push to `main`, and checks out that run's `head_sha`. Running on push in parallel with Tests lost: `strict` is off, so the merge result is untested until Tests on `main` passes. Unknown until 06: Trusted Publishing from a `workflow_run`-triggered workflow (believed supported; only reusable workflows are not).
- Q9: `strict` stays off. The Release run finds the merged PR's head branch through the commits/pulls API; a `release/*` merge whose tag already exists on another commit fails red with the PR number. Turning on `strict` lost: every PR would need updating before merge.
- Q10: a PR that changes `__version__` must come from `release/*`, and a `release/*` PR must change it. Anything else may ride along.
- Q11: the build makes the repo settings changes with `gh api` and logs each one in this plan's Amendments: `release-check` joins the required checks (01); the `pypi` environment's deployment policy becomes branch `main` only, with the `v*` tag rule removed (02).
- Q12: `upgrade` reads the pin, installs it from PyPI (replacing a source install, and saying so), restores the previous install on failure, then runs `doctor` and `doctor --scope <account>` from the new binary; `--check` prints the plan. It refuses with one line when there is no pin, no `uv`, the version isn't on PyPI, or the account isn't personal. Doctor's and SessionStart's mismatch fix text becomes `erudition upgrade`. 0.8.0 lacks the command, so the first move to 0.9.0 is the manual `uv` line, which the README keeps.
- Q13: the spike runs on the Windows machine with an MCP server running and writes `specs/v8/spike.md`, which is 04's input. Rename-aside installing works → `upgrade` installs on Windows; otherwise it lists processes and installs only when none run.
- Q14: v8 ships as 0.9.0 through `release/0.9.0`, which is the smoke run. `v8/build` carries no version bump. At close, the vault's tagging gotchas and "Claude pushes tags" decisions are replaced, and a Codex release-PR reviewer joins the backlog.
- Spec-time choices the user accepted with the coverage table: an unreachable PyPI fails `release-check` closed (only on PRs that change the version; other PRs make no network call); `upgrade --to <ver>` installs an explicit version for rollback; a doctor failure after a good install keeps the install and exits 1.
- Spec-time clarification: a `release/<x>` branch must set `__version__` to exactly `<x>`. It catches a wrong number before merge and costs nothing.
- Spec-time clarification: a Release run publishes only for a merge whose PR head is `release/*`, or for a `workflow_dispatch`. A later ordinary merge on top of an unpublished version goes red ("v<x> is unpublished: dispatch Release on the release merge") instead of publishing from a commit the release PR didn't produce.

## Build

Sequential (user, sign-off 2026-12-10): 04 waits on the Windows spike, so 02 and 04 would not be ready together; 03 runs on the Windows machine alongside.
- Branches: `v8/build` from `main` once `v8/plan` is merged. One PR, `v8/build` → `main`, with no version bump (01's check would reject it). Then `release/0.9.0` (ticket 06).
- Tests: from a work account they run as `env -u CLAUDE_CONFIG_DIR uv run pytest -q` (repo CLAUDE.md).
- Personal account: 04's real-vault `--check`, 06's pin and installs.
- The Windows machine: 03, and 06's Windows half.
- The settings changes (Q11) are logged under Amendments with the `gh api` call and its response.
- **Rollout order** (spec critic). At every step the repo can still publish, and no open PR is blocked by a check it can't run:
  - (a) During the build, add the `main` branch policy to the `pypi` environment alongside the `v*` tag policy (02).
  - (b) Merge `v8/build`, and confirm 02's no-op Release run on `main`. From here a tag push no longer publishes (its trigger is gone), and no release is cut until (c) is done.
  - (c) Delete the `v*` tag policy (02), and make `release-check` a required check (01). PRs opened before (b) must merge `main` first to get the job.
  - (d) Cut `release/0.9.0` (06).

## Spec critic

**Ran 2026-12-10** (one fresh-context critic, Opus 5.5, read-only). It raised 25 items, and all are fixed in the tickets. Changes beyond wording:
- 02 peels annotated tags: `v0.8.0` is a tag object.
- A `tag` action only runs for a release merge or a dispatch, never on an ordinary merge.
- `gh api` calls use `repos/${{ github.repository }}` with `GH_TOKEN`.
- The tag job's `if` survives a skipped `publish`.
- Every job checks out `decide`'s `sha`.
- `pr_head` is the one merged PR whose `merge_commit_sha` is the commit.
- `skip-existing: true` replaces the manual upload of a partial release.
- `concurrency` moved from the workflow to the publish and tag jobs, because a group keeps one pending run and ordinary merges could cancel a queued release.
- Untrusted refs and the dispatch SHA go through `env:`, and the SHA is validated in the script.
- The rollout order above replaces "change the settings during the build", which would have broken publishing or blocked open PRs.
- 01's `wheel` installs `build`, handles the Windows venv layout, and is tested in its CI job, not the pytest matrix.
- 03 runs from a plain terminal, records the trampoline's process tree and the receipts for a source install.
- 04 rolls back from a copy of the tool dir on every OS, and runs doctor from `uv tool dir --bin`, not `PATH`. It excludes its own parent chain when counting processes, and refuses when the install isn't a uv tool install. It defines the detached-child output, and puts timeouts on every subprocess (R1). The doctor goldens don't change.
- 04's real `--check` eval expects 0.8.0 from a source install of `v8/build`.
- 05's checks compare against placeholder patterns, allow "never push a tag", and use an allowlist instead of a private name list.
- 06 drops the real duplicate-PR step, because 01's rule 4 makes it impossible outside a fork; 02's table tests cover it. 06 also gives the recovery for a refused OIDC token (dispatch on the merge), and reads the base version from `main`. On Windows it closes sessions before the manual line.
- User-checks that a Claude session on the Windows machine can run and paste became Claude-runs.

## Amendments

- 2026-12-10 (user, at sign-off; changes Q2): v7's only open ticket is its Windows smoke run, so v8 does not wait for v7 to close. The specs are signed off and `status: building` on `v8/plan`, and `v8/build` branches from it. Q2's reason, a `planning` v8 blocking v7 fixes, no longer applies once v8 is `building`. The `v8/build` PR still merges after v7/08 so that 0.9.0 is cut on a closed v7.
- 2026-12-10 (user, small change to sign-off): build is orchestrated ("utilize agent orchestration"). The coordinator is the Mac work-account thread. 01 and 03 run in parallel, 01 in a worktree builder here and 03 as a delegate on the Windows machine. 02 follows 01 and 04 follows 03 without waiting for the whole wave, because neither depends on the other's ticket. Each coded ticket gets a fresh critic. The Build line above saying "Sequential" is superseded.
- 2026-12-10 (clarifications from the 03 spike, applied to 04's PRD and eval before its build):
  - Windows is Check and print, and the printed command is the raw `uv tool install --force` line, because `erudition upgrade` holds the shim itself.
  - When no other erudition runs, the Windows install happens in a detached base-interpreter child.
  - The install check reads the receipt and the dist-info, not `--version`; `erudition --version` is added, since 0.8.0 has none and the argument starts the MCP server.
  - A stale receipt yields to `direct_url.json`.
  - `.prev` moves outside the tools folder.
  - The Windows hint and doctor fix keep the raw `uv` line.
- 2026-12-10 (rollout step a, Q11): `gh api -X POST repos/Ralf090102/Erudition/environments/pypi/deployment-branch-policies -f name=main -f type=branch` → `{"id":70298968,"name":"main","type":"branch"}`. The policies are now `main` (branch) and `v*` (tag). `v*` goes at step (c).
- 2026-12-10 (04 critic round 2): the Windows in-use probe (opening `.prev/Scripts/python.exe` for writing) is unverified on Windows; 06 step 6 adds a check that it reports "in use" for a launcher a session holds. Critics that copy a worktree with `cp -R` must rebuild the copy's venv (`rm -rf .venv && uv sync`); otherwise its pytest imports the original's `erudition` and mutations look harmless. Script-path tests (01, 02) were unaffected.
- 2026-12-10 (for 05, from the 04 critics): Recovery must cover "tool folder missing, `erudition-mcp.prev` beside the tools folder" after a hard-killed upgrade (rename it back, or `uv tool install --force erudition-mcp==<x>`), since the shim has nothing to run then. On Windows, after "finishing in the background", wait for the log result before starting erudition.
- 2026-12-10 (coordinator, 05): the Windows background message changed in code, test and README. Old: "open a new terminal and run erudition doctor". New: "start no erudition or Claude session for a minute, then run erudition upgrade --check for the result". The old text invited starting erudition while the child installs, which makes the install give up or fail. Small change to 04; its PRD line is updated.
- 2026-12-10 (coordinator, ordering): the `v8/build` PR merges without waiting for v7/08. The user called v7/08 (the Windows smoke run) no obstacle, and a bug it finds ships as 0.9.x. This replaces the earlier sign-off amendment's "merges after v7/08".
- 2026-12-10 (bug sweep of the `v8/build` PR, `/code-review high`; fixes on `v8/bug-sweep`):
  - 02: a dispatch publishes only a release merge: the commit's merged PR is `release/*` (the pulls are now fetched on dispatch too), or it changes `__version__` against its first parent. Otherwise `error`: "dispatch sha <short> is not a release merge (it doesn't change __version__); dispatch on the release merge".
  - 02: with no tag and no release, when an earlier commit on main's first-parent line last changed `__version__`, `decide` returns `none`: "v<x> is released from <short> (its own Release run publishes it; dispatch there if that run failed)". "unpublished" and "untagged" remain for when no such commit is found. First-parent, so a merge-commit release resolves to the merge, not the branch commit.
  - 02: the concurrency groups are per version and job (`release-publish-<x>`, `release-tag-<x>`), so one run's pending `tag` can't cancel another run's pending `publish`.
  - 01: `wheel` clears folders in `dist/` and reports an OS error or an empty import as a `release-check:` line.
  - 04: off the pin (`--to <x>`, `<x>` ≥ 0.8.0), the doctors run with `--json` and their lines are rebuilt from the records; a run whose only failing check is `version` ends with "⚠️ upgrade: <x> installed; the vault pins <pin>, so doctor's version check fails until the pin changes" and exits 0. "matches the pin" is said only when the target is the pin. The POSIX upgrade hint and doctor fix name the uv line for non-uv installs.
  - 02 (critic follow-up): a dispatch on a commit inside a merged PR that isn't its merge (an earlier commit of a rebase merge) is refused: "dispatch sha <short> is inside PR #<n>, not its merge; dispatch on <merge short>", checked before the `__version__` fallback. That fallback fails closed: a git failure, or a shallow clone's boundary commit, is a refusal, and only a real root commit counts as a change.
- 2026-12-10 (rollout b, c): #71 merged (`d244e3d`); its Release run decided "none" (run 48484981326). `gh api -X DELETE …/environments/pypi/deployment-branch-policies/70004335` removed the `v*` tag policy (policies now: `main` branch only), and `release-check` was added to `main`'s required checks (12 contexts).
- 2026-12-10 (06): PyPI accepted the `workflow_run` OIDC token, so step 3.5's fallback was not needed. Step 5.4 changes with the bug sweep: `--to 0.8.0` off a 0.9.0 pin now ends with the ⚠️ version-pin line and exits 0 (another failing doctor check still exits 1).
- 2026-12-10 (bug fix outside v8's tickets, triaged as a small change to shipped behaviour; branch `fix/worktree-repo-identity`): a path in a linked git worktree (T3 Code's `~/.t3/worktrees/<repo>/<id>`, `git worktree add` anywhere, a repo's own `.worktrees/`) now counts as its main checkout, read from the worktree's `.git` file and `commondir` (`erudition/worktree.py`). Applied in the scoped SessionStart brief (was `repo <worktree folder> → [[<scope top project>]]`), the digest's session-to-project mapping (personal `project_for` and scoped `shared_repo_project`; worktree sessions were dropped as "not allowlisted"), the git-guard's `can_write` (a work account could commit in a worktree of a repo it can't write), and the ticket gate (edits in a worktree outside `projects_root` weren't gated; now gated under the repo's name by the worktree's own plans). A worktree counts as its main checkout only when that checkout is under `projects_root` (also when the root is reached through a symlink, since git records resolved paths); otherwise it is judged by its own folder as before. The brief's next ticket comes from the worktree's own board. Code review (`/code-review high`, PR #74) found the symlink and outside-checkout regressions in the first cut. Known gap: a worktree removed before the digest runs can't be traced back, so its session is still dropped. Not changed: `auto:git` lines still read the main checkout's `HEAD` branch, so commits on a worktree's branch count once merged into it.
- 2026-12-10 (close): the user closed v8 after steps 1–4 and the Mac install. The vault pin and the personal-account checks of steps 5 and 6 need the personal account, so they moved to `specs/backlog.md` "Left from v8 at close".

## Post-release
- 2026-12-10 (polish, from the bug sweep's open item): after an earlier release merge (`released_from`) left the version untagged, an ordinary merge's Release run says `none` only while that merge is pending, else goes red: "… and its release merge <short> has no run pending: dispatch Release on <short>". Pending: its push Tests run is unfinished or passed under 10 minutes ago (GitHub creates the Release run after that), or its own Release run is unfinished. A `workflow_run` run's `head_sha` is main's tip at its start (seen on the 0.9.1 run), so Release runs are titled `run-name: Release <sha>` and matched by title. `decide` takes `--runs` (main's `actions/runs`, fetched tolerantly), `--run-id` and `--now`, and reads the runs only on that path. The decide job gains `actions: read`. A fresh `/code-review high` of the first cut (any unfinished Release run counted as pending) found two overlapping ordinary runs could hide each other, and a false red in the gap before the Release run exists; the second review found a finished own run ended it during a Tests rerun, so Tests is always checked first.
- 2026-12-10 (polish, fix to the line above, found on the first live run `48507451250`): a workflow with a `run-name` reports that title as the run's `name` too, so Release runs were named `Release <sha>` and `release_pending` never matched one; an own Release run outlasting the 10-minute grace would have read as over. Runs are now told apart by workflow file (`path`), and the tests' run fixture takes the live API's shape.
