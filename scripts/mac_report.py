#!/usr/bin/env python3
"""Tells of a run of the whole suite on macOS, which nothing waits for. Standard library and the program `gh`.

  mac_report.py --repo <owner>/<name> --run <the number of the run that it is a job of>

  red     opens an issue with the names of the failed tests, the version and a link. While one is open, it comments there.
          It is assigned to the repo's owner: GitHub tells an assignee, and else only those who watch the repo.
  green   closes the open issue and names the run, unless that issue tells of a later run, or of a commit that isn't in this one.
  neither GitHub only lost a Mac, or somebody ended the run: nobody is told, since it says nothing of a test.

The issue is public, so of the run's own text it holds nothing but the names of tests, and only what looks like one. A part
that failed without naming a test (an install, the upgrade, one that ran out of time) is named itself.

It knows its own issue by the title and by who opened it. A run may be told of twice, by a second attempt or by this job
alone: what stands there already isn't written again. What can't be read or written ends the job with 1, and
the next attempt goes on from what stands there. Once it knows that the run was red, it tells so without the details that it
can't read. A red run that ends after a later commit's green one opens an issue too, which the next green run closes."""

import argparse
import base64
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from collections.abc import Callable, Iterator
from typing import Any, NamedTuple

GH = ["gh"]
TRIES = (2, 10, None)
"""The pauses after a question to GitHub that got no answer. The last one is asked no more."""
PATIENCE = 60
UNREADABLE = (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError, AttributeError, zipfile.BadZipFile)

TITLE, US = "The tests are red on macOS", "github-actions[bot]"
OURS = "mac / "
"""How GitHub begins the names of the jobs that `Daily Mac` takes from tests.yml."""
SUMMARY = f"{OURS}Tests summary"
A_PART = re.compile(r"mac / test \([\w-]+, (3\.\d+), (\d+)\)")
A_TEST = re.compile(r"(tests(?:/\w+)+\.py(?:::\w+)*)(\[.*\])?", re.ASCII | re.DOTALL)
A_PLAIN_CASE = re.compile(r"\[[\w .,:;/+='()-]{1,120}\]", re.ASCII)
VERSION = re.compile(r'^__version__ = "(\d+\.\d+\.\d+)"$', re.MULTILINE)
NAMED = 40

Ask = Callable[..., bytes]


class NotThere(OSError):
    """GitHub answered, and has no such thing."""


class Job(NamedTuple):
    number: int
    name: str
    ended: str
    began_at: str
    steps: tuple[str | None, ...]
    """How each ended, None for one that GitHub knows no end of."""

    @classmethod
    def of(cls, said: dict[str, Any]) -> "Job":
        if said["conclusion"] is None:
            raise ValueError(f"the job {said['name']} hasn't ended")
        return cls(said["id"], said["name"], said["conclusion"], said["started_at"], tuple(step["conclusion"] for step in said["steps"]))

    def part(self) -> str:
        """A run that somebody ended has no report, so what was cancelled ran out of time."""
        return self.name.removeprefix(OURS) + (", ended before it was done" if self.ended == "cancelled" else "")


class Run(NamedTuple):
    """`red`: the jobs that something is wrong with, and `lost`: how many Macs GitHub lost besides."""
    red: tuple[Job, ...] = ()
    lost: int = 0
    of_nobody: str = ""
    """Why nobody is told."""


def gh(path: str, method: str = "GET", fields: dict[str, Any] | None = None) -> bytes:
    """A write is asked for once, since one without an answer may have been taken."""
    # platform: gh refuses to print a log, for its escape sequences, and `--silent` still tells whether there is one
    more = ["--input", "-"] if fields is not None else ["--silent"] if path.endswith("/logs") else []
    given = json.dumps(fields).encode() if fields is not None else b""
    for pause in TRIES if method == "GET" else (None,):
        try:
            done = subprocess.run([*GH, "api", "--method", method, path, *more], capture_output=True, input=given, timeout=PATIENCE, check=False)
            if not done.returncode:
                return done.stdout
            said = done.stderr.decode("utf-8", "replace").strip() or f"gh ended with {done.returncode}"
        except subprocess.TimeoutExpired:
            said = f"no answer within {PATIENCE} s"
        if "HTTP 404" in said:
            raise NotThere(said)
        if pause:
            time.sleep(pause)
    raise OSError(said)


class Repo:
    def __init__(self, name: str, ask: Ask):
        self.name, self.ask = name, ask

    def get(self, path: str) -> Any:
        return json.loads(self.ask(f"repos/{self.name}/{path}"))

    def write(self, method: str, path: str, **fields: str | list[str]) -> Any:
        return json.loads(self.ask(f"repos/{self.name}/{path}", method, fields))

    def link(self, run: int) -> str:
        return f"https://github.com/{self.name}/actions/runs/{run}"

    def is_lost(self, job: Job) -> bool:
        """GitHub lost the machine, by the three signs of `CLAUDE.md`. What GitHub doesn't tell is no sign."""
        if job.ended != "cancelled" or job.steps and None not in job.steps:
            return False
        try:
            self.ask(f"repos/{self.name}/actions/jobs/{job.number}/logs")
        except NotThere:
            return True
        except OSError:
            pass
        return False

    def jobs(self, run: int) -> list[Job]:
        """GitHub's list can lag behind what has ended, and is asked for again."""
        for pause in TRIES:
            listed = [one for one in self.get(f"actions/runs/{run}/jobs?filter=latest&per_page=100")["jobs"] if one["name"].startswith(OURS)]
            if pause is None or all(one["conclusion"] for one in listed):
                break
            time.sleep(pause)
        return [Job.of(one) for one in listed]

    def judged(self, run: int) -> Run:
        jobs = self.jobs(run)
        if not jobs:
            return Run(of_nobody="It tested nothing.")
        [summary] = [job for job in jobs if job.name == SUMMARY]
        if summary.ended == "cancelled" and not summary.steps and not any(job.ended == "failure" for job in jobs):
            return Run(of_nobody="Somebody ended the run.")
        wrong = [job for job in jobs if job is not summary and job.ended not in ("success", "skipped")]
        lost = [job for job in wrong if self.is_lost(job)]
        red = [job for job in wrong if job not in lost] or ([summary] if summary.ended != "success" and not lost else [])
        return Run(tuple(red), len(lost), f"GitHub lost {macs(len(lost))}, and nothing else is wrong." if lost and not red else "")

    def failed_in(self, run: int, job: Job) -> set[str]:
        """The tests that failed in a part of the suite, by the log that it handed in. One from before the job began is an
        earlier attempt's."""
        if not (part := A_PART.fullmatch(job.name)):
            return set()
        name = f"shard-macOS-{part[1]}-{part[2]}"
        listed = self.get(f"actions/runs/{run}/artifacts?name={name}&per_page=100")["artifacts"]
        own = [one for one in listed if one["created_at"] >= job.began_at]
        if not own:
            return set()
        last = max(own, key=lambda one: one["created_at"])
        with zipfile.ZipFile(io.BytesIO(self.ask(f"repos/{self.name}/actions/artifacts/{last['id']}/zip"))) as archive:
            return failed_tests(archive.read("shard.jsonl").decode("utf-8", "replace")) if "shard.jsonl" in archive.namelist() else set()

    def head_of(self, run: int) -> str:
        return str(self.get(f"actions/runs/{run}")["head_sha"])

    def version(self, commit: str) -> str:
        try:
            found = VERSION.search(base64.b64decode(self.get(f"contents/erudition/__init__.py?ref={commit}")["content"]).decode("utf-8"))
        except UNREADABLE:
            found = None
        return f"version {found[1]} at {commit[:8]}" if found else commit[:8]

    def is_in(self, commit: str, later: str) -> bool:
        return self.get(f"compare/{commit}...{later}?per_page=1")["status"] in ("identical", "ahead")

    def open_issue(self) -> dict[str, Any] | None:
        listed = self.get("issues?state=open&creator=github-actions%5Bbot%5D&per_page=100")
        return next((one for one in listed if one["title"] == TITLE and one["user"]["login"] == US and "pull_request" not in one), None)

    def told(self, issue: dict[str, Any]) -> list[str]:
        """What stands in the issue and was written by this job."""
        return [issue["body"] or "", *(comment["body"] for comment in self.comments(issue["number"]) if comment["user"]["login"] == US)]

    def comments(self, issue: int) -> Iterator[dict[str, Any]]:
        page, found = 1, [{}] * 100
        while len(found) == 100:
            found = self.get(f"issues/{issue}/comments?per_page=100&page={page}")
            yield from found
            page += 1


def macs(count: int) -> str:
    return "1 Mac" if count == 1 else f"{count} Macs"


def failed_tests(log: str) -> set[str]:
    """pytest-reportlog's lines. The last one can be cut off when the part ran out of time."""
    failed = set()
    for line in log.splitlines():
        try:
            said = json.loads(line)
        except ValueError:
            continue
        if isinstance(said, dict) and said.get("outcome") == "failed":
            failed.add(str(said.get("nodeid")))
    return failed


def shown(test: str) -> str | None:
    """A test's name as it may stand in public, without a case that could be more than a name. None for what is no test's."""
    found = A_TEST.fullmatch(test)
    if not found:
        return None
    return found[1] + (found[2] if found[2] and A_PLAIN_CASE.fullmatch(found[2]) else "")


def body_of(repo: Repo, run: int, judged: Run, version: str) -> str:
    failed, unread = dict.fromkeys(judged.red, set[str]()), set()
    for job in judged.red:
        try:
            failed[job] = repo.failed_in(run, job)
        except UNREADABLE:
            unread.add(job)
    names = [shown(test) for test in set().union(*failed.values())]
    known = sorted({name for name in names if name})
    lines = [f"- `{name}`" for name in known[:NAMED]]
    lines += [f"- and {len(known) - NAMED} more"] if len(known) > NAMED else []
    lines += [f"- and {names.count(None)} whose names don't look like a test's"] if None in names else []
    without = "; ".join(job.part() + (", whose log can't be read" if job in unread else "") for job, tests in failed.items() if not tests)
    said = [f"The whole suite ran on macOS and was red: {version}.", repo.link(run)]
    said += ["Failed:", "\n".join(lines)] if lines else []
    said += [f"Failed without the name of a test: {without}."] if without else []
    said += [f"GitHub lost {macs(judged.lost)} besides, which says nothing of a test."] if judged.lost else []
    return "\n\n".join(said)


def tell_red(repo: Repo, run: int, judged: Run, version: str) -> str:
    body, issue = body_of(repo, run, judged, version), repo.open_issue()
    if issue is None:
        opened = repo.write("POST", "issues", title=TITLE, body=body, assignees=[repo.name.split("/")[0]])
        return f"Red, which issue {opened['number']} tells now."
    if body in repo.told(issue):
        return f"Red, which issue {issue['number']} tells already."
    repo.write("POST", f"issues/{issue['number']}/comments", body=body)
    return f"Red, which issue {issue['number']} tells now."


def tell_green(repo: Repo, run: int, commit: str, version: str) -> str:
    issue = repo.open_issue()
    if issue is None:
        return "Green, and no issue is open."
    told, number = repo.told(issue), issue["number"]
    runs = {int(one) for text in told for one in re.findall(re.escape(repo.link(0))[:-1] + r"(\d+)", text)}
    if any(one > run for one in runs):
        return f"Green, but issue {number} tells of a later run, so it stays open."
    if not all(repo.is_in(one, commit) for one in {repo.head_of(one) for one in runs}):
        return f"Green, but issue {number} tells of a commit that isn't in this one, so it stays open."
    body = f"Green again: {version}.\n\n{repo.link(run)}"
    if body not in told:
        repo.write("POST", f"issues/{number}/comments", body=body)
    repo.write("PATCH", f"issues/{number}", state="closed")
    return f"Green, so issue {number} is closed."


def tell(repo: Repo, run: int) -> str:
    judged = repo.judged(run)
    if judged.of_nobody:
        return f"{judged.of_nobody} Nobody is told."
    commit = repo.head_of(run)
    version = repo.version(commit)
    return tell_red(repo, run, judged, version) if judged.red else tell_green(repo, run, commit, version)


def main(argv: list[str], ask: Ask = gh) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--run", type=int, required=True)
    given = parser.parse_args(argv)
    try:
        said, code = tell(Repo(given.repo, ask), given.run), 0
    except UNREADABLE as error:
        said, code = f"GitHub's answer couldn't be read ({type(error).__name__}: {' '.join(str(error).split())[:200]}), so this job has to run again.", 1
    print(said, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
            file.write(f"{said}\n")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
