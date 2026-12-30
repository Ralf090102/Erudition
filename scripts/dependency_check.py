#!/usr/bin/env python3
"""Which of Dependabot's open PRs may merge now, and what holds the others? Standard library only.

  dependency_check.py judge --repo <owner/name>
  dependency_check.py act --repo <owner/name>

Run once a day by .github/workflows/dependencies.yml, from main's copy, as two jobs. Both ask GitHub through
the `gh` program.

`judge` only reads. In a clone that holds `origin/main` and the PRs' branches it reads what each PR would
bring into main as data (`git diff`, `git cat-file`) and runs none of it. It writes `plan` to
`$GITHUB_OUTPUT`: main's commit and, for each PR it is done with, the commit it judged and the reasons to
wait. `act` takes that from `$PLAN`, merges a PR without a reason and tells the others theirs, each once.

What the check can't read or look up counts as a no, and one no makes the PR wait for a person. Everything
in the PR may be written by an attacker, so a reason quotes only what a strict pattern let through."""

import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple

PYPI = "https://pypi.org"
GITHUB = "https://github.com"
GITHUB_OWNERS = ("actions", "github")
REGISTRY = {"registry": f"{PYPI}/simple"}
TIMEOUT = 30
MIN_AGE = timedelta(days=7)
LOOKUPS_AT_ONCE = 8
REASONS_SHOWN = 20
ANSWERS = {True: "yes", False: "no", None: "not yet"}
LOCK = "uv.lock"
DEPENDABOT = ("dependabot[bot]", 49699333)
OWN_LOGIN = "github-actions[bot]"
CHECKS_APP = "github-actions"
REQUIRED_CHECKS = (
    "lint", "bootstrap-smoke", "smoke (ubuntu-latest)", "smoke (windows-latest)", "release-check", "Tests summary", "Speed",
    "New tests",
)
PACKAGE_KEYS = {
    "name", "version", "source", "resolution-markers", "dependencies", "optional-dependencies", "sdist", "wheels",
}
FILE_KEYS = {"url", "hash", "size", "upload-time"}
NAME = re.compile(r"(?=.{1,100}\Z)[a-z0-9]+(-[a-z0-9]+)*")
COMMIT = re.compile(r"[0-9a-f]{40}")
VERSION = re.compile(r"[0-9A-Za-z.!+_-]{1,80}")
PLAIN_VERSION = re.compile(r"[0-9]{1,18}(\.[0-9]{1,18}){0,5}")
USES = re.compile(
    r"(?P<lead> *(- +)?uses: +)(?P<action>[A-Za-z0-9-]{1,40}/[A-Za-z0-9._-]{1,100}(/[A-Za-z0-9._-]{1,100}){0,5})"
    r"@(?P<commit>[0-9a-f]{40}) # v(?P<version>[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9})")
WORKFLOW = re.compile(r"\.github/workflows/[A-Za-z0-9._-]+\.ya?ml")
PLAIN_PATH = re.compile(r"[A-Za-z0-9._/-]{1,200}")
REBASE = ", which a rebase by Dependabot settles: its `rebase` command starts one"
CONCLUSION = re.compile(r"[a-z_]{1,40}")
KIND = re.compile(r"[A-Za-z]{1,40}")
REPOSITORY = re.compile(r"[A-Za-z0-9._-]{1,100}(/[A-Za-z0-9._-]{1,100}){1,5}")


class Unsure(Exception):
    """Something the check can't read, look up or allow; the message is the reason."""


class Finding(NamedTuple):
    ok: bool | None  # None: not known yet, so the next run looks again
    what: str
    why: str


class Package(NamedTuple):
    name: str
    version: str
    source: Any
    files: dict[str, str]
    entry: dict


class Publisher(NamedTuple):
    kind: str
    repository: str


class Release(NamedTuple):
    publisher: Publisher
    complete: datetime
    withdrawn: bool


class Pin(NamedTuple):
    action: str
    commit: str
    version: str


class Change(NamedTuple):
    path: str
    old_mode: str
    new_mode: str
    old_blob: str
    new_blob: str
    status: str


class Pull(NamedTuple):
    number: int
    head: str


GitHub = Callable[..., tuple[int, str]]


def titled(package: Package) -> str:
    return f"`{package.name}` {package.version}"


def say(message: str) -> None:
    print(f"dependency-check: {message}", flush=True)


def git(*args: str, conflict: str = "") -> bytes:
    """What git printed. An exit code of 1 is `conflict`'s reason, for a command that has one."""
    try:
        result = subprocess.run(["git", *args], capture_output=True, timeout=TIMEOUT, check=False)
    except subprocess.TimeoutExpired as error:
        raise Unsure(f"`git {args[0]}` took too long on its commits") from error
    if result.returncode != 0:
        raise Unsure(conflict if conflict and result.returncode == 1 else f"`git {args[0]}` failed on its commits")
    return result.stdout


def read_file(file: dict) -> tuple[str, str]:
    if not file.keys() <= FILE_KEYS or not file["hash"].startswith("sha256:"):
        raise ValueError(file)
    return file["url"], file["hash"].removeprefix("sha256:")


def read_package(entry: dict) -> Package:
    name, source = entry["name"], entry["source"]
    if isinstance(source, dict) and source.keys() & {"editable", "virtual"}:
        # this project's own entry: no files, and no version when pyproject.toml makes it dynamic
        version, files = entry.get("version", "0"), []
    else:
        version, files = entry["version"], [*entry.get("wheels", []), *([entry["sdist"]] if "sdist" in entry else [])]
        if not entry.keys() <= PACKAGE_KEYS:
            raise ValueError(entry)
    if not (NAME.fullmatch(name) and VERSION.fullmatch(version)):
        raise ValueError(entry)
    hashes = dict(read_file(file) for file in files)
    if len(hashes) != len(files):
        raise ValueError(entry)
    return Package(name, version, source, hashes, entry)


def read_lock(data: bytes) -> tuple[dict, dict[str, list[Package]]]:
    """The lock's own settings, and its packages by name."""
    packages: dict[str, list[Package]] = {}
    try:
        settings = tomllib.loads(data.decode("utf-8"))
        for entry in settings.pop("package"):
            package = read_package(entry)
            packages.setdefault(package.name, []).append(package)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise Unsure("the check can't read it") from error
    return settings, packages


def step(old: str, new: str) -> str:
    """`patch` or `minor`; any other change of version is a reason to wait."""
    if not (PLAIN_VERSION.fullmatch(old) and PLAIN_VERSION.fullmatch(new)):
        raise Unsure("a version the check can't compare")
    parts = [tuple(int(part) for part in version.split(".")) for version in (old, new)]
    length = max(3, *map(len, parts))
    before, now = (part + (0,) * (length - len(part)) for part in parts)
    if now <= before:
        raise Unsure("not a newer version")
    if now[0] != before[0]:
        raise Unsure("a major update")
    if now[1] == before[1]:
        return "patch"
    if now[0] == 0:
        raise Unsure("a minor update of a 0.x version")
    return "minor"


def ask_pypi(path: str, about: str, opener) -> Any:
    """PyPI's JSON answer, or None for a 404."""
    try:
        with opener(f"{PYPI}/{path}", timeout=TIMEOUT) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise Unsure(f"PyPI answered HTTP {error.code} about {about}") from error
    except (OSError, http.client.HTTPException) as error:
        raise Unsure(f"PyPI gave no answer about {about}") from error
    except (ValueError, RecursionError) as error:
        raise Unsure(f"PyPI's answer about {about} can't be read") from error


def files_on_pypi(package: Package, opener) -> dict[str, tuple[str, datetime, bool]]:
    """The hash of each file of the version, when PyPI got it, and whether its makers withdrew ("yanked") it since."""
    answer = ask_pypi(f"pypi/{package.name}/{package.version}/json", package.version, opener)
    if answer is None:
        raise Unsure(f"PyPI has no {package.version}")
    try:
        files = {file["url"]: (file["digests"]["sha256"], datetime.fromisoformat(file["upload_time_iso_8601"]),
                               file["yanked"] is not False) for file in answer["urls"]}
        if any(uploaded.tzinfo is None for _, uploaded, _ in files.values()):
            raise ValueError(answer)
    except (KeyError, TypeError, ValueError) as error:
        raise Unsure(f"PyPI's answer about {package.version} can't be read") from error
    return files


def file_publishers(package: Package, url: str, opener) -> set[Publisher]:
    filename = urllib.parse.quote(url.rsplit("/", 1)[1])
    path = f"integrity/{package.name}/{package.version}/{filename}/provenance"
    answer = ask_pypi(path, f"the publisher of {package.version}", opener)
    if answer is None:
        raise Unsure(f"PyPI names no publisher for a file of {package.version}")
    try:
        found = {Publisher(bundle["publisher"]["kind"], bundle["publisher"]["repository"])
                 for bundle in answer["attestation_bundles"]}
        readable = found and all(KIND.fullmatch(one.kind) and REPOSITORY.fullmatch(one.repository) for one in found)
    except (KeyError, TypeError) as error:
        raise Unsure(f"PyPI names no repository as the publisher of {package.version}") from error
    if not readable:
        raise Unsure(f"PyPI names no repository as the publisher of {package.version}")
    return found


def release(package: Package, opener) -> Release:
    """The one repository that published every file the lock names for this version, and when the last one came."""
    listed = files_on_pypi(package, opener)
    if not package.files or any(url not in listed or listed[url][0] != digest for url, digest in package.files.items()):
        raise Unsure(f"a file of {package.version} isn't one PyPI lists for it")
    with ThreadPoolExecutor(LOOKUPS_AT_ONCE) as pool:
        found = set().union(*pool.map(lambda url: file_publishers(package, url, opener), package.files))
    if len(found) > 1:
        raise Unsure(f"the files of {package.version} come from more than one repository")
    return Release(found.pop(), max(listed[url][1] for url in package.files), any(listed[url][2] for url in package.files))


def judge_update(old: Package, new: Package, now: datetime, opener) -> Finding:
    what = f"`{new.name}` {old.version} → {new.version}"
    try:
        if new.source != REGISTRY or old.source != REGISTRY:
            raise Unsure("its source isn't PyPI")
        size = step(old.version, new.version)
        (to, complete, withdrawn), (was, _, _) = release(new, opener), release(old, opener)
        if withdrawn:
            raise Unsure(f"{new.version} was withdrawn from PyPI")
        if to != was:
            kinds = (f" ({to.kind})", f" ({was.kind})") if to.kind != was.kind else ("", "")
            raise Unsure(f"{new.version} was published by `{to.repository}`{kinds[0]}, "
                         f"{old.version} by `{was.repository}`{kinds[1]}")
        if now < complete + MIN_AGE:
            raise Unsure(f"{new.version} is younger than {MIN_AGE.days} days; "
                         f"it can merge from {(complete + MIN_AGE).astimezone(UTC):%Y-%m-%d %H:%M} UTC on")
    except Unsure as reason:
        return Finding(False, what, str(reason))
    return Finding(True, what, f"a {size} update, published by `{to.repository}` as before")


def judge_package(old: list[Package], new: list[Package], now: datetime, opener) -> list[Finding]:
    """One name's entries before and after."""
    gone, came = [one for one in old if one not in new], [one for one in new if one not in old]
    if gone and not came and new:
        return [Finding(False, titled(one), "gone from the lock, and another version of it stays") for one in gone]
    if not came:
        return [Finding(True, titled(one), "gone from the lock, nothing of it is installed") for one in gone]
    if not gone:
        why = "new to the lock, so no version before it to compare its publisher with"
        return [Finding(False, titled(one), why) for one in came]
    if len(gone) > 1 or len(came) > 1:
        return [Finding(False, f"`{gone[0].name}`", "several of its versions change at once")]
    if gone[0].version == came[0].version:
        return [Finding(False, titled(came[0]), "its entry changed and its version didn't")]
    return [judge_update(gone[0], came[0], now, opener)]


def judge_lock(before: bytes, after: bytes, now: datetime, opener) -> list[Finding]:
    try:
        (old_settings, old), (new_settings, new) = read_lock(before), read_lock(after)
        if old_settings != new_settings:
            raise Unsure("more than its packages changed")
    except Unsure as reason:
        return [Finding(False, f"`{LOCK}`", str(reason))]
    findings = []
    for name in sorted(old.keys() | new.keys()):
        findings += judge_package(old.get(name, []), new.get(name, []), now, opener)
    return findings or [Finding(False, f"`{LOCK}`", "it changed and none of its packages did")]


def changed_pins(before: bytes, after: bytes) -> set[tuple[Pin, Pin]]:
    """The pins that changed, when nothing else in the workflow did."""
    try:
        old, new = (data.decode("utf-8").split("\n") for data in (before, after))
    except UnicodeDecodeError as error:
        raise Unsure("the check can't read it") from error
    pins = set()
    for was, now in zip(old, new, strict=False):
        if was != now:
            left, right = USES.fullmatch(was), USES.fullmatch(now)
            if not left or not right or left["lead"] != right["lead"] or left["action"] != right["action"]:
                raise Unsure("more than the pins of its actions changed")
            pins.add((Pin(left["action"], left["commit"], left["version"]),
                      Pin(right["action"], right["commit"], right["version"])))
    if len(old) != len(new):
        raise Unsure("more than the pins of its actions changed")
    return pins


def commit_of_tag(repository: str, tag: str) -> str | None:
    """The commit a tag names in the action's own repository, peeled when the tag is annotated."""
    ref = f"refs/tags/{tag}"
    try:
        result = subprocess.run(
            ["git", "ls-remote", f"{GITHUB}/{repository}", ref, f"{ref}^{{}}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT, check=False,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except subprocess.TimeoutExpired as error:
        raise Unsure("its tags can't be looked up") from error
    if result.returncode != 0:
        raise Unsure("its tags can't be looked up")
    found = {name: commit for commit, _, name in (line.partition("\t") for line in result.stdout.splitlines())}
    return found.get(f"{ref}^{{}}") or found.get(ref)


def judge_pins(pins: set[tuple[Pin, Pin]]) -> list[Finding]:
    """An action's update always waits. The findings are what the person who merges it needs to know."""
    findings = []
    for old, new in sorted(pins):
        owner, name = new.action.split("/")[:2]
        try:
            named = "the" if commit_of_tag(f"{owner}/{name}", f"v{new.version}") == new.commit else "NOT the"
            pin = f"the pin is {named} commit that `v{new.version}` names in its repository"
        except Unsure as reason:
            pin = str(reason)
        whose = "GitHub's own action" if owner in GITHUB_OWNERS else "not GitHub's own action"
        findings.append(Finding(False, f"`{new.action}` {old.version} → {new.version}", f"{whose}; {pin}"))
    why = "a person merges an action's update, since GitHub lets no workflow's own token change a workflow"
    return [Finding(False, "the workflows", why), *findings] if findings else []


def changes(main: str, head: str) -> list[Change]:
    """What a merge of `head` would change in main as it is now, as `git diff --raw` lists it."""
    tree = git("merge-tree", "--write-tree", main, head, conflict=f"it conflicts with `main`{REBASE}").decode().split("\n")[0]
    fields = git("diff", "--raw", "-z", "--no-abbrev", "--no-renames", main, tree).decode("utf-8", "replace").split("\0")
    return [Change(path, *raw.removeprefix(":").split(" ")) for raw, path in zip(fields[::2], fields[1::2], strict=False)]


def judge_file(change: Change, now: datetime, opener) -> tuple[list[Finding], set[tuple[Pin, Pin]]]:
    """The findings of one changed file, and the pins it changes (judged once for all files)."""
    shown = f"`{change.path}`" if PLAIN_PATH.fullmatch(change.path) else "a file with an unusual name"
    try:
        if change.path != LOCK and not WORKFLOW.fullmatch(change.path):
            raise Unsure(f"only `{LOCK}` and the pins in the workflows may change")
        if (change.status, change.old_mode, change.new_mode) != ("M", "100644", "100644"):
            raise Unsure("added, removed or no longer a plain file")
        before, after = (git("cat-file", "blob", blob) for blob in (change.old_blob, change.new_blob))
        if change.path == LOCK:
            return judge_lock(before, after, now, opener), set()
        return [], changed_pins(before, after)
    except Unsure as reason:
        return [Finding(False, shown, str(reason))], set()


def judge_files(main: str, head: str, now: datetime, opener) -> list[Finding]:
    findings, pins = [], set()
    changed = changes(main, head)
    if not changed:
        raise Unsure("it changes nothing in `main`")
    if LOCK in (change.path for change in changed) and git("rev-list", "--max-count=1", f"{head}..{main}", "--", LOCK):
        why = f"`main`'s lock changed after this branch left it, so the checks ran on another one{REBASE}"
        findings.append(Finding(False, f"`{LOCK}`", why))
    for change in changed:
        found, repinned = judge_file(change, now, opener)
        findings += found
        pins |= repinned
    return findings + judge_pins(pins)


def gh(args: list[str], body: str = "") -> tuple[int, str]:
    """GitHub's own program: its exit code, and what it printed."""
    try:
        result = subprocess.run(["gh", *args], input=body, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, f"gh gave no answer: {type(error).__name__}"
    return result.returncode, result.stdout if result.returncode == 0 else result.stderr


def ask_github(path: str, about: str, github: GitHub, read: Callable[[list], Any]) -> Any:
    """What `read` takes from GitHub's answer, a list with one item a page."""
    code, answer = github(["api", "--paginate", "--slurp", path])
    if code != 0:
        say(f"GitHub gave no answer about {about}: {' '.join(answer.split())}")
        raise Unsure(f"GitHub gave no answer about {about}")
    try:
        pages = json.loads(answer)
        if not isinstance(pages, list):
            raise ValueError(pages)
        return read(pages)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError) as error:
        raise Unsure(f"GitHub's answer about {about} can't be read") from error


def dependabot_s_pulls(pages: list) -> list[Pull]:
    """The PRs that Dependabot opened into main from this repository's own branches; the others are nobody's
    business here. A branch's name counts for nothing, since anyone can choose one."""
    found = []
    for pull in (pull for page in pages for pull in page):
        user, source, into = pull["user"] or {}, pull["head"]["repo"] or {}, pull["base"]
        if ((user.get("login"), user.get("id")) == DEPENDABOT and into["ref"] == "main"
                and source.get("full_name") == into["repo"]["full_name"]):
            if type(pull["number"]) is not int or not COMMIT.fullmatch(pull["head"]["sha"]):
                raise ValueError(pull)
            found.append(Pull(pull["number"], pull["head"]["sha"]))
    return found


def is_dependabot_s(commit: dict) -> bool:
    """Made by Dependabot and signed by GitHub. The author's name alone is text that a pusher writes."""
    author, committer = commit["author"], commit["committer"]
    return bool(author and committer and (author["login"], author["id"]) == DEPENDABOT
                and committer["login"] == "web-flow" and commit["commit"]["verification"]["verified"] is True)


def judge_commits(repo: str, pull: Pull, main: str, github: GitHub) -> list[Finding]:
    made = ask_github(f"repos/{repo}/pulls/{pull.number}/commits?per_page=100", "its commits", github,
                      lambda pages: {commit["sha"]: is_dependabot_s(commit) for page in pages for commit in page})
    held = git("rev-list", f"{main}..{pull.head}").decode().split()
    if made.keys() != set(held):
        raise Unsure("GitHub lists other commits than the clone holds")
    return [Finding(False, f"commit {sha[:12]}", "not one that Dependabot made and GitHub signed")
            for sha in held if not made[sha]]


def judge_checks(repo: str, head: str, github: GitHub) -> list[Finding]:
    """The required checks at this very commit. A name counts once every result it has there is a success."""
    runs = ask_github(
        f"repos/{repo}/commits/{head}/check-runs?per_page=100", "its checks", github,
        lambda pages: [(run["name"], run["conclusion"] if run["status"] == "completed" else None)
                       for page in pages for run in page["check_runs"] if run["app"]["slug"] == CHECKS_APP])
    findings = []
    for name in REQUIRED_CHECKS:
        results = {conclusion for made, conclusion in runs if made == name}
        red = sorted(result if CONCLUSION.fullmatch(result) else "no success" for result in results - {None, "success"})
        if red:
            findings.append(Finding(False, f"check `{name}`", f"{red[0]} at this commit"))
        elif None in results or not results and None in {conclusion for _, conclusion in runs}:
            findings.append(Finding(None, f"check `{name}`", "still running"))
        elif not results:
            findings.append(Finding(False, f"check `{name}`", "no result at this commit"))
        else:
            findings.append(Finding(True, f"check `{name}`", "success"))
    return findings


def judge_pull(repo: str, pull: Pull, main: str, now: datetime, opener, github: GitHub) -> list[Finding]:
    try:
        strangers = judge_commits(repo, pull, main, github)
        if strangers:
            return strangers
        findings = judge_files(main, pull.head, now, opener)
        return findings + (judge_checks(repo, pull.head, github) if all(finding.ok for finding in findings) else [])
    except Unsure as reason:
        return [Finding(False, "the PR", str(reason))]


def shown(refused: list[Finding]) -> list[str]:
    lines = [f"- {finding.what}: {finding.why}" for finding in refused[:REASONS_SHOWN]]
    if len(refused) > REASONS_SHOWN:
        lines.append(f"- and {len(refused) - REASONS_SHOWN} more, in the log of the run")
    return lines


def judge(repo: str, now: datetime, opener, github: GitHub) -> int:
    try:
        main = git("rev-parse", "--verify", "origin/main^{commit}").decode().strip()
        pulls = ask_github(f"repos/{repo}/pulls?state=open&base=main&sort=created&direction=asc&per_page=100",
                           "the open PRs", github, dependabot_s_pulls)
    except Unsure as reason:
        say(f"nothing is judged: {reason}")
        return 1
    plan = []
    for pull in pulls:
        findings = judge_pull(repo, pull, main, now, opener, github)
        say(f"#{pull.number} at {pull.head[:12]}")
        for finding in findings:
            say(f"  {ANSWERS[finding.ok]}: {finding.what}: {finding.why}")
        refused = [finding for finding in findings if finding.ok is False]
        if refused or all(finding.ok for finding in findings):
            plan.append({**pull._asdict(), "reasons": shown(refused)})
    say(f"{len(pulls)} open PRs of Dependabot's")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        out.write(f"plan={json.dumps({'main': main, 'pulls': plan})}\n")
    return 0


def tell(repo: str, pull: Pull, reasons: list[str], github: GitHub) -> None:
    """Comment the reasons that no earlier comment on this commit gave, so a daily run doesn't repeat itself."""
    opening = f"Checked at {pull.head[:12]}"
    said = ask_github(
        f"repos/{repo}/issues/{pull.number}/comments?per_page=100", "its comments", github,
        lambda pages: {line for page in pages for comment in page
                       if (comment["user"] or {}).get("login") == OWN_LOGIN and comment["body"].startswith(opening)
                       for line in comment["body"].splitlines()})
    new = [reason for reason in reasons if reason not in said]
    if not new:
        say(f"#{pull.number} waits, and its comments say why")
        return
    body = "\n".join([f"{opening}: this doesn't merge by itself as it is. The check looks again every day.", "", *new])
    code, answer = github(["pr", "comment", str(pull.number), "--repo", repo, "--body-file", "-"], body)
    if code != 0:
        raise Unsure(f"GitHub took no comment: {' '.join(answer.split())}")
    say(f"#{pull.number} waits, and a new comment says why")


def merge(repo: str, pull: Pull, main: str, github: GitHub) -> bool:
    """Merge the very commit that was judged into the main it was judged for, or leave it to the next run."""
    tip = ask_github(f"repos/{repo}/git/ref/heads/main", "`main`", github, lambda pages: pages[0]["object"]["sha"])
    if tip != main:
        say(f"#{pull.number}: `main` moved after it was judged, so the next run looks again")
        return False
    code, answer = github(["pr", "merge", str(pull.number), "--repo", repo, "--merge", "--match-head-commit", pull.head])
    if code == 0:
        say(f"#{pull.number} is merged at {pull.head}")
        return True
    say(f"#{pull.number}: GitHub's answer to the merge: {' '.join(answer.split())}")
    head = ask_github(f"repos/{repo}/pulls/{pull.number}", "its head", github, lambda pages: pages[0]["head"]["sha"])
    if head != pull.head:
        say(f"#{pull.number} has another head than {pull.head[:12]} by now, so the next run judges it")
        return False
    tell(repo, pull, ["- the PR: the check passed and the merge didn't go through; GitHub's answer is in the log of the run"], github)
    return False


def act(repo: str, plan: dict, github: GitHub) -> int:
    """One merge a run at most: it changes main's lock, and the checks of the other PRs ran without that."""
    merged = failed = False
    for one in plan["pulls"]:
        pull = Pull(one["number"], one["head"])
        try:
            if one["reasons"]:
                tell(repo, pull, one["reasons"], github)
            elif merged:
                say(f"#{pull.number}: this run has just changed `main`'s lock, so the next run looks again")
            else:
                merged = merge(repo, pull, plan["main"], github)
        except Unsure as reason:
            say(f"#{pull.number}: {reason}")
            failed = True
    return 1 if failed else 0


def main(argv: list[str] | None = None, opener=urllib.request.urlopen, github: GitHub = gh, now: datetime | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dependency_check.py")
    parser.add_argument("job", choices=["judge", "act"])
    parser.add_argument("--repo", required=True)
    args = parser.parse_args(argv)
    if args.job == "judge":
        return judge(args.repo, now or datetime.now(UTC), opener, github)
    return act(args.repo, json.loads(os.environ["PLAN"]), github)


if __name__ == "__main__":
    sys.exit(main())
