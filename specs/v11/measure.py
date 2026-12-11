"""v11's size metric. From the repo root:

    python specs/v11/measure.py            # totals per area
    python specs/v11/measure.py --files    # one row per file as well
    python specs/v11/measure.py --json

For each of erudition/, tests/ and scripts/: files, raw lines, code lines,
tokens and docstring lines. Code lines and tokens are counted after
`ruff format --line-length 120` on a temp copy (so joining statements gains
nothing), with blank lines, comments and docstrings left out (so deleting
prose gains nothing either). The repo itself is never reformatted.
"""

from __future__ import annotations

import ast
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
HOLDS_DOCSTRING = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def tracked(area: str) -> list[Path]:
    out = subprocess.run(["git", "ls-files", area], capture_output=True, text=True, check=True, timeout=30).stdout
    return [Path(line) for line in out.splitlines() if line.endswith(".py")]


def docstring_lines(text: str) -> set[int]:
    lines: set[int] = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, HOLDS_DOCSTRING) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                lines.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    return lines


def measure_file(formatted: Path, original: Path) -> dict[str, int]:
    text = formatted.read_text(encoding="utf-8")
    prose = docstring_lines(text)
    with_code: set[int] = set()
    tokens = 0
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type in SKIPPED_TOKENS or token.start[0] in prose:
            continue
        tokens += 1
        with_code.update(range(token.start[0], token.end[0] + 1))
    return {"raw_lines": len(original.read_text(encoding="utf-8").splitlines()), "code_lines": len(with_code),
            "tokens": tokens, "docstring_lines": len(prose)}


def measure(area: str) -> dict[str, dict[str, int]]:
    files = tracked(area)
    rows: dict[str, dict[str, int]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        copies = []
        for i, path in enumerate(files):
            copy = Path(tmp) / f"{i}.py"
            shutil.copyfile(path, copy)
            copies.append(copy)
        if copies:
            subprocess.run(["ruff", "format", "--line-length", "120", "--quiet", "--isolated", *map(str, copies)],
                           check=True, timeout=120)
        for path, copy in zip(files, copies, strict=True):
            rows[str(path)] = measure_file(copy, path)
    return rows


COLUMNS = ("raw_lines", "code_lines", "tokens", "docstring_lines")


def main() -> int:
    per_file = {area: measure(area) for area in AREAS}
    totals = {area: {"files": len(rows), **{c: sum(r[c] for r in rows.values()) for c in COLUMNS}}
              for area, rows in per_file.items()}
    if "--json" in sys.argv:
        print(json.dumps({"totals": totals, "files": per_file}, indent=2))
        return 0
    header = f"{'':34} {'files':>5} {'raw':>7} {'code':>7} {'tokens':>8} {'docstr':>7}"
    print(header)
    for area, row in totals.items():
        print(f"{area:34} {row['files']:>5} {row['raw_lines']:>7} {row['code_lines']:>7} {row['tokens']:>8} "
              f"{row['docstring_lines']:>7}")
    if "--files" in sys.argv:
        for rows in per_file.values():
            for name, row in sorted(rows.items(), key=lambda item: -item[1]["code_lines"]):
                print(f"{name:34} {'':>5} {row['raw_lines']:>7} {row['code_lines']:>7} {row['tokens']:>8} "
                      f"{row['docstring_lines']:>7}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
