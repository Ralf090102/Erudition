#!/usr/bin/env python3
"""Whether the daily Mac run has anything new to test. Standard library and the program `gh`.

  daily_mac.py --repo <owner>/<name> --sha <commit> --event <GitHub's name of the event>

A commit isn't tested again once a full run of `Daily Mac` on it was green. A run that skipped the Macs is green too and
is no full one: it has no summary. One started by hand always runs. An answer that can't be read runs everything, since a
run too many costs an hour of Macs and one too few hides a fault.

Writes `covered=true` or `covered=false` to GITHUB_OUTPUT, and why to the log and GitHub's summary of the job."""

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Callable
from typing import Any

GH = ["gh"]
SUMMARY = "mac / Tests summary"
"""The job that ends a full run, as `daily-mac.yml` and `tests.yml` name it."""
UNREADABLE = (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError)


def gh(path: str) -> Any:
    done = subprocess.run([*GH, "api", path], capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=60, check=False)
    if done.returncode:
        raise OSError(done.stderr.strip() or f"gh ended with {done.returncode}")
    return json.loads(done.stdout)


def full_and_green(repo: str, sha: str, ask: Callable[[str], Any]) -> str | None:
    """The address of a run that tested this commit on every Mac and was green."""
    for run in ask(f"repos/{repo}/actions/workflows/daily-mac.yml/runs?head_sha={sha}&per_page=100")["workflow_runs"]:
        if (run["head_sha"], run["status"], run["conclusion"]) != (sha, "completed", "success"):
            continue
        jobs = ask(f"repos/{repo}/actions/runs/{run['id']}/jobs?filter=latest&per_page=100")["jobs"]
        if any((job["name"], job["conclusion"]) == (SUMMARY, "success") for job in jobs):
            return run["html_url"]
    return None


def look(repo: str, sha: str, event: str, ask: Callable[[str], Any]) -> tuple[bool, str]:
    if event == "workflow_dispatch":
        return False, "Started by hand, so everything runs."
    try:
        relied_on = full_and_green(repo, sha, ask)
    except UNREADABLE as error:
        return False, f"GitHub's answer couldn't be read ({type(error).__name__}: {' '.join(str(error).split())[:200]}), so everything runs."
    if relied_on:
        return True, f"Nothing new: {relied_on} ran the whole suite on this commit on every Mac, and was green."
    return False, "No full run of Daily Mac on this commit was green, so everything runs."


def main(argv: list[str], ask: Callable[[str], Any] = gh) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--repo", "--sha", "--event"):
        parser.add_argument(name, required=True)
    given = parser.parse_args(argv)
    covered, why = look(given.repo, given.sha, given.event, ask)
    print(why, flush=True)
    for place, line in (("GITHUB_STEP_SUMMARY", why), ("GITHUB_OUTPUT", f"covered={str(covered).lower()}")):
        if os.environ.get(place):
            with open(os.environ[place], "a", encoding="utf-8") as file:
                file.write(f"{line}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
