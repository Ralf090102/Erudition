#!/usr/bin/env python3
"""The shards of one CI cell together ran exactly the tests that cell collected. Standard library only.

  shard_union.py <collected.txt> <shard-1.jsonl> [<shard-2.jsonl> ...]

`collected.txt` is the cell's `pytest --collect-only -q` output (one node ID per line, then a summary).
Each shard file is that shard's pytest-reportlog output (`--report-log`). A test counts as run by a shard
when the shard logged its setup report, which every test that starts has, skipped ones included.
Exit 0 when every collected test ran in exactly one shard and no shard is empty; else exit 1, naming
each test missing, run twice or run without being collected."""

import json
import sys
from pathlib import Path


def collected_ids(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if "::" in line]


def ran_ids(path: Path) -> list[str]:
    ids = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        report = json.loads(line)
        if report.get("$report_type") == "TestReport" and report.get("when") == "setup":
            ids.append(report["nodeid"])
    return ids


def problems(collected: list[str], shards: list[list[str]]) -> list[str]:
    out = []
    if not collected:
        out.append("collected no test")
    out += [f"shard {n} ran no test" for n, ran in enumerate(shards, 1) if not ran]
    seen: dict[str, int] = {}
    for ran in shards:
        for nodeid in ran:
            seen[nodeid] = seen.get(nodeid, 0) + 1
    wanted = set(collected)
    out += [f"missing: {nodeid}" for nodeid in collected if nodeid not in seen]
    out += [f"ran twice: {nodeid}" for nodeid, count in seen.items() if count > 1]
    out += [f"not collected: {nodeid}" for nodeid in seen if nodeid not in wanted]
    return out


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    collected = collected_ids(Path(argv[0]))
    shards = [ran_ids(Path(path)) for path in argv[1:]]
    sizes = " + ".join(str(len(ran)) for ran in shards)
    print(f"{len(collected)} collected, {sum(map(len, shards))} ran ({sizes} in {len(shards)} shards)")
    found = problems(collected, shards)
    for problem in found:
        print(problem)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
