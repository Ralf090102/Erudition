#!/usr/bin/env python3
"""Release checks that run on every PR and on the Release run. Standard library only.

  release_check.py pr --base <sha> --head-ref <branch>
  release_check.py wheel [--expect-version <v>]

`pr` proves a PR leaves `__version__` alone or is a new release on `release/<version>`.
`wheel` builds the package and imports it from a fresh venv (needs `pip install build`).
The helpers (`read_version`, `pypi_has`, `remote_tag_commit`) are importable by path."""

import argparse
import glob
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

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
    result = run_git("ls-remote", "origin", ref, f"{ref}^{{}}", cwd=cwd)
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


def checked(argv: list[str], timeout: int, **kwargs) -> subprocess.CompletedProcess:
    result = subprocess.run(
        argv, capture_output=True, text=True, encoding="utf-8", timeout=timeout, check=False, **kwargs
    )
    if result.returncode != 0:
        raise Failed(f"`{' '.join(argv[:4])}` exited {result.returncode}: {(result.stderr or result.stdout).strip()[-800:]}")
    return result


def wheel_command(args: argparse.Namespace) -> int:
    root = Path(__file__).resolve().parent.parent
    tree = args.expect_version or read_version((root / VERSION_FILE).read_text(encoding="utf-8"))
    try:
        for stale in glob.glob(str(root / "dist" / "*")):
            os.remove(stale)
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
            code = "import erudition, erudition.cli, erudition.server; print(erudition.__version__)"
            result = checked([str(python), "-c", code], 120, env={**os.environ, "ERUDITION_VAULT_PATH": str(vault)})
            wheel_version = result.stdout.strip().splitlines()[-1]
    except subprocess.TimeoutExpired as error:
        say(f"`{' '.join(map(str, error.cmd[:4]))}` timed out after {error.timeout}s")
        return 1
    except Failed as error:
        say(str(error))
        return 1
    if wheel_version != tree:
        say(f"wheel reports {wheel_version}, tree is {tree}")
        return 1
    say(f"ok (wheel installs and reports {wheel_version})")
    return 0


def main(argv: list[str] | None = None, opener=urllib.request.urlopen) -> int:
    parser = argparse.ArgumentParser(prog="release_check.py")
    commands = parser.add_subparsers(dest="command", required=True)
    pr = commands.add_parser("pr", help="check a PR's version against its base")
    pr.add_argument("--base", required=True, help="the base commit SHA")
    pr.add_argument("--head-ref", required=True, help="the PR's head branch name")
    wheel = commands.add_parser("wheel", help="build, install the wheel in a fresh venv, import it")
    wheel.add_argument("--expect-version", help="test hook: the version the wheel must report (default: the tree's)")
    args = parser.parse_args(argv)
    if args.command == "pr":
        return pr_command(args, opener)
    return wheel_command(args)


if __name__ == "__main__":
    sys.exit(main())
