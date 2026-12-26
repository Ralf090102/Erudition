"""Which Erudition version a vault wants (`System/pins.toml`).

A work account may be able to write that file, so its word decides nothing
alone. The machine manifest's `erudition_version` is the floor: a file that
names less, or that can't be read as a version, doesn't count. Why it didn't
is said in fixed words, never in the file's own, since the owner's sessions
read them. `Vault.pin` is how everyone reads it.

Who may name a version doesn't decide what is installed: PyPI does. `judged`
takes one only when PyPI says that this project's own release workflow
published each of its files. That is PyPI's word over HTTPS; the signature in
its answer isn't checked. PyPI is asked by `erudition pin`, by
`erudition upgrade` and once a day by the page, unless "Look for new versions"
is off (`updates.DailyLook`), never by a hook, and told the package and the
version.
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
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from erudition import dailynote
from erudition.manifest import not_utf8, text_in

if TYPE_CHECKING:
    from erudition.config import EruditionConfig
    from erudition.vault import Vault

PATH = "System/pins.toml"
MOST_BYTES = 16 * 1024
# platform: only Windows refuses to open a file while another program replaces it, and only briefly.
_REPLACED_WITHIN = 0.5 if sys.platform == "win32" else 0.0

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


_BAD_FLOOR = "the machine manifest's erudition_version isn't one like 1.2.3"


def pin_of(vault: Path, floor: object) -> Pin:
    """The vault's pin, `floor` being its manifest's `erudition_version`. A
    floor that is no version lets no file count: there is nothing to hold it to."""
    if floor is not None and not is_version(floor):
        return Pin(problem=_BAD_FLOOR)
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


def _tables(data: bytes) -> dict[str, Any]:
    """What the file says, each float in its own words: `nan` isn't even
    equal to itself, and two readings of the file are compared."""
    try:
        return tomllib.loads(text_in(data), parse_float=str)
    except UnicodeDecodeError as exc:
        raise _DoesNotCount(f"it {not_utf8(exc)}") from None
    except (ValueError, RecursionError) as exc:
        raise _DoesNotCount(f"it isn't valid TOML{_where(exc)}") from None


def _where(exc: Exception) -> str:
    """The line an error of `tomllib` ends with. The rest of it can quote the file."""
    found = re.search(r" \((?:at (line [0-9]+), column [0-9]+|at end of document)\)\Z", str(exc))
    return f" ({found[1] or 'at its end'})" if found else ""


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
        raise Unproven("PyPI's answer is about another package or version")
    taken_back = [thing.get("yanked") for thing in (info, *files)]
    if True in taken_back:
        raise Unproven(f"{PACKAGE} {version} was taken back (yanked)")
    if any(said is not False for said in taken_back):
        raise Unproven(f"PyPI doesn't say whether {PACKAGE} {version} was taken back")
    wheel = _wheel(version, files)
    for file in files:
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", file["filename"]):
            raise Unproven(f"PyPI names a file of {PACKAGE} {version} that can't be asked about")
        _check_publisher(version, file["filename"])
    return wheel


def _wheel(version: str, files: list[dict[str, Any]]) -> Wheel:
    name = f"erudition_mcp-{version}-py3-none-any.whl"
    found = next((file for file in files if file["filename"] == name), None)
    if found is None:
        raise Unproven(f"{PACKAGE} {version} has no wheel on PyPI")
    url, sha256 = found["url"], found["digests"]["sha256"]
    if not url.startswith(SCHEME):
        raise Unproven(f"PyPI gives no https address for the wheel of {PACKAGE} {version}")
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise Unproven(f"PyPI gives no SHA-256 for the wheel of {PACKAGE} {version}")
    return Wheel(version, name, url, sha256)


def _check_publisher(version: str, file: str) -> None:
    said = ask(f"/integrity/{PACKAGE}/{version}/{file}/provenance")
    bundles = said["attestation_bundles"] if said is not None else []
    if not bundles or not all(_attests(bundle["attestations"]) for bundle in bundles):
        raise Unproven(f"PyPI doesn't say who published {file}")
    for bundle in bundles:
        publisher = bundle["publisher"]
        if {key: publisher.get(key) for key in PUBLISHER} != PUBLISHER:
            raise Unproven(f"PyPI says someone else published {file}")


def _attests(attestations: object) -> bool:
    return (isinstance(attestations, list) and len(attestations) > 0
            and all(isinstance(one, dict) and len(one) > 0 for one in attestations))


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
    """What is at `url`, None for a 404. Raises Unproven for more than `most`
    bytes, or when it isn't all there `seconds` after it was asked for. A
    socket's own limit can't say that: it starts anew with each byte and each
    address of a host, and looking a host up has none. So a thread asks, and
    is left alone once the time is up."""
    import threading

    until = time.monotonic() + seconds
    came: list[bytes | Exception | None] = []

    def ask() -> None:
        try:
            came.append(_answer(url, most, until))
        except Exception as exc:  # noqa: BLE001
            came.append(exc)

    thread = threading.Thread(target=ask, daemon=True)
    thread.start()
    while thread.is_alive() and (left := until - time.monotonic()) > 0:
        # platform: on Windows Ctrl-C isn't heard during a wait, so it is a short one each time.
        thread.join(min(left, 0.2))
    if not came:
        raise Unproven(_LATE)
    if isinstance(came[0], Exception):
        raise came[0]
    return came[0]


_LATE = "PyPI unreachable (timed out)"


def _answer(url: str, most: int, until: float) -> bytes | None:
    """`_get`'s request. It says the package's name as its User-Agent and
    nothing of who asks, and an answer that points elsewhere isn't followed."""
    import http.client
    import urllib.error
    import urllib.request

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args: Any, **kwargs: Any) -> None:
            return None

    data = bytearray()
    request = urllib.request.Request(url, headers={"User-Agent": PACKAGE})
    try:
        with urllib.request.build_opener(Stay).open(request, timeout=WAIT_SECONDS) as answer:
            while part := answer.read1(65536):
                data += part
                if len(data) > most:
                    raise Unproven(f"PyPI unreachable (its answer is over {most // 1_000_000} MB)")
                if time.monotonic() > until:
                    raise Unproven(_LATE)
    except urllib.error.HTTPError as exc:
        exc.close()
        if exc.code == 404:
            return None
        raise Unproven(f"PyPI unreachable (HTTP {exc.code})") from exc
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise Unproven(f"PyPI unreachable ({getattr(exc, 'reason', None) or exc})") from exc
    return bytes(data)


class _Refusal(Exception):
    """The one line said, with exit 1 and nothing written."""


def run(argv: list[str]) -> int:
    """`erudition pin [<x.y.z> [--check]]`. A work account runs it too, with
    the grants the approved table gives it on `System/pins.toml`."""
    import argparse

    from erudition.config import EruditionConfigError, from_machine

    parser = argparse.ArgumentParser(prog="erudition pin", description="See or raise the erudition version the vault wants.")
    parser.add_argument("version", nargs="?", help="pin this version (x.y.z); without it, say what is pinned")
    parser.add_argument("--check", action="store_true", help="say what pinning it would do, and write nothing")
    args = parser.parse_args(argv)
    if args.check and args.version is None:
        parser.error("--check needs a version")
    try:
        config = from_machine()
        account = _account(config, ("read",) if args.version is None else ("write", "read"))
        return _run(config, account, args.version, args.check)
    except EruditionConfigError as exc:
        print(f"❌ pin: {exc}")
    except _Refusal as refusal:
        print(refusal)
    except KeyboardInterrupt:
        print("❌ pin: stopped")
        return 130
    return 1


def _account(config: EruditionConfig, actions: tuple[Literal["read", "write"], ...]) -> str | None:
    """The account this shell runs as, None for the personal one, once it may
    do all the `actions` with the file. Raising the pin tells what it was, so
    it takes the right to read it too. A refusal is logged for the owner."""
    from erudition import access, refusals

    vault = config.vault_path
    lock = access.load_lock(vault)
    account = access.current_account(vault, lock=lock)
    try:
        name = access.run_as(account, config.scope, lock)
    except access.AccessRefused as exc:
        rule = f"lock: {lock.kind}" if isinstance(lock, access.LockProblem) else exc.detail
        refusals.record(vault, account=account.id, action="use", path="", zone=None, rule=rule, surface="pin")
        raise _Refusal(f"Refused: {exc}.") from exc
    if name is None:
        return None
    assert isinstance(lock, access.AccessTable)
    for action in actions:
        found = access.AccountView(name, lock, vault).decision(PATH, action)
        if not found.allowed:
            refusals.record(vault, account=name, action=action, path=PATH, zone=found.zone, rule=found.rule, surface="pin")
            raise _Refusal(f"Refused: {name} has no grant {'for' if action == 'read' else 'to write'} this path.")
    return name


def _run(config: EruditionConfig, account: str | None, version: str | None, check: bool) -> int:
    from erudition import access
    from erudition.git_utils import commit_write
    from erudition.logline import vault_lock
    from erudition.manifest import ManifestError
    from erudition.vault import Vault

    vault = config.vault_path
    try:
        if version is None:
            return _show(Vault.of(config).pin)
        if not is_version(version):
            raise _Refusal(f"❌ pin: a version is written like 1.2.3, not {version!r}")
        now, text = _plan(Vault.of(config), version)
        if text is not None:
            if why := published(version):
                raise _Refusal(f"❌ pin: {why}")
            if check:
                print(f"↷ pin: would pin {version} (now {now.version or 'none'})")
                return 0
            with vault_lock(vault):
                now, text = _plan(Vault.of(config), version)
                if text is not None:
                    dailynote.write_atomic(vault, vault / PATH, text, newline="")
    except ManifestError as exc:
        raise _Refusal(f"❌ pin: {exc if account is None else access.CONFIG_ERROR}") from exc
    except TimeoutError as exc:
        raise _Refusal(f"❌ pin: {PATH} wasn't written (another session is writing to the vault)") from exc
    except OSError as exc:
        raise _Refusal(f"❌ pin: {PATH} wasn't written ({exc.strerror or type(exc).__name__})") from exc
    if text is None:
        print(f"✅ pin: {version} is already pinned")
        return 0
    print(f"✅ pin: {version} is pinned (was {now.version or 'none'})")
    if config.auto_commit and (warning := commit_write(vault, PATH, "pin", quoting=account is None)):
        print(f"⚠️ pin: {warning}")
    return 0


def _show(now: Pin) -> int:
    import erudition

    source = {"file": PATH, "manifest": "the machine manifest"}
    print(f"pin: {now.version} ({source[now.source]})" if now.source else "pin: none")
    print(f"floor: {now.floor or 'none'}")
    print(f"installed: {erudition.__version__}")
    if now.problem:
        print(f"⚠️ {now.problem}")
    return 0


def _plan(vault: Vault, version: str) -> tuple[Pin, str | None]:
    """The pin as it is, and what the file has to say for `version` to be it:
    None when it is already. A file that doesn't count is mended when all
    that is wrong with it is the version."""
    now = vault.pin
    if now.problem == _BAD_FLOOR:
        raise _Refusal(f"❌ pin: {now.problem}")
    if now.version == version and now.problem is None:
        return now, None
    if now.version is not None and older(version, now.version):
        by_hand = f"; to lower that, edit {PATH}" if now.source == "file" else ""
        raise _Refusal(f"❌ pin: {version} is below the pin, {now.version}{by_hand}")
    try:
        data = _bytes(vault.path / PATH) or b""
        tables = _tables(data)
    except _DoesNotCount as why:
        raise _Refusal(f"❌ pin: {PATH} doesn't count: {why}. Mend or delete it first") from None
    text = _with_version(text_in(data), tables, version)
    if text is None:
        raise _Refusal(f"❌ pin: the version in {PATH} has to be changed by hand")
    return now, text


_TABLE = r"""(?:erudition|"erudition"|'erudition')"""
_HEADER = re.compile(rf"^[ \t]*\[[ \t]*{_TABLE}[ \t]*\][^\r\n]*", re.MULTILINE)
_INLINE = re.compile(rf"^[ \t]*{_TABLE}[ \t]*=[ \t]*\{{[ \t]*", re.MULTILINE)
_VERSION_SET = re.compile(
    r"""(?<![\w"'-])["']?version["']?[ \t]*=[ \t]*(?P<value>"[^"\r\n]*"|'[^'\r\n]*'|[^\s#,}]+)""")
_MOST_PLACES = 50


def _with_version(text: str, wanted: dict[str, Any], version: str) -> str | None:
    """The file's `text`, which says what is in `wanted`, with this version
    and everything else as it was. Each place the version could stand is
    tried and the outcome read, so a line that only looks like it isn't
    taken. None when no place will do."""
    table = wanted.setdefault("erudition", {})
    if not isinstance(table, dict):
        return None
    places = _over_the_old(text, version) if "version" in table else _as_a_new_line(text, version)
    table["version"] = version
    for changed in islice(places, _MOST_PLACES):
        try:
            if _tables(data := changed.encode()) == wanted and len(data) <= MOST_BYTES:
                return changed
        except _DoesNotCount:
            continue
    return None


def _over_the_old(text: str, version: str) -> Iterator[str]:
    for found in _VERSION_SET.finditer(text):
        yield f'{text[:found.start("value")]}"{version}"{text[found.end("value"):]}'


def _as_a_new_line(text: str, version: str) -> Iterator[str]:
    end = "\r\n" if "\r\n" in text else "\n"
    for found in _HEADER.finditer(text):
        yield f'{text[:found.end()]}{end}version = "{version}"{text[found.end():]}'
    for found in _INLINE.finditer(text):
        for comma in ("", ", "):
            yield f'{text[:found.end()]}version = "{version}"{comma}{text[found.end():]}'
    before = text if not text or text.endswith("\n") else text + end
    yield f'{before}{end if text else ""}[erudition]{end}version = "{version}"{end}'
