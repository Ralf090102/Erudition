# 03 xdist: eval

- **Claude-runs (grouping bites, locally):** a scratch file with two `xdist_group("serial")` tests and two unmarked tests, each writing `os.environ["PYTEST_XDIST_WORKER"]` to a file under `tmp_path_factory.getbasetemp().parent`, run with `uv run pytest <scratch> -n 4 --dist loadgroup`: the two marked tests report the same worker. With `--dist load` instead (the broken variant), run 5 times: at least once they report different workers. Scratch file not committed.
- **Claude-runs:** `uv run pytest -q -n auto --dist loadgroup --max-worker-restart 0 --timeout 300` locally, three runs: each the same passed count and the same skipped count as a serial `uv run pytest -q` on the same commit (2034 and 8 today).
- **Claude-runs:** `uv run pytest --collect-only -q -m "not smoke" | tail -1` gives the same number of tests as the xdist runs' passed + skipped.
- **Claude-runs:** the PR's Tests run, via the jobs API: every job green; each `test` job's log shows `N workers [M items]` with M equal to the collect-only count printed in the same job, and its passed and skipped counts, each compared separately with 01's count baseline for that cell (a difference is explained by a named test added or removed on `main`, or it fails the check); job durations in a table against the baseline and 02's run.
- **Claude-runs:** the `serial` group's share of each Windows cell's pytest time (D8): under half, or the split of behaviour step 5 done.
- **Claude-runs:** `grep -n "n auto" CLAUDE.md` shows the local command and the flake rule line.
- **Claude-runs:** `python scripts/release_check.py pr --base <main sha> --head-ref v12/03-xdist` passes.

Done when the PR merges through the merge gate with every job green, and the Windows `test` job durations (median of at least 3 attempts of the PR's final head, each read from the attempts API as in 05) decide 04: over 5 minutes → 04 runs; else 04 closes "not needed".
