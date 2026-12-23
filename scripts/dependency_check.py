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
from typing import NamedTuple

PYPI = "https://pypi.org"
REGISTRY = {"registry": f"{PYPI}/simple"}
TIMEOUT = 30
LOOKUPS_AT_ONCE = 8
LOCK = "uv.lock"
PACKAGE_KEYS = {"name", "version", "source", "resolution-markers", "dependencies", "optional-dependencies", "sdist", "wheels"}
FILE_KEYS = {"url", "hash", "size", "upload-time"}
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
VERSION = re.compile(r"[0-9A-Za-z.!+_-]{1,80}")
PLAIN_VERSION = re.compile(r"[0-9]{1,18}(\.[0-9]{1,18}){0,5}")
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
    source: object
    files: dict[str, str]
    entry: dict


class Publisher(NamedTuple):
    kind: str
    repository: str


def titled(package: Package) -> str:
    return f"`{package.name}` {package.version}"


def say(message: str) -> None:
    print(f"dependency-check: {message}", flush=True)


def git(*args: str) -> bytes:
    result = subprocess.run(["git", *args], capture_output=True, timeout=TIMEOUT, check=False)
    if result.returncode != 0:
        raise Unsure(f"`git {args[0]}` failed on the PR's commits")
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


def ask_pypi(path: str, about: str, opener) -> object | None:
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
    return findings


def judge(args: argparse.Namespace, opener) -> list[Finding]:
    before, after = (git("cat-file", "blob", f"{sha}:{LOCK}") for sha in (args.base, args.head))
    return judge_lock(before, after, opener)


def comment_on(head: str, refused: list[Finding]) -> str:
    """The comment on a PR that waits. It names the commit, since the next one is judged anew."""
    lines = [f"- {finding.what}: {finding.why}" for finding in refused]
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
