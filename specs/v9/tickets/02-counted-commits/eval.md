# 02 counted-commits: eval

All Claude-runs, on real temp git repos (no mocked git), through `git_lines` and `digest_git` with a temp vault. PR #79's tests are the starting set. Each test below except the rerun test fails on `main`'s `gitsource` first.

- A commit on a worktree branch (`git worktree add -b`) counts; a commit on the main checkout's detached `HEAD` counts, also with files named `HEAD` and `head` in the repo; a commit on a detached linked worktree (`git worktree add --detach`) counts.
- A branch with 2 counted commits is deleted (its worktree removed first); the next run's line still says 2 with the same latest subject; a new commit on `main` makes it 3.
- A cherry-picked copy of a commit counted yesterday adds nothing today, with a window covering both days and with a window covering only today.
- Two distinct commits with the same author second and subject count as 2.
- A commit with a multi-line body (including a line `* x`) is parsed and counted once.
- A GitHub squash commit (committer `GitHub <noreply@github.com>`, title `x (#9)`, body `* a\n* b`) pulled into `main` after `a` and `b` were counted adds nothing; the same squash with no matching subjects counts 1 (cloud-made PR). Plus any rule 01 adds, with its own pair of cases.
- Two folders mapped to one project: one line, count = both folders' commits.
- An existing Daily line `5 commits` with a 3-commit draft: the line stays 5 and the report counts 1 kept, 0 duplicate. An old-format line from before v9 with no day files: same rule.
- The patch-id call failing (a `git` wrapper first on `PATH` that fails `patch-id`): the repo is skipped with `patch-id failed`, no day file is written; the next run with a working git counts each commit once.
- `--dry-run` reports exactly the lines the following real run writes, and counts kept apart from duplicate; it writes no day file and no Daily and prunes nothing.
- A day file older than 45 days is deleted by a real run; a `last_run` 60 days ago doesn't count commits from before the 45-day line; a corrupt day file doesn't crash the run.
- A rerun with no new commits leaves the day files' bytes and the Daily unchanged (a regression check; it also passes on `main`).
- Broken variants, each shown failing once in the build evidence: drop the `--`, key without patch-id, sha keys on patch-id failure, skip pruning, lower the line, upsert after writing day files.
- Full suite, ruff, mypy clean.

Done when every check above passes on the branch.
