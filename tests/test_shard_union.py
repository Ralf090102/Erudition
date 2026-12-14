"""scripts/shard_union.py: the shards of one CI cell together ran exactly the tests that cell collected.

Inputs are written here in the shapes the CI job produces: `pytest --collect-only -q` output and
pytest-reportlog JSON lines. A pass here does not prove the CI wiring hands the script the right
files; the v12/04 PR shows that with a broken variant on the real workflow."""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "shard_union.py"

COLLECTED = ["tests/test_a.py::test_one", "tests/test_a.py::test_two[x]", "tests/test_b.py::TestC::test_three"]


def collected_file(tmp_path: Path, ids: list[str]) -> Path:
    path = tmp_path / "collected.txt"
    path.write_text("\n".join([*ids, "", f"{len(ids)}/{len(ids) + 1} tests collected (1 deselected) in 0.1s", ""]),
                    encoding="utf-8")
    return path


def report_log(tmp_path: Path, name: str, ran: dict[str, str]) -> Path:
    """A reportlog file in which each test ran with `outcome` ("passed" or "skipped")."""
    lines = [{"pytest_version": "9.2.0", "$report_type": "SessionStart"}]
    for nodeid, outcome in ran.items():
        if outcome == "skipped":
            lines.append({"$report_type": "TestReport", "nodeid": nodeid, "when": "setup", "outcome": "skipped"})
            lines.append({"$report_type": "TestReport", "nodeid": nodeid, "when": "teardown", "outcome": "passed"})
            continue
        for when in ("setup", "call", "teardown"):
            lines.append({"$report_type": "TestReport", "nodeid": nodeid, "when": when, "outcome": "passed"})
    lines.append({"$report_type": "SessionFinish", "exitstatus": 0})
    path = tmp_path / name
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return path


def run(*args: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", timeout=60)


def test_shards_that_together_ran_every_collected_test_pass(tmp_path):
    result = run(collected_file(tmp_path, COLLECTED),
                 report_log(tmp_path, "1.jsonl", {COLLECTED[0]: "passed", COLLECTED[2]: "skipped"}),
                 report_log(tmp_path, "2.jsonl", {COLLECTED[1]: "passed"}))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "3 collected, 3 ran (2 + 1 in 2 shards)" in result.stdout


def test_a_test_no_shard_ran_fails_and_is_named(tmp_path):
    result = run(collected_file(tmp_path, COLLECTED),
                 report_log(tmp_path, "1.jsonl", {COLLECTED[0]: "passed"}),
                 report_log(tmp_path, "2.jsonl", {COLLECTED[1]: "passed"}))
    assert result.returncode == 1
    assert f"missing: {COLLECTED[2]}" in result.stdout


def test_a_test_two_shards_ran_fails_and_is_named(tmp_path):
    result = run(collected_file(tmp_path, COLLECTED),
                 report_log(tmp_path, "1.jsonl", {COLLECTED[0]: "passed", COLLECTED[1]: "passed"}),
                 report_log(tmp_path, "2.jsonl", {COLLECTED[1]: "passed", COLLECTED[2]: "passed"}))
    assert result.returncode == 1
    assert f"ran twice: {COLLECTED[1]}" in result.stdout


def test_an_empty_shard_fails(tmp_path):
    result = run(collected_file(tmp_path, COLLECTED),
                 report_log(tmp_path, "1.jsonl", dict.fromkeys(COLLECTED, "passed")),
                 report_log(tmp_path, "2.jsonl", {}))
    assert result.returncode == 1
    assert "ran no test" in result.stdout


def test_a_test_nobody_collected_fails_and_is_named(tmp_path):
    result = run(collected_file(tmp_path, COLLECTED[:2]),
                 report_log(tmp_path, "1.jsonl", {COLLECTED[0]: "passed", COLLECTED[2]: "passed"}),
                 report_log(tmp_path, "2.jsonl", {COLLECTED[1]: "passed"}))
    assert result.returncode == 1
    assert f"not collected: {COLLECTED[2]}" in result.stdout


def test_an_empty_collection_fails(tmp_path):
    result = run(collected_file(tmp_path, []), report_log(tmp_path, "1.jsonl", {}))
    assert result.returncode == 1
    assert "collected no test" in result.stdout
