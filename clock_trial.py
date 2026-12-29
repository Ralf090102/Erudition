"""Trial, never merged: what the guard's clock does on this machine with the cure and with Python's own 5 ms."""

import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SOURCE = Path("erudition/hook_guard.py")
CURED = SOURCE.read_text(encoding="utf-8")
OLD = re.sub(r"(?m)^TURN = .*$", "TURN = 0.005", CURED)
assert OLD != CURED
TESTS = ["tests/test_guard_reader.py::test_a_rule_that_looks_at_the_disk_now_and_then_does_not_shut_the_clock_out",
         "tests/test_guard_reader.py::test_a_long_command_is_judged_or_refused_within_a_second"]


def noted(tests: list[str], *options: str) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as folder:
        log = Path(folder) / "log.jsonl"
        subprocess.run([sys.executable, "-P", "-m", "pytest", "-m", "speed", "-q", "-n", "0", "-p", "no:cacheprovider", f"--report-log={log}", *options, *tests],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, check=False)
        found = {}
        for line in log.read_text(encoding="utf-8").splitlines():
            report = json.loads(line)
            if report["$report_type"] == "TestReport" and report["when"] == "call":
                said = dict(map(tuple, report["user_properties"]))
                found[report["nodeid"].partition("::")[2]] = f"{report['outcome']}: {said.get('missed') or said.get('took')}"
        return found


def hook() -> float:
    """The best of 15 runs of the hook as its own process, before a harmless command."""
    given = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git status && ls -la | head"}, "cwd": os.getcwd()})
    took = []
    for _ in range(15):
        begun = time.perf_counter()
        subprocess.run([sys.executable, "-P", "-m", "erudition", "hook", "git-guard"], input=given, text=True, capture_output=True, check=False)
        took.append(time.perf_counter() - begun)
    return min(took) * 1000


print(platform.platform(), platform.processor(), sys.version, os.cpu_count())
if Path("/proc/cpuinfo").exists():
    print(next(line for line in Path("/proc/cpuinfo").read_text().splitlines() if "model name" in line))
for turn in range(3):
    for name, text in (("5 ms", OLD), ("cured", CURED)):
        SOURCE.write_text(text, encoding="utf-8")
        print(f"== round {turn + 1}, {name}: the hook takes {hook():.1f} ms", flush=True)
        for test, said in {**noted(TESTS[:1]), **noted([f"{TESTS[1]}[git words]"])}.items():
            print("  ", test[:60], said, flush=True)
SOURCE.write_text(CURED, encoding="utf-8")
print("== every long command, cured")
for test, said in noted(TESTS[1:]).items():
    print("  ", test[60:], said, flush=True)
