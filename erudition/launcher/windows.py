"""Erudition's launcher on Windows: what `erudition.exe` on the PATH runs.

`erudition upgrade` puts this file into that program as its `__main__.py`,
with the folder of the versions written into it, and Python runs it with
`-I -S`. So it uses the standard library alone, reads nothing of the current
folder and nothing of the environment, and names each file by its full path.

It starts the version that `current` names and gives back its exit code. When
`current` can't be used, that is the newest whole version, with a line on
stderr. `read` is also how every other reader of `current` and `state.json`
reads them (`erudition.versions`).
"""

from __future__ import annotations

import os
import re
import sys
import time

HOME = "@HOME@"
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
READ_TRIES, READ_PAUSE = 5, 0.01


def read(path: str) -> bytes | None:
    """What a small file holds, None when it isn't there or can't be read."""
    for tried in range(READ_TRIES):
        if tried:
            time.sleep(READ_PAUSE)
        try:
            with open(path, "rb") as file:
                return file.read(65536)
        except PermissionError:
            # platform: Windows refuses to open a file in the moment another program replaces it.
            continue
        except OSError:
            return None
    return None


def rank(version: str) -> tuple[int, ...]:
    """Where a version stands among the others, `()` for what is none."""
    found = VERSION.fullmatch(version)
    return tuple(int(part) for part in found.groups()) if found else ()


def named(home: str) -> str | None:
    """The version that `current` names: one like 1.2.3 and a line break,
    and nothing else, since a file cut short can name another one."""
    data = (read(os.path.join(home, "current")) or b"").decode("ascii", "replace")
    return data[:-1] if data.endswith("\n") and rank(data[:-1]) else None


def python(home: str, version: str) -> str:
    return os.path.join(home, "versions", version, "Scripts", "python.exe")


def is_whole(home: str, version: str) -> bool:
    return os.path.isfile(python(home, version)) and os.path.isfile(os.path.join(home, "versions", version, "Scripts", "erudition.exe"))


def newest(home: str) -> str | None:
    try:
        names = os.listdir(os.path.join(home, "versions"))
    except OSError:
        return None
    return max((name for name in names if rank(name) and is_whole(home, name)), key=rank, default=None)


def choose(home: str) -> str | None:
    version = named(home)
    if version is not None and is_whole(home, version):
        return version
    version = newest(home)
    if version is not None:
        say(f"{os.path.join(home, 'current')} names no installed version; running {version}")
    return version


def say(text: str) -> None:
    print(f"erudition: {text}", file=sys.stderr, flush=True)


def code_for_nothing(args: list[str]) -> int:
    # platform: Claude Code lets a command through unless its hook exits 2, whatever else went wrong.
    scoped = any(arg == "--scope" or arg.startswith("--scope=") for arg in args)
    return 2 if scoped and "hook" in args and "git-guard" in args else 127


def start(argv: list[str]) -> int:
    """Run `argv` with this process's input and output until it ends; its exit code."""
    import signal
    import subprocess

    # platform: Ctrl-C reaches every process of the console; the version decides what it does, and this one waits for it.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    child = subprocess.Popen(argv, executable=argv[0], close_fds=False)
    job = end_with_this_process(child)
    code = child.wait()
    del job
    return code


def end_with_this_process(child: object) -> object:
    """Put the child into a job that Windows closes, and so ends the child,
    when this process ends in whatever way. What the child itself starts is
    outside the job, as with the launchers of uv and pip: the page's server
    and the digest live on. The job, to be held until the child has ended."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD),
        ]

    class Extended(ctypes.Structure):
        _fields_ = [
            ("Basic", Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    extended_limits, kill_on_close, silent_breakaway = 9, 0x2000, 0x1000
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel32.CreateJobObjectW(None, None)
    limits = Extended()
    limits.Basic.LimitFlags = kill_on_close | silent_breakaway
    kernel32.SetInformationJobObject(job, extended_limits, ctypes.byref(limits), ctypes.sizeof(limits))
    kernel32.AssignProcessToJobObject(job, int(child._handle))  # type: ignore[attr-defined]
    return job


def run(home: str, args: list[str]) -> int:
    version = choose(home)
    if version is None:
        say(f"no version under {os.path.join(home, 'versions')} can run; install one: uv tool install --force erudition-mcp")
        return code_for_nothing(args)
    return start([python(home, version), "-P", "-m", "erudition", *args])


def main() -> None:
    args = sys.argv[1:]
    try:
        code = run(HOME, args)
    except Exception as exc:  # noqa: BLE001
        say(f"the launcher failed ({type(exc).__name__}: {exc})")
        code = code_for_nothing(args)
    # platform: Windows' exit codes have 32 bits without a sign (Ctrl-C is 3221225786), and Python's exit takes them with one.
    os._exit(code if code < 2**31 else code - 2**32)


if __name__ == "__main__":
    main()
