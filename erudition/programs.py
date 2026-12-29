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
import threading
from pathlib import Path

_PATHEXT = ".COM;.EXE;.BAT;.CMD;.VBS;.JS;.WS;.MSC"
_found: dict[tuple[str, str, str], str] = {}
_LEAVES_IT_OUT = "NODEFAULTCURRENTDIRECTORYINEXEPATH"
_added = False


def leave_out_the_current_folder() -> None:
    """On Windows, have everything this process starts look for programs on the
    PATH alone, and what that starts in turn: a `claude.cmd` that npm made
    names `node`, and a git hook may name anything. Every command, every hook
    and the MCP server begin with it."""
    # platform: cmd.exe and CreateProcess skip the current folder for a bare name when this variable is there. cmd.exe
    # platform: then finds nothing at all on a PATH that begins with an empty entry.
    global _added
    if sys.platform != "win32":
        return
    if _LEAVES_IT_OUT not in os.environ:
        os.environ[_LEAVES_IT_OUT] = "1"
        _added = True
    if os.environ.get("PATH", "").startswith(";"):
        os.environ["PATH"] = os.environ["PATH"].lstrip(";")


def environment_given() -> dict[str, str]:
    """This process's environment without what `leave_out_the_current_folder`
    added, for a program that is the person's own and outlives this one."""
    return {name: value for name, value in os.environ.items() if not (_added and name == _LEAVES_IT_OUT)}


def closes_files() -> bool:
    """`close_fds` of `subprocess` for a program that is started now: whether
    it is to close this process's files, or is known to be given none. One that
    this process was itself started with is given on unless it is closed."""
    # platform: to close them, Python on macOS copies its whole process first (3 to 5 ms for a start, not 0.5). Every file is made as one that no program is given, but a pipe or a socket only a moment later there, and another thread may start a program in between.
    if sys.platform != "darwin" or threading.active_count() > 1:
        return True
    try:
        return any(map(_is_given_on, os.listdir("/dev/fd")))
    except OSError:
        return True


def _is_given_on(name: str) -> bool:
    """Whether a program is given the open file of that number; the first three are its own."""
    try:
        return int(name) > 2 and os.get_inheritable(int(name))
    except OSError:
        return False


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
