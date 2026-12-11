"""v11's size metric. `python specs/v11/measure.py [--json]` from the repo root.

For each of erudition/, tests/ and scripts/: files, raw lines, code lines
(non-blank, non-comment, after `ruff format --line-length 120` on a temp
copy, so joining statements on one line gains nothing) and Python tokens
(comments, newlines and indentation left out). The repo itself is never
reformatted.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import tokenize
from pathlib import Path

AREAS = ("erudition", "tests", "scripts")
SKIPPED_TOKENS = {tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
                  tokenize.ENCODING, tokenize.ENDMARKER}


def tracked(area: str) -> list[Path]:
    out = subprocess.run(["git", "ls-files", area], capture_output=True, text=True, check=True, timeout=30).stdout
    return [Path(line) for line in out.splitlines() if line.endswith(".py")]


def measure(area: str) -> dict[str, int]:
    files = tracked(area)
    with tempfile.TemporaryDirectory() as tmp:
        copies = []
        for i, path in enumerate(files):
            copy = Path(tmp) / f"{i}.py"
            shutil.copyfile(path, copy)
            copies.append(copy)
        if copies:
            subprocess.run(["ruff", "format", "--line-length", "120", "--quiet", "--isolated", *map(str, copies)],
                           check=True, timeout=120)
        lines = tokens = 0
        for copy in copies:
            text = copy.read_text(encoding="utf-8")
            with_code: set[int] = set()
            for token in tokenize.generate_tokens(io.StringIO(text).readline):
                if token.type in SKIPPED_TOKENS:
                    continue
                tokens += 1
                with_code.update(range(token.start[0], token.end[0] + 1))
            lines += len(with_code)
    raw = sum(len(path.read_text(encoding="utf-8").splitlines()) for path in files)
    return {"files": len(files), "raw_lines": raw, "code_lines": lines, "tokens": tokens}


def main() -> int:
    result = {area: measure(area) for area in AREAS}
    if "--json" in sys.argv:
        print(json.dumps(result, indent=2))
        return 0
    print(f"{'area':10} {'files':>6} {'raw lines':>10} {'code lines':>11} {'tokens':>8}")
    for area, row in result.items():
        print(f"{area:10} {row['files']:>6} {row['raw_lines']:>10} {row['code_lines']:>11} {row['tokens']:>8}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
