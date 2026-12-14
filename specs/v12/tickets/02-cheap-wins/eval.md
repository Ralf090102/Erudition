# 02 cheap-wins: eval

- **Claude-runs:** `actionlint .github/workflows/tests.yml` clean (or `uvx actionlint` / the docker image if not installed).
- **Claude-runs:** the PR's Tests run, via the jobs API: every job green; each `test` job's install-step seconds before (baseline run) and after, on the second push (warm cache); passed/skipped per cell equal to 01's count baseline.
- **Claude-runs (cancel):** push a second commit to the PR while its first run is in progress: `gh run list --branch v12/02-cheap-wins --json databaseId,conclusion` shows the older run `cancelled`, the newer one running or done.
- **Claude-runs (main never cancelled):** after the merge, the `main` push run for the merge SHA completes with `success`, and `gh run list --branch main --json conclusion,headSha` shows no `cancelled` Tests run for any `main` SHA since the merge.
- **Claude-runs (timeout bites, once, locally):** a scratch test that sleeps 5 s run with `uv run pytest <scratch> --timeout 2` fails with `Timeout`; then with `--timeout 2 --timeout-method thread -p xdist -n 2` (`uv run --with pytest-xdist`), the run fails and the output shows the dumped stack and the lost worker (what a Windows timeout looks like). The scratch file is not committed.
- **Claude-runs:** `python scripts/release_check.py pr --base <main sha> --head-ref v12/02-cheap-wins` passes (no `__version__` change).

Done when the PR merges through the merge gate with every job green and the cancel and main checks above pasted on the board.
