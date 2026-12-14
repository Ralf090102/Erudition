# 05 smoke: eval

- **Claude-runs:** `gh run list --workflow Tests --branch v12/close --json databaseId,headSha,conclusion,createdAt,updatedAt` and `gh api repos/{owner}/{repo}/actions/runs/<id>/attempts/<n>` and `.../attempts/<n>/jobs` for attempts 1–5: the table and medians in `evidence/smoke.md`; the three pass conditions of step 3 each stated with its number.
- **Claude-runs:** after the merge, `gh run list --workflow Tests --branch main --json headSha,conclusion,event` shows the merge SHA `success` on `push`; `gh run view <release run> --log` shows `decide` output `action=none`; `gh release list` / `git ls-remote --tags origin` show no new tag; `__version__` unchanged.
- **User-checks:** none.

Done when step 3 passes on 5 runs and step 5's three facts are on the board.
