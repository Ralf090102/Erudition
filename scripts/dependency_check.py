#!/usr/bin/env python3
"""May a Dependabot PR merge by itself once its checks are green? Standard library only.

  dependency_check.py --base <sha> --head <sha> --facts <folder>

Run by .github/workflows/dependencies.yml from main's copy, in a clone that holds both commits. The PR is
read as data (`git diff`, `git cat-file`) and none of it is run. `--facts` holds GitHub's answers about it:
`pull.json`, `commits.json`, `branch.json` and `rules.json`.

Writes `verdict` (`merge` or `wait`) and `comment` (why it waits, empty for `merge`) to `$GITHUB_OUTPUT`.
What the check can't read or look up counts as a no, and one no makes the PR wait for a person. Everything
in the PR may be written by an attacker, so a reason quotes only what a strict pattern let through."""

import argparse
import http.client
import json
import os
import re
import secrets
import subprocess
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, NamedTuple

PYPI = "https://pypi.org"
GITHUB = "https://github.com"
REGISTRY = {"registry": f"{PYPI}/simple"}
TIMEOUT = 30
LOOKUPS_AT_ONCE = 8
REASONS_SHOWN = 40
LOCK = "uv.lock"
DEPENDABOT = ("dependabot[bot]", 49699333)
REQUIRED_CHECKS = (
    "lint", "bootstrap-smoke", "smoke (ubuntu-latest)", "smoke (windows-latest)", "release-check", "Tests summary",
)
PACKAGE_KEYS = {
    "name", "version", "source", "resolution-markers", "dependencies", "optional-dependencies", "sdist", "wheels",
}
FILE_KEYS = {"url", "hash", "size", "upload-time"}
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
VERSION = re.compile(r"[0-9A-Za-z.!+_-]{1,80}")
PLAIN_VERSION = re.compile(r"[0-9]{1,18}(\.[0-9]{1,18}){0,5}")
USES = re.compile(
    r"(?P<lead> *(- +)?uses: +)(?P<action>[A-Za-z0-9-]{1,40}/[A-Za-z0-9._-]{1,100}(/[A-Za-z0-9._-]{1,100}){0,5})"
    r"@(?P<commit>[0-9a-f]{40}) # v(?P<version>[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9})")
WORKFLOW = re.compile(r"\.github/workflows/[A-Za-z0-9._-]+\.ya?ml")
PLAIN_PATH = re.compile(r"[A-Za-z0-9._/-]{1,200}")
KIND = re.compile(r"[A-Za-z]{1,40}")
REPOSITORY = re.compile(r"[A-Za-z0-9._-]{1,100}(/[A-Za-z0-9._-]{1,100}){1,5}")


class Unsure(Exception):
    """Something the check can't read, look up or allow; the message is the reason."""


class Finding(NamedTuple):
    ok: bool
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


def titled(package: Package) -> str:
    return f"`{package.name}` {package.version}"


def say(message: str) -> None:
    print(f"dependency-check: {message}", flush=True)


def git(*args: str) -> bytes:
    try:
        result = subprocess.run(["git", *args], capture_output=True, timeout=TIMEOUT, check=True)
    except subprocess.SubprocessError as error:
        raise Unsure(f"`git {args[0]}` failed on its commits") from error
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
    return Package(name, version, source, dict(read_file(file) for file in files), entry)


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


def files_on_pypi(package: Package, opener) -> dict[str, str]:
    answer = ask_pypi(f"pypi/{package.name}/{package.version}/json", package.version, opener)
    if answer is None:
        raise Unsure(f"PyPI has no {package.version}")
    try:
        return {file["url"]: file["digests"]["sha256"] for file in answer["urls"]}
    except (KeyError, TypeError) as error:
        raise Unsure(f"PyPI's answer about {package.version} can't be read") from error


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


def publisher(package: Package, opener) -> Publisher:
    """The one repository that published every file the lock names for this version."""
    listed = files_on_pypi(package, opener)
    if not package.files or any(listed.get(url) != digest for url, digest in package.files.items()):
        raise Unsure(f"a file of {package.version} isn't one PyPI lists for it")
    with ThreadPoolExecutor(LOOKUPS_AT_ONCE) as pool:
        found = set().union(*pool.map(lambda url: file_publishers(package, url, opener), package.files))
    if len(found) > 1:
        raise Unsure(f"the files of {package.version} come from more than one repository")
    return found.pop()


def judge_update(old: Package, new: Package, opener) -> Finding:
    what = f"`{new.name}` {old.version} → {new.version}"
    try:
        if new.source != REGISTRY or old.source != REGISTRY:
            raise Unsure("its source isn't PyPI")
        size = step(old.version, new.version)
        now, before = publisher(new, opener), publisher(old, opener)
        if now != before:
            kinds = (f" ({now.kind})", f" ({before.kind})") if now.kind != before.kind else ("", "")
            raise Unsure(f"{new.version} was published by `{now.repository}`{kinds[0]}, "
                         f"{old.version} by `{before.repository}`{kinds[1]}")
    except Unsure as reason:
        return Finding(False, what, str(reason))
    return Finding(True, what, f"a {size} update, published by `{now.repository}` as before")


def judge_package(name: str, gone: list[Package], came: list[Package], opener) -> list[Finding]:
    if not came:
        return [Finding(True, titled(one), "gone from the lock, nothing of it is installed") for one in gone]
    if not gone:
        why = "new to the lock, so no version before it to compare its publisher with"
        return [Finding(False, titled(one), why) for one in came]
    if len(gone) > 1 or len(came) > 1:
        return [Finding(False, f"`{name}`", "several of its versions change at once")]
    old, new = gone[0], came[0]
    if old.version == new.version:
        return [Finding(False, titled(new), "its entry changed and its version didn't")]
    return [judge_update(old, new, opener)]


def judge_lock(before: bytes, after: bytes, opener) -> list[Finding]:
    try:
        (old_settings, old), (new_settings, new) = read_lock(before), read_lock(after)
        if old_settings != new_settings:
            raise Unsure("more than its packages changed")
    except Unsure as reason:
        return [Finding(False, f"`{LOCK}`", str(reason))]
    findings = []
    for name in sorted(old.keys() | new.keys()):
        gone = [package for package in old.get(name, []) if package not in new.get(name, [])]
        came = [package for package in new.get(name, []) if package not in old.get(name, [])]
        findings += judge_package(name, gone, came, opener)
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


def judge_pin(old: Pin, new: Pin) -> Finding:
    what = f"`{new.action}` {old.version} → {new.version}"
    owner, name = new.action.split("/")[:2]
    try:
        if owner != "actions":
            raise Unsure("an action that isn't GitHub's own")
        size = step(old.version, new.version)
        if commit_of_tag(f"{owner}/{name}", f"v{new.version}") != new.commit:
            raise Unsure(f"the pin isn't the commit that `v{new.version}` names")
    except Unsure as reason:
        return Finding(False, what, str(reason))
    return Finding(True, what, f"a {size} update of GitHub's own action")


def changes(base: str, head: str) -> list[Change]:
    """What the PR changes since it left `base`, as `git diff --raw` lists it."""
    since = git("merge-base", base, head).decode().strip()
    fields = git("diff", "--raw", "-z", "--no-abbrev", "--no-renames", since, head).decode("utf-8", "replace").split("\0")
    return [Change(path, *raw.removeprefix(":").split(" ")) for raw, path in zip(fields[::2], fields[1::2], strict=False)]


def judge_file(change: Change, opener) -> tuple[list[Finding], set[tuple[Pin, Pin]]]:
    """The findings of one changed file, and the pins it changes (judged once for all files)."""
    shown = f"`{change.path}`" if PLAIN_PATH.fullmatch(change.path) else "a file with an unusual name"
    try:
        if change.path != LOCK and not WORKFLOW.fullmatch(change.path):
            raise Unsure(f"only `{LOCK}` and the pins in the workflows may change")
        if (change.status, change.old_mode, change.new_mode) != ("M", "100644", "100644"):
            raise Unsure("added, removed or no longer a plain file")
        before, after = (git("cat-file", "blob", blob) for blob in (change.old_blob, change.new_blob))
        if change.path == LOCK:
            return judge_lock(before, after, opener), set()
        return [], changed_pins(before, after)
    except Unsure as reason:
        return [Finding(False, shown, str(reason))], set()


def judge_files(base: str, head: str, opener) -> list[Finding]:
    findings, pins = [], set()
    changed = changes(base, head)
    if not changed:
        raise Unsure("it changes no file")
    for change in changed:
        found, repinned = judge_file(change, opener)
        findings += found
        pins |= repinned
    return findings + [judge_pin(old, new) for old, new in sorted(pins)]


def fact(folder: Path, name: str, about: str) -> Any:
    """One of GitHub's answers, as the workflow saved it; a failed fetch left an empty file."""
    try:
        return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as error:
        raise Unsure(f"GitHub's answer about {about} can't be read") from error


def judge_pull(pull: Any, head: str) -> None:
    try:
        user, into, branch = pull["user"], pull["base"], pull["head"]
        dependabot = (user["login"], user["id"]) == DEPENDABOT
        same_repository = branch["repo"]["full_name"] == into["repo"]["full_name"]
        target, tip = into["ref"], branch["sha"]
    except (KeyError, TypeError) as error:
        raise Unsure("GitHub's answer about it can't be read") from error
    if not dependabot:
        raise Unsure("it isn't Dependabot's")
    if not same_repository:
        raise Unsure("its branch isn't in this repository")
    if target != "main":
        raise Unsure("it doesn't go into `main`")
    if tip != head:
        raise Unsure("its head moved while it was checked")


def is_dependabot_s(commit: dict) -> bool:
    """Made by Dependabot and signed by GitHub. The author's name alone is text that a pusher writes."""
    author, committer = commit["author"], commit["committer"]
    return bool(author and committer and (author["login"], author["id"]) == DEPENDABOT
                and committer["login"] == "web-flow" and commit["commit"]["verification"]["verified"] is True)


def judge_commits(commits: Any, base: str, head: str) -> list[Finding]:
    since = git("merge-base", base, head).decode().strip()
    held = git("rev-list", f"{since}..{head}").decode().split()
    try:
        made = {commit["sha"]: is_dependabot_s(commit) for commit in commits}
    except (KeyError, TypeError) as error:
        raise Unsure("GitHub's answer about its commits can't be read") from error
    if made.keys() != set(held):
        raise Unsure("GitHub lists other commits than the clone holds")
    return [Finding(False, f"commit {sha[:12]}", "not one that Dependabot made and GitHub signed")
            for sha in held if not made[sha]]


def judge_main(branch: Any, rules: Any) -> list[Finding]:
    """`gh pr merge --auto` merges at once when no required check is pending, so main must require them."""
    try:
        classic = branch["protection"]["required_status_checks"] if branch["protected"] else {}
        required = set(classic["contexts"]) if classic.get("enforcement_level", "off") != "off" else set()
        for rule in rules:
            if rule["type"] == "required_status_checks":
                required |= {check["context"] for check in rule["parameters"]["required_status_checks"]}
    except (KeyError, TypeError, AttributeError):
        return [Finding(False, "`main`", "GitHub's answer about the checks it requires can't be read")]
    why = "it doesn't require `{}`, so nothing would hold the merge until that check is green"
    return [Finding(False, "`main`", why.format(name)) for name in REQUIRED_CHECKS if name not in required]


def judge(args: argparse.Namespace, opener) -> list[Finding]:
    try:
        judge_pull(fact(args.facts, "pull", "it"), args.head)
        strangers = judge_commits(fact(args.facts, "commits", "its commits"), args.base, args.head)
        if strangers:
            return strangers
        main = judge_main(fact(args.facts, "branch", "`main`"), fact(args.facts, "rules", "the rules of `main`"))
        return main + judge_files(args.base, args.head, opener)
    except Unsure as reason:
        return [Finding(False, "the PR", str(reason))]


def comment_on(head: str, refused: list[Finding]) -> str:
    """The comment on a PR that waits. It names the commit, since the next one is judged anew."""
    lines = [f"- {finding.what}: {finding.why}" for finding in refused[:REASONS_SHOWN]]
    if len(refused) > REASONS_SHOWN:
        lines.append(f"- and {len(refused) - REASONS_SHOWN} more, in the log of the run")
    return "\n".join([f"Checked at {head[:12]}: this update doesn't merge by itself and waits for a person.", "", *lines])


def write_outputs(verdict: str, comment: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        end = secrets.token_hex(16)
        with open(path, "a", encoding="utf-8") as out:
            out.write(f"verdict={verdict}\ncomment<<{end}\n{comment}\n{end}\n")


def main(argv: list[str] | None = None, opener=urllib.request.urlopen) -> int:
    parser = argparse.ArgumentParser(prog="dependency_check.py")
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--facts", required=True, type=Path)
    args = parser.parse_args(argv)
    findings = judge(args, opener)
    for finding in findings:
        say(f"{'yes' if finding.ok else 'no'}: {finding.what}: {finding.why}")
    refused = [finding for finding in findings if not finding.ok]
    say("wait for a person" if refused else "merge once the required checks pass")
    write_outputs("wait" if refused else "merge", comment_on(args.head, refused) if refused else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
