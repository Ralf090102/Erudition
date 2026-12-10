# 01 squash-match-spike: eval

- **Claude-runs:** `specs/v9/spike.md` has one row per merged PR #60–#85, each with the squash title, the PR's commit subjects, matched yes/no and the reason for a miss. The match rate and the false-positive rate are computed from the table, and the squash author email is compared with `user.email`.
- **Claude-runs:** the verdict is one of the three in `prd.md`; a fallback rule is stated as inputs → match, and checked against every miss in the table.

Done when the verdict is recorded, or the user has been asked (verdict "neither").
