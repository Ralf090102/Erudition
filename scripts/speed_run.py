#!/usr/bin/env python3
"""The speed tests, one at a time. A time that missed its limit is measured twice more, alone, and counts when all three
miss. Standard library and pytest only.

  speed_run.py [<option of pytest> ...]

A runner now and then stops for a moment, which says nothing about the code; a slower build misses each time. Nothing
else is tried again: a wrong answer, or a test that fails for any other reason than its time, is red at once.

What each time took stands in the log, and for every test that missed once in GitHub's summary of the job. Exit 0 when
each time was within its limit at least once, 1 when not, and pytest's own code when it couldn't run the tests."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

TRIES = 3
TOOK, MISSED = "took", "missed"
"""The names under which `tests/within.py` notes a time in a test's report, and that it was over its limit."""


class Try(NamedTuple):
    code: int
    ran: int
    took: dict[str, str]
    """What each test noted of its times."""
    missed: list[str]
    broken: list[str]
    """Tests that failed for another reason than their time."""


def one_try(options: list[str], folder: Path, only_missed: bool) -> Try:
    log = folder / "speed.jsonl"
    log.unlink(missing_ok=True)
    again = ["--lf", "--lfnf=none"] if only_missed else []
    done = subprocess.run([sys.executable, "-P", "-m", "pytest", "-m", "speed", "-o", f"cache_dir={folder / 'cache'}", f"--report-log={log}", *again, *options],
                          stdin=subprocess.DEVNULL, check=False)
    return Try(done.returncode, *read(log))


def read(log: Path) -> tuple[int, dict[str, str], list[str], list[str]]:
    ran, took, missed, broken = 0, dict[str, str](), list[str](), list[str]()
    for line in log.read_text(encoding="utf-8").splitlines() if log.exists() else []:
        report = json.loads(line)
        if report["$report_type"] != "TestReport":
            continue
        noted: dict[str, list[str]] = {}
        for name, value in report["user_properties"]:
            noted.setdefault(name, []).append(value)
        if report["when"] == "call":
            ran += 1
            took[report["nodeid"]] = "; ".join(noted.get(MISSED) or noted.get(TOOK, []))
        if report["outcome"] == "failed":
            (missed if report["when"] == "call" and MISSED in noted else broken).append(report["nodeid"])
    return ran, took, missed, broken


def summary(tries: list[Try]) -> str:
    first = tries[0]
    red = [test for test in first.missed if all(test in one.missed for one in tries)]
    lines = []
    if not first.ran and not first.broken:
        lines.append(f"no speed test ran: pytest ended with {first.code}")
    elif not first.missed and not first.broken:
        lines.append(f"{first.ran} speed tests, each within its limit")
    else:
        lines.append(f"{first.ran} speed tests: {len(first.missed)} missed the limit at first, {len(red)} each time")
    for test in dict.fromkeys(broken for one in tries for broken in one.broken):
        lines += ["", f"RED {test}", "    failed for another reason than its time, so nothing was measured again"]
    for test in sorted(first.missed, key=lambda test: test not in red):
        lines += ["", f"{'RED' if test in red else 'ok '} {test}"]
        lines += [f"    {number}. {one.took[test]}" for number, one in enumerate(tries, 1) if test in one.took]
    return "\n".join(lines)


def main(options: list[str]) -> int:
    with tempfile.TemporaryDirectory(prefix="erudition-speed-") as folder:
        tries = [one_try(options, Path(folder), only_missed=False)]
        while len(tries) < TRIES and tries[-1].code == 1 and tries[-1].missed and not tries[-1].broken:
            tries.append(one_try(options, Path(folder), only_missed=True))
    said = summary(tries)
    print(f"\n{said}", flush=True)
    if place := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(place, "a", encoding="utf-8") as file:
            file.write(f"~~~text\n{said}\n~~~\n")
    return tries[-1].code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
