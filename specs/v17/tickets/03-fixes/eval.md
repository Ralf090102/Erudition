# 03 fixes: eval

- **Claude-runs:** for each of 1–4, the new test's failing output on the unfixed code is pasted, then the passing run.
- **Claude-runs:** P3: with 500 planted records over 12 threads, a thread's read opens only its own records (counted by a spy on file opens); an undone record dated 31 days ago is gone after the next write, one dated 29 days ago stays.
- **Claude-runs:** P5: the tests pass 20 times in a row with every core busy (a load generator at twice the core count).
- **Claude-runs:** P7: the Windows CI job's log shows the test ran (not skipped) and passed, or the evidence says why it can't.
- **Claude-runs:** `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n auto` passes.

Done when all five are green and the full suite passes.
