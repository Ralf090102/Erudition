# The end of a turn (v23/13)

Run on 2026-12-29 on the Mac, on built vaults with a bare repo on the same disk as the remote. "Old" is 0.25.0.

## The same answers (check 1)

30 repos of ten kinds, three of each, and four of the test's own, in one projects folder: no origin, a plain one, one that
the person's `insteadOf` rewrites, one that an include of the person's rewrites, an include in the repo's own config, a
rewrite in the repo's own config, a config that includes a broken file, a worktree, a linked folder, a repo of the owner's.
34 folders gave 9 different answers, 6 of them none. In 50 runs of 50, each a process of its own, the new code gave the
answers of the old in the same order, and wrote the same 44 deny rules, the same record and the same lines.

## The programs a Stop starts (check 3)

Ten repos in the projects folder. "The same ends": what is said on stdout and stderr, the last commits here and at the
remote, what is left uncommitted or unsent, and the work account's settings.

| Case | personal, old | new | a work account, old | new | The ends |
|---|---|---|---|---|---|
| nothing changed | 16 | 15 | 19 | 16 | the same |
| one note changed | 19 | 17 | 26 | 20 | the same |
| ahead of the remote | 19 | 18 | 26 | 22 | the same |
| a held Daily line | 14 | 14 | 15 | 13 | the same |
| a changed manifest | 19 | 17 | 13 | 13 | the same |
| a conflict with the remote | 19 | 29 | 26 | 32 | 12's: the note in conflict is named |
| the remote is ahead | 19 | 38 | 26 | 44 | 12's rule 7: fetched, merged and pushed |

A personal Stop with one changed note, in order:

| Program | What it answers |
|---|---|
| `git log --since=30.days --name-only` in each repo a project note names (2, at once) | the Dashboard's hot spots; asked once a day for each repo |
| `git config --get-regexp …` in each repo of the projects folder (10, now at once) | its origin, for the deny rules |
| `git rev-parse --is-inside-work-tree --absolute-git-dir` | whether the vault is a repo, and where its `.git` is, by whose files one sees that somebody has a merge or a rebase open |
| `git grep --untracked -l` | whether a note holds conflict markers, which holds the commit back |
| `git add -A --verbose` | what it staged; only when it names nothing does `git diff --cached` tell whether another program had staged something |
| `git commit` | |
| `git push` | |

A work account's Stop has no Dashboard and asks more:

| Program | What it answers |
|---|---|
| `git config` in one repo that the account may write to | whether lint may look at the project's repo: a step of its own, after the deny rules were written |
| `git status --branch` of the manifest and the access lock, before the commit and again before the push | whether one of them was changed here, and whether the branch has an upstream; asked again on purpose, since another session can change both in between |
| `git diff` of the two from the remote's commit to the one to push; before the commit only when `git status` said that a commit waits for its push | whether a commit that isn't sent yet changes one |
| `git for-each-ref` | which commit is to be pushed, and where to |
| `git push origin <commit>:refs/heads/…` | |

Gone as programs of their own, with their answers told by another at the same step: `git rev-parse --absolute-git-dir`,
`git rev-parse --verify @{upstream}` before each `git diff`, `git rev-list --count` before the push (a Stop has just made the commit,
or counted those that wait), and since the PC's second numbers
`git diff --cached --quiet` after a `git add` that staged something and `git diff @{upstream}...HEAD` where no commit waits. One that was fetched once and is
gone now fails the `git diff`; only then is git asked for the upstream, to tell the one failure from another.
`test_scoped_stop_says_that_the_access_files_are_unsure_when_the_upstream_cannot_be_compared` holds the other failure: an
upstream whose commit isn't in the repo.

## On the PC, 2026-12-29

Windows 11, 12 cores, Python 3.15: 0.25.0 and this build in turns, one changed note, a vault of 1,000
notes, medians with the fastest and the slowest. The remote on the same disk was measured 15 times each with the machine 12% busy, the
one that answers after 1.1 s 8 times each at 5%.

| Remote | Account | 0.25.0 | This build | Share |
|---|---|---|---|---|
| same disk | the owner's | 1238 ms (1210 to 1282) | 902 ms (885 to 912) | 72.9% |
| same disk | a work account | 981 ms (950 to 1363) | 718 ms (686 to 809) | 73.2% |
| after 1.1 s | the owner's | 1275 ms (1260 to 1454) | 935 ms (908 to 1147) | 73.3% |
| after 1.1 s | a work account | 1039 ms (1009 to 1360) | 746 ms (720 to 1077) | 71.8% |

The target is 75% at most. A run before it, with other work on the machine, gave 72.8, 71.7, 72.7 and 68.8%.
Starts of the same build beside 0.25.0: 88% and 79% with the remote on the same disk, 39% and 32% with the slow one.

## On the quiet Mac, 2026-12-30

At 02:07 and again at 02:20, nothing else running, load 2.0 to 3.4: the same comparison, 15, 25 and 10 times each in turns.

| Remote | Account | 0.25.0 | This build | Share |
|---|---|---|---|---|
| same disk | the owner's | 359 and 352 ms | 281 and 281 ms | 78 and 80%: **over the target of 75** |
| same disk | a work account | 280 and 281 ms | 198 and 196 ms | 71 and 70% |
| after 1.1 s | the owner's | 377 ms | 268 ms | 71% |
| after 1.1 s | a work account | 267 ms | 196 ms | 73% |

The owner's Stop is 71 to 78 ms quicker where 88 to 90 were wanted. The plan's first target for the Mac was 350 ms.

| Start, remote | Account | 0.25.0 | This build | Share |
|---|---|---|---|---|
| same disk | the owner's | 292 and 284 ms | 242 and 244 ms | 83 and 86% |
| same disk | a work account | 232 and 225 ms | 185 and 182 ms | 80 and 81% |
| after 1.1 s | the owner's | 1420 ms | 234 ms | 16%, target 53 |
| after 1.1 s | a work account | 1348 ms | 179 ms | 13%, target 53 |

## A repo that never answers, and Ctrl-C (check 2), and as many at once as there are cores (check 7)

Tests in `tests/test_denyrules.py`, each seen red on a broken variant: `test_a_repo_whose_git_never_answers_costs_its_own_time_and_no_other_answer`
and `test_ctrl_c_ends_a_survey_and_the_gits_it_waits_for` (each with one core and with four), and
`test_as_many_repos_are_asked_at_once_as_the_machine_has_cores_and_never_more_than_ten`, which counts and holds no time.
Whether a git is gone is told by a connection that ends with it.
