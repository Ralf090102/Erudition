# v9/01 squash-match spike (2026-12-11)

**Verdict: rule holds.** 02 uses Q4's subject rule as written, with no fallback and no change to the `user.email` filter.

## Method

Every merged PR #60–#85 of this repo (25; #72 and #79 were closed unmerged). For each, the squash commit on `origin/main` (`git show -s --format=%P%x1f%ce%x1f%ae%x1f%s%x1f%b`) against the PR's own commits (`gh api repos/<owner>/<repo>/pulls/<n>/commits`). The rule matches when the squash title without ` (#N)`, or one of its body's `* ` lines, equals a PR commit's subject. Script: a scratch file outside the repo (not kept).

## Results

- **Match: 25 / 25 (100%).** Every squash has one parent, committer `noreply@github.com` and a ` (#N)` title. Multi-commit PRs list their commits as `* ` lines. In the single-line squashes (no `* ` lines), the title equals one of the PR's commit subjects, including PRs merged by the T3 merge tool.
- **Author email.** All 25 squashes are authored with the same address as the local `user.email`, so the existing filter keeps them and the squash rule is what decides. A GitHub account set to keep its email private would author squashes as `<id>+<login>@users.noreply.github.com`; then `user.email` drops every squash, so a cloud-made PR doesn't count either. That's the pre-v9 behaviour for that setup, and it is left as is (no `gh` lookup, per Q4).
- **Matches against other PRs' commit subjects:** 2 squashes.
  - #69 hits 5 subjects of #67/#68. These are the same commits (same shas), merged into the v7 branch, so dropping #69's squash is correct when they were counted.
  - #65 hits `release: 0.7.2`, which is also the subject of a different commit in #63. That's one real collision in 25. It drops a squash wrongly only when that squash's own commits were never counted on this machine and a counted commit has the same subject.

## Table

| PR | squash | `* ` lines | PR commits | matched on | other-PR subject hits |
|---|---|---|---|---|---|
| #60 | `2aeb350` | 4 | 4 | `* ` line | – |
| #61 | `a098022` | 0 | 1 | title | – |
| #62 | `d63e570` | 3 | 3 | `* ` line | – |
| #63 | `fe6e46a` | 6 | 7 | `* ` line | – |
| #64 | `76c934a` | 0 | 2 | title | – |
| #65 | `d2629b7` | 5 | 6 | `* ` line | 1 |
| #66 | `cbc4245` | 0 | 1 | title | – |
| #67 | `be6beff` | 3 | 4 | `* ` line | – |
| #68 | `54b2f70` | 6 | 6 | `* ` line | – |
| #69 | `42c5503` | 43 | 54 | `* ` line | 5 |
| #70 | `44328a4` | 2 | 2 | `* ` line | – |
| #71 | `d244e3d` | 37 | 39 | `* ` line | – |
| #73 | `6882322` | 2 | 2 | `* ` line | – |
| #74 | `7df41ca` | 3 | 4 | `* ` line | – |
| #75 | `01aa78b` | 0 | 2 | title | – |
| #76 | `0101a5e` | 0 | 1 | title | – |
| #77 | `3c79398` | 0 | 1 | title | – |
| #78 | `cf435b7` | 3 | 3 | `* ` line | – |
| #80 | `f09ad57` | 0 | 1 | title | – |
| #81 | `2f6fd9a` | 0 | 2 | title | – |
| #82 | `eb225a8` | 2 | 2 | `* ` line | – |
| #83 | `8f861a4` | 0 | 1 | title | – |
| #84 | `5751ef4` | 2 | 2 | title | – |
| #85 | `5c73d42` | 0 | 1 | title | – |
