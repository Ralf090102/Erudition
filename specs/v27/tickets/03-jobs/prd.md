# 03 jobs

Jobs that look after the machine, one look a day each. The first one finds the worktrees and branches that nobody needs any more, and removes what the owner picks.

## Why

22 GB of worktrees lie on a disk that is 85% full, and this repo alone has 636 local branches. Each thread leaves some behind, and nothing takes them away, since nobody can tell at a glance which ones hold something.

## Behaviour: the jobs

1. **A job** has a name, a title, and two steps. **look** finds items and changes nothing outside Erudition's own records and refs. **do** carries out one item. A new job is one new file beside `cleaner.py`, and an entry in a list.
2. **The command.** Every form but one is the personal account's alone, and `jobs.run` refuses the others itself (`cli.account_refusal`):
   - `erudition jobs`: each job, on or off, when it last looked, what it found.
   - `erudition jobs look [name]`: looks now and prints the list.
   - `erudition jobs do <job> <id>…` or `--all`: says what it would do, and does it with `--yes`.
   - `erudition jobs undo <id>…`, and without an id the list of what can be brought back. `erudition jobs on|off <job>`.
   - `erudition jobs repos add|remove <folder>`: what the cleaner looks at beyond the owner's own repos.
   - `erudition jobs look --due`: **any account may**, since a work session may start the day's look (D13). It writes the records, prints nothing and gives 0, also when nothing was due, it was off, or it failed.
3. **An item** has an id made from all that its judgement rests on: an item that has changed since the look has another id, and `do` refuses the old one.
4. **Records** lie in `.erudition/jobs/<host>/`, one file for each job: on or off, when it looked, the items (those that can go, 1,000 at most, and 200 of the others; the rest of both counted), the last failure, what was done (the last 1,000).
5. **Due:** when no look was finished today and none was tried within the last hour. Two at once: one looks, the other leaves.
6. **A look ends after five minutes**, keeps what it has found, and names what it didn't get to. One that didn't get as far as the repos, or that failed, leaves the last list as it was and says so. Nothing is ever called clean that wasn't looked at: no repos because the manifest doesn't know this machine or the projects folder isn't there is said as that, in `look` and in `erudition jobs` alike.

## Behaviour: the cleaner

7. **Which repos:** those under this machine's projects folder that lie in no professional zone, and those that the owner added. A worktree belongs to its repo, wherever it lies. It never asks or changes anything on a remote: no fetch, no push.
8. **A worktree is offered** when all of this holds:
   - **Its commits are in the default branch** (`origin/HEAD`, else `origin/main`, else `origin/master`): the tip is in its history, or has exactly the files of one of its commits since the two parted (a squashed pull request) and not the files of the commit where they parted (work that was taken back).
   - **git sees no change**, asked so that no setting hides one: with all untracked files, whatever `status.showUntrackedFiles` says, and no file marked as assume-unchanged or skip-worktree. Nothing is under way in it (merge, rebase, bisect, revert, cherry-pick), and it isn't locked or sparse.
   - **It has no refs of its own** (`refs/worktree/`, `refs/bisect/`, `refs/rewritten/`).
   - **No other worktree or repo lies in it**, and it has no submodule.
   - **It holds no ignored file** but what builds make and files that are byte for byte those at the same place in the repo's main folder (a copied `.env`). A build's are, by a list in the code, `node_modules`, `.venv`, `__pycache__`, caches of test and lint tools, and `dist`, `build` and `target` as long as nothing in those three is more than a day newer than the last commit.
   - **Nobody was in it for three days**: by its index, its own reflog, its newest file that isn't a build's, and the newest session of any account on this machine that ran there. Where its age can't be told, it is kept.
   - **No open thread** of T3 Code (neither settled nor archived) has it as its folder. When T3 Code can't be asked, or answers in a form that isn't known, every worktree below T3 Code's own folder is kept. T3 Code doesn't list the threads of subagents: one counts through the thread that waits for it, and one that no listed thread waits for only through its last session, by the three days above.
9. **A branch is offered** when its commits are in the default branch by the same rule, it is checked out nowhere, nobody moved it for three days (by its reflog, else by its tip's date), and it isn't the default branch itself.
10. **Everything else is listed with its reason and can't be picked:** "2 commits that are nowhere else", "3 changed files", "holds files that git doesn't watch", "holds HANDOFF.md, which git ignores", "a thread is open in it", "used yesterday". The reason is the first one that holds, in this order.
11. **Judged again right before it is removed**, by the same code. Anything that isn't as it was: skipped, and said.
12. **Removing:**
    - first a line in the record;
    - then hidden refs (`refs/erudition/removed/<day>-<id>/…`) on the tip, on the worktree's `ORIG_HEAD`, and on each commit that nothing else names but the reflog of this worktree or of this branch;
    - then `git worktree remove` without force, or the branch by `git update-ref -d` with the commit that it must still be at.

    When a program holds a file of the worktree, nothing of it is removed. An interrupted removal is finished or taken back by the next run, and never leaves an item without its refs.
13. **`undo`** within 30 days: the branch is there again with its upstream, and the worktree at its old place with its files as they were committed. What builds made isn't brought back. When the name or the place is taken it says so and changes nothing. A look drops refs older than 30 days, and only those under `refs/erudition/removed/`.
14. **A worktree whose folder is gone** is listed with that reason, and never offered: its disk may only be away.
15. **The list** is by repo, offered ones first, each with its size (measured for offered worktrees only, within the look's time).

## Non-goals

A cleaner for the vault; branches on GitHub; stashes, notes and what git remembers of conflicts (they belong to the repo and stay); caches, Docker, downloads; removing anything by itself; jobs that start an agent; a job's schedule other than daily; the digest, doctor's run and the look for new versions, which stay where they are.

## Edge cases

Nothing found ("Nothing to clean."); a repo without a remote, without a default branch there, with no commits, bare, broken, or unsafe to git (named with its reason, the others go on); a repo that is the vault (never looked at); a worktree inside the main folder; two repos with a branch of the same name; branch names that differ only in case, with spaces, or that begin with a dash; a worktree on a link; a shallow clone; reflogs switched off; a branch moved without being checked out; a fetch, a gc or an agent's commit at the same moment; a file held on Windows; paths over 260 letters on Windows; the clock set back; a record that is damaged (looked at again from nothing, what was removed stays findable by its refs); a folder added that isn't a repo.

## Files

**May touch:** `erudition/jobs/`, `tests/test_jobs.py` (new), `tests/test_cleaner.py` (new), `tests/repo_world.py`, `tests/operations/jobs.py` (new), `tests/operations/jobs.seen` (new), `specs/v27/`.
**Must not touch:** `erudition/cli.py`, `erudition/git_utils.py`, `erudition/threads.py`, `erudition/threadpage.py`, `erudition/sessions.py`, `erudition/updates.py`, `erudition/ui.py`, `README.md`, `specs/board.md`.

## Depends on

The coordinator's first commit (`plan.md`, "Order"). Its release waits for v26's 03 on `main` (the list of writes).
