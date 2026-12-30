#!/usr/bin/env python3
"""Release checks that run on every PR and on the Release run. Standard library only.

  release_check.py pr --base <sha> --head-ref <branch>
  release_check.py wheel [--expect-version <v>] [--root <tree>]
  release_check.py decide --trigger {workflow_run,dispatch} --sha <sha> [--pulls <file>]
                          [--runs <file>] [--run-id <id>] [--now <iso>]

`pr` proves a PR leaves `__version__` alone or is a new release on `release/<version>`.
`wheel` builds the package and imports it from a fresh venv (needs `pip install build`).
`decide` gathers the facts about a commit on main and says whether the Release run publishes, does
nothing, or fails; `--pulls` is the JSON of `gh api repos/<repo>/commits/<sha>/pulls`. A dispatch
publishes only a release merge: a commit whose merged PR is `release/*`, or that changes `__version__`,
and only one whose own Tests run on main was green.
`--runs` is the JSON of `gh api repos/<repo>/actions/runs?branch=main`, read on a dispatch, which publishes
nothing without it, and when an ordinary merge sits on an untagged release merge; without it that release
merge counts as over, so the result is red.
The helpers (`read_version`, `pypi_has`, `remote_tag_commit`) are importable by path."""

import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import NamedTuple

PYPI_URL = "https://pypi.org/pypi/erudition-mcp/{version}/json"
PYPI_TIMEOUT = 15
GIT_TIMEOUT = 60
VERSION_FILE = "erudition/__init__.py"
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
VERSION_LINE = re.compile(r'^__version__ = "(.*)"$', re.MULTILINE)


class Unreachable(Exception):
    """A lookup that could not answer (PyPI timeout, 5xx, DNS; origin unreadable)."""


class Failed(Exception):
    """A rule failed; the message is the whole output line."""


def say(message: str) -> None:
    print(f"release-check: {message}", flush=True)


def read_version(text: str) -> str | None:
    match = VERSION_LINE.search(text)
    return match.group(1) if match else None


def as_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def run_git(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=GIT_TIMEOUT, check=False
    )


def pypi_has(version: str, opener=urllib.request.urlopen) -> bool:
    """True when erudition-mcp <version> is on PyPI (yanked counts), False on 404, else Unreachable.

    `opener(url, timeout=...)` returns a context manager with `.status`, as `urllib.request.urlopen` does."""
    url = PYPI_URL.format(version=version)
    try:
        with opener(url, timeout=PYPI_TIMEOUT) as response:
            status = response.status
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise Unreachable(f"HTTP {error.code}") from error
    except urllib.error.URLError as error:
        raise Unreachable(str(error.reason)) from error
    except OSError as error:  # TimeoutError and socket errors
        raise Unreachable(str(error) or type(error).__name__) from error
    if status == 200:
        return True
    raise Unreachable(f"HTTP {status}")


def remote_tag_commit(tag: str, cwd: Path | None = None) -> str | None:
    """The commit `tag` points at on origin (peeled through an annotated tag), or None when absent."""
    ref = f"refs/tags/{tag}"
    try:
        result = run_git("ls-remote", "origin", ref, f"{ref}^{{}}", cwd=cwd)
    except subprocess.TimeoutExpired as error:
        raise Unreachable(f"git ls-remote timed out after {error.timeout}s") from error
    if result.returncode != 0:
        raise Unreachable(f"git ls-remote: {result.stderr.strip() or result.returncode}")
    found: dict[str, str] = {}
    for line in result.stdout.splitlines():
        sha, _, name = line.partition("\t")
        found[name] = sha
    return found.get(f"{ref}^{{}}") or found.get(ref)


def base_version(base: str, root: Path) -> str | None:
    result = run_git("show", f"{base}:{VERSION_FILE}", cwd=root)
    if result.returncode != 0:
        raise Failed(f"cannot read {VERSION_FILE} at {base}: {result.stderr.strip()}")
    return read_version(result.stdout)


def check_pr(base: str, head_ref: str, root: Path, opener) -> str:
    """Run the rules in order, printing one line per rule checked; return the summary or raise Failed."""
    head = read_version((root / VERSION_FILE).read_text(encoding="utf-8"))
    old = base_version(base, root)
    changed = head != old
    release = head_ref.startswith("release/")

    for label, version in (("head", head), ("base", old)):
        if label == "base" and not changed:
            continue
        if version is None or not SEMVER.match(version):
            raise Failed(f'__version__ "{version}" is not X.Y.Z')
    assert head is not None and old is not None
    say(f"version format ok ({head})")

    if changed and not release:
        raise Failed(f"__version__ changed ({old} → {head}) outside a release/<version> branch")
    if release and not changed:
        raise Failed(f"a release/* branch must change __version__ (still {head})")
    if release:
        if head_ref != f"release/{head}":
            raise Failed(f"branch {head_ref} sets __version__ to {head}")
        say(f"branch {head_ref} matches version")
    if not changed:
        return f"version unchanged at {head}"

    if as_tuple(head) <= as_tuple(old):
        raise Failed(f"__version__ goes from {old} to {head}; it must go up")
    say(f"version goes up ({old} → {head})")

    try:
        tagged = remote_tag_commit(f"v{head}", cwd=root)
    except Unreachable as error:
        raise Failed(f"origin unreachable ({error}); rerun the job") from error
    if tagged is not None:
        raise Failed(f"tag v{head} already exists")
    say(f"tag v{head} is free")

    try:
        on_pypi = pypi_has(head, opener)
    except Unreachable as error:
        raise Failed(f"PyPI unreachable ({error}); rerun the job") from error
    if on_pypi:
        raise Failed(f"erudition-mcp {head} is already on PyPI")
    say(f"erudition-mcp {head} is not on PyPI")
    return f"new release {old} → {head}"


def pr_command(args: argparse.Namespace, opener) -> int:
    try:
        summary = check_pr(args.base, args.head_ref, Path.cwd(), opener)
    except Failed as error:
        say(str(error))
        return 1
    say(f"ok ({summary})")
    return 0


FULL_SHA = re.compile(r"^[0-9a-f]{40}$")


class Facts(NamedTuple):
    sha: str
    version: str
    tag_sha: str | None
    on_pypi: bool
    pr_head: str | None
    pr_number: int | None
    trigger: str  # "workflow_run" or "dispatch"
    changes_version: bool = False  # the commit's __version__ differs from its first parent's
    released_from: str | None = None  # the main commit that last changed __version__, when it is an earlier one
    inside_pr: tuple[int, str] | None = None  # (number, merge sha) of a merged PR holding this commit, not merged at it
    release_pending: bool = False  # released_from may still publish (see release_pending)
    untested: str | None = None  # why a dispatch may not take this commit for one that Tests passed on main


class Decision(NamedTuple):
    action: str  # "publish", "none" or "error"
    sha: str
    version: str
    reason: str


def decide(facts: Facts) -> Decision:
    """The Release run's decision table (specs/v8 ticket 02), a pure function of the facts."""
    v, x, sha = f"v{facts.version}", facts.version, facts.sha
    release_pr = (facts.pr_head or "").startswith("release/")
    inside = facts.inside_pr if facts.trigger == "dispatch" and not release_pr else None
    release = release_pr or (facts.trigger == "dispatch" and inside is None and facts.changes_version)
    if facts.tag_sha == sha:
        action, reason = ("none", f"{v} already released at this commit") if facts.on_pypi else (
            "error", f"tag {v} exists but PyPI has no {x}; investigate")
    elif facts.tag_sha is not None:
        if release and facts.trigger == "workflow_run":
            action, reason = "error", f"release PR #{facts.pr_number} merged but {v} already exists at {facts.tag_sha}; open a new release PR"
        else:
            action, reason = "none", f"no new version ({v} at {facts.tag_sha})"
    elif release and facts.trigger == "dispatch" and facts.untested:
        action, reason = "error", f"dispatch sha {sha[:7]} publishes nothing: {facts.untested}"
    elif release:
        action, reason = "publish", f"releasing {x}"
    elif inside is not None:
        action, reason = "error", f"dispatch sha {sha[:7]} is inside PR #{inside[0]}, not its merge; dispatch on {inside[1][:7]}"
    elif facts.trigger == "dispatch":
        action, reason = "error", (f"dispatch sha {sha[:7]} is not a release merge (it doesn't change __version__); "
                                   "dispatch on the release merge")
    elif facts.released_from is not None and facts.release_pending:
        action, reason = "none", (f"{v} is released from {facts.released_from[:7]} "
                                  "(its own Release run publishes it; dispatch there if that run failed)")
    elif facts.released_from is not None:
        made = facts.released_from[:7]
        state = f"{x} is on PyPI but untagged" if facts.on_pypi else f"{v} is unpublished"
        action, reason = "error", f"{state} and its release merge {made} has no run pending: dispatch Release on {made}"
    elif not facts.on_pypi:
        action, reason = "error", f"{v} is unpublished: dispatch Release on the release merge"
    else:
        action, reason = "error", f"{x} is on PyPI but untagged: dispatch Release on the release merge"
    return Decision(action, sha, x, reason)


def check_dispatch_sha(sha: str, root: Path) -> None:
    """A dispatch sha must be a full lowercase commit id that is an ancestor of origin/main."""
    refusal = Failed(f"dispatch sha {sha} is not a full commit on main")
    if not FULL_SHA.match(sha):
        raise refusal
    if run_git("merge-base", "--is-ancestor", sha, "origin/main", cwd=root).returncode != 0:
        raise refusal


def merged_into_main(pulls_text: str) -> list[tuple[str, int, str]]:
    """(head ref, number, merge commit) of each PR in a commits/<sha>/pulls response that merged into main."""
    try:
        pulls = json.loads(pulls_text)
        if not isinstance(pulls, list):
            raise ValueError("not a list")
        return [(pull["head"]["ref"], int(pull["number"]), str(pull["merge_commit_sha"]))
                for pull in pulls if pull["merged_at"] and pull["base"]["ref"] == "main"]
    except (ValueError, KeyError, TypeError) as error:
        raise Unreachable(f"unreadable pulls response ({error})") from error


def pr_for(pulls_text: str, sha: str) -> tuple[str, int] | None:
    """(head ref, number) of the merged PR into main whose merge commit is `sha`, else None."""
    return next(((head, number) for head, number, merge in merged_into_main(pulls_text) if merge == sha), None)


def containing_pr(pulls_text: str, sha: str) -> tuple[int, str] | None:
    """(number, merge commit) of a merged PR into main that holds `sha` without being merged at it (an earlier
    commit of a rebase merge), else None. None as well when some PR's merge commit is `sha`."""
    merged = merged_into_main(pulls_text)
    if any(merge == sha for _, _, merge in merged):
        return None
    return next(((number, merge) for _, number, merge in merged), None)


def changes_version(sha: str, version: str, root: Path) -> bool:
    """Whether `sha` sets `__version__` to something other than its first parent's (a root commit does).
    Raises Failed when git can't say, including a shallow clone's boundary, whose parents are cut off."""
    listed = run_git("rev-list", "--parents", "-n1", sha, cwd=root)
    if listed.returncode != 0:
        raise Failed(f"cannot read the parents of {sha}: {listed.stderr.strip() or listed.returncode}")
    parents = listed.stdout.split()[1:]
    if not parents:
        shallow = run_git("rev-parse", "--is-shallow-repository", cwd=root)
        if shallow.returncode != 0:
            raise Failed(f"cannot tell whether the clone is shallow: {shallow.stderr.strip() or shallow.returncode}")
        if shallow.stdout.strip() != "false":
            raise Failed(f"{sha} shows no parents in a shallow clone; check out with fetch-depth: 0")
        return True
    return base_version(parents[0], root) != version


def released_from(sha: str, root: Path) -> str | None:
    """The commit on `sha`'s first-parent line that last changed `__version__`, when it is a proper
    ancestor of `sha`; None when it is `sha` itself or git can't say. First-parent, so a merge commit
    release is found as the merge, not as the release branch's own commit."""
    result = run_git("log", "-1", "--first-parent", "--format=%H", "-G__version__", sha, "--", VERSION_FILE, cwd=root)
    found = result.stdout.strip()
    if result.returncode != 0 or not FULL_SHA.match(found) or found == sha:
        return None
    return found


RELEASE_RUN_GRACE = dt.timedelta(minutes=10)
# A workflow with a `run-name` reports that title as the run's `name`, so runs are told apart by file.
TESTS_WORKFLOW, RELEASE_WORKFLOW = ".github/workflows/tests.yml", ".github/workflows/release.yml"


def tests_on_main(runs_text: str, sha: str) -> list[dict]:
    """The runs of Tests that a push of `sha` to main began, newest first. `runs_text` is the JSON of
    `actions/runs?branch=main`, which GitHub cuts off after the newest hundred runs."""
    if not runs_text.strip():
        raise Unreachable("unreadable runs response (empty: the actions/runs fetch failed, see its step)")
    try:
        return [r for r in json.loads(runs_text)["workflow_runs"] if r["path"] == TESTS_WORKFLOW and r["event"] == "push" and r["head_sha"] == sha]
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise Unreachable(f"unreadable runs response ({error})") from error


def why_untested(runs_text: str, sha: str) -> str | None:
    """Why `sha` can't be taken for a commit that Tests passed on main; None when it can."""
    try:
        tests = tests_on_main(runs_text, sha)
        if not tests:
            return "no Tests run of it is among the newest runs on main that GitHub lists"
        if tests[0]["status"] != "completed":
            return "its Tests run on main hasn't ended"
        return None if tests[0]["conclusion"] == "success" else f"its Tests run on main ended as {tests[0]['conclusion']}"
    except (Unreachable, KeyError) as error:
        return f"the list of runs can't be read ({error})"


def release_pending(runs_text: str, release_sha: str, own_run_id: int, now: str) -> bool:
    """Whether the release merge `release_sha` may still publish: its push Tests run is unfinished, or
    passed within RELEASE_RUN_GRACE of `now` (GitHub creates the Release run after it), or a Release run
    of its own is unfinished. A `workflow_run` run's head_sha is main's tip at its start, so a Release
    run names its commit in its title (`Release <sha>`). A merge older than the listing is over."""
    tests = tests_on_main(runs_text, release_sha)
    try:
        runs = json.loads(runs_text)["workflow_runs"]
        if tests and tests[0]["status"] != "completed":
            return True
        if tests and tests[0]["conclusion"] == "success":
            finished = dt.datetime.fromisoformat(tests[0]["updated_at"].replace("Z", "+00:00"))
            if dt.datetime.fromisoformat(now.replace("Z", "+00:00")) - finished < RELEASE_RUN_GRACE:
                return True
        return any(r["path"] == RELEASE_WORKFLOW and r["id"] != own_run_id and r["status"] != "completed"
                   and r["display_title"] == f"Release {release_sha}" for r in runs)
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise Unreachable(f"unreadable runs response ({error})") from error


def gather_facts(trigger: str, sha: str, root: Path, opener, pulls_text: str | None,
                 runs_text: str | None = None, own_run_id: int = 0, now: str = "") -> Facts:
    """Collect the facts for `decide`. Raises Failed (unreadable version) or Unreachable (PyPI, origin, gh)."""
    version = base_version(sha, root)
    if version is None or not SEMVER.match(version):
        raise Failed(f'__version__ "{version}" at {sha} is not X.Y.Z')
    tag_sha = remote_tag_commit(f"v{version}", cwd=root)
    try:
        on_pypi = pypi_has(version, opener)
    except Unreachable as error:
        raise Unreachable(f"PyPI unreachable ({error})") from error
    pr = pr_for(pulls_text or "[]", sha)
    changed = trigger == "dispatch" and changes_version(sha, version, root)
    made = released_from(sha, root)
    reads_runs = (trigger == "workflow_run" and tag_sha is None and made is not None and runs_text is not None
                  and not (pr[0] if pr else "").startswith("release/"))
    pending = reads_runs and release_pending(runs_text or "", made or "", own_run_id, now)
    untested = why_untested(runs_text or "", sha) if trigger == "dispatch" else None
    return Facts(sha, version, tag_sha, on_pypi, pr[0] if pr else None, pr[1] if pr else None, trigger, changed,
                 made, containing_pr(pulls_text or "[]", sha), pending, untested)


def write_outputs(decision: Decision) -> None:
    """Job outputs and summary; each value is a validated sha or version, or our own reason text."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as out:
            for key in ("action", "sha", "version", "reason"):
                out.write(f"{key}={getattr(decision, key)}\n")
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as out:
            out.write(f"### Release: {decision.action}\n\n{decision.reason}\n")


def decide_command(args: argparse.Namespace, opener) -> int:
    root = Path.cwd()
    try:
        if args.trigger == "dispatch":
            check_dispatch_sha(args.sha, root)
        elif not FULL_SHA.match(args.sha):
            raise Failed(f"workflow_run sha {args.sha} is not a full commit id")
        pulls = Path(args.pulls).read_text(encoding="utf-8") if args.pulls else None
        runs = Path(args.runs).read_text(encoding="utf-8") if args.runs else None
        now = args.now or dt.datetime.now(dt.timezone.utc).isoformat()
        decision = decide(gather_facts(args.trigger, args.sha, root, opener, pulls, runs, args.run_id, now))
    except Failed as error:
        say(str(error))
        return 1
    except Unreachable as error:
        say(f"{error}; rerun the job")
        return 1
    except subprocess.TimeoutExpired as error:
        say(f"`{' '.join(map(str, error.cmd[:4]))}` timed out after {error.timeout}s; rerun the job")
        return 1
    write_outputs(decision)
    say(f"{decision.action}: {decision.reason}" if decision.action != "error" else decision.reason)
    return 1 if decision.action == "error" else 0


def checked(argv: list[str], timeout: int, **kwargs) -> subprocess.CompletedProcess:
    result = subprocess.run(
        argv, capture_output=True, text=True, encoding="utf-8", timeout=timeout, check=False, **kwargs
    )
    if result.returncode != 0:
        raise Failed(f"`{' '.join(argv[:4])}` exited {result.returncode}: {(result.stderr or result.stdout).strip()[-800:]}")
    return result


def clear_dist(dist: Path) -> None:
    """Empty `dist/` of files and folders alike; Failed when something can't go."""
    try:
        for stale in sorted(dist.glob("*")):
            if stale.is_dir() and not stale.is_symlink():
                shutil.rmtree(stale)
            else:
                stale.unlink()
    except OSError as error:
        raise Failed(f"cannot clear dist/ ({error})") from error


def wheel_command(args: argparse.Namespace) -> int:
    root = Path(args.root) if args.root else Path(__file__).resolve().parent.parent
    tree = args.expect_version or read_version((root / VERSION_FILE).read_text(encoding="utf-8"))
    try:
        clear_dist(root / "dist")
        checked([sys.executable, "-m", "build"], 600, cwd=root)
        wheels = sorted(glob.glob(str(root / "dist" / "*.whl")))
        if len(wheels) != 1:
            raise Failed(f"expected one wheel in dist/, found {len(wheels)}")
        say(f"built {Path(wheels[0]).name}")
        with tempfile.TemporaryDirectory() as tmp:
            venv = Path(tmp) / "venv"
            vault = Path(tmp) / "vault"
            vault.mkdir()
            checked([sys.executable, "-m", "venv", str(venv)], 300)
            # platform: a venv's interpreter is Scripts\python.exe on Windows, bin/python elsewhere
            python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            checked([str(python), "-m", "pip", "install", "--quiet", wheels[0]], 600)
            # Imports only: a bare `erudition` starts the MCP server and waits on stdin.
            # erudition.server resolves its vault at import, so it gets an empty one.
            # The installed copy prints the page files it serves, then its version; each served kind the source
            # folder holds must be among them, so a wheel whose package data leaves a file out fails naming it.
            # It also makes both launchers, which reads each file that `erudition upgrade` puts on the PATH.
            code = ("import json, erudition, erudition.cli, erudition.server, erudition.launcher as l, erudition.ui as u; "
                    "from pathlib import Path; l.for_posix(Path('/')); l.for_windows(Path('/'), Path('/python.exe')); "
                    "print(json.dumps({'files': sorted(u.static_files()), 'kinds': sorted(u.STATIC_TYPES)})); "
                    "print(erudition.__version__)")
            # cwd: `-c` puts the working folder first on the path, so from the repo this would import the source tree.
            result = checked([str(python), "-c", code], 120, cwd=tmp, env={**os.environ, "ERUDITION_VAULT_PATH": str(vault)})
            printed = result.stdout.strip().splitlines()
            if not printed:
                raise Failed("the installed wheel's import printed no version")
            wheel_version = printed[-1]
            lacking = _page_files_lacking(root / "erudition" / "ui_static", printed[:-1])
            if lacking:
                raise Failed(f"the installed wheel lacks page files: {', '.join(lacking)}")
    except subprocess.TimeoutExpired as error:
        say(f"`{' '.join(map(str, error.cmd[:4]))}` timed out after {error.timeout}s")
        return 1
    except Failed as error:
        say(str(error))
        return 1
    except OSError as error:
        say(f"wheel failed ({error})")
        return 1
    if wheel_version != tree:
        say(f"wheel reports {wheel_version}, tree is {tree}")
        return 1
    say(f"ok (wheel installs and reports {wheel_version})")
    return 0


def _page_files_lacking(folder: Path, printed: list[str]) -> list[str]:
    """The files of a served kind under the source's `folder` (hidden ones
    left out, as the server leaves them out) that the installed copy didn't
    list on the line before its version."""
    try:
        served = json.loads(printed[-1])
        files, kinds = set(served["files"]), set(served["kinds"])
    except (IndexError, ValueError, KeyError, TypeError):
        raise Failed("the installed wheel didn't list the page files it serves") from None
    source = (path.relative_to(folder) for path in folder.rglob("*") if path.is_file()) if folder.is_dir() else ()
    return sorted(rel.as_posix() for rel in source
                  if not any(part.startswith(".") for part in rel.parts) and rel.suffix.removeprefix(".") in kinds
                  and rel.as_posix() not in files)


def main(argv: list[str] | None = None, opener=urllib.request.urlopen) -> int:
    parser = argparse.ArgumentParser(prog="release_check.py")
    commands = parser.add_subparsers(dest="command", required=True)
    pr = commands.add_parser("pr", help="check a PR's version against its base")
    pr.add_argument("--base", required=True, help="the base commit SHA")
    pr.add_argument("--head-ref", required=True, help="the PR's head branch name")
    wheel = commands.add_parser("wheel", help="build, install the wheel in a fresh venv, import it")
    wheel.add_argument("--expect-version", help="test hook: the version the wheel must report (default: the tree's)")
    wheel.add_argument("--root", help="test hook: the source tree to build (default: this script's repo)")
    decide_parser = commands.add_parser("decide", help="decide whether a commit on main is published, skipped or an error")
    decide_parser.add_argument("--trigger", required=True, choices=["workflow_run", "dispatch"])
    decide_parser.add_argument("--sha", required=True, help="the commit: the workflow_run head SHA or the dispatch input")
    decide_parser.add_argument("--pulls", help="file with the JSON of commits/<sha>/pulls")
    decide_parser.add_argument("--runs", help="file with the JSON of actions/runs?branch=main")
    decide_parser.add_argument("--run-id", type=int, default=0, help="this Release run's id, left out of --runs")
    decide_parser.add_argument("--now", help="test hook: the current UTC time, ISO 8601 (default: the clock)")
    args = parser.parse_args(argv)
    if args.command == "pr":
        return pr_command(args, opener)
    if args.command == "decide":
        return decide_command(args, opener)
    return wheel_command(args)


if __name__ == "__main__":
    sys.exit(main())
