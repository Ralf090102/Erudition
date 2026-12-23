"""Where the programs that Erudition starts are: on the PATH, each by its full
path, never in the folder Erudition happens to run in.

That folder is the repo a session was opened in, for a hook and for the MCP
server, and a repo can hold a `git.exe` or a `uv.cmd` of its own. Every start of
a program goes through `find`, or `require` when the start is to fail as it does
for a program that isn't installed."""

from __future__ import annotations

import errno
import os
import sys
from pathlib import Path

_PATHEXT = ".COM;.EXE;.BAT;.CMD;.VBS;.JS;.WS;.MSC"
_found: dict[tuple[str, str, str], str] = {}


# platform: Windows looks in the current folder before the PATH: `shutil.which` in Python 3.11 always, later unless
# platform: NoDefaultCurrentDirectoryInExePath is set, and so does the system for an .exe started by its bare name.
def find(name: str, path: str | None = None) -> str | None:
    """The full path of the program `name` on the PATH, or on `path`; None when
    it isn't there. An entry that isn't a full path doesn't count, and neither
    does a `name` with a folder in it that isn't one. On Windows a name gets the
    endings of PATHEXT. A program that was found is kept for the process while
    it is there and the PATH is the same."""
    searched = os.environ.get("PATH", os.defpath) if path is None else path
    endings = (os.environ.get("PATHEXT") or _PATHEXT) if sys.platform == "win32" else ""
    asked = (name, searched, endings)
    known = _found.get(asked)
    if known is not None and _runs(known):
        return known
    program = _look(name, searched.split(os.pathsep), endings)
    if program is not None:
        _found[asked] = program
    return program


def _look(name: str, folders: list[str], pathext: str) -> str | None:
    endings = [ending for ending in pathext.split(";") if ending]
    if not endings or name.lower().endswith((".exe", *(ending.lower() for ending in endings))):
        endings = [""]
    if os.path.dirname(name):
        folders = [os.path.dirname(name)]
    places = (os.path.join(folder, os.path.basename(name) + ending)
              for folder in folders if Path(folder).is_absolute() for ending in endings)
    return next(filter(_runs, places), None)


def _runs(file: str) -> bool:
    return os.access(file, os.X_OK) and not os.path.isdir(file)


def require(name: str, path: str | None = None) -> str:
    """The full path of a program that the system starts itself, an `.exe` on
    Windows. Raises the system's own FileNotFoundError when there is none."""
    # platform: only an .exe is started without cmd.exe, which would read the arguments given to a .cmd as its own.
    program = find(f"{name}.exe" if sys.platform == "win32" else name, path)
    if program is not None:
        return program
    if sys.platform == "win32":
        import ctypes

        raise FileNotFoundError(errno.ENOENT, ctypes.FormatError(2).rstrip(". "), None, 2)
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


def of_windows() -> str:
    """The folder of Windows' own programs, for `path`: `cmd` and `taskkill`
    are there whatever the PATH says."""
    return os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32")
