"""Which Erudition version a vault wants (`System/pins.toml`).

A work account may be able to write that file, so its word decides nothing
alone. The machine manifest's `erudition_version` is the floor: a file that
names less, or that can't be read as a version, doesn't count. Why it didn't
is said in fixed words, never in the file's own, since the owner's sessions
read them. `Vault.pin` is how everyone reads it.
"""

from __future__ import annotations

import os
import re
import stat
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from erudition import dailynote

PATH = "System/pins.toml"
MOST_BYTES = 16 * 1024
# platform: only Windows refuses to open a file while another program replaces it, and only briefly.
_REPLACED_WITHIN = 1.0 if sys.platform == "win32" else 0.0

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
