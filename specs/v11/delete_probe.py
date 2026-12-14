"""v11's statement-deletion probe (plan A20, ticket 14).

Deletes each statement inside a function body of `erudition/`, one at a
time (the statement becomes `pass`, line numbers kept), runs the tests that
cover it, and records whether any test failed. A deletion no test notices is
either dead code or a behaviour no test pins.

    python specs/v11/delete_probe.py collect            # per-test coverage (~6 min)
    python specs/v11/delete_probe.py run [--workers 5] [--only access.py,hooks.py]
    python specs/v11/delete_probe.py --summary

`collect` runs the suite once under coverage with a context per test.
`run` copies the repo into worker folders (each with its own venv) under
`.erudition-probe/`, and appends one JSON line per statement to
`.erudition-probe/results.jsonl`, so it resumes where it stopped. Run it
without CLAUDE_CONFIG_DIR, like the suite. Stress, smoke and model tests
are left out: a statement only they reach is listed as `slow-only`.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import queue
import shutil
import subprocess
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".erudition-probe"
COVERAGE_JSON = WORK / "coverage.json"
RESULTS = WORK / "results.jsonl"
LEFT_OUT = ("tests/test_stress.py", "tests/test_smoke.py", "tests/test_model_concurrency.py")
# platform: coverage stores per-test contexts through sqlite3.connect, which this test replaces process-wide.
NOT_UNDER_COVERAGE = ("tests/test_search_index.py::test_open_index_raises_search_index_unavailable_without_fts5",)
TEST_TIMEOUT = 600
STATIC = ("uncovered", "subprocess-only")


def collect() -> int:
    WORK.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
    data = WORK / ".coverage"
    env["COVERAGE_FILE"] = str(data)
    subprocess.run(["uv", "run", "--with", "pytest-cov", "pytest", "-q", "-p", "no:cacheprovider",
                    "--cov=erudition", "--cov-context=test", "--cov-report=", "-m", "not stress and not smoke",
                    *[f"--deselect={p}" for p in LEFT_OUT + NOT_UNDER_COVERAGE]], cwd=ROOT, env=env, check=False, timeout=7200)
    subprocess.run(["uv", "run", "--with", "pytest-cov", "coverage", "json", "--show-contexts", "-o",
                    str(COVERAGE_JSON)], cwd=ROOT, env=env, check=True, timeout=600)
    print(f"wrote {COVERAGE_JSON}")
    return 0


def statements(path: Path) -> list[dict]:
    """Every statement in a function body (nested bodies included) that a
    deletion can turn into `pass` alone on its lines."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    tree = ast.parse(text)
    out: list[dict] = []

    def body_lists(node: ast.AST):
        for field in ("body", "orelse", "finalbody"):
            value = getattr(node, field, None)
            if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
                yield value
        for handler in getattr(node, "handlers", []) or []:
            yield handler.body
        for case in getattr(node, "cases", []) or []:
            yield case.body

    def visit(node: ast.AST, in_function: bool) -> None:
        for child in ast.iter_child_nodes(node):
            inside = in_function or isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            visit(child, inside)
        if not in_function and not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return
        for body in body_lists(node):
            for i, stmt in enumerate(body):
                if isinstance(stmt, (ast.Pass, ast.Global, ast.Nonlocal)):
                    continue
                if (i == 0 and isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                        and isinstance(stmt.value.value, str)):
                    continue
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                start, end = stmt.lineno, stmt.end_lineno or stmt.lineno
                first = lines[start - 1]
                if first[: stmt.col_offset].strip() or lines[end - 1][stmt.end_col_offset:].strip(" ;"):
                    continue
                out.append({"file": str(path.relative_to(ROOT)), "start": start, "end": end,
                            "indent": stmt.col_offset, "kind": type(stmt).__name__,
                            "text": first.strip()[:100]})

    visit(tree, False)
    seen: set[tuple[int, int]] = set()
    unique = []
    for s in sorted(out, key=lambda s: (s["start"], s["end"])):
        if (s["start"], s["end"]) not in seen:
            seen.add((s["start"], s["end"]))
            unique.append(s)
    return unique


def covering_tests(cov: dict, stmt: dict) -> tuple[set[str], bool]:
    """(test node ids that ran any line of the statement, whether a line ran
    with no test context: in a subprocess or at import)."""
    entry = cov["files"].get(stmt["file"])
    tests: set[str] = set()
    untagged = False
    if not entry:
        return tests, untagged
    contexts = entry.get("contexts", {})
    for line in range(stmt["start"], stmt["end"] + 1):
        for ctx in contexts.get(str(line), []):
            if not ctx:
                untagged = True
                continue
            tests.add(ctx.rsplit("|", 1)[0])
    return tests, untagged


def probe_id(stmt: dict) -> str:
    return f"{stmt['file']}:{stmt['start']}-{stmt['end']}"


def prepare_worker(n: int) -> Path:
    folder = WORK / f"w{n}"
    if not (folder / ".venv").exists():
        if folder.exists():
            shutil.rmtree(folder)
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True,
                                 timeout=60).stdout.decode().split("\0")
        for rel in filter(None, tracked):
            src = ROOT / rel
            if src.is_file():
                dst = folder / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        subprocess.run(["git", "init", "-q"], cwd=folder, check=True, timeout=60)
        subprocess.run(["uv", "sync", "-q", "--python", "3.11"], cwd=folder, check=True, timeout=600)
    else:
        for rel in (p.relative_to(ROOT) for p in (ROOT / "erudition").glob("*.py")):
            shutil.copy2(ROOT / rel, folder / rel)
    return folder


def run_one(folder: Path, stmt: dict, tests: list[str]) -> dict:
    target = folder / stmt["file"]
    original = target.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    lines[stmt["start"] - 1] = " " * stmt["indent"] + "pass\n"
    for i in range(stmt["start"], stmt["end"]):
        lines[i] = "\n"
    target.write_text("".join(lines), encoding="utf-8")
    args_file = folder / ".probe-args"
    args_file.write_text("\n".join(sorted(tests)) + "\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "VIRTUAL_ENV")}
    # platform: Python reuses a cached .pyc when the source's mtime (whole seconds) and size match, so two
    # same-length deletions in one second would run the earlier one's bytecode.
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    shutil.rmtree(folder / "erudition" / "__pycache__", ignore_errors=True)
    started = time.monotonic()
    try:
        done = subprocess.run([str(folder / ".venv/bin/python"), "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
                               "-p", "no:randomly", f"@{args_file}"], cwd=folder, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=TEST_TIMEOUT)
        code = done.returncode
        tail = (done.stdout.strip().splitlines() or [""])[-1]
    except subprocess.TimeoutExpired:
        code, tail = -1, "timeout"
    finally:
        target.write_text(original, encoding="utf-8")
    verdict = {0: "survived", 1: "killed", -1: "timeout"}.get(code, f"error-{code}")
    return {"id": probe_id(stmt), **stmt, "tests": len(tests), "verdict": verdict, "tail": tail[:160],
            "seconds": round(time.monotonic() - started, 1), "bytecode_safe": True}


def run(workers: int, only: set[str]) -> int:
    cov = json.loads(COVERAGE_JSON.read_text(encoding="utf-8"))
    done = set()
    if RESULTS.exists():
        rows = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines() if line]
        latest = {row["id"]: row for row in rows}
        done = {i for i, row in latest.items() if row.get("bytecode_safe") or row["verdict"] in STATIC}
    jobs: queue.Queue = queue.Queue()
    static = []
    for path in sorted((ROOT / "erudition").glob("*.py")):
        if only and path.name not in only:
            continue
        for stmt in statements(path):
            if probe_id(stmt) in done:
                continue
            tests, untagged = covering_tests(cov, stmt)
            if not tests:
                static.append({"id": probe_id(stmt), **stmt, "tests": 0,
                               "verdict": "subprocess-only" if untagged else "uncovered"})
            else:
                jobs.put((stmt, sorted(tests)))
    lock = threading.Lock()
    with RESULTS.open("a", encoding="utf-8") as out:
        for row in static:
            out.write(json.dumps(row) + "\n")
        out.flush()
        total = jobs.qsize()
        print(f"{total} deletions to run, {len(static)} with no covering test", flush=True)
        count = [0]

        def worker(n: int) -> None:
            folder = prepare_worker(n)
            while True:
                try:
                    stmt, tests = jobs.get_nowait()
                except queue.Empty:
                    return
                row = run_one(folder, stmt, tests)
                with lock:
                    out.write(json.dumps(row) + "\n")
                    out.flush()
                    count[0] += 1
                    if row["verdict"] != "killed" or count[0] % 100 == 0:
                        print(f"[{count[0]}/{total}] {row['verdict']:9} {row['id']} {row['text']}", flush=True)

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    return 0


def summary() -> int:
    rows = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines() if line]
    latest = {row["id"]: row for row in rows}
    counts = Counter(row["verdict"] for row in latest.values())
    print("verdicts:", dict(counts))
    per_file: dict[str, Counter] = defaultdict(Counter)
    for row in latest.values():
        per_file[row["file"]][row["verdict"]] += 1
    for name, c in sorted(per_file.items()):
        print(f"  {name:32} " + "  ".join(f"{k} {v}" for k, v in sorted(c.items())))
    for verdict in ("survived", "timeout", "subprocess-only", "uncovered"):
        listed = sorted((r for r in latest.values() if r["verdict"] == verdict), key=lambda r: (r["file"], r["start"]))
        if listed:
            print(f"\n## {verdict} ({len(listed)})")
            for r in listed:
                print(f"{r['id']}\t{r['kind']}\t{r['text']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", nargs="?", choices=("collect", "run"))
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--only", default="")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    if args.summary:
        return summary()
    if args.action == "collect":
        return collect()
    if args.action == "run":
        return run(args.workers, {n for n in args.only.split(",") if n})
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
