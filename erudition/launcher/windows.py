"""Erudition's launcher on Windows: what `erudition.exe` on the PATH runs.

`erudition upgrade` puts this file into that program as its `__main__.py`,
with the folder of the versions written into it, and Python runs it with
`-I -S`. So it uses the standard library alone, reads nothing of the current
folder and nothing of the environment, and names each file by its full path.

The bridge (`erudition.launcher.with_bridge`) is this file too, beside the
`cli.py` of a uv tool install that it stands in for (`instead_of`).

It starts the version that `current` names and gives back its exit code. When
`current` can't be used, that is the newest whole version, with a line on
stderr. `read` is also how every other reader of `current` and `state.json`
reads them (`erudition.versions`).

`hook git-guard` with `--scope` decides whether a work account's command runs,
and Claude Code blocks a command on exit 2 alone. So both launchers ask the
version with the few lines of `ASK`, which end with `YES` once it has let the
command through. Any other end is 2: of a version that is damaged, that was
killed, or that never came to say anything.

`hook thread-filter` with `--scope` cuts what such an account reads of other
accounts' threads, and Claude Code shows the whole answer unless the hook ends
with 0 and prints JSON. So the launchers ask in the same way, keep what the
version says until it has ended, and print `NOTE` for any other end: what
`erudition.threads` shows for a thread that it couldn't check.
"""

from __future__ import annotations

import os
import re
import stat
import sys
import time

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any, NoReturn

HOME = "@HOME@"
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
READ_TRIES, READ_PAUSE = 25, 0.01
LOOKS, LOOK_PAUSE = 3, 0.05
YES = 77
MEND = "uv tool install --force --no-cache erudition-mcp, then erudition upgrade"
NOTE = (r"""{"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedMCPToolOutput": "{\"note\": \"Erudition couldn't check this """
        r"""thread, so its content is hidden. Run erudition doctor from the personal account.\"}"}}""")
ASK = """import sys
del sys.argv[0]
try:
    from erudition.cli import main
    said = main()
except SystemExit as end:
    said = end.code
sys.exit(@YES@ if said == 0 else 2)
""".replace("@YES@", str(YES))


def read(path: str) -> bytes | None:
    """What a small file holds, None when it isn't there, can't be read or is
    no plain file: a pipe would keep its reader waiting."""
    for tried in range(READ_TRIES):
        if tried:
            time.sleep(READ_PAUSE)
        try:
            if not stat.S_ISREG(os.stat(path).st_mode):
                return None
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


def named(current: bytes | None) -> str | None:
    """The version that `current` names, which holds this: one like 1.2.3 and
    a line break, and nothing else, since a file cut short can name another one."""
    text = (current or b"").decode("ascii", "replace")
    return text[:-1] if text.endswith("\n") and rank(text[:-1]) else None


def python(home: str, version: str) -> str:
    return os.path.join(home, "versions", version, "Scripts", "python.exe")


def program(home: str, version: str) -> str:
    return os.path.join(home, "versions", version, "Scripts", "erudition.exe")


def has(path: str) -> bool:
    """Whether a file is there and holds something."""
    try:
        return os.path.isfile(path) and os.path.getsize(path) > 0
    except OSError:
        return False


def is_whole(home: str, version: str) -> bool:
    return has(python(home, version)) and has(program(home, version))


def newest(home: str) -> str | None:
    """The newest whole version. One that this machine went back from is the
    last to be taken: it was left on purpose."""
    try:
        names = os.listdir(os.path.join(home, "versions"))
    except OSError:
        return None
    there = [name for name in names if rank(name) and is_whole(home, name)]
    left = held(home) if len(there) > 1 else None
    return max((name for name in there if name != left), key=rank, default=None)


def held(home: str) -> str | None:
    """The version that `state.json` holds back."""
    import json

    try:
        version = json.loads(read(os.path.join(home, "state.json")) or b"")["held"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    return version if isinstance(version, str) and rank(version) else None


def choose(home: str) -> str | None:
    """The version in use, else the newest. `current` is looked at more than
    once: while a replace of it is slow, Windows takes the name away, for up
    to 23 ms where it was measured (one switch in 18,000)."""
    for look in range(LOOKS):
        if look:
            time.sleep(LOOK_PAUSE)
        version = named(read(os.path.join(home, "current")))
        if version is not None and is_whole(home, version):
            return version
    other = newest(home)
    if other is not None:
        why = "no version could be read from it" if version is None else f"{version} isn't whole"
        say(f"{os.path.join(home, 'current')} names no installed version ({why}); running {other}")
    return other


def say(text: str) -> None:
    """A line on stderr. One that can't be written there changes no exit code."""
    # platform: Windows gives a program's stderr the old code page, and None when it was closed.
    if sys.stderr is not None:
        try:
            sys.stderr.buffer.write(f"erudition: {text}\n".encode("utf-8", "backslashreplace"))
            sys.stderr.buffer.flush()
        except OSError:
            pass


def is_guard(args: list[str]) -> bool:
    return "git-guard" in args and is_an_accounts_hook(args)


def is_filter(args: list[str]) -> bool:
    return "thread-filter" in args and is_an_accounts_hook(args)


def is_an_accounts_hook(args: list[str]) -> bool:
    return "hook" in args and any(arg == "--scope" or arg.startswith("--scope=") for arg in args)


def code_for_nothing(args: list[str]) -> int:
    """How it ends when no version could answer."""
    if is_filter(args):
        return answer(b"")
    return 2 if is_guard(args) else 127


def answer(said: bytes) -> int:
    """Print what the filter `said`, the note in place of nothing."""
    sys.stdout.buffer.write(said if said.strip() else NOTE.encode() + b"\n")
    sys.stdout.buffer.flush()
    return 0


def start(argv: list[str], keeps: bool = False) -> tuple[int, bytes]:
    """Run `argv` with this process's input and output until it ends; its
    exit code, and what it printed when that is kept back."""
    import signal
    import subprocess

    # platform: Ctrl-C reaches every process of the console; the version decides what it does, and this one waits for it.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    put_into_job = ends_with_this_process()
    child = subprocess.Popen(argv, executable=argv[0], stdin=None, stdout=subprocess.PIPE if keeps else None, close_fds=False)
    put_into_job(child)
    said, _ = child.communicate()
    return child.returncode, said or b""


def ends_with_this_process() -> Callable[[Any], object]:
    """What puts a child into a job that Windows closes, and so ends the
    child, when this process ends in whatever way. What the child itself
    starts is outside the job, as with the launchers of uv and pip: the page's
    server and the digest live on. The job is made before the child, which
    else has started others by then."""
    if sys.platform != "win32":
        return lambda child: None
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
    return lambda child: kernel32.AssignProcessToJobObject(job, int(child._handle))


def failed(which: str, exc: Exception) -> None:
    say(f"the {which} failed ({type(exc).__name__}: {exc}); to mend it, close every session, then run {MEND}")


def run_version(home: str, args: list[str]) -> int:
    version = choose(home)
    if version is None:
        say(f"no version under {os.path.join(home, 'versions')} can run; install one: {MEND}")
        return code_for_nothing(args)
    return start_version(home, version, args)


def start_version(home: str, version: str, args: list[str]) -> int:
    if not is_guard(args) and not is_filter(args):
        return start([python(home, version), "-P", "-m", "erudition", *args])[0]
    code, said = start([python(home, version), "-P", "-c", ASK, program(home, version), *args], keeps=is_filter(args))
    if is_filter(args):
        return answer(said if code == YES else b"")
    return 0 if code == YES else 2


def main() -> None:
    args = sys.argv[1:]
    try:
        code = run_version(HOME, args)
    except Exception as exc:  # noqa: BLE001
        failed("launcher", exc)
        code = code_for_nothing(args)
    leave(code)


def leave(code: int) -> NoReturn:
    # platform: Windows' exit codes have 32 bits without a sign (Ctrl-C is 3221225786), and Python's exit takes them with one.
    os._exit(code if code < 2**31 else code - 2**32)


def instead_of(before: Callable[[], object]) -> object:
    """What the bridge in a uv tool install runs in place of `before`, that
    install's own `main`: the version that the launcher would run, and
    `before` only where there is none. Its answer as the guard and as the
    filter is held to the same rule as a version's (`ASK`)."""
    args = sys.argv[1:]
    try:
        version = choose(HOME)
        if version is not None:
            leave(start_version(HOME, version, args))
    except Exception as exc:  # noqa: BLE001
        failed("bridge", exc)
        leave(code_for_nothing(args))
    if not is_guard(args) and not is_filter(args):
        return before()
    import io

    stdout, kept = sys.stdout, io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    if is_filter(args):
        sys.stdout = kept
    said: object = None
    try:
        said = before()
    except SystemExit as end:
        said = end.code
    except BaseException as exc:  # noqa: BLE001
        say(f"the hook failed ({type(exc).__name__}: {exc})")
    sys.stdout = stdout
    for stream in (stdout, sys.stderr, kept):
        try:
            stream.flush()
        except (OSError, ValueError, AttributeError):
            continue
    if is_filter(args):
        leave(answer(kept.buffer.getvalue() if said == 0 else b""))  # type: ignore[attr-defined]
    leave(0 if said == 0 else 2)


if __name__ == "__main__":
    main()
