# 07 leak-canary: eval

- **Claude-runs:** `pytest tests/test_canary.py` green (paste the summary with counts per surface: tools, hooks, CLI).
- **Claude-runs:** every parametrised bite (one per filter listed in the PRD) fails the sweep when its filter is bypassed (paste the parametrised result lines). The suite's own test asserts these fail. A bite that passes is a red test.
- **Claude-runs:** the `ALLOWED-*` reachability test passes (each allowed marker found at least once).
- **Claude-runs:** the personal-mode snapshot diff is empty. The snapshot script, run on `main`'s 0.5.4 checkout (a worktree), reproduces the committed snapshot byte-for-byte (paste the command and the clean diff).
- **Claude-runs:** CI green on 3 OSes × 2 Pythons.

**Done when:** all of the above pass, and any leak found was fixed in its owning module with a line in `plan.md` Amendments.
