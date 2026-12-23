"""Which Erudition version a vault wants (`System/pins.toml`).

A work account may be able to write that file, so its word decides nothing
alone. The machine manifest's `erudition_version` is the floor: a file that
names less, or that can't be read as a version, doesn't count. Why it didn't
is said in fixed words, never in the file's own, since the owner's sessions
read them. `Vault.pin` is how everyone reads it.

Who may name a version doesn't decide what is installed: PyPI does. `judged`
takes one only when PyPI says that this project's own release workflow
published each of its files. That is PyPI's word over HTTPS; the signature in
its answer isn't checked. PyPI is asked by `erudition pin` and
`erudition upgrade`, never by a hook, and told the package and the version.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from erudition import dailynote

PATH = "System/pins.toml"
MOST_BYTES = 16 * 1024
# platform: only Windows refuses to open a file while another program replaces it, and only briefly.
_REPLACED_WITHIN = 1.0 if sys.platform == "win32" else 0.0

PACKAGE = "erudition-mcp"
PYPI = "https://pypi.org"
SCHEME = "https://"
PUBLISHER = {"kind": "GitHub", "repository": "Ralf090102/Erudition", "workflow": "release.yml", "environment": "pypi"}
WAIT_SECONDS = 15.0
_MOST_ANSWER, _MOST_WHEEL = 4_000_000, 64_000_000
_WHEEL_WAITS = 12

_NUMBER = r"(0|[1-9][0-9]{0,8})"
_VERSION = re.compile(rf"{_NUMBER}\.{_NUMBER}\.{_NUMBER}")


@dataclass(frozen=True)
class Pin:
    """The `version` the vault wants and what names it: `file`
    (`System/pins.toml`) or `manifest`, None for neither. `problem`: why the
    file, or the manifest's own version, didn't count. `floor`: the
    manifest's version."""

    version: str | None = None
    source: Literal["file", "manifest"] | None = None
    problem: str | None = None
    floor: str | None = None


def is_version(text: object) -> bool:
    """Whether this is `X.Y.Z` as a release is named, and nothing beside it."""
    return isinstance(text, str) and _VERSION.fullmatch(text) is not None


def older(version: str, than: str) -> bool:
    """Whether `version` is below `than`: the one comparison of versions. One
    that isn't `X.Y.Z`, such as a build of one's own, is older than each that is."""
    return _rank(version) < _rank(than)


def _rank(version: str) -> tuple[int, ...]:
    found = _VERSION.fullmatch(version)
    return tuple(int(part) for part in found.groups()) if found else (-1,)


class _DoesNotCount(Exception):
    """Why the file names no version that can be taken."""


def pin_of(vault: Path, floor: object) -> Pin:
    """The vault's pin, `floor` being its manifest's `erudition_version`. A
    floor that is no version lets no file count: there is nothing to hold it to."""
    if floor is not None and not is_version(floor):
        return Pin(problem="the machine manifest's erudition_version isn't one like 1.2.3")
    low = str(floor) if floor is not None else None
    problem = None
    try:
        named = _named(vault)
        if named and low and older(named, low):
            raise _DoesNotCount(f"it names {named}, below the machine manifest's {low}")
    except _DoesNotCount as why:
        named, problem = None, f"{PATH} doesn't count: {why}"
    if named:
        return Pin(named, "file", None, low)
    return Pin(low, "manifest" if low else None, problem, low)


def _named(vault: Path) -> str | None:
    """The version the file names, None when there is no file or it names none."""
    data = _bytes(Path(vault) / PATH)
    if data is None:
        return None
    table = _tables(data).get("erudition", {})
    if isinstance(table, dict) and "version" not in table:
        return None
    version = table["version"] if isinstance(table, dict) else None
    if not is_version(version):
        raise _DoesNotCount("its version isn't one like 1.2.3")
    return str(version)


def _tables(data: bytes) -> dict[str, object]:
    try:
        return tomllib.loads(data.decode())
    except (ValueError, RecursionError):
        raise _DoesNotCount("it isn't valid TOML") from None


def _bytes(path: Path) -> bytes | None:
    """What the file holds, None when it isn't there. Nothing but a plain
    file is opened: a pipe in its place would never answer, and a link would
    have `erudition pin` write elsewhere."""
    try:
        data: bytes | None = dailynote._retrying(lambda: _plain_bytes(path), path, _REPLACED_WITHIN)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        raise _DoesNotCount("it can't be read") from None
    if data is not None and len(data) > MOST_BYTES:
        raise _DoesNotCount(f"it is over {MOST_BYTES // 1024} KB")
    return data


def _plain_bytes(path: Path) -> bytes:
    if not stat.S_ISREG(os.lstat(path).st_mode):
        raise _DoesNotCount("it isn't a plain file")
    # platform: opening a pipe waits for its other end without O_NONBLOCK, and Windows has neither flag.
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
    with open(fd, "rb") as f:
        return f.read(MOST_BYTES + 1)


class Unproven(Exception):
    """Why a version isn't known to be this project's own release."""


@dataclass(frozen=True)
class Wheel:
    """The one file of a judged version that is installed: where PyPI keeps
    it and the SHA-256 PyPI gives for it."""

    version: str
    name: str
    url: str
    sha256: str


def published(version: str) -> str | None:
    """None when this project's release workflow published `version`, else why
    that isn't known. No answer is a reason too."""
    try:
        judged(version)
    except Unproven as why:
        return str(why)
    return None


def judged(version: str) -> Wheel:
    """The wheel of `version`, once PyPI has it, doesn't call it yanked, and
    names `PUBLISHER` for each of its files. Raises Unproven."""
    if not is_version(version):
        raise Unproven("a version is written like 1.2.3")
    try:
        return _judged(version)
    except (LookupError, TypeError, AttributeError):
        raise Unproven(_STRANGE) from None


_STRANGE = "PyPI's answer isn't one this version of Erudition can read"


def _judged(version: str) -> Wheel:
    release = ask(f"/pypi/{PACKAGE}/{version}/json")
    if release is None:
        raise Unproven(f"{PACKAGE} {version} is not on PyPI (yet?)")
    info, files = release["info"], release["urls"]
    if (info["name"], info["version"]) != (PACKAGE, version):
        raise Unproven(_STRANGE)
    if any(thing["yanked"] is not False for thing in (info, *files)):
        raise Unproven(f"{PACKAGE} {version} was taken back (yanked)")
    wheel = _wheel(version, files)
    for file in files:
        _check_publisher(version, file["filename"])
    return wheel


def _wheel(version: str, files: list[dict[str, Any]]) -> Wheel:
    name = f"erudition_mcp-{version}-py3-none-any.whl"
    found = next((file for file in files if file["filename"] == name), None)
    if found is None:
        raise Unproven(f"{PACKAGE} {version} has no wheel on PyPI")
    url, sha256 = found["url"], found["digests"]["sha256"]
    if not url.startswith(SCHEME) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise Unproven(_STRANGE)
    return Wheel(version, name, url, sha256)


def _check_publisher(version: str, file: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", file):
        raise Unproven(_STRANGE)
    said = ask(f"/integrity/{PACKAGE}/{version}/{file}/provenance")
    bundles = said["attestation_bundles"] if said is not None else []
    if not bundles or not all(bundle["attestations"] for bundle in bundles):
        raise Unproven(f"PyPI doesn't say who published {file}")
    for bundle in bundles:
        publisher = bundle["publisher"]
        if {key: publisher.get(key) for key in PUBLISHER} != PUBLISHER:
            raise Unproven(f"PyPI says someone else published {file}")


def ask(path: str) -> dict[str, Any] | None:
    """PyPI's JSON answer at `path`, None where it has nothing. Raises Unproven."""
    data = _get(PYPI + path, _MOST_ANSWER, WAIT_SECONDS)
    try:
        answer = json.loads(data) if data is not None else None
    except (ValueError, RecursionError):
        raise Unproven(_STRANGE) from None
    if answer is not None and not isinstance(answer, dict):
        raise Unproven(_STRANGE)
    return answer


def fetch(wheel: Wheel, folder: Path) -> Path:
    """The judged file, downloaded into `folder`. Raises Unproven, and leaves
    nothing there, when it isn't byte for byte the one PyPI names."""
    data = _get(wheel.url, _MOST_WHEEL, WAIT_SECONDS * _WHEEL_WAITS)
    if data is None:
        raise Unproven(f"PyPI no longer has {wheel.name}")
    if hashlib.sha256(data).hexdigest() != wheel.sha256:
        raise Unproven(f"the {wheel.name} that came isn't the one PyPI names (its SHA-256 differs)")
    path = folder / wheel.name
    path.write_bytes(data)
    return path


def _get(url: str, most: int, seconds: float) -> bytes | None:
    """What is at `url`, None for a 404. A request says the package's name as
    its User-Agent and nothing of who asks; an answer that points elsewhere
    isn't followed. Raises Unproven after `seconds`, or for more than `most` bytes."""
    import http.client
    import urllib.error
    import urllib.request

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args: Any, **kwargs: Any) -> None:
            return None

    until, data = time.monotonic() + seconds, bytearray()
    request = urllib.request.Request(url, headers={"User-Agent": PACKAGE})
    try:
        with urllib.request.build_opener(Stay).open(request, timeout=WAIT_SECONDS) as answer:
            while part := answer.read1(65536):
                data += part
                if len(data) > most:
                    raise Unproven(f"PyPI unreachable (its answer is over {most // 1_000_000} MB)")
                if time.monotonic() > until:
                    raise TimeoutError("timed out")
    except urllib.error.HTTPError as exc:
        exc.close()
        if exc.code == 404:
            return None
        raise Unproven(f"PyPI unreachable (HTTP {exc.code})") from exc
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise Unproven(f"PyPI unreachable ({getattr(exc, 'reason', None) or exc})") from exc
    return bytes(data)
