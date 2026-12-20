"""A CI shard starts its slowest tests first (tests/conftest.py), so a long test can't start last and
hold the shard open after the other workers are done.

Runs this repo's own suite with CI's split options, collection only, against the committed
`.test_durations`. A pass shows the order pytest hands to xdist; that xdist then starts the first
items first is its scheduling, checked by the shard spans of a real CI run, not here."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def collected(*options: str) -> list[str]:
    # The outer run's PYTEST_ADDOPTS (CI's --basetemp) must not reach the inner run: it would clear
    # the outer run's temp folder.
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *options],
                         cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=240, check=True)
    return [line.strip() for line in out.stdout.splitlines() if "::" in line]


def test_a_shard_runs_its_slowest_tests_first():
    durations = json.loads((ROOT / ".test_durations").read_text(encoding="utf-8"))
    shard = collected("--splits=10", "--group=1", "--splitting-algorithm=least_duration")
    assert len(shard) > 10
    times = [durations.get(nodeid, 0.0) for nodeid in shard]
    assert times == sorted(times, reverse=True)
    assert times[0] == max(durations[nodeid] for nodeid in shard if nodeid in durations)

