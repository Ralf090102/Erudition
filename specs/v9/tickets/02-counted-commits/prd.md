# 02 counted-commits

## Behaviour

`digest_git` writes one `auto:git` line per allowlisted project per local day, as today (same rollup id, same `upsert_log_line`), with these changes.

1. **Window.** The git window starts at local midnight of `max(since - _GIT_OVERLAP, today - 45 days)`, so it never reaches past retention (rule 7).
2. **Which commits.** This user's non-merge commits reachable from every local branch, from `HEAD`, and from each linked worktree's `HEAD` (the `HEAD <sha>` lines of `git worktree list --porcelain`, which include detached worktrees): `git log --no-merges --branches HEAD <worktree shas> --since=<window start> --`. The trailing `--` keeps a file named `HEAD` or `head` from making git exit 128. The `user.email` filter stays (author email, case-insensitive), plus whatever 01's verdict adds for squash commits.
3. **Record format.** `--format=%x1e%H%x1f%ae%x1f%ce%x1f%aI%x1f%cI%x1f%s%x1f%b`: records split on `\x1e`, fields on `\x1f`, body last (it may hold newlines). A record without 7 fields is skipped.
4. **Key.** `<author date ISO>\x1f<subject>\x1f<patch-id>`. Patch-ids come from one batch call: `git log <same revs and window> --no-merges --format='commit %H' -p --no-color --no-ext-diff --no-textconv --src-prefix=a/ --dst-prefix=b/ -- | git patch-id --stable`, joined to commits on sha (timeout 60 s). A commit with an empty diff (no patch-id line) keys on `sha:<hash>` instead of a patch-id. **If the patch-id call fails or times out, the repo is skipped for this run** with reason `patch-id failed`, and no keys are added, so a later run never counts the same commits under different keys.
5. **Day files.** `.erudition/git-counted/<yyyy-mm-dd>.json`: `{"<project>": [{"key", "subject", "committed"}...]}` in counted order (`committed` = committer date ISO). Keyed by project, so two folders mapped to one project share one list and one line. A run loads every retained file. For each commit in the window, oldest first by committer date, whose key appears in no retained file and not earlier in this run, an entry is appended to the file of its committer date's local day (Q6: a copy seen later finds the key already counted).
6. **Squash merges.** A commit whose committer email is `noreply@github.com` and whose subject ends with ` (#<digits>)` is a squash candidate. It is skipped (no entry) when every `* <subject>` line of its body (leading `* ` and trailing whitespace stripped) equals the subject of an entry already counted, or, when it has no `* ` lines, its subject without the suffix does (amended by the bug sweep; was: any one of them), counted for that project in any retained file or earlier in this run. Otherwise it is counted like any commit. 01's verdict may change this rule; its exact form is copied here as an amendment before this ticket is built.
7. **Pruning.** Day files for days before `today - 45 days` are deleted after a successful non-dry run.
8. **Drafts.** One draft for every (project, day) in the window that has entries: `N commit(s) → latest: <subject>`, N = the entries' count, latest = the last entry's subject (redacted and neutralised as today). This works when the commits' branch is gone.
9. **Never lowered.** A new read-only `logline.existing_line(vault, interface, date, id)` returns the Daily's line with that `^id`, if any. When its leading count is higher than N, the draft is not written and is counted as `kept`. Equal text is `duplicate` as today; anything else is upserted.
10. **Ownership and order.** `gitsource.git_lines` stays pure: it reads git and the loaded day files and returns the drafts plus the updated day-file contents. `digest_git` (which runs under `run()`'s digest lock) upserts the drafts first, then writes each changed day file atomically (temp + rename), then prunes. A crash between the two leaves the Daily ahead of the files; the next run re-adds the same keys and recomputes the same counts.
11. **`--dry-run`.** Same computation, nothing written (no Daily, no day file, no prune). The report lists the lines a real run would write and counts `kept` apart from `duplicate`, using `existing_line` on both paths. `Report` gains `git_kept`, shown in `text()` and counted in its "nothing to digest" test.

## Non-goals

Network calls; syncing day files between machines; counting merges or other people's commits; recounting days outside the window.

## Data and state

`.erudition/git-counted/*.json`, derived and untracked. A missing or unparsable file is treated as empty and rewritten on the next real run. That run may count that day's still-reachable commits again from zero, and the never-lower rule keeps the Daily line from dropping.

## Edge cases

- A deleted branch: its entries stay, so the count holds; new commits elsewhere still add.
- A cherry-picked or rebased copy, inside retention: same key, counted on its first day only.
- Two commits in the same second with the same subject but different diffs: two keys.
- A detached `HEAD` in the main checkout or in a linked worktree: counted.
- A repo with no commits in the window, a missing repo, no `user.email`, git failing: as today (no draft, or skipped with a reason).

## Known limits

Recorded in `plan.md`: the first run after upgrade and anything older than 45 days have no keys to match.

## Checks

See `eval.md`.

## May touch

`erudition/gitsource.py`, `erudition/digest.py` (`digest_git`, `Report`), `erudition/logline.py` (`existing_line` only), `tests/test_gitsource.py`, `tests/test_digest.py`, `specs/v9/plan.md` (Amendments).

## Must not touch

`erudition/pending.py`, `erudition/verdicts.py` (03), `README.md` (04). 03 also edits `digest.py` (`run`'s arguments); 03 is built and merged first, and 02 rebases on it.

## Depends on

01, 03 (shared `digest.py`).
