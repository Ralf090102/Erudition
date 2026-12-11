---
version: v9
status: done
signed_off: 2026-12-11
build: sequential
---

# v9: `auto:git` counts every branch (Erudition 0.10.0)

**Goal:** `auto:git` lines count every commit made in a repo, on any local branch or worktree, once, and never lower a day's count.

Grilled 2026-12-10/11 (round 1, Q1–Q6; the user took every recommendation on 2026-12-11 and signed off). Scope source: `specs/backlog.md` "auto:git counts worktree branches" (draft PR #79 and its three review rounds) and T2 of "Digest summariser eval".

## In scope

| # | Ticket | Grill |
|---|---|---|
| 01 | squash-match-spike: check the GitHub squash-merge rule against this repo's real merged PRs (prototype; findings only) | Q4 |
| 02 | counted-commits: commits on every local branch and a detached `HEAD`, keyed by author date + subject + patch-id, kept per day in `.erudition/git-counted/`; squash merges matched by subject; a line is never lowered | Q3–Q6 |
| 03 | verdict-record (backlog T2): `resolve_pending` keeps each draft with its verdict; `erudition digest --stats` prints discard and edit rates | Q2 |
| 04 | docs-release: README digest section, then the 0.10.0 release PR | Q1 |
| 05 | smoke-run: the real digest on a temp vault counts a worktree branch's commits before the release; the user checks the real vault after it | – |

## Non-goals

- Network or `gh` calls from the digest (Q4 rejected a PR lookup).
- Syncing counted keys between machines. `.erudition/` is untracked, so each machine counts what it saw; the never-lower rule stops two machines from pulling a line down (Q5).
- Counting another person's commits: the `user.email` filter stays.
- Merge commits: `--no-merges` stays.
- T1 (no draft for covered work): it waits on its own first count (Q2). T3, T4 wait on the eval.
- Rewriting past days' lines: only days the run's window reaches are written, as today.

## Decisions

- Q1: the goal above; release 0.10.0, because existing lines change meaning.
- Q2: `auto:git` plus T2 only; T1 waits for its count.
- Q3: commit key = author date (ISO, to the second) + subject + `git patch-id --stable`. A commit with an empty diff (no patch-id) keys on its hash. Beat: patch-id alone (a revert of a revert collides), author date + subject + tree (a rebase onto a moved base changes the tree).
- Q4: a squash merge made by GitHub (committer `noreply@github.com`, title ending ` (#N)`) is not counted when its title without ` (#N)`, or one of its body's `* <subject>` lines, equals the subject of a commit already counted in that repo (any retained day). Otherwise it counts, so a PR made in the cloud still shows. 01 checks the rule on real history first. Beat: a `gh` lookup of the PR's head branch (network and auth in a hook), counting squashes too (double count).
- Q5: one file per local day, `.erudition/git-counted/<yyyy-mm-dd>.json`, holding `{project: [entries]}` (spec critic: keyed by project, so two folders of one project share a line); derived, untracked, written atomically under the digest lock. `.erudition/` already lives in each machine's own copy of the vault, so the path needs no host part. Day files older than 45 days are deleted by the run. The Daily line is never lowered: a draft whose count is below the number in the existing line with its `^id` keeps the existing line.
- Q6: a commit belongs to the day it was first counted. A key already in any retained day file is never counted again, so a rebased or cherry-picked copy can't add to a later day.

## Known limits (accepted at sign-off)

- An amend that changes a commit's diff or subject gives a new key, so an amended commit counted before the amend counts twice. Before v9 the amended-away commit dropped out of the count instead.
- A worktree removed before the digest runs takes its unmerged branch's commits with it, unless the branch still exists in the main checkout.
- A single-commit PR whose squash title is the PR title rather than the commit's subject is matched only if 01 finds a usable rule for it.
- Keys exist only from the first v9 run, and only for 45 days. On the first run after upgrading, a rebased or cherry-picked copy of an older commit, or the squash of a PR whose branch commits were never keyed, counts once more. The same holds past 45 days (a PR open longer than that).
- The first v9 run on a day that already has an old HEAD-only line keeps that line if it is higher, latest subject included, until the new count passes it.

## Spec critic (2026-12-11)

One fresh-context critic, 21 items, all fixed in the tickets: exact git record format and patch-id pipeline; a patch-id failure skips the repo instead of keying on sha (no double count later); worktree detached HEADs; day files keep ordered entries, so a deleted branch keeps its line and latest subject; the Daily is upserted before day files are written; window clamped to retention; per-project files; `existing_line` read on both real and dry paths, `git_kept` in the report; 01 measures false positives and the squash author email; 03's `--stats` is dispatched before the digest's gates and is personal-only, its dedupe test can fail, edits are compared without the account tag; 05's steps made runnable; 02 and 03 share `digest.py`, so 03 is built first.

## Amendments

- 2026-12-11 (01): spike verdict "rule holds"; 02's squash rule and the `user.email` filter stay as written. A GitHub account with a private email authors squashes from `users.noreply.github.com`, so they never count there (pre-v9 behaviour, unchanged).
- 2026-12-11 (03): `cli.py` was outside 03's may-touch list; its personal-only check is split into `account_refusal(what, rest)` so `digest --stats` refuses a work account with the same message. `personal_only_refusal` behaves as before.
- 2026-12-11 (02): `git_utils.run_git` gains `input=` so `git patch-id` reads the log on stdin through the one git runner (code rule R3); `git_utils.py` was outside 02's may-touch list. The digest's Report line reads `git: N written, N duplicate, N kept`.
- 2026-12-11 (bug sweep, `/code-review high` on PR #86, 6 findings, all fixed): patch-ids are computed only for this user's commits (`git log --no-walk --stdin`), so other authors' diffs can't push a repo past the timeout; a squash is skipped when every `* ` line is a counted subject, or, with none, its title is (the spike's 15 multi-commit squashes list only their own subjects, so 25/25 still match, and one shared generic subject no longer hides a PR made elsewhere); a day's entries are kept in committed order so `latest` names the newest commit; `HEAD` is walked only when it resolves (an orphan checkout no longer hides the other branches); `verdicts.jsonl` gets a newline before appending after a torn last line; a record with a non-string field is unreadable, not a crash.
- 2026-12-11 (05): steps 3–4 passed on the Mac from the personal account; the Windows install waits for a plain terminal with every Claude session closed. Two follow-ups went to the backlog ("From the v9 smoke run").
- 2026-12-11 (close): the user closed v9. Left for the personal account: 0.10.0 on wingoat11 from a plain terminal with every Claude session closed (`uv tool install --force erudition-mcp==0.10.0`, `erudition bootstrap --yes --scope tuncarp --vault <vault>`, both doctors).

## Post-release
