"""Check a mutation run against K, the mutants the full suite kills (plan A19).

Usage: python specs/v11/compare_mutants.py <K file> <results file>

<K file> has one mutant name per line; <results file> is `mutmut results --all true` output
(`<name>: <status>`). Prints every K mutant the run did not kill or time out, then a summary.
Exits 1 when any K mutant is lost, 2 when any is still unchecked.
"""

import sys
from collections import Counter
from pathlib import Path

CAUGHT = {"killed", "timeout"}


def main(k_path: str, results_path: str) -> int:
    k = Path(k_path).read_text(encoding="utf-8").split()
    status = {}
    for line in Path(results_path).read_text(encoding="utf-8").splitlines():
        name, sep, value = line.strip().rpartition(": ")
        if sep:
            status[name] = value
    counts = Counter(status.get(name, "missing") for name in k)
    lost = [name for name in k if status.get(name, "missing") not in CAUGHT | {"not checked"}]
    for name in lost:
        print(f"{name}: {status.get(name, 'missing')}")
    print(f"K {len(k)}: " + ", ".join(f"{s} {n}" for s, n in sorted(counts.items())))
    if lost:
        return 1
    return 2 if counts["not checked"] else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
