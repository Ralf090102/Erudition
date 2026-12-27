"""The `erudition` on the PATH where versions have folders of their own.

It is one small file that runs the version `current` names: a shell script on
macOS and Linux (`posix.sh`), and on Windows `t64.exe` with a line that names
a Python and the script `windows.py`. The folder of the versions is written
into it, so no variable a session's environment sets leads it elsewhere.

On Windows a session that was started before the move from a uv tool install
keeps uv's `erudition.exe` open, so that the launcher can't take its place yet.
Until it can, that program leads to the version in use by the bridge: the
`cli.py` it runs gets a few lines at its end (`with_bridge`) and `windows.py`
as a module beside it (`bridge`).

`t64.exe` is the launcher stub of `distlib` 0.4.5 as PyPI has it, which pip
ships too; its licence is `LICENSE-t64.txt`.
"""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

from erudition.launcher import windows

FILES = ("posix.sh", "windows.py", "t64.exe", "LICENSE-t64.txt")
_HERE = Path(__file__).resolve().parent
BRIDGE = "_bridge.py"
NOTE = windows.NOTE
"""What `thread-filter` prints in place of an answer that nobody could check: both launchers, the bridge and the
command in an account's settings.json (`erudition.bootstrap`)."""
_MARK = b"\n\n# --- Erudition's bridge; above it is the file as uv installed it ---\n"
_HANDS_ON = b'''
_main_of_this_install = main


def main(*given, **named):
    """Run the version that Erudition's `current` names; without one, this install."""
    if given or named:
        return _main_of_this_install(*given, **named)
    import os
    import sys

    try:
        from erudition._bridge import instead_of
    except Exception:
        if "hook" in sys.argv and any(word.split("=")[0] == "--scope" for word in sys.argv):
            if "thread-filter" in sys.argv:
                print(@NOTE@, flush=True)
                os._exit(0)
            if "git-guard" in sys.argv:
                os._exit(2)
        return _main_of_this_install()
    return instead_of(_main_of_this_install)
'''.replace(b"@NOTE@", ascii(NOTE).encode())


def for_posix(home: Path) -> bytes:
    text = _source("posix.sh").replace("@ASK@", _quoted(windows.ASK), 1).replace("@NOTE@", _quoted(NOTE), 1)
    text = text.replace("@YES@", str(windows.YES), 1)
    return os.fsencode(text.replace("@HOME@", _quoted(str(home)), 1))


def for_windows(home: Path, python: Path) -> bytes:
    """`python` is the one that runs the script: not a version's own, which
    could then never be deleted while the launcher runs."""
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr(zipfile.ZipInfo("__main__.py"), bridge(home))
    return _stub() + f'#!"{python}" -I -S\r\n'.encode() + packed.getvalue()


def python_of(launcher: bytes) -> Path | None:
    """The Python a launcher for Windows names, None for any other file."""
    begins, ends, stub = b'#!"', b'" -I -S\r\n', _stub()
    if not launcher.startswith(stub + begins) or ends not in launcher:
        return None
    return Path(launcher[len(stub) + len(begins):launcher.index(ends, len(stub))].decode())


def leads_to(program: bytes, home: Path) -> bool:
    """Whether this is a launcher, of whatever version of Erudition, for the
    versions in `home`: each one says so in the same two lines."""
    if python_of(program) is None:
        named = os.fsencode(f"\ne_home={_quoted(str(home))}\n")
        return program.startswith(b"#!/bin/sh\n''':'\n# Erudition's launcher") and named in program
    try:
        with zipfile.ZipFile(io.BytesIO(program)) as packed:
            return _names(packed.read("__main__.py"), home)
    except (zipfile.BadZipFile, KeyError):
        return False


def _names(script: bytes, home: Path) -> bool:
    return f"\nHOME = {ascii(str(home))}\n".encode() in script


def bridge(home: Path) -> bytes:
    """`windows.py` for the versions in `home`."""
    return _source("windows.py").replace('"@HOME@"', ascii(str(home)), 1).encode()


def with_bridge(cli: bytes) -> bytes:
    """The `cli.py` of a uv tool install, whose `main` hands on to the version in use."""
    return without_bridge(cli) + _MARK + _HANDS_ON


def without_bridge(cli: bytes) -> bytes:
    """What uv installed as `cli.py`."""
    return cli.partition(_MARK)[0]


def is_bridged(package: Path, home: Path) -> bool:
    """Whether the `erudition` in this folder hands on to the versions in `home`."""
    try:
        return _MARK in (package / "cli.py").read_bytes() and _names((package / BRIDGE).read_bytes(), home)
    except OSError:
        return False


def _source(name: str) -> str:
    return (_HERE / name).read_text(encoding="utf-8")


def _stub() -> bytes:
    return (_HERE / "t64.exe").read_bytes()


def _quoted(path: str) -> str:
    """`path` as the shell reads it back. The launcher is also read by
    Python, inside a text in three quotes, so no three come together and a
    backslash stands doubled in double quotes."""
    apart = {"'": "'\"'\"'", "\\": "'\"\\\\\"'"}
    return "'" + "".join(apart.get(letter, letter) for letter in path) + "'"
