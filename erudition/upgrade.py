"""`erudition upgrade`: install the erudition version the vault pins.

The target is `--to <x.y.z>`, else the vault's pin (`Vault.pin`), which a
work account may have written. So nothing is installed for being named:
`pins.judged` first has PyPI say that this project's own workflow published
the version, and a version below the installed one needs `--to` with
`--older`. The current install is read from `uv tool dir`: its
`uv-receipt.toml` says PyPI or a source, unless the dist-info's
`direct_url.json` (written by a later `uv pip install` the receipt never saw)
says otherwise.

What is installed is the file that was judged. It is downloaded from the
address PyPI gave into `<uv tool dir>/../erudition-mcp-wheel`, compared with
PyPI's SHA-256 there and again right before uv runs, and what uv installed is
compared with it afterwards, both ways (`unlike`). How uv behaves, seen
2026-12-24 with 0.13.13 and 0.12.8 on macOS and with 0.12.8 on Windows,
decides how it is told:

- `--default-index` on the command line doesn't outrank `UV_INDEX`,
  `UV_INDEX_URL`, `UV_EXTRA_INDEX_URL` or `UV_FIND_LINKS`, and
  `UV_CONFIG_FILE` counts even with `--no-config`. So `uv_env` hands on only
  the `UV_` variables that say where uv's folders are and how it reaches the
  network, and `--no-config` leaves out every `uv.toml`.
- A wheel given by its path is written into the receipt as that path, and
  every later `uv tool upgrade` then fails once the file is gone. It also
  isn't checked against a hash in its URL. Given as a `--find-links` folder,
  the wheel in it is taken before the index's file of the same name and the
  receipt says `==<x>`, as for any install from PyPI.
- Another build of the same version that the index lists, with a build number
  or a narrower tag, is taken before the one in the folder. With
  `--exclude-newer-package` and a date before all of them none in an index
  counts, and the folder's, which has no date, still does. uv has that option
  since 0.8.4.
- A wheel that was once in that folder under the same name is taken from uv's
  cache, whatever is there now; `--refresh-package` has it look again.
- The receipt keeps that folder's name, and `uv tool upgrade` fails when it is
  gone. So the wheel is deleted after the install and the folder stays, empty.

A run that is killed once uv is done leaves an install that nobody compared,
and the wheel. While the wheel of the installed version is there, the next run
doesn't take that version for installed and installs it again.

Before installing, `<uv tool dir>/erudition-mcp` is renamed to
`<uv tool dir>/../erudition-mcp.prev` (outside the tools folder, where
`uv tool list` would warn about it), and on macOS and Linux the bin shim is
copied beside it. The install counts only when uv exits 0, the new folder
has a receipt and `erudition_mcp-<x>.dist-info`; anything else deletes the
new folder and renames `.prev` back, so a rollback needs no network.

On macOS and Linux uv installs in this process and both doctors then run
from the new bin shim. On Windows every running `erudition` holds the bin
shim, this one included, so `upgrade` refuses while any other runs and
otherwise hands the install to a detached child: the base interpreter
running a copy of this file with `-I`. That child waits for this process's
chain to exit, installs, and writes its result to
`<uv tool dir>/../erudition-mcp-upgrade.log`, which the next run prints
once. Everything the child calls therefore uses the standard library only,
and it is given `uv`'s path, since it can't ask `programs`;
erudition's own modules are imported inside the parent's functions. The
child is handed the wheel's SHA-256 and finds the wheel in its folder.

A page server that runs for the vault (`erudition ui`) is stopped before the
other running processes are counted, and runs again after the install, whether
that worked or not, for the account it ran for. On Windows the child starts
it, told so by `--page-vault` and `--page-config`.

All of that is the old way, for a version from before `versions.FIRST` and
for an install from a source. Every other upgrade is `_Beside`'s: each version
has a folder of its own (`versions.py`), the new one is installed and checked
beside the one in use, and nothing has to be closed, on Windows either.

The first of them moves the machine from its uv tool install, also when it
runs through `uvx`, which has its own copy in uv's cache. uv's install stays
whole and in use until `current` names the new version, and the launcher
takes the place of uv's program last; where that can't be done, `current` is
deleted again. What uv still holds is left to the person, with the command that
deletes it: uv's own would delete the launcher as well.

`--back` has `current` name the version that `state.json` says was in use
before. The one it leaves is `held`: nobody is asked to install it again
until the vault pins a newer one or `erudition upgrade` runs without `--back`.

Never writes the pin, the manifest, the lock or an account's settings: a
hook that is new in the version reaches those through `erudition bootstrap`.
The last lines say for which account that is left to do, as the new version's
own doctor found when it was checked (`left_to_do`). Where the lines of the
doctors are printed themselves they say it, and after a background run, in
which none runs, the person is sent to them.
"""

from __future__ import annotations

import argparse
import configparser
import contextlib
import csv
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import tomllib
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, NamedTuple

if TYPE_CHECKING:
    from erudition import access
    from erudition.installsteps import Steps
    from erudition.pins import Pin, Wheel
    from erudition.versions import Check, Failed, OnThePath, State, Versions

PACKAGE = "erudition-mcp"
DIST = "erudition_mcp"
PYPI_INDEX = "https://pypi.org/simple"
UV_VARIABLES = frozenset({
    "UV_CACHE_DIR", "UV_NO_CACHE", "UV_TOOL_DIR", "UV_TOOL_BIN_DIR", "UV_LINK_MODE",
    "UV_PYTHON", "UV_PYTHON_INSTALL_DIR", "UV_PYTHON_PREFERENCE", "UV_PYTHON_DOWNLOADS", "UV_MANAGED_PYTHON", "UV_NO_MANAGED_PYTHON",
    "UV_SYSTEM_CERTS", "UV_NATIVE_TLS", "UV_HTTP_TIMEOUT", "UV_HTTP_RETRIES", "UV_OFFLINE", "UV_EXCLUDE_NEWER",
})
UV_SINCE = {"--exclude-newer-package": "0.8.4", "--default-index": "0.4.23", "--no-project": "0.2.32", "--relocatable": "0.2.31"}
UV_ADDS = ("INSTALLER", "REQUESTED", "RECORD", "uv_cache.json")
INSTALL_TIMEOUT = 600
DOCTOR_TIMEOUT = 120
WAIT_SECONDS = 60
PAGE_STOP_SECONDS = 10
PAGE_START_TIMEOUT = 60
LAUNCHER_SECONDS = 2
MEND = f"uv tool install --force --no-cache {PACKAGE}, then erudition upgrade"
"""What mends each install, whatever of it is damaged or gone. `--no-cache`:
where uv makes hard links, as on Windows, a file that was damaged in place is
damaged in uv's cache too, and `--force` and `--reinstall` bring it back.
What can't import this holds it as a text (`launcher/`, `bootstrap.UNCHECKED`,
`hooks.py`), and a test compares them."""
PAGE_UNKNOWN = "the page's server was stopped and stays so, since the account it ran for isn't known any more; erudition ui starts one"


class Refusal(Exception):
    """One `❌ upgrade:` line and exit 1, with nothing installed."""


@dataclass(frozen=True)
class Proc:
    pid: int
    ppid: int
    image: str


class ToolPaths:
    """Where uv keeps the tool (`tools`: `uv tool dir`; `bin`: `uv tool dir
    --bin`) and the files `upgrade` keeps beside the tools folder. `wheels`
    holds the judged wheel until what uv made of it has been compared: while
    that of the installed version is there, nobody knows what is installed."""

    def __init__(self, tools: Path, bin: Path) -> None:
        self.tools, self.bin, self.folder = tools, bin, tools / PACKAGE
        self.prev, self.prev_shim, self.log, self.seen, self.script = (
            tools.parent / f"{PACKAGE}{end}"
            for end in (".prev", ".prev-shim", "-upgrade.log", "-upgrade.log.seen", "-upgrade.py")
        )
        self.wheels = tools.parent / f"{PACKAGE}-wheel"

    def wheel(self, version: str) -> Path:
        return self.wheels / f"{DIST}-{version}-py3-none-any.whl"

    def shim(self, windows: bool) -> Path:
        """The `erudition` that is on PATH."""
        return self.bin / ("erudition.exe" if windows else "erudition")


@dataclass(frozen=True)
class Outcome:
    ok: bool
    text: str
    warning: str | None = None


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _remove(path: Path) -> None:
    """Delete `path`, a folder or a file, if it exists."""
    if not os.path.lexists(path):
        return
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def _discard(path: Path) -> str | None:
    """Delete `path` if it exists; why it couldn't be, else None."""
    try:
        _remove(path)
    except OSError as exc:
        return f"couldn't delete {path} ({exc})"
    return None


def _last_line(text: str) -> str:
    """The last line that says something: uv ends its refusal of a value with
    a pointer to its help, below the reason."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return next((line for line in reversed(lines) if not line.startswith("For more information")), "")


def dist_infos(folder: Path) -> list[Path]:
    """The `erudition_mcp-*.dist-info` folders in a tool venv, either layout."""
    layouts = ("Lib/site-packages", "lib/python*/site-packages")
    return [path for layout in layouts for path in folder.glob(f"{layout}/{DIST}-*.dist-info")]


def _run(
    argv: list[str], timeout: float, env: dict[str, str] | None = None, cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        timeout=timeout, env=env, cwd=cwd,
    )


@dataclass(frozen=True)
class Page:
    """The vault's page server, to be started again: `config_dir` is the
    Claude config folder of the account it ran for, None for personal, whose
    own environment this is, as no other account runs `upgrade`."""

    vault: Path
    config_dir: Path | None


def start_page(program: Sequence[str], page: Page) -> str | None:
    """Have the installed `erudition`, started by `program`, start the vault's
    page server in the background; why it didn't, else None. The login link it
    prints is never shown, and nobody can use it after a minute."""
    env = {name: value for name, value in os.environ.items() if name != "T3CODE_THREAD_ID"}
    env["ERUDITION_VAULT_PATH"] = str(page.vault)
    if page.config_dir is not None:
        env["CLAUDE_CONFIG_DIR"] = str(page.config_dir)
    try:
        result = _run([*program, "ui", "--link"], PAGE_START_TIMEOUT, env)
    except (OSError, subprocess.SubprocessError) as exc:
        why = str(exc)
    else:
        if result.returncode == 0:
            return None
        why = _last_line(result.stderr) or _last_line(result.stdout) or f"exit {result.returncode}"
    return f"the page's server didn't start again ({why})"


def uv_env() -> dict[str, str]:
    """The environment uv installs in: no variable of its own that could name
    another source of packages, those of a later uv included."""
    return {name: value for name, value in os.environ.items() if not name.upper().startswith("UV_") or name.upper() in UV_VARIABLES}


def uv_failure(argv: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> str | None:
    """Run uv, in `uv_env` unless another is given; why it failed, else None."""
    try:
        result = _run(argv, INSTALL_TIMEOUT, uv_env() if env is None else env, cwd)
    except subprocess.TimeoutExpired:
        return f"uv timed out after {INSTALL_TIMEOUT} s"
    except OSError as exc:
        return f"uv didn't start: {exc}"
    if result.returncode == 0:
        return None
    if unknown := re.search(r"unexpected argument '(--[a-z-]+)'", result.stderr):
        since = f", which came with {UV_SINCE[unknown[1]]}" if unknown[1] in UV_SINCE else ""
        return f"this uv doesn't know {unknown[1]}{since}; update uv"
    if "Hash mismatch" in result.stderr:
        return "the file that uv read isn't the one that PyPI names: its SHA-256 differs"
    return _last_line(result.stderr) or _last_line(result.stdout) or f"uv exited {result.returncode}"


def _held(wheel: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(wheel)) as packed:
        return {name: packed.read(name) for name in packed.namelist() if not name.endswith("/")}


def _in_info(held: dict[str, bytes], name: str) -> str:
    """A file of the wheel's dist-info folder, empty when it has none."""
    return next((data for path, data in held.items() if path.endswith(f".dist-info/{name}") and path.count("/") == 1), b"").decode()


def _entry_points(held: dict[str, bytes]) -> configparser.ConfigParser:
    parsed = configparser.ConfigParser(delimiters=("=",), interpolation=None)
    parsed.optionxform = str  # type: ignore[assignment,method-assign]
    parsed.read_string(_in_info(held, "entry_points.txt"))
    return parsed


def odd(wheel: bytes) -> str | None:
    """What this wheel has that `unlike` can't compare once it is installed,
    else None. This project makes no such wheel."""
    try:
        held = _held(wheel)
        programs = _entry_points(held)
    except (zipfile.BadZipFile, configparser.Error, ValueError) as exc:
        return f"the wheel can't be read ({exc})"
    if data := next((name for name in held if name.split("/")[0].endswith(".data")), None):
        return f"the wheel has a .data folder ({data})"
    if programs.has_section("gui_scripts"):
        return f"the wheel has gui_scripts programs ({', '.join(programs['gui_scripts'])})"
    named = programs["console_scripts"] if programs.has_section("console_scripts") else ()
    capital = next((name for name in named if name != name.lower()), None)
    return f"the wheel has a program with a capital letter in its name ({capital})" if capital else None


def python_wanted(wheel: bytes) -> str | None:
    """The Pythons that this wheel runs on, such as `>=3.11`, None when it doesn't say."""
    from email.parser import HeaderParser

    return HeaderParser().parsestr(_in_info(_held(wheel), "METADATA"))["Requires-Python"]


def unlike(wheel: bytes, info: Path, by_path: bool = False) -> str | None:
    """Why the install with the dist-info folder `info` isn't this `wheel`,
    else None. Each file of the wheel is there byte for byte; one that has a
    `.data` folder, which uv empties, is therefore never like its install.
    And neither the install's RECORD nor the wheel's own folders hold more than
    those, uv's own (`UV_ADDS`, and `direct_url.json` for a wheel given `by_path`),
    the program of each entry point and what Python compiled. A late uv names
    every file there that it put anywhere; those up to 0.10 leave out one that
    the wheel's own RECORD left out."""
    held, site = _held(wheel), info.parent
    added, record = {f"{info.name}/{name}" for name in (*UV_ADDS, *(["direct_url.json"] if by_path else []))}, f"{info.name}/RECORD"
    try:
        named = {row[0] for row in csv.reader(io.StringIO((info / "RECORD").read_text(encoding="utf-8"))) if row}
    except (OSError, ValueError, csv.Error):
        return f"{record} can't be read"
    for name in (name for name in held if name not in added):
        try:
            same = (site / name).read_bytes() == held[name]
        except FileNotFoundError:
            return f"{name} is missing"
        except OSError:
            same = False
        if not same:
            return f"{name} differs"
        if name not in named:
            return f"{record} doesn't name {name}"
    programs = _entry_points(held)
    for program in programs["console_scripts"] if programs.has_section("console_scripts") else ():
        added |= {f"../../../bin/{program}", f"../../Scripts/{program}.exe"}
    there = {path.relative_to(site).as_posix() for top in {name.split("/")[0] for name in held} for path in (site / top).rglob("*")
             if path.is_symlink() or not path.is_dir()}
    compiled = {name for name in there if name.endswith(".pyc") and name.split("/")[-2] == "__pycache__"}
    return next((f"{name} isn't in it" for name in sorted((named | there - compiled) - held.keys() - added)), None)


def _install(uv: str, version: str, sha256: str, paths: ToolPaths) -> str | None:
    """Have uv install the judged wheel, its dependencies from PyPI alone;
    why the result isn't a good install of it, else None."""
    path = paths.wheel(version)
    try:
        wheel = path.read_bytes()
    except OSError as exc:
        return f"couldn't read {path} ({exc})"
    if hashlib.sha256(wheel).hexdigest() != sha256:
        return f"{path.name} isn't the file PyPI names (its SHA-256 differs)"
    if failed := uv_failure([uv, "tool", "install", "--force", "--no-config", "--default-index", PYPI_INDEX,
                             "--find-links", str(paths.wheels), "--exclude-newer-package", f"{PACKAGE}=1970-01-01T00:00:00Z",
                             "--refresh-package", PACKAGE, f"{PACKAGE}=={version}"]):
        return failed
    if not (paths.folder / "uv-receipt.toml").is_file():
        return "uv wrote no uv-receipt.toml"
    info = next((info for info in dist_infos(paths.folder) if info.name == f"{DIST}-{version}.dist-info"), None)
    if info is None:
        return f"the new install holds no {DIST}-{version}.dist-info"
    if why := unlike(wheel, info):
        return f"uv installed something else than the judged wheel: {why}"
    return None


def _save_shim(shim: Path | None, paths: ToolPaths) -> str | None:
    if shim is None or not os.path.lexists(shim):
        return None
    try:
        shutil.copy2(shim, paths.prev_shim, follow_symlinks=False)
    except OSError as exc:
        return f"couldn't copy {shim} aside ({exc})"
    return None


def _restore(paths: ToolPaths, shim: Path | None) -> None:
    _remove(paths.folder)
    os.rename(paths.prev, paths.folder)
    if shim is not None and os.path.lexists(paths.prev_shim):
        os.replace(paths.prev_shim, shim)


def replace_install(paths: ToolPaths, version: str, sha256: str, was: str, uv: str, shim: Path | None) -> Outcome:
    """Rename the tool folder to `.prev` (and copy `shim` aside when given),
    install the wheel of `version`, which has this `sha256`, and keep it only
    if it checks out; otherwise put the old folder and shim back."""
    if os.path.lexists(paths.prev):
        return Outcome(False, f"{paths.prev} still exists; nothing changed")
    try:
        os.rename(paths.folder, paths.prev)
    except OSError as exc:
        return Outcome(False, f"couldn't move {paths.folder} aside ({exc}); nothing changed")

    def restore_failure() -> str | None:
        try:
            _restore(paths, shim)
        except OSError as exc:
            return (f"restoring {was} failed too ({exc}); "
                    f"repair by hand: uv tool install --force --no-cache {PACKAGE}=={version}")
        return None

    try:
        reason = _save_shim(shim, paths) or _install(uv, version, sha256, paths)
    except BaseException as interrupted:
        if failure := restore_failure():
            interrupted.add_note(failure)
        raise
    if reason is None:
        problems = [p for p in (_discard(paths.prev), _discard(paths.prev_shim)) if p]
        return Outcome(True, f"installed {version}", "; ".join(problems) or None)
    return Outcome(False, f"install failed ({reason}); {restore_failure() or f'restored {was}'}")


def _drop_wheel(paths: ToolPaths, version: str, was: str, outcome: Outcome | None) -> None:
    """Delete the wheel of a run that ends. After one that failed to install
    the version that is there already, what is there is still unknown, and the
    wheel stays to say so."""
    if version != was or (outcome is not None and outcome.ok):
        _discard(paths.wheel(version))


def _alive(pid: int) -> bool:
    """Whether a process with this pid is running. A reused pid counts."""
    if sys.platform == "win32":
        # platform: os.kill(pid, 0) on Windows terminates the process, and its exit code is there before it let go of its files, so ask whether it has ended.
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        synchronize, ended, access_denied = 0x100000, 0, 5
        handle = kernel32.OpenProcess(synchronize, False, pid)
        if not handle:
            return ctypes.get_last_error() == access_denied
        try:
            return kernel32.WaitForSingleObject(handle, 0) != ended
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _log_result(paths: ToolPaths, ok: bool, text: str) -> int:
    """Append a result line to the child's log; the child's exit code."""
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        old = paths.log.read_bytes()
    except OSError:
        old = b""
    _write_atomic(paths.log, old + f"{stamp} {'ok' if ok else 'failed'} {text}\n".encode())
    return 0 if ok else 1


def finish_in_background(
    paths: ToolPaths, version: str, sha256: str, was: str, uv: str, wait_for: list[int], *,
    alive: Callable[[int], bool] = _alive,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    processes: Callable[[], list[Proc]] | None = None,
    page: Page | None = None,
    start: Callable[[Sequence[str], Page], str | None] = start_page,
) -> int:
    """The Windows child: wait until every pid in `wait_for` has exited (at
    most WAIT_SECONDS, then give up with nothing touched), check that no
    `erudition` started meanwhile, replace the install, start the `page`
    server again when one ran, log the result, and delete the wheel and its
    own script copy. The bin shim is left alone: it is the same file for every
    version."""

    def install() -> Outcome:
        deadline = clock() + WAIT_SECONDS
        while running := [pid for pid in wait_for if alive(pid)]:
            if clock() >= deadline:
                pids = ("pid " if len(running) == 1 else "pids ") + ", ".join(str(pid) for pid in running)
                return Outcome(False, f"gave up after {WAIT_SECONDS} s waiting for {pids} to exit; nothing changed")
            sleep(0.5)
        try:
            started = [proc.pid for proc in (processes or windows_processes)() if is_erudition(proc.image, paths)]
        except OSError as exc:
            return Outcome(False, f"gave up: couldn't list the running processes ({exc}); nothing changed")
        if started:
            return Outcome(False, f"gave up: {len(started)} erudition processes started meanwhile "
                                  f"({', '.join(str(pid) for pid in started)})")
        return replace_install(paths, version, sha256, was, uv, shim=None)

    problem = outcome = None
    try:
        try:
            outcome = install()
        finally:
            if page is not None:
                problem = start([str(paths.shim(sys.platform == "win32"))], page)
        return _log_result(paths, outcome.ok, "; ".join(filter(None, (outcome.text, outcome.warning, problem))))
    finally:
        _drop_wheel(paths, version, was, outcome)
        _discard(paths.script)


def child_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog=f"{PACKAGE}-upgrade")
    for option in ("--tools", "--bin", "--version", "--sha256", "--was", "--uv"):
        parser.add_argument(option, required=True)
    parser.add_argument("--wait", default="")
    parser.add_argument("--page-vault", help="start this vault's page server again")
    parser.add_argument("--page-config", default="", help="as the account of this Claude config folder")
    args = parser.parse_args(argv)
    pids = [int(pid) for pid in args.wait.split(",") if pid.strip()]
    page = Page(Path(args.page_vault), Path(args.page_config) if args.page_config else None) if args.page_vault else None
    paths = ToolPaths(Path(args.tools), Path(args.bin))
    return finish_in_background(paths, args.version, args.sha256, args.was, args.uv, pids, page=page)


def windows_processes() -> list[Proc]:
    """Every process with its parent pid and full image path, from a
    Toolhelp snapshot. Empty off Windows. A process whose image can't be
    read (protected, or already gone) has an empty image."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    for name in ("Process32FirstW", "Process32NextW"):
        getattr(kernel32, name).argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        getattr(kernel32, name).restype = wintypes.BOOL
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot_processes, query_limited_information = 0x2, 0x1000

    def image(pid: int) -> str:
        handle = kernel32.OpenProcess(query_limited_information, False, pid)
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(32768)
            buffer = ctypes.create_unicode_buffer(size.value)
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return ""
            return buffer.value
        finally:
            kernel32.CloseHandle(handle)

    snapshot = kernel32.CreateToolhelp32Snapshot(snapshot_processes, 0)
    if not snapshot or snapshot == ctypes.c_void_p(-1).value:
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot failed")
    procs: list[Proc] = []
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            procs.append(Proc(entry.th32ProcessID, entry.th32ParentProcessID, image(entry.th32ProcessID)))
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return procs


def parent_chain(procs: list[Proc], pid: int) -> list[int]:
    """`pid`, its parent, its parent's parent, … as far as `procs` knows."""
    parents = {proc.pid: proc.ppid for proc in procs}
    chain = [pid]
    while (parent := parents.get(chain[-1])) and parent not in chain:
        chain.append(parent)
    return chain


def _norm(path: str | Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def is_erudition(image: str, paths: ToolPaths) -> bool:
    """Whether a process image is an `erudition` run: uv's trampoline in the
    bin dir, or the tool venv's launcher. The base interpreter both start is
    shared with unrelated Python processes, so it never counts."""
    scripts = paths.folder / "Scripts"
    return _norm(image) in {
        _norm(paths.shim(windows=True)), _norm(scripts / "python.exe"), _norm(scripts / "pythonw.exe")}


def other_erudition_pids(procs: list[Proc], paths: ToolPaths, *pids: int) -> list[int]:
    """The `erudition` processes outside the parent chains of `pids`."""
    mine = {pid for known in pids for pid in parent_chain(procs, known)}
    return [proc.pid for proc in procs if proc.pid not in mine and is_erudition(proc.image, paths)]


def judged(version: str) -> Wheel:
    """The wheel of `version`, once PyPI says that this project published it."""
    from erudition import pins

    try:
        return pins.judged(version)
    except pins.Unproven as why:
        raise Refusal(str(why)) from why


def fetch(wheel: Wheel, folder: Path) -> None:
    """The judged wheel, downloaded into `folder` and alone there: uv would
    take a dependency from it too. What was there stays until it has come."""
    from erudition import pins

    try:
        if folder.is_symlink() or not folder.is_dir():
            _remove(folder)
            folder.mkdir()
        judged = pins.fetch(wheel, folder)
        for path in folder.iterdir():
            if path != judged:
                _remove(path)
    except pins.Unproven as why:
        raise Refusal(str(why)) from why
    except OSError as exc:
        raise Refusal(f"couldn't keep {wheel.name} in {folder} ({exc})") from exc


def base_interpreter(venv: Path) -> str:
    """The interpreter a venv was made from (its `pyvenv.cfg` `home`): it
    lives outside the tool folder the child renames."""
    try:
        text = (venv / "pyvenv.cfg").read_text(encoding="utf-8")
    except OSError:
        text = ""
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "home":
            for name in ("python.exe", "python3", "python"):
                candidate = Path(value.strip()) / name
                if candidate.is_file():
                    return str(candidate)
    return str(getattr(sys, "_base_executable", sys.executable))


def held_by_a_process(folder: Path) -> bool:
    """Whether a running process holds the venv launcher in `folder`, which
    then can't be deleted. False off Windows, where nothing holds it."""
    if sys.platform != "win32":
        return False
    for name in ("python.exe", "pythonw.exe"):
        try:
            fd = os.open(folder / "Scripts" / name, os.O_RDWR)
        except PermissionError:
            # platform: Windows refuses to open a running image for writing (a sharing violation)
            return True
        except OSError:
            continue
        os.close(fd)
    return False


def stop_page(vault: Path) -> dict[str, Any] | None:
    """Stop the vault's page server; what it said of itself, None when none ran."""
    from erudition import ui

    return ui.stop_running(vault, PAGE_STOP_SECONDS)


def launch_child(argv: list[str], log_root: Path) -> None:
    """Start the detached child with launch.py's flags; its stray output goes
    to `<log_root>/.erudition/digest.log`."""
    from erudition import launch

    launch.launch_detached(argv, log_root)


def find_program(name: str) -> str | None:
    """The full path of a program on the PATH."""
    from erudition import programs

    return programs.find(name)


def found_on_the_path(prefix: Path) -> str | None:
    """The `erudition` that a new session finds. uvx and `uv run` put the
    install that runs this, `prefix`, first on the PATH, for this run alone."""
    from erudition import programs

    own = os.path.realpath(prefix)
    folders = [folder for folder in os.environ.get("PATH", os.defpath).split(os.pathsep) if not Path(os.path.realpath(folder)).is_relative_to(own)]
    return programs.find("erudition", os.pathsep.join(folders))


@dataclass
class Host:
    """What `upgrade` reads from or does to this machine, so tests can swap
    each part."""

    platform: str = sys.platform
    prefix: Path = Path(sys.prefix)
    executable: str = sys.executable
    which: Callable[[str], str | None] = find_program
    processes: Callable[[], list[Proc]] = windows_processes
    pid: int = os.getpid()
    launch: Callable[[list[str], Path], None] = launch_child
    base_python: Callable[[], str] = lambda: base_interpreter(Path(sys.prefix))
    in_use: Callable[[Path], bool] = held_by_a_process
    found: Callable[[Path], str | None] = found_on_the_path
    stop_page: Callable[[Path], dict[str, Any] | None] = stop_page
    start_page: Callable[[Sequence[str], Page], str | None] = start_page
    step: Callable[[str], None] = lambda name: None


def _pin(vault: Path | None, strict: bool) -> Pin:
    """The vault's pin. An unreadable manifest refuses when `strict`, and
    reads as no pin otherwise (`--to` needs none)."""
    from erudition.manifest import ManifestError
    from erudition.pins import Pin
    from erudition.vault import Vault

    if vault is None:
        return Pin()
    try:
        return Vault(vault).pin
    except (ManifestError, OSError) as exc:
        if strict:
            raise Refusal(str(exc)) from exc
        return Pin(problem=str(exc))


def _target(to: str | None, pin: Pin) -> str:
    from erudition.pins import is_version

    if to is not None and not is_version(to):
        raise Refusal(f"--to takes a version like 1.2.3, not {to}")
    target = to or pin.version
    if not target:
        raise Refusal(f"{pin.problem or 'the vault pins no erudition_version'}; pass --to <version>")
    return target


def _uv_dir(uv: str, *extra: str) -> Path:
    command = " ".join(["uv", "tool", "dir", *extra])
    try:
        result = _run([uv, "tool", "dir", *extra], 60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refusal(f"`{command}` failed ({exc})") from exc
    if result.returncode != 0 or not result.stdout.strip():
        raise Refusal(f"`{command}` failed ({_last_line(result.stderr) or f'exit {result.returncode}'})")
    return Path(result.stdout.strip())


def _source(folder: Path) -> str | None:
    """`pypi` or `source (<where>)` for the install in `folder` (the tool
    folder, or `.prev` while `--check` leaves a restore pending). None when
    uv installed nothing there."""
    receipt_path = folder / "uv-receipt.toml"
    if not receipt_path.is_file():
        return None
    for info in dist_infos(folder):
        try:
            url = json.loads((info / "direct_url.json").read_text(encoding="utf-8"))["url"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        return f"source ({url})"
    try:
        receipt = tomllib.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise Refusal(f"can't read {receipt_path} ({exc})") from exc
    for requirement in receipt.get("tool", {}).get("requirements", []):
        if isinstance(requirement, dict) and requirement.get("name") == PACKAGE:
            where = next((requirement[k] for k in ("directory", "editable", "git", "path", "url") if isinstance(requirement.get(k), str)), None)
            return f"source ({where})" if where else "pypi"
    return "pypi"


def _runs_through_uvx(uv: str, host: Host) -> bool:
    """Whether this runs from uv's cache, where `uvx` keeps what it runs."""
    try:
        said = _run([uv, "cache", "dir"], 60)
    except (OSError, subprocess.SubprocessError):
        return False
    cache = said.stdout.strip()
    return said.returncode == 0 and os.path.isabs(cache) and Path(os.path.realpath(host.prefix)).is_relative_to(os.path.realpath(cache))


def _report_background_run(paths: ToolPaths, vault: Path | None) -> None:
    """Print the last result the Windows child logged, once."""
    try:
        lines = paths.log.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return
    last = next((line for line in reversed(lines) if line.strip()), "")
    if last:
        stamp, _, rest = last.partition(" ")
        status, _, text = rest.partition(" ")
        print(f"{'✅' if status == 'ok' else '❌'} upgrade: background run at {stamp}: {text}")
        if status == "ok":
            for account in accounts(vault):
                print(f"↷ upgrade: to do: {_its_doctor_says('it', account)}")
    try:
        os.replace(paths.log, paths.seen)
    except OSError as exc:
        print(f"⚠️ upgrade: couldn't rename {paths.log} ({exc})")


def _recover_interrupted(paths: ToolPaths, windows: bool, check: bool) -> Path:
    """A run killed mid-install leaves the tool folder missing and the old
    install in `.prev`: rename it back (`--check` only says it would). Returns
    the folder holding the current install."""
    if os.path.lexists(paths.folder) or not os.path.lexists(paths.prev):
        return paths.folder
    if check:
        print(f"↷ upgrade: would restore {paths.prev} left by an interrupted run")
        return paths.prev
    try:
        _restore(paths, None if windows else paths.bin / "erudition")
    except OSError as exc:
        raise Refusal(f"couldn't restore {paths.prev} left by an interrupted run ({exc})") from exc
    print(f"↷ upgrade: restored {paths.prev} left by an interrupted run")
    return paths.folder


def _leftover_held(paths: ToolPaths, host: Host, windows: bool) -> bool | None:
    """None when there is no leftover `.prev` beside the tool folder, else
    whether an old session still holds it. Refuses when the tool folder
    doesn't check out, since `.prev` may then be the only good install."""
    if not os.path.lexists(paths.prev) or not os.path.lexists(paths.folder):
        return None
    if not ((paths.folder / "uv-receipt.toml").is_file() and dist_infos(paths.folder)):
        raise Refusal(f"{paths.folder} is incomplete (no receipt or dist-info) and {paths.prev} holds an earlier "
                      "install; move one of them away, then rerun")
    return windows and host.in_use(paths.prev)


def _scoped_accounts(vault: Path | None, table: access.AccessTable | access.LockProblem | None = None) -> list[str]:
    """The non-personal accounts whose config folder exists on this host, by
    the vault's lock: the `table`, for one who has read it."""
    if vault is None:
        return []
    from erudition import access
    from erudition.manifest import host_key

    table = table or access.load_lock(vault)
    if not isinstance(table, access.AccessTable):
        return []
    host = host_key()
    folders = {account: access.account_config_dir(table, account, host) for account in sorted(table.accounts)}
    return [a for a, folder in folders.items() if a != access.PERSONAL and folder is not None and folder.is_dir()]


def accounts(vault: Path | None, table: access.AccessTable | access.LockProblem | None = None) -> list[str | None]:
    """The accounts on this host as `--scope` names them: None for the personal one."""
    return [None, *_scoped_accounts(vault, table)]


def _for(command: str, account: str | None) -> str:
    return f"erudition {command} --scope {account}" if account else f"erudition {command}"


def _its_doctor_says(version: str, account: str | None) -> str:
    return f"{_for('doctor', account)}, which says whether {version} needs erudition bootstrap there"


class Left(NamedTuple):
    """Something left to do in an `account`, None for the personal one: the
    `command` to run there, and the `line` that says why, with that in it."""

    account: str | None
    line: str
    command: str


def left_to_do(version: str, vault: Path | None, those: Sequence[str | None] | None = None) -> list[Left]:
    """What the person has to do in each account now that this version is in
    use, by what its own doctor found when it was checked: `erudition
    bootstrap` where a check names it, and what else fails there. Without such
    a result, to ask that doctor. What it says of the version is left out: the
    upgrade says that itself. `those`: the accounts, for one who has them."""
    from erudition import access, doctor
    from erudition.manifest import host_key

    left = []
    for account in accounts(vault) if those is None else those:
        ask, mend = _for("doctor", account), _for("bootstrap", account)
        found = doctor.read_cached(vault, host_key(), account or access.PERSONAL) if vault is not None else "missing"
        if not isinstance(found, dict) or found.get("erudition") != version:
            left.append(Left(account, _its_doctor_says(version, account), ask))
            continue
        broken = [check for check in found["checks"] if check["status"] in ("warn", "fail") and check["id"] != "version"]
        asks = [check for check in broken if doctor.BOOTSTRAP in f"{check.get('detail')} {check.get('fix')}"]
        fails = [check for check in broken if check["status"] == "fail" and check not in asks]
        names, others = (", ".join(dict.fromkeys(doctor.CHECK_IDS[check["id"]] for check in checks)) for checks in (asks, fails))
        if names:
            left.append(Left(account, f"{mend}, since {version}'s doctor asks for it ({names})", mend))
        if others:
            left.append(Left(account, f"see {ask}, which fails {others}", ask))
    return left


def _runs_from(paths: ToolPaths, host: Host) -> list[str] | None:
    """Each process but this one that runs from uv's install, as a person can
    find it; None when that can't be told. On Windows nobody is told where a
    process stands, and uv's program in the bin folder doesn't count: the
    launcher has its place, and stays there as long as what it started."""
    from erudition import versions

    if host.platform == "win32":
        try:
            procs = host.processes()
        except OSError:
            return None
        mine, folder = parent_chain(procs, host.pid), _norm(paths.folder) + os.sep
        return [f"process {proc.pid}" for proc in sorted(procs, key=lambda one: one.pid) if proc.pid not in mine and _norm(proc.image).startswith(folder)]
    if (listed := versions._commands()) is None:
        return None

    def is_named(commands: str) -> bool:
        return versions._is_named(commands, paths.tools, PACKAGE, paths.folder)

    others = [line for line in listed.splitlines() if line.split()[:1] not in ([], [str(host.pid)])]
    those = [line.split()[0] for line in others if is_named(line)] if is_named("\n".join(others)) else []
    stands = versions._where_they_stand(those)
    return [f"process {pid} in {stands[pid]}" if pid in stands else f"process {pid}" for pid in sorted(those, key=int)]


def _page_of(vault: Path, account: object) -> Page | None:
    """The page server that ran for `account`; None when that can't be told
    any more, as it must not start for an account that may see more."""
    from erudition import access
    from erudition.manifest import host_key

    if account == access.PERSONAL:
        return Page(vault, None)
    table = access.load_lock(vault)
    known = isinstance(account, str) and isinstance(table, access.AccessTable)
    folder = access.account_config_dir(table, account, host_key()) if known else None  # type: ignore[arg-type]
    return Page(vault, folder) if folder is not None else None


@dataclass
class _Stopped:
    """The vault's page server while `upgrade` works: whether one `ran`, and
    the `page` to start again, by the Windows child once `handed_over`."""

    ran: bool = False
    page: Page | None = None
    handed_over: bool = False


@contextlib.contextmanager
def _without_page_server(vault: Path | None, host: Host, program: Sequence[str]) -> Iterator[_Stopped]:
    """`vault`'s page server is stopped, and one that ran is started again at
    the end by `program`, whatever came of the upgrade."""
    said = host.stop_page(vault) if vault is not None else None
    stopped = _Stopped()
    if vault is not None and said is not None:
        stopped = _Stopped(True, _page_of(vault, said.get("account")))
        if stopped.page is None:
            print(f"⚠️ upgrade: {PAGE_UNKNOWN}")
    try:
        yield stopped
    finally:
        if stopped.page is not None and not stopped.handed_over and (problem := host.start_page(program, stopped.page)):
            print(f"⚠️ upgrade: {problem}")


def _others_running(paths: ToolPaths, host: Host, page_pid: object, wait: float) -> tuple[list[Proc], list[int]]:
    """All processes, and the `erudition` ones among them that are neither
    this run's nor the page server's. They get `wait` seconds to end: the
    launchers of a server that stopped end a moment after it."""
    until = time.monotonic() + wait
    mine = [host.pid, *([page_pid] if isinstance(page_pid, int) else [])]
    while True:
        try:
            procs = host.processes()
        except OSError as exc:
            raise Refusal(f"couldn't list the running processes ({exc})") from exc
        others = other_erudition_pids(procs, paths, *mine)
        if not others or time.monotonic() >= until:
            return procs, others
        time.sleep(0.1)


def _read_doctor(stdout: str, stderr: str, returncode: int, as_json: bool) -> tuple[list[str], set[str]]:
    """One doctor run's lines and its failing check IDs, or `exit` when it
    failed without naming one (text mode, bad JSON, or no failing record).
    With `as_json` the lines are doctor's text lines, rebuilt from its
    `--json` records."""
    from erudition import doctor

    lines, failing = (stdout + stderr).splitlines(), set()
    if as_json:
        try:
            doc = json.loads(stdout)
            named = {check["id"] for check in doc["checks"] if check["status"] == "fail"}
            rebuilt = [f"Vault: {doc['vault']}"] if doc.get("vault") and "vault" not in named else []
            for check in doc["checks"]:
                name = doctor.CHECK_IDS.get(check.get("id"), check.get("id"))
                line = f"{doctor.MARKS.get(check['status'], '?')} {name}: {check.get('detail')}"
                rebuilt.append(line if check.get("fix") is None else f"{line} → {check['fix']}")
            lines, failing = rebuilt + stderr.splitlines(), named
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    return lines, failing or ({"exit"} if returncode else set())


def _run_doctors(shim: Path, vault: Path | None, as_json: bool) -> list[set[str]]:
    """Run `doctor` and `doctor --scope <id>` from the new shim, printing each
    under a heading; each run's failures as `_read_doctor` gives them. With
    `as_json` they run with `--json`, so the failing check IDs are known."""
    on_vault = ["--vault", str(vault)] if vault is not None else []
    mode = ["--json"] if as_json else []
    results = []
    for extra in [[], *(["--scope", account] for account in _scoped_accounts(vault))]:
        print(f"── {' '.join(['doctor', *extra])} ──", flush=True)
        try:
            result = _run([str(shim), "doctor", *mode, *extra, *on_vault], DOCTOR_TIMEOUT)
        except subprocess.TimeoutExpired:
            lines, failing = [f"(timed out after {DOCTOR_TIMEOUT} s)"], {"exit"}
        except OSError as exc:
            lines, failing = [f"(didn't start: {exc})"], {"exit"}
        else:
            lines, failing = _read_doctor(result.stdout, result.stderr, result.returncode, as_json)
        for line in lines:
            print(line)
        results.append(failing)
    return results


def _uv(host: Host) -> str:
    """uv by its full path: Windows looks for a program in the current folder too."""
    uv = host.which("uv")
    if uv is None or not os.path.isabs(uv):
        raise Refusal("uv not found; install it from https://docs.astral.sh/uv/")
    return uv


def _say_level(target: str, pin: Pin) -> None:
    said = "matches the pin" if target == pin.version else f"as asked (the vault pins {pin.version or 'nothing'})"
    print(f"✅ upgrade: {target} installed (pypi), {said}")


def _is_above(args: argparse.Namespace, target: str, installed: str, source: str) -> bool:
    """Whether the installed version is above the pin, which is said and is
    no reason to install that one. One below that is asked for needs `--older`."""
    from erudition.pins import older

    if not older(target, installed) or args.older:
        return False
    if args.to is not None:
        raise Refusal(f"{target} is below the installed {installed}; add --older to install it")
    print(f"✅ upgrade: {installed} installed ({source}), above the pin {target}; to go back to that: erudition upgrade --to {target} --older")
    return True


@contextlib.contextmanager
def _alone(versions: Versions) -> Iterator[None]:
    from erudition.versions import Busy, NoLock

    try:
        with versions.locked():
            yield
    except Busy:
        raise Refusal("another erudition upgrade is running; try again once it has ended") from None
    except NoLock as why:
        raise Refusal(str(why)) from why
    except OSError as exc:
        raise Refusal(f"stopped ({exc}); run it again") from exc


@dataclass(frozen=True)
class Tool:
    """The machine's uv tool install, of a release, in `folder`."""

    folder: Path
    version: str


@dataclass
class _Beside:
    """An upgrade where each version has a folder of its own, or gets one now.
    `paths`: where uv keeps its programs, None without a uv. `tool` is what
    runs until the first move, and is there still for a while after it.
    `suspect`: the version in use while it isn't trusted (`look_for_damage`).
    `finished`: the version that an earlier run, which was cut short, had put
    in use without its last lines. `steps`: the record of what this run does."""

    args: argparse.Namespace
    host: Host
    steps: Steps
    versions: Versions
    vault: Path | None
    pin: Pin
    paths: ToolPaths | None
    tool: Tool | None = None
    suspect: str = ""
    finished: str = ""

    def run(self, target: str) -> int:
        """The new version is installed and checked beside the one in use,
        then `current` names it, and on the first move the launcher takes the
        place of uv's program last. The page's server runs from the version in
        use, so it is moved to uv's install before that version is made anew.

        The lock is let go of while PyPI is asked, and what is there is looked
        at again once it is held: another run can have changed all of it."""
        from erudition.pins import older
        from erudition.versions import FIRST, Failed, State, command

        versions, args, pin = self.versions, self.args, self.pin
        if args.to is not None and older(target, FIRST):
            raise Refusal(f"{target} is from before versions had folders of their own; to go back to it: uv tool install --force {PACKAGE}=={target}")
        if args.to is None and pin.problem:
            print(f"⚠️ upgrade: {pin.problem}")
        self.refuse_what_cannot_begin()
        self.refuse_to_mend_itself(target)
        if args.check:
            return self.say_what_would_happen(target)
        with _alone(versions):
            versions.step("locked")
            self.tidy()
            if self.is_done(target):
                return self.end(self.finished)
            seen = self.in_use()
        check: Check = "published"
        missing = None
        try:
            wheel = judged(target)
            check = "install"
            uv = _uv(self.host)
            self.paths = self.paths or uvs_paths(self.host)
        except Refusal as why:
            missing = Failed(check, str(why))
        with _alone(versions):
            self.tidy()
            versions.step("swept")
            was, known = self.in_use(), versions.state_before()
            if versions.current() == target:
                _say_level(target, pin)
                return self.end(self.finished)
            first = self.runs_from_uv()
            before, old = self.said_in_use(), self.tool.folder if first and self.tool else versions.folder(was)
            left = self.suspect if self.suspect not in ("", target) else known.previous if known else None
            begun = State("installing", was, target, held=known.held if known else None, previous=left if left != was else None)
            if missing is not None:
                self.steps.begin(versions, begun, is_here=versions.is_whole(target), is_published=missing.check != "published")
                return self.failed(begun, missing, before)
            if was != seen:
                raise Refusal(f"another run has put {was} in use meanwhile; run it again")
            is_here = self.is_here(target)
            self.steps.begin(versions, begun, is_here)
            if not self.tell(begun):
                return self.failed(begun, Failed("install", "what it does can't be written down"), before)
            versions.step("begun")
            does = (f"checking {target}, which is here already, before it takes the place of {before}" if is_here else
                    f"installing {target} {'in a folder of its own, ' if first else ''}beside {before}")
            print(f"↷ upgrade: {does}{', downgrading' if older(target, was) else ''}", flush=True)
            try:
                if first and target in versions.damaged:
                    _page_server_anew(versions, self.host, self.vault, command(old))
                versions.take(wheel, uv, command(old), self.vault, _scoped_accounts(self.vault))
                for good in (target, self.suspect):
                    versions.damaged.pop(good, None)
                self.switch(begun)
            except Failed as why:
                return self.failed(begun, why, before)
        print(f"✅ upgrade: {target} installed; {self.what_a_session_keeps(before, target)}")
        if pin.version is not None and older(target, pin.version):
            print(f"⚠️ upgrade: the vault pins {pin.version}, so doctor's version check fails until the pin changes")
        if first:
            self.say_what_the_path_finds()
        return self.end(target)

    def back(self) -> int:
        """`--back`: `current` names the version before again, once that has
        passed the check. Needs no network."""
        from erudition.versions import Failed, State, check, command

        versions = self.versions
        self.refuse_what_cannot_begin()
        if self.args.check:
            return self.say_what_back_would_do()
        with _alone(versions):
            versions.step("locked")
            if self.tidy():
                return self.end()
            versions.step("swept")
            was, state = self.in_use(), versions.state_before()
            to = self.version_before(state)
            begun = State("installing", was, to, previous=was, held=state.held if state else None)
            self.steps.begin(versions, begun)
            if not self.tell(begun):
                return self.failed(begun, Failed("install", "what it does can't be written down"), was)
            versions.step("begun")
            print(f"↷ upgrade: going back from {was} to {to}", flush=True)
            try:
                versions.problems.extend(check(to, command(versions.folder(to)), command(versions.folder(was)), self.vault,
                                               _scoped_accounts(self.vault), versions.home))
                versions.step("checked")
                self.switch(begun)
            except Failed as why:
                return self.failed(begun, why, was)
        print(f"✅ upgrade: {to} in use again; {self.what_a_session_keeps(was, to)}")
        return self.end()

    def what_a_session_keeps(self, before: str, now: str) -> str:
        """`before`: what was in use until `now`. A session from before that
        can run a version that is older still."""
        others = [one for one in self.versions.names() if one not in (before, now) and self.versions.is_in_use(one)]
        if not others:
            return f"a session that is open keeps {before} until it ends"
        return f"a session that is open keeps the version it began with until it ends: {', '.join(others)} or {before}"

    def is_here(self, version: str) -> bool:
        """Whether this version needs no install: `Versions.take` leaves a
        folder that is whole and undamaged as it is."""
        from erudition.versions import damage

        return self.versions.is_whole(version) and damage(self.versions.folder(version)) is None

    def version_before(self, state: State | None) -> str:
        """The version that `--back` takes, as this state names it once a run
        that was cut short is tidied up after. Refusal without one. One that is
        damaged is said to be: it can still be the better one of the two."""
        from erudition.versions import damage, is_link, no_folder

        was, to = self.in_use(), state.previous if state else None
        if to is None or to == was or self.runs_from_uv():
            raise Refusal(f"there is no version before {self.said_in_use()} to go back to")
        folder = self.versions.folder(to)
        if is_link(folder):
            raise Refusal(no_folder(folder))
        if not folder.exists():
            raise Refusal(f"{to} was in use before {was}, and its folder is gone ({folder})")
        if not self.versions.is_whole(to):
            raise Refusal(f"{to} was in use before {was}, and it can't run any more ({folder} isn't whole)")
        if why := damage(folder, self.versions.problems.append):
            print(f"⚠️ upgrade: {to} is damaged: {why}")
        return to

    def say_what_back_would_do(self) -> int:
        """`--back --check`: changes nothing."""
        state = self.versions.state_before()
        if state is not None and _is_cut_short(state):
            print("↷ upgrade: another run is at work, or was cut short and would be tidied up after")
            ended = state.to == self.versions.current()
            if ended and state.goes_back:
                return 0
            state = state.done(self.before(state)) if ended else state.failed(None)
        self.say_whether_the_launcher_is_there()
        to = self.version_before(state)
        print(f"↷ upgrade: would go back from {self.in_use()} to {to}")
        return 0

    def is_done(self, target: str) -> bool:
        """Whether there is nothing to install, which is then said. Such a
        run ends a hold as well."""
        if target == self.versions.current():
            _say_level(target, self.pin)
        elif not self.is_above(target):
            return False
        if (state := self.versions.state_before()) is not None and state.held is not None:
            self.versions.tell(replace(state, held=None))
        return True

    def is_above(self, target: str) -> bool:
        """`_is_above`, but for the version that `current` names: uv's install
        has only taken its place, so it is nothing older that is asked for."""
        return target != self.versions.named() and _is_above(self.args, target, self.in_use(), "pypi")

    def say_what_would_happen(self, target: str) -> int:
        """`--check`: changes nothing."""
        from erudition.pins import older

        versions = self.versions
        if _is_cut_short(versions.state_before()):
            print("↷ upgrade: another run is at work, or was cut short and would be tidied up after")
        was, first = self.in_use(), self.runs_from_uv()
        there = self.say_whether_the_launcher_is_there()
        if target == was and not first and versions.is_whole(was):
            if there:
                _say_level(target, self.pin)
            return 0
        if self.is_above(target):
            return 0
        judged(target)
        _uv(self.host)
        self.say_what_is_held()
        where = f"in a folder of its own, beside uv's {was}" if first else f"(installed {was})"
        does = (f"check {target}, which is here already, and have it take the place of {self.said_in_use()}" if self.is_here(target) else
                f"install {target} {where}")
        print(f"↷ upgrade: would {does}{', downgrading' if older(target, was) else ''}")
        return 0

    def say_what_is_held(self) -> None:
        """The version that this machine went back from, until the vault pins
        a newer one, as `versions.held_back` has it for the page."""
        from erudition.pins import older

        state = self.versions.state()
        if state is not None and state.held and not (self.pin.version and older(state.held, self.pin.version)):
            print(f"↷ upgrade: {state.held} is held back on this machine until the vault pins a newer one, or erudition upgrade runs without --back")

    def say_what_the_path_finds(self) -> None:
        """Once the launcher was put in a place: another one can come first."""
        if not self.is_the_place(found := self.host.found(self.host.prefix)):
            print(f"⚠️ upgrade: the PATH finds {f'{found} first' if found else 'no erudition'}, and the launcher is {self.place}")

    def say_whether_the_launcher_is_there(self) -> bool:
        if self.runs_from_uv() or self.place is None or self.launcher_is_right() or self.on_the_path() in ("bridge", "unread"):
            return True
        print(f"↷ upgrade: would put Erudition's launcher at {self.place}, which isn't there now")
        return False

    @property
    def place(self) -> Path | None:
        """The `erudition` that is the launcher or becomes it: the one that
        the PATH finds where that is the launcher already, since uv can put its
        programs elsewhere by now, else uv's. None when nobody knows it."""
        if (found := self.host.found(self.host.prefix)) and self.versions.on_the_path(Path(found)) == "launcher":
            # platform: Windows gives a program that it finds the ending as PATHEXT has it, which is `.EXE`
            return Path(found).with_name(os.path.basename(found).lower())
        return self.paths.shim(self.host.platform == "win32") if self.paths else None

    def launcher_is_right(self) -> bool:
        place = self.place
        return place is not None and self.on_the_path() == "launcher" and os.access(place, os.X_OK)

    def is_the_place(self, found: str | None) -> bool:
        """Whether the program that the PATH finds is the one that uv knows."""
        from erudition import access

        place = self.place
        return (found is not None and place is not None and os.path.basename(found).lower() == place.name
                and access.same_folder(Path(found).parent, place.parent))

    def refuse_what_cannot_begin(self) -> None:
        """Refusal for what stops each run, as far as it is seen before it
        has changed anything. Until the first move `erudition` can also be uv's
        link in a folder that uv doesn't use any more: the launcher would lie
        beside it, and the link would end with uv's install."""
        if why := self.versions.no_lock():
            raise Refusal(why)
        if self.place and self.place.parent.is_dir() and not os.access(self.place.parent, os.W_OK) and not self.launcher_is_right():
            raise Refusal(f"nothing can be written in {self.place.parent}, where the launcher has to be")
        found = self.host.found(self.host.prefix) if self.runs_from_uv() else None
        if found is None or self.paths is None or self.is_the_place(found):
            return
        if Path(os.path.realpath(found)).is_relative_to(os.path.realpath(self.paths.folder)):
            here = os.path.dirname(found)
            raise Refusal(f"the erudition on the PATH is uv's in {here}, and uv puts its programs into {self.paths.bin} now; "
                          f"run it again with UV_TOOL_BIN_DIR={here}")

    def look_for_damage(self) -> None:
        """Before anything goes by what is in use: a damaged version counts
        as one that can't run, so a uv tool install that was made to mend it
        is what is in use, and stays so until there is a whole one again.

        Not all damage is seen. So the version that `current` names counts as
        damaged too while uv's program has the launcher's place, as the first
        command of `MEND` leaves it, until this run has put a good one in use.
        An upgrade that was killed and a `uv tool upgrade` leave it so as well:
        a folder made for nothing."""
        versions = self.versions
        if self.args.back:
            return
        versions.look_for_damage()
        self.say_problems()
        for version, why in versions.damaged.items():
            print(f"⚠️ upgrade: {version} is damaged: {why}")
        used = versions.named()
        if used and used not in versions.damaged and self.tool and self.on_the_path() == "another" and _source(self.tool.folder) == "pypi":
            self.suspect, versions.damaged[used] = used, "a repair has begun"
            print(f"↷ upgrade: {self.place} isn't Erudition's launcher, as after a repair, so this run doesn't rely on the {used} that is there")

    def refuse_to_mend_itself(self, target: str) -> None:
        """Nothing can take away the folder that it runs from."""
        from erudition.pins import older
        from erudition.versions import home_of

        own = _own_version(self.host) if home_of(self.host.prefix) is not None else ""
        if own in self.versions.damaged and not older(own, target) and not (self.args.older and older(target, own)):
            raise Refusal(f"{own} is damaged and can't mend itself; close every session, then run {MEND}")

    def has_moved(self) -> bool:
        return self.versions.current() is not None or self.on_the_path() in ("launcher", "bridge")

    def on_the_path(self) -> OnThePath | None:
        place = self.place
        return self.versions.on_the_path(place, self.paths.folder if self.paths else None) if place else None

    def runs_from_uv(self) -> bool:
        """Whether uv's install is the one in use: no version was moved to yet."""
        return self.tool is not None and not self.has_moved()

    def in_use(self) -> str:
        """The version in use. Where `current` names none it is the one that
        the last upgrade left in use, else the one that runs this: a start took
        the newest then, which can be one that the person had gone back from."""
        if current := self.versions.current():
            return current
        if self.tool is not None and self.runs_from_uv():
            return self.tool.version
        state = self.versions.state_before()
        left = state.in_use if state else None
        if left is not None and self.versions.is_whole(left):
            return left
        from erudition.versions import home_of

        if home_of(self.host.prefix) is not None:
            return _own_version(self.host)
        if left := self.versions.newest() or next(iter(self.versions.damaged), None):
            return left
        raise Refusal(f"no version under {self.versions.folders} can run; install one: {MEND}")

    def tidy(self) -> bool:
        """What every run does first: have `current` name a version, finish a
        run that was cut short after it switched, say of one before that it
        failed, and delete or write what an earlier one couldn't. Whether it
        has finished one that went back."""
        from erudition.versions import Failed

        versions = self.versions
        versions.problems.clear()
        if versions.current() is None and not self.runs_from_uv() and versions.is_whole(used := self.in_use()):
            versions.switch(used)
        left = versions.state_before()
        versions.sweep(self.place)
        if left is not None and _is_cut_short(left):
            if left.to == versions.current():
                try:
                    self.after_the_switch(left)
                except Failed as failed:
                    versions.tell(left.failed(failed.check))
                    self.say_problems()
                    raise Refusal(self.not_done(left, failed, self.said_in_use())) from failed
                did = f"gone back to {left.to}" if left.goes_back else f"installed {left.to}"
                print(f"↷ upgrade: finished an earlier run, which had {did}")
                self.finished = "" if left.goes_back else left.to
                return left.goes_back
            versions.tell(left.failed(None))
            did = f"gone back to {left.to}" if left.goes_back else f"installed {left.to}"
            print(f"↷ upgrade: tidied up after an earlier run, which was cut short before it had {did}")
        there, was_right = self.on_the_path(), self.launcher_is_right()
        if why := self.put_launcher():
            raise Refusal(f"{why}; {self.what_runs(self.in_use())}")
        if there not in (None, "bridge") and not was_right and (current := versions.current()):
            was = {"nothing": "was gone", "launcher": "couldn't be started"}.get(there or "", "was another program")
            print(f"↷ upgrade: {self.place} {was}; it runs {current} again")
            self.say_what_the_path_finds()
        versions.prune(_pinned(self.vault))
        return False

    def switch(self, begun: State) -> None:
        """Have `current` name the new version, and do what follows."""
        from erudition.versions import Failed

        try:
            self.versions.switch(begun.to)
        except OSError as exc:
            raise Failed("install", str(exc)) from exc
        self.versions.step("switched")
        self.after_the_switch(begun)

    def after_the_switch(self, begun: State) -> None:
        """The rest of an upgrade once `current` names the new version. It is
        done again as a whole when it was cut short. Nothing is deleted while
        `state.json` still names an older version to go back to. Raises Failed
        where `erudition` can't be made to run the new version: it runs what
        it did before."""
        from erudition.versions import Failed, command

        versions = self.versions
        if why := self.put_launcher():
            self.take_back(begun)
            raise Failed("install", why)
        versions.step("launcher")
        _page_server_anew(versions, self.host, self.vault, command(versions.folder(begun.to)))
        versions.step("page started")
        told = self.tell(begun.done(self.before(begun)))
        versions.step("told")
        if told:
            versions.prune(_pinned(self.vault))

    def tell(self, state: State) -> bool:
        """Write down how this run stands. A page shows the record of its steps
        only beside a state that the record names, so that is written first.
        What this run writes of an earlier one (`tidy`, `is_done`) isn't its own
        and goes past the record."""
        self.steps.tells(state)
        return self.versions.tell(state)

    def before(self, begun: State) -> str | None:
        """The version to go back to once this run is done: the one it found,
        else the one before that, where it has a folder of its own."""
        return next((one for one in (begun.was, begun.previous) if one is not None and one != begun.to and self.versions.is_whole(one)), None)

    def put_launcher(self) -> str | None:
        return self.versions.put_launcher(self.place, self.paths.folder if self.paths else None)

    def take_back(self, begun: State) -> None:
        """Have `current` name again what was in use: none where that was uv's
        install, which has no folder among the versions."""
        versions = self.versions
        try:
            if begun.was is not None and begun.was != begun.to and versions.is_whole(begun.was):
                versions.switch(begun.was)
            elif self.tool is not None:
                versions.switch_off()
        except OSError as exc:
            versions.problems.append(f"{versions.home / 'current'} still names {begun.to} ({exc}); the next upgrade tries again")

    def failed(self, begun: State, why: Failed, in_use: str) -> int:
        self.tell(begun.failed(why.check))
        print(f"❌ upgrade: {self.not_done(begun, why, in_use)}")
        self.say_problems()
        return 1

    def not_done(self, begun: State, why: Failed, in_use: str) -> str:
        from erudition.versions import WORDS

        what = "isn't in use again" if begun.goes_back else "wasn't installed"
        return f"{begun.to} {what}: {WORDS[why.check]} ({why}); {self.what_runs(in_use)}"

    def what_runs(self, in_use: str) -> str:
        """What a new session gets from the `erudition` on the PATH after a run
        that failed, as that says itself: `in_use` when all is as it was."""
        place = self.place
        said = self.said_by(place) if place else in_use.removeprefix("uv's ")
        if said == in_use.removeprefix("uv's "):
            return f"{in_use} is still in use"
        if said is not None:
            return f"{place} runs {said} now and not {in_use}; erudition upgrade tries again"
        if self.on_the_path() == "unread":
            return "try again once no other program holds it"
        there = f"{place} doesn't run Erudition now" if place and os.path.lexists(place) else f"there is no {place} now"
        return f"{there}; this puts one there: {MEND}"

    def said_by(self, program: Path) -> str | None:
        """The version of Erudition that this program says it is."""
        from erudition.pins import is_version

        said = self.versions.said_by(program).out.strip().removeprefix("erudition ")
        return said if is_version(said) else None

    def said_in_use(self) -> str:
        return f"uv's {self.in_use()}" if self.runs_from_uv() else self.in_use()

    def say_problems(self) -> None:
        for problem in dict.fromkeys(self.versions.problems):
            print(f"⚠️ upgrade: {problem}")

    def end(self, installed: str = "") -> int:
        """What every run says last that has changed what it could, and what is
        left to do in each account for the version that it has `installed`."""
        there, current = self.on_the_path(), None
        try:
            current = self.versions.current()
        except Refusal as why:
            self.versions.problems.append(str(why))
        self.say_problems()
        if self.args.back:
            self.say_what_is_held()
        if there is None and current and (found := self.host.found(self.host.prefix)) and (said := self.said_by(Path(found))) != current:
            print(f"⚠️ upgrade: the erudition on the PATH ({found}) runs {said or 'another program'} and not {current}; "
                  "with uv on the PATH, erudition upgrade puts the launcher there")
        if installed:
            left = [f"to do: {one.line}" for one in left_to_do(installed, self.vault)]
            for line in left or [f"nothing to do for any account: {installed} needs no erudition bootstrap"]:
                print(f"↷ upgrade: {line}")
        if there == "bridge" and current:
            print(f"↷ upgrade: a session from before the move keeps uv's {self.place} open. It runs {current} for every new start; "
                  "the first upgrade after that session has ended puts the launcher in its place")
        if self.paths is not None and there == "launcher" and os.path.lexists(self.paths.folder):
            print(f"↷ upgrade: {_what_uv_holds(self.paths, self.host)}")
        self.versions.step("ended")
        return 0


def _what_uv_holds(paths: ToolPaths, host: Host) -> str:
    """What is to be done about the install that uv still has, once the launcher
    has the place of its program."""
    running, delete = _runs_from(paths, host), _deletes(paths.folder, host)
    if running is None:
        return f"uv still holds its old install; once every session that is open now has ended, delete it: {delete}"
    if not running:
        return f"to do: delete uv's old install, which nothing runs from any more: {delete}"
    *others, last = running
    by, ended = (f"{', '.join(others)} and {last}", "those sessions have") if others else (last, "that session has")
    return f"uv's old install is still in use, by {by}; once {ended} ended, delete it: {delete}"


def _deletes(folder: Path, host: Host) -> str:
    """The command that deletes a folder, in the shell of this system."""
    if host.platform == "win32":
        quoted = str(folder).replace("'", "''")
        return f"Remove-Item -Recurse -Force -LiteralPath '{quoted}'"
    return shlex.join(["rm", "-r", str(folder)])


def _pinned(vault: Path | None) -> set[str] | None:
    """The versions that the vault pins now; None when nobody can tell: its
    folder can be on a disk that isn't there."""
    if vault is None or not vault.is_dir():
        return None
    pin = _pin(vault, strict=False)
    return None if pin.problem else {one for one in (pin.version, pin.floor) if one}


def _own_version(host: Host) -> str:
    """The version that runs this. A link it was started through has any name."""
    return os.path.basename(os.path.realpath(host.prefix))


def _is_cut_short(state: State | None) -> bool:
    return state is not None and state.result == "installing"


def uvs_paths(host: Host) -> ToolPaths | None:
    """Where uv keeps its tools and their programs; None without a uv: what
    needs none then goes on."""
    try:
        uv = _uv(host)
        return ToolPaths(_uv_dir(uv), _uv_dir(uv, "--bin"))
    except Refusal:
        return None


def _tool_in(folder: Path) -> Tool | None:
    """The release that uv's install in `folder` holds, None for any other."""
    from erudition.pins import is_version

    named = [info.name.removeprefix(f"{DIST}-").removesuffix(".dist-info") for info in dist_infos(folder)]
    return Tool(folder, named[0]) if len(named) == 1 and is_version(named[0]) else None


def _moves_to(args: argparse.Namespace, target: str, installed: str) -> str | None:
    """The version that a move away from uv's install installs: the one asked
    for, or the `installed` one where the vault pins one below it. None when
    that is from before versions had folders of their own."""
    from erudition.pins import older
    from erudition.versions import FIRST

    if args.to is None and older(target, installed):
        target = installed
    return None if older(target, FIRST) else target


def _page_server_anew(versions: Versions, host: Host, vault: Path | None, program: Sequence[str]) -> None:
    """Stop `vault`'s page server and have `program` start it again, and one
    that a run stopped which was then cut short. It is written down before it
    is stopped, as far as its `ui.json` tells: it gets a while to end. Only
    one can be written down, so that of another vault is started first."""
    from erudition.dailynote import WORKDIR, read_json

    def start(vault: Path, account: object) -> None:
        page = _page_of(vault, account)
        problem = PAGE_UNKNOWN if page is None else host.start_page(program, page)
        if problem:
            print(f"⚠️ upgrade: {problem}")

    left = versions.page_left()
    if left is not None and vault is not None and left[0] != vault:
        start(*left)
        left = None
    if vault is not None:
        if left is None and (written := read_json(vault / WORKDIR / "ui.json")):
            versions.keep_page(vault, written.get("account"))
        if (said := host.stop_page(vault)) is not None:
            left = vault, said.get("account")
            versions.keep_page(*left)
    versions.step("page stopped")
    if left is not None:
        start(*left)
    versions.forget_page()


def _upgrade(args: argparse.Namespace, host: Host, steps: Steps) -> int:
    import erudition
    from erudition import access, cli, doctor, versions
    from erudition.dailynote import WORKDIR, read_json
    from erudition.pins import older

    installed = erudition.__version__
    vault = doctor._find_vault(args.vault, Path.home())
    if vault is not None and (why := cli.why_not_opened(vault)):
        raise Refusal(why)
    pin = _pin(vault, strict=args.to is None and not args.back)
    target = "" if args.back else _target(args.to, pin)
    if (home := versions.home_of(host.prefix)) is not None:
        beside = _Beside(args, host, steps, versions.Versions(home, steps.step), vault, pin, uvs_paths(host))
        beside.look_for_damage()
        return beside.back() if args.back else beside.run(target)
    uv = _uv(host)
    paths = ToolPaths(_uv_dir(uv), _uv_dir(uv, "--bin"))
    _report_background_run(paths, vault)
    windows = host.platform == "win32"
    current = _recover_interrupted(paths, windows, args.check)
    is_the_tool = access.same_folder(host.prefix, paths.folder)
    source, tool = _source(current) if is_the_tool else None, _tool_in(current)
    beside = _Beside(args, host, steps, versions.Versions(Path(os.path.realpath(versions.home_folder())), steps.step), vault, pin, paths, tool)
    beside.look_for_damage()
    through_uvx = not is_the_tool and _runs_through_uvx(uv, host)
    if (through_uvx or source is not None) and beside.has_moved():
        return beside.back() if args.back else beside.run(target)
    if through_uvx and (held_by_uv := _source(current)) != "pypi":
        raise Refusal(f"the uv tool install here is a {held_by_uv}, which stays as it is" if held_by_uv else
                      f"there is no uv tool install of {PACKAGE} here to move; install it with: uv tool install {PACKAGE}")
    if tool is not None and (through_uvx or source == "pypi"):
        if args.back:
            return beside.back()
        if (moves_to := _moves_to(args, target, beside.versions.named() or tool.version)) is not None:
            return beside.run(moves_to)
        if through_uvx:
            raise Refusal(f"{target} is from before versions had folders of their own; name a newer one: "
                          f"uvx --from {PACKAGE}=={installed} erudition upgrade --to <version>")
    if args.back:
        raise Refusal(f"this erudition ({host.executable}) has no version before it to go back to")
    held = _leftover_held(paths, host, windows)
    in_use = f"{paths.prev} is still in use by an old session; close it and rerun"
    if args.to is None and pin.problem:
        print(f"⚠️ upgrade: {pin.problem}")
    cut_short = target == installed and paths.wheel(installed).exists()
    if target == installed and source == "pypi" and not cut_short:
        _say_level(target, pin)
        return 0
    if _is_above(args, target, installed, source or host.executable):
        return 0
    wheel = judged(target)
    if source is None:
        raise Refusal(f"this erudition is not a uv tool install ({host.executable}); "
                      f"install it with: uv tool install {PACKAGE}=={target}")
    notes = [
        note
        for note, applies in (
            ("downgrading", older(target, installed)),
            ("replacing a source install", source != "pypi"),
            ("again since an earlier run was cut short", cut_short),
        )
        if applies
    ]
    shim = paths.shim(windows)
    again = " ".join(["erudition upgrade", *(["--to", args.to] if args.to else []), *(["--older"] if args.older else [])])
    with _without_page_server(None if args.check else vault, host, [str(shim)]) as server:
        page_pid = read_json(vault / WORKDIR / "ui.json").get("pid") if args.check and vault is not None else None
        procs, others = _others_running(paths, host, page_pid, LAUNCHER_SECONDS if server.ran else 0)
        images = {proc.pid: proc.image for proc in procs}
        chain = [p for p in parent_chain(procs, host.pid) if p == host.pid or is_erudition(images.get(p, ""), paths)]
        if args.check:
            print(f"↷ upgrade: would install {target} (installed {installed}, {source})")
            for note in notes:
                print(f"  {note}")
            if held is not None:
                print(f"  leftover {paths.prev} from an earlier run {'(in use: will refuse)' if held else '(will be removed)'}")
            if windows:
                print(f"  running erudition processes: {len(others)}")
        if others:
            raise Refusal(
                f"{len(others)} erudition processes are running ({', '.join(str(pid) for pid in others)}); close every "
                f"Claude session, then run in a plain terminal: {again}")
        if held:
            raise Refusal(in_use)
        if args.check:
            return 0
        for leftover in (paths.prev, paths.prev_shim):
            if problem := _discard(leftover):
                raise Refusal(in_use if windows else problem)
        print(f"↷ upgrade: installing {target} (was {installed}, {source})" + "".join(f", {note}" for note in notes))
        fetch(wheel, paths.wheels)
        if windows:
            page = server.page
            told = ["--page-vault", str(page.vault), "--page-config", str(page.config_dir or "")] if page is not None else []
            try:
                _write_atomic(paths.script, Path(__file__).read_bytes())
                host.launch(
                    [host.base_python(), "-I", str(paths.script), "--tools", str(paths.tools), "--bin", str(paths.bin),
                     "--version", target, "--sha256", wheel.sha256, "--was", installed, "--uv", uv, "--wait", ",".join(str(pid) for pid in chain), *told],
                    vault or paths.tools.parent,
                )
            except OSError as exc:
                raise Refusal(f"couldn't start the background install ({exc}); nothing changed") from exc
            server.handed_over = True
            print("↷ upgrade: finishing in the background; start no erudition or Claude session for a minute, then run erudition upgrade --check for the result")
            return 0
        outcome = None
        try:
            outcome = replace_install(paths, target, wheel.sha256, installed, uv, shim)
        finally:
            _drop_wheel(paths, target, installed, outcome)
    if not outcome.ok:
        print(f"❌ upgrade: {outcome.text}")
        return 1
    if outcome.warning:
        print(f"⚠️ upgrade: {outcome.warning}")
    failures = _run_doctors(shim, vault, as_json=pin.version is not None and target != pin.version)
    if not any(failures):
        print(f"✅ upgrade: {target} installed")
        return 0
    if all(failing <= {"version"} for failing in failures):
        print(f"⚠️ upgrade: {target} installed; the vault pins {pin.version}, so doctor's version check fails until the pin changes")
        return 0
    print(f"❌ upgrade: {target} installed, but a doctor failed (see above)")
    return 1


def run(argv: list[str], host: Host | None = None) -> int:
    from erudition.installsteps import Steps

    host = host or Host()
    steps = Steps(host.step)
    parser = argparse.ArgumentParser(prog="erudition upgrade", description="Install the erudition version the vault pins.")
    parser.add_argument("--check", action="store_true", help="print what would happen, and install nothing")
    parser.add_argument("--to", help="install this version (x.y.z) instead of the pin")
    parser.add_argument("--older", action="store_true", help="with --to: install a version below the installed one")
    parser.add_argument("--vault", help="the vault whose pin to read (default: as erudition doctor finds it)")
    parser.add_argument("--back", action="store_true", help="go back to the version that was in use before, which needs no network")
    args = parser.parse_args(argv)
    if args.back and (args.to is not None or args.older):
        parser.error("--back takes the version before, and neither --to nor --older")
    if args.older and args.to is None:
        parser.error("--older needs --to")
    try:
        return _upgrade(args, host, steps)
    except Refusal as exc:
        print(f"❌ upgrade: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(child_main(sys.argv[1:]))
