#!/usr/bin/env python3
"""What a run of Tests, or of Speed, has left to test. Standard library, git, and the program `gh`.

  what_to_test.py tests   --repo <owner>/<name> --event <GitHub's name of the event> [--head-ref <a pull request's branch>]
                          [--before <main's commit before a push>] [--only-macos <true, or anything else>]
  what_to_test.py speed   the same
  what_to_test.py prove   the same, and what `tests` said: --asked, --cells, --upgrades, --relied-on;
                          --results "<job>=<its result> ..."
  what_to_test.py hand-in --cells <those that ran>
  what_to_test.py moments --repo <owner>/<name> --event <GitHub's name of the event>

It reads the checkout that GitHub made for the run: its merge of a pull request with `main`, or the push to `main`, with
the parents beside it (`fetch-depth: 2`).

`tests` answers with one of these, as `asked`, and what can't be read or looked up is `everything`: a run too many costs
minutes, one too few hides a fault.

  texts        every file that changed is one of the repo's own texts, so the tests that read those run (`-m texts`)
  nothing      a push, whose very files a green run tested on Windows and Linux with both Pythons
  the rest     a push, whose very files a green run tested in some of those four cells, so the others run
  everything

Which files a run tested is told by git's tree, never by a branch or a date. `hand-in` writes that tree and the cells that
ran into `tested.json`, which the last job of a run hands in. On a push the newest run of the merged branch's last commit
is asked for its file. `speed` does the same for the run of Speed, which hands in its file only when it measured.

`prove` is asked by the last job of Tests, since `nothing` lets a release go out: it looks itself whether the named run was
green, reads its file and compares the tree with its own checkout. Exit 1 when what ran isn't what had to.

`moments` says for the daily run which interrupted operations it plays (tests/moments.py): all that a pull request leaves
out. For Tests the same stands in the answer of `tests`.

`tests`, `speed` and `moments` write their answer to GITHUB_OUTPUT, and why to the log and GitHub's summary of the job."""

import argparse
import datetime as dt
import io
import json
import math
import os
import re
import subprocess
import sys
import time
import zipfile
from collections.abc import Callable, Iterable
from typing import Any, NamedTuple

GH = ["gh"]
TRIES = (2, 10, None)
"""The pauses after a question to GitHub that got no answer. The last one is asked no more."""
TEXTS, NOTHING, REST, EVERYTHING = "texts", "nothing", "the rest", "everything"
RUNNERS = {"Windows": "windows-latest", "Linux": "ubuntu-latest", "macOS": "macos-26-intel"}
ON_MAIN = ("Windows-3.11", "Windows-3.15", "Linux-3.11", "Linux-3.15")
ON_A_PULL_REQUEST = ("Windows-3.11", "Linux-3.11", "Linux-3.15")
ON_MACS = ("macOS-3.11", "macOS-3.15")
"""A cell is a system with a version of Python; in each, its parts together run the whole suite once."""
ON_A_PULL_REQUEST_LINUX_PLAYS = "all"
"""`all` moments of the operations, or `a third`: every kill, and a third of the other ways in turn, by the run's number.
Windows plays the first, the middle and the last moment of each way, where a play takes ten times as long."""
COSTS = {("Linux", "all"): 37, ("Linux", "a third"): 24, ("Windows", "ends"): 62, ("Windows", "all"): 266, ("macOS", "all"): 91}
"""What an operation costs, in seconds of one processor, its workers' idle time in it. All come from
what GitHub measured, raised to today's 288 plays; `ends` is as measured, since it plays as many as before (specs/v26/evidence/moments-cost.md)."""
OF_A_PART, MOST_PARTS = 480, 6
"""What one job takes, whose machine has four processors, and the most jobs for one system: the account runs 20 at once."""
MOST_AT_ONCE = {("Windows", "ends"): 1}
"""How many of its parts one run plays, in turn by the run's number: six pull requests play all six, and each day does."""
OPERATIONS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "operations")
MEASURED = ("Windows-3.11", "Linux-3.15")
PLAIN_FILE = {"000000", "100644"}
"""The modes git gives a plain file, and one that isn't there."""
VERSION_FILE = "erudition/__init__.py"
TESTED = "tested.json"
RELIED_ON_FOR = dt.timedelta(days=2)
"""The same files aren't the same test for ever: most jobs install the newest packages that there are."""
TREE = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
UNREADABLE = (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError, AttributeError, zipfile.BadZipFile)

Ask = Callable[[str], bytes]


class Unsure(Exception):
    """Something that can't be read, looked up or relied on; the message is the reason."""


class Answer(NamedTuple):
    asked: str
    why: str
    cells: tuple[str, ...] = ()
    upgrades: tuple[str, ...] = ()
    relied_on: str = ""


RULES = {f"{folder}/CLAUDE.md" for folder in ("erudition", "erudition/ui_static", "tests", "scripts", ".github")}
"""The rules of each folder. No program is made of them, and the wheel holds none."""


class Change(NamedTuple):
    path: str
    modes: frozenset[str]

    def is_text(self) -> bool:
        """One of the repo's own texts, which no program of it is made of: `specs/**/*.md`, the `.md` files at its root, and `RULES`."""
        is_there = "/" not in self.path or self.path.startswith("specs/") or self.path in RULES
        return self.path.endswith(".md") and is_there and self.modes <= PLAIN_FILE


class Tested(NamedTuple):
    """What a run handed in."""
    tree: str
    cells: tuple[str, ...]


def git(*args: str) -> str:
    try:
        done = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        raise Unsure(f"`git {args[0]}` gave no answer ({type(error).__name__})") from error
    if done.returncode:
        raise Unsure(f"`git {args[0]}` failed ({' '.join(done.stderr.split())[:200]})")
    return done.stdout


def gh(path: str) -> bytes:
    for pause in TRIES:
        done = subprocess.run([*GH, "api", path], capture_output=True, stdin=subprocess.DEVNULL, timeout=60, check=False)
        if not done.returncode:
            return done.stdout
        if pause:
            time.sleep(pause)
    raise OSError(done.stderr.decode("utf-8", "replace").strip() or f"gh ended with {done.returncode}")


def own_tree() -> str:
    return git("rev-parse", "HEAD^{tree}").strip()


def merged() -> tuple[str, str]:
    """The parents of the merge that is checked out: `main` before it, and the branch."""
    parents = git("rev-list", "--parents", "-n1", "HEAD").split()[1:]
    if len(parents) != 2:
        raise Unsure("what is checked out is no merge of a branch into `main`")
    return parents[0], parents[1]


def changes(before: str) -> list[Change]:
    """What `main` got since that commit. A file that moved is a change of both its places."""
    fields = git("diff-tree", "-r", "-z", "--no-renames", before, "HEAD").split("\0")
    return [Change(path, frozenset(raw.removeprefix(":").split(" ")[:2])) for raw, path in zip(fields[::2], fields[1::2], strict=False)]


def are_texts(changed: list[Change]) -> bool:
    return bool(changed) and all(change.is_text() for change in changed)


def newest_run(repo: str, workflow: str, event: str, sha: str, ask: Ask) -> dict[str, Any] | None:
    """The last one that this repo's own copy of a workflow began for a commit."""
    try:
        runs = json.loads(ask(f"repos/{repo}/actions/workflows/{workflow}/runs?head_sha={sha}&per_page=100"))["workflow_runs"]
        return max((run for run in runs if run["head_sha"] == sha and is_own(run, repo, workflow, event)), key=lambda run: run["run_number"], default=None)
    except UNREADABLE as error:
        raise unread(error) from error


def is_own(run: dict[str, Any], repo: str, workflow: str, event: str) -> bool:
    return (run["path"], run["event"], run["head_repository"]["full_name"]) == (f".github/workflows/{workflow}", event, repo)


def is_green(run: dict[str, Any]) -> bool:
    return (run["status"], run["conclusion"]) == ("completed", "success")


def is_of_days_ago(run: dict[str, Any]) -> bool:
    try:
        return dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(run["created_at"].replace("Z", "+00:00")) > RELIED_ON_FOR
    except UNREADABLE as error:
        raise unread(error) from error


def unread(error: Exception) -> Unsure:
    return Unsure(f"GitHub's answer couldn't be read ({type(error).__name__}: {' '.join(str(error).split())[:200]})")


def handed_in(repo: str, run: str, name: str, ask: Ask) -> Tested:
    try:
        listed = json.loads(ask(f"repos/{repo}/actions/runs/{run}/artifacts?name={name}&per_page=100"))["artifacts"]
        kept = [one for one in listed if one["name"] == name and not one["expired"]]
        if not kept:
            raise Unsure(f"run {run} handed in no `{name}`, or GitHub keeps it no longer")
        last = max(kept, key=lambda one: one["created_at"])
        with zipfile.ZipFile(io.BytesIO(ask(f"repos/{repo}/actions/artifacts/{last['id']}/zip"))) as archive:
            given = json.loads(archive.read(TESTED))
        tree, cells = given["tree"], tuple(given["cells"])
        if not TREE.fullmatch(tree) or not cells or not {*cells} <= {*ON_MAIN, *ON_MACS}:
            raise ValueError(given)
    except UNREADABLE as error:
        raise unread(error) from error
    return Tested(tree, cells)


def is_release(given: argparse.Namespace) -> bool:
    return given.event == "pull_request" and given.head_ref.startswith("release/")


def may_change_the_version(given: argparse.Namespace) -> bool:
    try:
        return given.event == "push" and any(change.path == VERSION_FILE for change in changes(given.before))
    except Unsure:
        return True


def cells_of(given: argparse.Namespace) -> tuple[str, ...]:
    """The cells that have to be tested on this occasion."""
    if given.only_macos:
        return ON_MACS
    return ON_A_PULL_REQUEST if given.event == "pull_request" and not is_release(given) else ON_MAIN


def everything(given: argparse.Namespace, why: str = "") -> Answer:
    """`upgrade` runs on macOS too before a version goes out: a fault there is one that the next version can't cure. The whole
    suite runs there after it (`Daily Mac`)."""
    if given.only_macos:
        return Answer(EVERYTHING, why, cells_of(given), ("macOS",))
    return Answer(EVERYTHING, why, cells_of(given), ("Windows", "Linux", *(["macOS"] if is_release(given) or may_change_the_version(given) else [])))


def and_so(reason: Unsure) -> str:
    return f"{str(reason)[0].upper()}{str(reason)[1:]}, so everything runs."


def look(given: argparse.Namespace, ask: Ask, workflow: str = "tests.yml", name: str = "tested", wanted: tuple[str, ...] = ON_MAIN) -> Answer:
    if given.only_macos:
        return everything(given, "The whole suite runs on macOS.")
    try:
        if given.event == "pull_request":
            if are_texts(changes(merged()[0])):
                return Answer(TEXTS, "Only texts changed, so the tests that read them run.")
            return everything(given, "More than texts changed, so everything runs.")
        return look_at_a_push(given, ask, workflow, name, wanted)
    except Unsure as reason:
        return everything(given, and_so(reason))


def look_at_a_push(given: argparse.Namespace, ask: Ask, workflow: str, name: str, wanted: tuple[str, ...]) -> Answer:
    before, branch = merged()
    if given.event != "push" or before != given.before:
        raise Unsure("this is no push of one merge")
    if are_texts(changes(before)):
        look_at_what_was_there(given.repo, workflow, before, ask)
        return Answer(TEXTS, "Only texts changed, so the tests that read them run.")
    run = newest_run(given.repo, workflow, "pull_request", branch, ask)
    if run is None:
        raise Unsure("no run of the merged branch's last commit is known")
    if not is_green(run):
        raise Unsure(f"the merged branch's last run isn't green ({run['html_url']})")
    if is_of_days_ago(run):
        raise Unsure(f"the merged branch's last run is from days ago, and packages may be newer now ({run['html_url']})")
    tested = handed_in(given.repo, run["id"], name, ask)
    if tested.tree != own_tree():
        raise Unsure(f"the merged branch's last run had other files, since `main` had moved ({run['html_url']})")
    left = tuple(cell for cell in wanted if cell not in tested.cells)
    if left and (left == wanted or may_change_the_version(given)):
        raise Unsure(f"the merged branch's last run lacks {', '.join(left)} ({run['html_url']})")
    if left:
        return Answer(REST, f"{run['html_url']} was green for these very files, so only {', '.join(left)} is left.", left, relied_on=str(run["id"]))
    return Answer(NOTHING, f"{run['html_url']} was green for these very files, so nothing is left.", relied_on=str(run["id"]))


def look_at_what_was_there(repo: str, workflow: str, before: str, ask: Ask) -> None:
    """Texts are tested alone only on top of code that a run on `main` tested and was green. A merge that a workflow made
    with its own token starts no run there, so the next one has to test it. And a run that still goes on may end red, after
    these texts were green on top of it and the next ones relied on that."""
    run = newest_run(repo, workflow, "push", before, ask)
    if run is None or not is_green(run):
        raise Unsure("only texts changed, but no green run on `main` tested what was there before them")


def shards(given: argparse.Namespace) -> dict[str, int]:
    """Into how many parts each system's cells are split. An ordinary pull request has one cell of Windows, in ten."""
    return {"Windows": 10 if cells_of(given) == ON_A_PULL_REQUEST else 6, "Linux": 3, "macOS": 6}


def operations_there(folder: str | os.PathLike[str] = OPERATIONS) -> int:
    """How many operations `tests/moments.py` plays, by the lists of what they write."""
    names = set()
    for name in os.listdir(folder):
        if name.endswith(".seen"):
            with open(os.path.join(folder, name), encoding="utf-8") as file:
                names |= {line.rstrip("\n").split("\t")[1] for line in file if "\t" in line}
    return len(names)


def played_in(what: Iterable[tuple[str, str]], folder: str | os.PathLike[str] = OPERATIONS) -> list[dict[str, Any]]:
    """The matrix of the jobs that play them: for each system and which moments as many as the operations there are need."""
    found, run = [], int(os.environ.get("GITHUB_RUN_NUMBER") or 0)
    for system, which in what:
        parts = min(MOST_PARTS, max(1, math.ceil(operations_there(folder) * COSTS[system, which] / OF_A_PART)))
        its_name = f"third-{run % 3}" if which == "a third" else which
        at_once = min(parts, MOST_AT_ONCE.get((system, which), parts))
        found += [{"os": RUNNERS[system], "which": its_name, "part": part, "parts": parts}
                  for part in sorted((run * at_once + one) % parts + 1 for one in range(at_once))]
    return found


def left_out(moments: str) -> list[str]:
    """What the log of `look` says of the parts that another run plays."""
    there: dict[tuple[str, int], list[str]] = {}
    for one in json.loads(moments)["include"]:
        there.setdefault((one["os"], one["parts"]), []).append(str(one["part"]))
    names = {runner: system for system, runner in RUNNERS.items()}
    return [f"The interrupted operations on {names[runner]}: part{'s' * (len(its) > 1)} {' and '.join(its)} of {parts} {'are' if len(its) > 1 else 'is'} "
            "played here, in turn by the run's number. All are played each day." for (runner, parts), its in there.items() if len(its) < parts]


def moments_of(given: argparse.Namespace) -> list[tuple[str, str]]:
    """What a run of Tests plays that tests everything."""
    if given.only_macos:
        return [("macOS", "all")]
    return [("Linux", "all"), ("Windows", "all")] if is_release(given) else [("Linux", ON_A_PULL_REQUEST_LINUX_PLAYS), ("Windows", "ends")]


def moments_of_a_day() -> list[tuple[str, str]]:
    return [*([("Linux", "all")] if ON_A_PULL_REQUEST_LINUX_PLAYS != "all" else []), ("Windows", "all")]


def matrix(entries: list[dict[str, Any]]) -> str:
    return json.dumps({"include": entries})


def for_the_jobs(answer: Answer, given: argparse.Namespace) -> dict[str, str]:
    """`tests` is the matrix of the job `test`, one entry a part; `cells` says the same to the summary, as `<cell>/<parts>`."""
    of = shards(given)
    parts = [{"os": RUNNERS[system], "python-version": python, "shard": shard}
             for system, python in (cell.split("-") for cell in answer.cells) for shard in range(1, of[system] + 1)]
    return {"asked": answer.asked, "cells": " ".join(f"{cell}/{of[cell.split('-')[0]]}" for cell in answer.cells), "tests": matrix(parts),
            "shards": json.dumps({RUNNERS[system]: count for system, count in of.items()}),
            "upgrades": json.dumps([RUNNERS[system] for system in answer.upgrades]), "relied-on": answer.relied_on,
            "moments": matrix(played_in(moments_of(given)) if answer.asked == EVERYTHING else [])}


def is_measured(given: argparse.Namespace, ask: Ask) -> tuple[bool, str]:
    if given.event == "pull_request":
        return (True, "A release is measured before it is merged.") if is_release(given) else (
            False, "Speed isn't measured on this pull request. main's next run of it measures what it changes.")
    answer = look(given, ask, "speed.yml", "measured", MEASURED)
    return answer.asked not in (TEXTS, NOTHING), "Only texts changed, so nothing is measured." if answer.asked == TEXTS else answer.why


ENDS = {
    EVERYTHING: "look=success test=success texts=skipped smoke=success upgrade=success walks=success moments=success",
    REST: "look=success test=success texts=skipped smoke=success upgrade=skipped walks=skipped moments=skipped",
    NOTHING: "look=success test=skipped texts=skipped smoke=success upgrade=skipped walks=skipped moments=skipped",
    TEXTS: "look=success test=skipped texts=success smoke=success upgrade=skipped walks=skipped moments=skipped",
}
"""How the jobs end that the summary needs. `smoke` is a required check, so it reports always, if only that it had nothing to do."""
ENDS_ON_MACS = "look=success test=success texts=skipped smoke=skipped upgrade=success walks=skipped moments=success"


def prove(given: argparse.Namespace, ask: Ask) -> list[str]:
    """What speaks against taking this run for one that tested what it had to."""
    if given.asked not in ENDS:
        return [f"`look` said {given.asked!r}, which is no answer"]
    problems = []
    wanted = ENDS_ON_MACS if given.only_macos else ENDS[given.asked]
    if given.results.split() != wanted.split():
        problems.append(f"the jobs ended otherwise than asked\n  wanted {wanted}\n  found  {given.results}")
    ran = without_parts(given.cells)
    try:
        if given.asked == EVERYTHING:
            whole = everything(given)
            if (ran, given.upgrades) != (whole.cells, json.dumps([RUNNERS[system] for system in whole.upgrades])):
                problems.append(f"everything is {' '.join(whole.cells)} with upgrades on {', '.join(whole.upgrades)}, and `look` asked for {given.cells} with {given.upgrades}")
        elif given.only_macos:
            problems.append(f"a run on macOS alone was asked for {given.asked}")
        elif given.asked == TEXTS:
            if ran or not are_texts(changes(merged()[0])):
                problems.append("more than texts changed")
        else:
            problems += prove_what_was_taken_over(given, ran, ask)
    except Unsure as reason:
        problems.append(str(reason))
    return problems


def prove_what_was_taken_over(given: argparse.Namespace, ran: tuple[str, ...], ask: Ask) -> list[str]:
    if given.event != "push":
        return [f"only a push may leave out what another run tested, and this is a {given.event}"]
    try:
        run = json.loads(ask(f"repos/{given.repo}/actions/runs/{given.relied_on}"))
        counts = is_own(run, given.repo, "tests.yml", "pull_request") and is_green(run)
    except UNREADABLE as error:
        raise unread(error) from error
    tested, own = handed_in(given.repo, given.relied_on, "tested", ask), own_tree()
    problems = []
    if not counts:
        problems.append(f"run {given.relied_on} is no green one of a pull request in this repo")
    if tested.tree != own:
        problems.append(f"run {given.relied_on} tested the tree {tested.tree}, and this one is {own}")
    if missing := [cell for cell in ON_MAIN if cell not in (*tested.cells, *ran)]:
        problems.append(f"nobody tested {', '.join(missing)}")
    if twice := [cell for cell in ran if cell in tested.cells]:
        problems.append(f"{', '.join(twice)} ran, though run {given.relied_on} had tested it")
    if ran and may_change_the_version(given):
        problems.append("a push that changes the version leaves out nothing but what a release's own run tested in full")
    return problems


def without_parts(cells: str) -> tuple[str, ...]:
    return tuple(cell.split("/")[0] for cell in cells.split())


def tell(why: str, handed_on: dict[str, str]) -> None:
    print(why, flush=True)
    for place, lines in (("GITHUB_STEP_SUMMARY", [why]), ("GITHUB_OUTPUT", [f"{name}={value}" for name, value in handed_on.items()])):
        if os.environ.get(place):
            with open(os.environ[place], "a", encoding="utf-8") as file:
                file.writelines(f"{line}\n" for line in lines)


def main(argv: list[str], ask: Ask = gh) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    jobs = parser.add_subparsers(dest="job", required=True)
    for job in ("tests", "speed", "moments", "prove"):
        one = jobs.add_parser(job)
        for name in ("--repo", "--event"):
            one.add_argument(name, required=True)
        for name in ("--head-ref", "--before"):
            one.add_argument(name, default="")
        one.add_argument("--only-macos", type=lambda said: said == "true", default=False)
        if job == "prove":
            for name in ("--asked", "--cells", "--upgrades", "--relied-on", "--results"):
                one.add_argument(name, required=True)
    jobs.add_parser("hand-in").add_argument("--cells", required=True)
    given = parser.parse_args(argv)
    if given.job == "hand-in":
        with open(TESTED, "w", encoding="utf-8") as file:
            json.dump(Tested(own_tree(), without_parts(given.cells))._asdict(), file)
    elif given.job == "prove":
        problems = prove(given, ask)
        for problem in problems or [f"what ran is what had to ({given.asked})"]:
            print(problem, flush=True)
        return 1 if problems else 0
    elif given.job == "speed":
        measured, why = is_measured(given, ask)
        tell(why, {"is-measured": str(measured).lower()})
    elif given.job == "moments":
        tell("Every moment of every operation is played.", {"moments": matrix(played_in(moments_of_a_day()))})
    else:
        answer = look(given, ask)
        handed_on = for_the_jobs(answer, given)
        tell("\n".join([answer.why, *left_out(handed_on["moments"])]), handed_on)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
