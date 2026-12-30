#!/usr/bin/env python3
"""What a branch's new and changed tests cost, and which of them fail when the machine is busy. Standard library only;
pytest runs them.

  new_tests.py [--base origin/main] [--copies 5] [--workers auto] [--minutes 10]

New or changed is a test function whose source isn't the same where the branch left the base: its decorators, those of
its class, and the tables of the same file that they name count as part of it. They run once, for their times and for
what fails anyway, and then in several copies at once.

It ends with 1 when one of them failed, alone or beside the copies, and when it couldn't look: at a file of tests, or at
all. What the time didn't reach blocks nothing, so the first line says how many cases ran and how often. The report goes
to GitHub's summary of the job, and to the log as plain text."""

from __future__ import annotations

import argparse
import ast
import html
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

MARKS_LEFT_OUT = ("speed", "smoke", "wheels")
MOST_WARNINGS, MOST_SLOW, LONGEST_LINE = 9, 10, 200


class Fault(Exception):
    """The report can't be made."""


# --- what is new --------------------------------------------------------------------------


class Changed(NamedTuple):
    tests: list[str]
    """As pytest names them, without their cases."""
    unread: list[str]
    lines: tuple[int, int]
    """Lines that the branch adds in `tests/` and in `erudition/`."""


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, timeout=60, check=False)
    if done.returncode:
        raise Fault(f"git {args[0]}: {done.stderr.strip() or done.returncode}")
    return done.stdout


def is_a_test_file(rel: str) -> bool:
    path = Path(rel)
    return path.parts[0] == "tests" and path.name.startswith("test_") and path.suffix == ".py"


def functions(text: str) -> dict[str, str]:
    """Each test function of a file, by its name with its class's, and all that counts as its source."""
    module, lines = ast.parse(text), text.split("\n")
    tables = {target.id: node for node in module.body if isinstance(node, (ast.Assign, ast.AnnAssign))
              for target in (node.targets if isinstance(node, ast.Assign) else [node.target]) if isinstance(target, ast.Name)}

    def source(node: ast.stmt, end: int | None = None) -> str:
        begins = min([node.lineno, *(one.lineno for one in getattr(node, "decorator_list", []))])
        return "\n".join(lines[begins - 1:end or node.end_lineno])

    def named_in(nodes: list[ast.expr], known: dict[str, str]) -> dict[str, str]:
        for name in (one.id for node in nodes for one in ast.walk(node) if isinstance(one, ast.Name)):
            if name in tables and name not in known:
                known[name] = source(tables[name])
                named_in([tables[name].value] if tables[name].value else [], known)
        return known

    def tests(body: list[ast.stmt], above: str, before: str, decorators: list[ast.expr]) -> Iterator[tuple[str, str]]:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                all_named = named_in([*decorators, *node.decorator_list], {})
                yield above + node.name, "\n".join([before, source(node), *(all_named[name] for name in sorted(all_named))])
            elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                yield from tests(node.body, f"{above}{node.name}::", before + source(node, node.lineno), [*decorators, *node.decorator_list])

    return dict(tests(module.body, "", "", []))


def changed(root: Path, base: str) -> Changed:
    left = git(root, "merge-base", base, "HEAD").strip()
    named = [rel for rel in git(root, "diff", "--name-only", "--no-renames", "-z", left, "--", "tests").split("\0") if rel]
    named += [rel for rel in git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", "tests").split("\0") if rel]
    files = sorted({rel for rel in named if is_a_test_file(rel)})
    there = set(git(root, "ls-tree", "-r", "--name-only", "-z", left, "--", "tests").split("\0"))
    old: dict[str, dict[str, str]] = {}
    new: dict[str, dict[str, str]] = {}
    unread = []
    for rel in files:
        try:
            old[rel] = functions(git(root, "show", f"{left}:{rel}")) if rel in there else {}
        except SyntaxError:
            old[rel] = {}
        try:
            new[rel] = functions((root / rel).read_text(encoding="utf-8")) if (root / rel).is_file() else {}
        except (SyntaxError, ValueError):
            unread.append(rel)
            new[rel] = {}
    gone = Counter((name, source) for rel in files for name, source in old[rel].items() if name not in new[rel])
    tests = []
    for rel in files:
        for name, source in new[rel].items():
            if old[rel].get(name) == source:
                continue
            if name not in old[rel] and gone[name, source]:
                gone[name, source] -= 1
                continue
            tests.append(f"{rel}::{name}")
    return Changed(tests, unread, (added(root, left, "tests"), added(root, left, "erudition")))


def added(root: Path, left: str, folder: str) -> int:
    counts = [line.split("\t")[0] for line in git(root, "diff", "--numstat", left, "--", folder).splitlines()]
    return sum(int(count) for count in counts if count.isdigit()) + sum(
        len((root / rel).read_bytes().splitlines()) for rel in git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", folder).split("\0") if rel)


# --- running them -------------------------------------------------------------------------


class Ran(NamedTuple):
    took: dict[str, float]
    """Every case that ran to its end, with its seconds."""
    failed: dict[str, str]
    """What each failed case said last, and each file that couldn't be loaded."""
    skipped: dict[str, str]


def read(log: Path) -> Ran:
    ran, seconds, ended = Ran({}, {}, {}), Counter[str](), set[str]()
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if log.exists() else []:
        try:
            report = json.loads(line)
        except ValueError:
            continue
        kind, test = report.get("$report_type"), report.get("nodeid", "")
        if kind == "CollectReport" and report["outcome"] == "failed":
            ran.failed[test] = said_last(report)
        if kind != "TestReport":
            continue
        seconds[test] += report["duration"]
        if report["outcome"] == "failed":
            ran.failed.setdefault(test, said_last(report))
            ended.add(test)
        if report["outcome"] == "skipped":
            place = report.get("longrepr")
            ran.skipped[test] = str(place[2] if isinstance(place, list) and len(place) == 3 else "an expected failure").removeprefix("Skipped: ")
        if report["when"] == "teardown":
            ended.add(test)
    return ran._replace(took={test: seconds[test] for test in seconds if test in ended and test not in ran.skipped})


def said_last(report: dict) -> str:
    """The first line of the error that ended it, which is a traceback's last."""
    told = report.get("longrepr")
    crash = told.get("reprcrash") if isinstance(told, dict) else None
    message = crash["message"] if crash else str(told.get("longrepr", told) if isinstance(told, dict) else told)
    if crash:
        return next((line for line in message.splitlines() if line.strip()), "")
    return last_error(message)


def last_error(text: str) -> str:
    """In what pytest prints: the last of the lines it marks as an error, or the last one."""
    lines = [line for line in text.splitlines() if line.strip()]
    errors = [line[1:].strip() for line in lines if line.startswith("E ")]
    return errors[-1] if errors else lines[-1] if lines else ""


def start(root: Path, folder: Path, tests: list[str], workers: str) -> subprocess.Popen:
    """A run with a temp folder of its own, in a process group of its own."""
    (folder / "temp").mkdir(parents=True)
    env = {**os.environ, **dict.fromkeys(("TMPDIR", "TEMP", "TMP"), str(folder / "temp"))}
    env.pop("GITHUB_STEP_SUMMARY", None)
    with (folder / "said.txt").open("wb") as said:
        return subprocess.Popen(
            [sys.executable, "-P", "-m", "pytest", "-q", f"--numprocesses={workers}", "--dist=loadgroup", "--timeout=300", "-p", "no:cacheprovider",
             "--continue-on-collection-errors", f"--basetemp={folder / 'base'}", f"--report-log={folder / 'log.jsonl'}", *tests],
            cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.STDOUT, start_new_session=os.name != "nt")


def end(run: subprocess.Popen, until: float, log: Path) -> Ran:
    """Wait for it, and at the time end it with all that it started. What it told by then counts: while it is ended, it can take the end of its worker for
    a crash of the test."""
    try:
        run.wait(max(until - time.monotonic(), 0.1))
        return read(log)
    except subprocess.TimeoutExpired:
        told = read(log)
        kill(run)
        return told


def kill(run: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(run.pid)], capture_output=True, stdin=subprocess.DEVNULL, check=False)
    else:
        os.killpg(run.pid, signal.SIGKILL)
    run.wait(30)


COLLECTED = (0, 2, 5)
"""What pytest ends with when it could look: at all files, at all but some, and when it found no test."""


def collected(root: Path, tests: list[str], mark: str | None = None) -> list[str]:
    """The cases of these functions that pytest finds here, with one mark or as an ordinary run takes them."""
    wanted, files = set(tests), sorted({test.partition("::")[0] for test in tests})
    done = subprocess.run([sys.executable, "-P", "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *(["-m", mark] if mark else []), *files],
                          cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=120, check=False)
    if done.returncode not in COLLECTED:
        raise Fault(f"pytest: {last_error(done.stdout + done.stderr) or done.returncode}")
    return [line for line in done.stdout.splitlines() if line.partition("[")[0] in wanted]


# --- the report ---------------------------------------------------------------------------


def plain(text: str) -> str:
    """One line of text in which GitHub's Markdown and HTML find nothing."""
    line = "".join(sign if sign.isprintable() else " " for sign in text)[:LONGEST_LINE]
    return "".join(sign if sign.isalnum() or sign == " " else f"&#{ord(sign)};" for sign in line)


def code(text: str) -> str:
    """In it GitHub makes no `@name` a link to an account."""
    return f"<code>{plain(text)}</code>"


def for_the_log(text: str) -> str:
    """One line that the runner takes for no command: those begin with `::`, or have `##[` in them."""
    line = "".join(sign if sign.isprintable() else " " for sign in text)[:LONGEST_LINE].replace("##[", "# #[")
    return f"| {line}" if line.lstrip().startswith("::") else line


def warning(title: str, text: str) -> str:
    return f"::warning title={title}::{for_the_log(text).replace('%', '%25')}"


def without_folder(test: str) -> str:
    return test.removeprefix("tests/")


def counted(number: int, what: str) -> str:
    return f"{number} {what}{'' if number == 1 else 's'}"


class Case(NamedTuple):
    name: str
    said: str
    times: str = ""


class Results(NamedTuple):
    changed: Changed
    cases: int
    seconds: float
    copies: int
    failed: list[Case]
    under_load: list[Case]
    not_in_time: list[str]
    in_fewer_copies: int
    unread: list[Case]
    not_here: list[str]
    slowest: list[tuple[str, float]]

    def blocks(self) -> bool:
        return bool(self.failed or self.under_load or self.unread)

    def text(self) -> str:
        """In Markdown."""
        tests, erudition = self.changed.lines
        how = "none ran" if not self.cases else f"run once, then in {self.copies} copies at once" if self.copies else "run once, with no time left for the copies"
        out = [f"**New and changed tests: {counted(len(self.changed.tests), 'function')}, {counted(self.cases, 'case')}, {self.seconds:.0f} s** ({how})  ",
               f"Tests +{tests} lines, Erudition +{erudition}."]
        for title, cases in (("Failed", self.failed), ("Failed under load", self.under_load)):
            if cases:
                out += ["", f"**{title}: {len(cases)}**", "", *(f"- {code(without_folder(one.name))}{one.times}: {code(one.said)}" for one in cases)]
        if self.not_in_time:
            out += ["", f"**Not run in time: {len(self.not_in_time)}**", "", *(f"- {code(without_folder(name))}" for name in self.not_in_time)]
        if self.in_fewer_copies:
            out += ["", f"The time was over before {counted(self.in_fewer_copies, 'case')} had run in every copy."]
        if self.unread:
            out += ["", f"**Files that couldn't be read: {len(self.unread)}**", "", *(f"- {code(without_folder(one.name))}: {code(one.said)}" for one in self.unread)]
        if self.slowest:
            out += ["", "**Slowest**", "", "| Case | Seconds |", "|---|---|", *(f"| {code(without_folder(name))} | {took:.2f} |" for name, took in self.slowest)]
        if self.not_here:
            out += ["", f"Not run here: {', '.join(self.not_here)}."]
        return "\n".join(out) + "\n"

    def warnings(self) -> list[str]:
        told = [warning("New test failed", f"{without_folder(one.name)}: {one.said}") for one in self.failed]
        told += [warning("New test failed under load", f"{without_folder(one.name)}{one.times}: {one.said}") for one in self.under_load]
        told += [warning("New test not read", f"{without_folder(one.name)}: {one.said}") for one in self.unread]
        more = len(told) - MOST_WARNINGS
        return told if more <= 0 else [*told[:MOST_WARNINGS], warning("New tests", f"{more} more are in the run's summary")]


def results(root: Path, found: Changed, copies: int, workers: str, until: float, folder: Path) -> Results:
    here = collected(root, found.tests)
    marked = {mark: collected(root, found.tests, mark) for mark in MARKS_LEFT_OUT}
    names = {case.partition("[")[0] for case in here}
    wanted = [test for test in found.tests if test in names]
    lost = [test for test in found.tests if test not in names.union(case.partition("[")[0] for cases in marked.values() for case in cases)]
    once = start(root, folder / "once", [*wanted, *sorted({test.partition("::")[0] for test in lost})], workers) if wanted or lost else None
    first = end(once, until, folder / "once" / "log.jsonl") if once else Ran({}, {}, {})
    beside: list[Ran] = []
    if wanted and until - time.monotonic() > 1:
        runs = [start(root, folder / f"copy-{number}", wanted, workers) for number in range(1, copies + 1)]
        beside = [end(run, until, folder / f"copy-{number}" / "log.jsonl") for number, run in enumerate(runs, 1)]
    unread = [Case(rel, "it doesn't parse") for rel in found.unread] + [Case(rel, said) for rel, said in first.failed.items() if "::" not in rel]
    under_load = []
    for case in here:
        said = [one.failed[case] for one in beside if case in one.failed]
        if said and case not in first.failed:
            under_load.append(Case(case, said[0], f", {len(said)} of {sum(case in one.took for one in beside)} copies"))
    not_here = [f"{count} skipped ({code(why)})" for why, count in Counter(first.skipped.values()).most_common()]
    not_here += [f"{len(cases)} marked {mark}" for mark, cases in marked.items() if cases]
    not_collected = [test for test in lost if test.partition("::")[0] not in {one.name for one in unread}]
    not_here += [f"{counted(len(not_collected), 'function')} that pytest doesn't collect"] if not_collected else []
    asked_for = set(here)
    ran = {case: took for case, took in first.took.items() if case in asked_for}
    return Results(
        found, len(ran), sum(ran.values()), len(beside), [Case(case, said) for case, said in first.failed.items() if case in asked_for], under_load,
        [case for case in here if case not in ran and case not in first.skipped], sum(any(case not in one.took for one in beside) for case in ran), unread, not_here,
        sorted(ran.items(), key=lambda one: -one[1])[:MOST_SLOW])


def report(root: Path, base: str, copies: int, workers: str, minutes: float) -> tuple[str, list[str], bool]:
    """Its text, its warnings, and whether it blocks."""
    until = time.monotonic() + minutes * 60
    found = changed(root, base)
    if not found.tests and not found.unread:
        return "No new or changed tests.\n", [], False
    with tempfile.TemporaryDirectory(prefix="erudition-new-tests-", ignore_cleanup_errors=True) as folder:
        told = results(root, found, copies, workers, until, Path(folder))
    return told.text(), told.warnings(), told.blocks()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--copies", type=int, default=5)
    parser.add_argument("--workers", default="auto")
    parser.add_argument("--minutes", type=float, default=10)
    args = parser.parse_args(argv)
    try:
        text, warnings, blocks = report(Path.cwd(), args.base, args.copies, args.workers, args.minutes)
    except Exception as error:  # noqa: BLE001
        why = str(error) if isinstance(error, Fault) else f"{type(error).__name__}: {error}"
        text, warnings = f"**The report couldn't be made**: {code(why)}\n", [warning("New tests", f"The report couldn't be made: {why}")]
        blocks = True
    if place := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(place, "a", encoding="utf-8", newline="\n") as file:
            file.write(text)
    if os.environ.get("GITHUB_ACTIONS"):
        print(*warnings, sep="\n", flush=True)
    words = html.unescape(re.sub(r"</?code>", "", text))
    print(*(for_the_log(line) for line in words.splitlines()), sep="\n")
    return int(blocks)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
