"""`erudition upgrade`: install the erudition version the vault pins.

The target is `--to <x.y.z>`, else the manifest's `erudition_version`. The
current install is read from `uv tool dir`: its `uv-receipt.toml` says PyPI
or a source, unless the dist-info's `direct_url.json` (written by a later
`uv pip install` the receipt never saw) says otherwise.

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
once. Everything the child calls therefore uses the standard library only;
erudition's own modules are imported inside the parent's functions.

Never writes the pin, the manifest or the lock.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

PACKAGE = "erudition-mcp"
DIST = "erudition_mcp"
INSTALL_TIMEOUT = 600
DOCTOR_TIMEOUT = 120
UV_QUERY_TIMEOUT = 60
PYPI_TIMEOUT = 15
WAIT_SECONDS = 60
POLL_SECONDS = 0.5
PYPI_URL = "https://pypi.org/pypi/erudition-mcp/{version}/json"
UV_DOCS = "https://docs.astral.sh/uv/"
_VERSION = re.compile(r"\d+\.\d+\.\d+")
_SOURCE_KEYS = ("directory", "editable", "git", "path", "url")


class Refusal(Exception):
    """One `❌ upgrade:` line and exit 1, with nothing installed."""


class PyPIUnreachable(Exception):
    """The PyPI JSON API gave no answer about a version."""


@dataclass(frozen=True)
class Proc:
    pid: int
    ppid: int
    image: str


@dataclass(frozen=True)
class ToolPaths:
    """Where uv keeps the tool (`tools`: `uv tool dir`; `bin`: `uv tool dir
    --bin`) and the files `upgrade` keeps beside the tools folder."""

    tools: Path
    bin: Path

    @property
    def folder(self) -> Path:
        return self.tools / PACKAGE

    @property
    def receipt(self) -> Path:
        return self.folder / "uv-receipt.toml"

    @property
    def prev(self) -> Path:
        return self.tools.parent / f"{PACKAGE}.prev"

    @property
    def prev_shim(self) -> Path:
        return self.tools.parent / f"{PACKAGE}.prev-shim"

    @property
    def log(self) -> Path:
        return self.tools.parent / f"{PACKAGE}-upgrade.log"

    @property
    def seen(self) -> Path:
        return self.log.with_name(f"{self.log.name}.seen")

    @property
    def script(self) -> Path:
        return self.tools.parent / f"{PACKAGE}-upgrade.py"

    def shim(self, windows: bool) -> Path:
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


def _rmtree(path: Path) -> None:
    shutil.rmtree(path)


def _remove(path: Path, remove_tree: Callable[[Path], None]) -> None:
    if path.is_dir() and not path.is_symlink():
        remove_tree(path)
    else:
        path.unlink()


def _discard(path: Path, remove_tree: Callable[[Path], None]) -> str | None:
    """Delete `path` if it exists; why it couldn't be, else None."""
    if not os.path.lexists(path):
        return None
    try:
        _remove(path, remove_tree)
    except OSError as exc:
        return f"couldn't delete {path} ({exc})"
    return None


def _last_line(text: str | None) -> str:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def dist_infos(folder: Path) -> list[Path]:
    """The `erudition_mcp-*.dist-info` folders in a tool venv, either layout."""
    found: dict[str, Path] = {}
    for pattern in (f"Lib/site-packages/{DIST}-*.dist-info", f"lib/python*/site-packages/{DIST}-*.dist-info"):
        for path in folder.glob(pattern):
            found.setdefault(os.path.normcase(str(path)), path)
    return list(found.values())


def has_dist_info(folder: Path, version: str) -> bool:
    return any(path.name == f"{DIST}-{version}.dist-info" for path in dist_infos(folder))


def _install(uv: str, version: str, paths: ToolPaths) -> str | None:
    """Run `uv tool install --force`; why the result isn't a good install of
    `version`, else None."""
    try:
        result = subprocess.run(
            [uv, "tool", "install", "--force", f"{PACKAGE}=={version}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=INSTALL_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return f"uv timed out after {INSTALL_TIMEOUT} s"
    except OSError as exc:
        return f"uv didn't start: {exc}"
    if result.returncode != 0:
        return _last_line(result.stderr) or _last_line(result.stdout) or f"uv exited {result.returncode}"
    if not paths.receipt.is_file():
        return "uv wrote no uv-receipt.toml"
    if not has_dist_info(paths.folder, version):
        return f"the new install holds no {DIST}-{version}.dist-info"
    return None


def _save_shim(shim: Path | None, paths: ToolPaths) -> str | None:
    if shim is None or not os.path.lexists(shim):
        return None
    try:
        shutil.copy2(shim, paths.prev_shim, follow_symlinks=False)
    except OSError as exc:
        return f"couldn't copy {shim} aside ({exc})"
    return None


def _restore(paths: ToolPaths, shim: Path | None, remove_tree: Callable[[Path], None]) -> None:
    if os.path.lexists(paths.folder):
        _remove(paths.folder, remove_tree)
    os.rename(paths.prev, paths.folder)
    if shim is not None and os.path.lexists(paths.prev_shim):
        os.replace(paths.prev_shim, shim)


def replace_install(
    paths: ToolPaths, version: str, was: str, uv: str, shim: Path | None,
    remove_tree: Callable[[Path], None] = _rmtree,
) -> Outcome:
    """Rename the tool folder to `.prev` (and copy `shim` aside when given),
    install `version`, and keep it only if it checks out; otherwise put the
    old folder and shim back."""
    if os.path.lexists(paths.prev):
        return Outcome(False, f"{paths.prev} still exists; nothing changed")
    try:
        os.rename(paths.folder, paths.prev)
    except OSError as exc:
        return Outcome(False, f"couldn't move {paths.folder} aside ({exc}); nothing changed")
    try:
        reason = _save_shim(shim, paths) or _install(uv, version, paths)
    except BaseException as interrupted:
        try:
            _restore(paths, shim, remove_tree)
        except OSError as exc:
            interrupted.add_note(f"restoring {was} failed too ({exc}); "
                                 f"repair by hand: uv tool install --force {PACKAGE}=={version}")
        raise
    if reason is None:
        problems = [p for p in (_discard(paths.prev, remove_tree), _discard(paths.prev_shim, remove_tree)) if p]
        return Outcome(True, f"installed {version}", "; ".join(problems) or None)
    try:
        _restore(paths, shim, remove_tree)
    except OSError as exc:
        return Outcome(
            False,
            f"install failed ({reason}); restoring {was} failed too ({exc}); "
            f"repair by hand: uv tool install --force {PACKAGE}=={version}",
        )
    return Outcome(False, f"install failed ({reason}); restored {was}")


def _alive(pid: int) -> bool:
    """Whether a process with this pid is running. A reused pid counts."""
    if sys.platform == "win32":
        # platform: os.kill(pid, 0) on Windows terminates the process, so ask for its exit code instead.
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        query_limited_information, still_active, access_denied = 0x1000, 259, 5
        handle = kernel32.OpenProcess(query_limited_information, False, pid)
        if not handle:
            return ctypes.get_last_error() == access_denied
        try:
            code = ctypes.c_ulong()
            return not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _pids_text(pids: list[int]) -> str:
    return ("pid " if len(pids) == 1 else "pids ") + ", ".join(str(pid) for pid in pids)


def _log_result(paths: ToolPaths, ok: bool, text: str) -> None:
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        old = paths.log.read_bytes()
    except OSError:
        old = b""
    _write_atomic(paths.log, old + f"{stamp} {'ok' if ok else 'failed'} {text}\n".encode())


def finish_in_background(
    paths: ToolPaths, version: str, was: str, uv: str, wait_for: list[int], *,
    alive: Callable[[int], bool] = _alive,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    timeout: int = WAIT_SECONDS,
    remove_tree: Callable[[Path], None] = _rmtree,
    processes: Callable[[], list[Proc]] | None = None,
) -> int:
    """The Windows child: wait until every pid in `wait_for` has exited (at
    most `timeout` seconds, then give up with nothing touched), check that no
    `erudition` started meanwhile, replace the install, log the result, and
    delete its own script copy. The bin shim is left alone: it is the same
    file for every version."""
    try:
        return _finish(paths, version, was, uv, wait_for, alive, sleep, clock, timeout, remove_tree,
                       processes or windows_processes)
    finally:
        _discard(paths.script, remove_tree)


def _finish(
    paths: ToolPaths, version: str, was: str, uv: str, wait_for: list[int], alive: Callable[[int], bool],
    sleep: Callable[[float], None], clock: Callable[[], float], timeout: int,
    remove_tree: Callable[[Path], None], processes: Callable[[], list[Proc]],
) -> int:
    deadline = clock() + timeout
    while True:
        running = [pid for pid in wait_for if alive(pid)]
        if not running:
            break
        if clock() >= deadline:
            _log_result(paths, False, f"gave up after {timeout} s waiting for {_pids_text(running)} to exit; "
                                      "nothing changed")
            return 1
        sleep(POLL_SECONDS)
    try:
        started = [proc.pid for proc in processes() if is_erudition(proc.image, paths)]
    except OSError as exc:
        _log_result(paths, False, f"gave up: couldn't list the running processes ({exc}); nothing changed")
        return 1
    if started:
        _log_result(paths, False, f"gave up: {len(started)} erudition processes started meanwhile "
                                  f"({', '.join(str(pid) for pid in started)})")
        return 1
    outcome = replace_install(paths, version, was, uv, shim=None, remove_tree=remove_tree)
    _log_result(paths, outcome.ok, outcome.text + (f"; {outcome.warning}" if outcome.warning else ""))
    return 0 if outcome.ok else 1


def child_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog=f"{PACKAGE}-upgrade")
    for option in ("--tools", "--bin", "--version", "--was", "--uv"):
        parser.add_argument(option, required=True)
    parser.add_argument("--wait", default="")
    args = parser.parse_args(argv)
    pids = [int(pid) for pid in args.wait.split(",") if pid.strip()]
    return finish_in_background(ToolPaths(Path(args.tools), Path(args.bin)), args.version, args.was, args.uv, pids)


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
    if not image:
        return False
    scripts = paths.folder / "Scripts"
    return _norm(image) in {_norm(paths.shim(True)), _norm(scripts / "python.exe"), _norm(scripts / "pythonw.exe")}


def other_erudition_pids(procs: list[Proc], paths: ToolPaths, pid: int) -> list[int]:
    """The `erudition` processes outside `pid`'s parent chain."""
    mine = set(parent_chain(procs, pid))
    return [proc.pid for proc in procs if proc.pid not in mine and is_erudition(proc.image, paths)]


def _own_chain(procs: list[Proc], paths: ToolPaths, pid: int) -> list[int]:
    """`pid` and the `erudition` processes above it: what the child waits for."""
    images = {proc.pid: proc.image for proc in procs}
    return [pid] + [p for p in parent_chain(procs, pid)[1:] if is_erudition(images.get(p, ""), paths)]


def pypi_has(version: str) -> bool:
    """Whether PyPI has `erudition-mcp==version`. Raises PyPIUnreachable when
    it can't tell."""
    try:
        with urllib.request.urlopen(PYPI_URL.format(version=version), timeout=PYPI_TIMEOUT):
            return True
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise PyPIUnreachable(f"HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise PyPIUnreachable(str(exc.reason)) from exc
    except (OSError, ValueError) as exc:
        raise PyPIUnreachable(str(exc)) from exc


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


def _base_python() -> str:
    return base_interpreter(Path(sys.prefix))


def launch_child(argv: list[str], log_root: Path) -> None:
    """Start the detached child with launch.py's flags; its stray output goes
    to `<log_root>/.erudition/digest.log`."""
    from erudition import launch

    launch.launch_detached(argv, log_root)


@dataclass
class Host:
    """What `upgrade` reads from or does to this machine, so tests can swap
    each part."""

    platform: str = field(default_factory=lambda: sys.platform)
    prefix: Path = field(default_factory=lambda: Path(sys.prefix))
    executable: str = field(default_factory=lambda: sys.executable)
    which: Callable[[str], str | None] = shutil.which
    pypi: Callable[[str], bool] = pypi_has
    processes: Callable[[], list[Proc]] = windows_processes
    pid: int = field(default_factory=os.getpid)
    launch: Callable[[list[str], Path], None] = launch_child
    remove_tree: Callable[[Path], None] = _rmtree
    base_python: Callable[[], str] = _base_python
    in_use: Callable[[Path], bool] = held_by_a_process


def _vault(arg: str | None) -> Path | None:
    from erudition import doctor

    return doctor._find_vault(arg, Path.home())


def _pin(vault: Path | None, strict: bool) -> str | None:
    """The vault's `erudition_version`, or None. An unreadable manifest
    refuses when `strict`, and reads as no pin otherwise (`--to` needs none)."""
    from erudition.manifest import ManifestError, load_manifest

    if vault is None:
        return None
    try:
        pin = load_manifest(vault).erudition_version
    except ManifestError as exc:
        if strict:
            raise Refusal(str(exc)) from exc
        return None
    return str(pin) if pin else None


def _target(to: str | None, pin: str | None) -> str:
    if to is not None and not _VERSION.fullmatch(to):
        raise Refusal(f"--to takes a version like 1.2.3, not {to}")
    target = to or pin
    if not target:
        raise Refusal("the vault pins no erudition_version; pass --to <version>")
    if _VERSION.fullmatch(target) and _version_key(target) < (0, 10, 0):
        raise Refusal(f"0.12 can't install versions before 0.10.0; run uv tool install --force {PACKAGE}=={target}")
    return target


def _uv_dir(uv: str, *extra: str) -> Path:
    command = " ".join(["uv", "tool", "dir", *extra])
    try:
        result = subprocess.run(
            [uv, "tool", "dir", *extra], capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=UV_QUERY_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refusal(f"`{command}` failed ({exc})") from exc
    if result.returncode != 0 or not result.stdout.strip():
        raise Refusal(f"`{command}` failed ({_last_line(result.stderr) or f'exit {result.returncode}'})")
    return Path(result.stdout.strip())


def _source(paths: ToolPaths, host: Host, target: str, folder: Path) -> str:
    """`pypi` or `source (<where>)` for the install in `folder` (the tool
    folder, or `.prev` while `--check` leaves a restore pending). Refuses
    when this process isn't running from the uv tool folder."""
    from erudition import access

    receipt_path = folder / "uv-receipt.toml"
    if not receipt_path.is_file() or not access.same_folder(host.prefix, paths.folder):
        raise Refusal(f"this erudition is not a uv tool install ({host.executable}); "
                      f"install it with: uv tool install {PACKAGE}=={target}")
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
            where = next((requirement[k] for k in _SOURCE_KEYS if isinstance(requirement.get(k), str)), None)
            return f"source ({where})" if where else "pypi"
    return "pypi"


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", version)[:3])


def _notes(target: str, installed: str, source: str) -> list[str]:
    notes = []
    if _version_key(target) < _version_key(installed):
        notes.append("downgrading")
    if source != "pypi":
        notes.append("replacing a source install")
    return notes


def _report_background_run(paths: ToolPaths) -> None:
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
    try:
        os.replace(paths.log, paths.seen)
    except OSError as exc:
        print(f"⚠️ upgrade: couldn't rename {paths.log} ({exc})")


def _check_pypi(host: Host, target: str) -> None:
    try:
        found = host.pypi(target)
    except PyPIUnreachable as exc:
        raise Refusal(f"PyPI unreachable ({exc})") from exc
    if not found:
        raise Refusal(f"{PACKAGE} {target} is not on PyPI (yet?)")


def _busy(others: list[int], target: str) -> str:
    return (f"{len(others)} erudition processes are running ({', '.join(str(pid) for pid in others)}); "
            f"close every Claude session, then run in a plain terminal: uv tool install --force {PACKAGE}=={target}")


def _checks_out(folder: Path) -> bool:
    return (folder / "uv-receipt.toml").is_file() and bool(dist_infos(folder))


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
        os.rename(paths.prev, paths.folder)
        if not windows and os.path.lexists(paths.prev_shim):
            os.replace(paths.prev_shim, paths.shim(False))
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
    if not _checks_out(paths.folder):
        raise Refusal(f"{paths.folder} is incomplete (no receipt or dist-info) and {paths.prev} holds an earlier "
                      "install; move one of them away, then rerun")
    return windows and host.in_use(paths.prev)


def _in_use(paths: ToolPaths) -> str:
    return f"{paths.prev} is still in use by an old session; close it and rerun"


def _clear_leftover(paths: ToolPaths, windows: bool, remove_tree: Callable[[Path], None]) -> None:
    for leftover in (paths.prev, paths.prev_shim):
        if not os.path.lexists(leftover):
            continue
        try:
            _remove(leftover, remove_tree)
        except OSError as exc:
            if windows:
                raise Refusal(_in_use(paths)) from exc
            raise Refusal(f"couldn't delete {leftover} ({exc})") from exc


def _scoped_accounts(vault: Path | None) -> list[str]:
    """The non-personal accounts whose config folder exists on this host."""
    if vault is None:
        return []
    from erudition import access
    from erudition.manifest import host_key

    table = access.load_lock(vault)
    if not isinstance(table, access.AccessTable):
        return []
    host = host_key()
    found = []
    for account in sorted(table.accounts):
        folder = access.account_config_dir(table, account, host)
        if account != access.PERSONAL and folder is not None and folder.is_dir():
            found.append(account)
    return found


@dataclass(frozen=True)
class DoctorRun:
    """One doctor run's verdict: `failing` holds the failing check IDs, or
    None when the run gave no readable records (text mode, or bad JSON)."""

    ok: bool
    failing: frozenset[str] | None


def _render(doc: dict) -> list[str]:
    """Doctor's text lines, rebuilt from its `--json` records."""
    from erudition import doctor

    checks = doc.get("checks") or []
    lines = []
    if doc.get("vault") and not any(c.get("id") == "vault" and c.get("status") == "fail" for c in checks):
        lines.append(f"Vault: {doc['vault']}")
    for check in checks:
        mark = doctor.MARKS.get(check.get("status"), "?")
        name = doctor.CHECK_IDS.get(check.get("id"), check.get("id"))
        line = f"{mark} {name}: {check.get('detail')}"
        lines.append(f"{line} → {check['fix']}" if check.get("fix") is not None else line)
    return lines


def _read_doctor(output: str, stderr: str, returncode: int, as_json: bool) -> tuple[list[str], DoctorRun]:
    if as_json:
        try:
            doc = json.loads(output)
            failing = frozenset(c["id"] for c in doc["checks"] if c["status"] == "fail")
            lines = _render(doc)
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
        else:
            return lines + stderr.splitlines(), DoctorRun(returncode == 0 and not failing, failing)
    return (output + stderr).splitlines(), DoctorRun(returncode == 0, None)


def _run_doctors(shim: Path, vault: Path | None, as_json: bool) -> list[DoctorRun]:
    """Run `doctor` and `doctor --scope <id>` from the new shim, printing each
    under a heading. With `as_json` they run with `--json` and their lines
    are rebuilt from the records, so the failing check IDs are known."""
    on_vault = ["--vault", str(vault)] if vault is not None else []
    mode = ["--json"] if as_json else []
    runs: list[tuple[str, list[str]]] = [("doctor", [])] + [(f"doctor --scope {a}", ["--scope", a]) for a in _scoped_accounts(vault)]
    results = []
    for title, extra in runs:
        print(f"── {title} ──", flush=True)
        try:
            result = subprocess.run(
                [str(shim), "doctor", *mode, *extra, *on_vault], capture_output=True, text=True, encoding="utf-8",
                errors="replace", stdin=subprocess.DEVNULL, timeout=DOCTOR_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            print(f"(timed out after {DOCTOR_TIMEOUT} s)")
            results.append(DoctorRun(False, None))
            continue
        except OSError as exc:
            print(f"(didn't start: {exc})")
            results.append(DoctorRun(False, None))
            continue
        lines, run = _read_doctor(result.stdout, result.stderr, result.returncode, as_json)
        for line in lines:
            print(line)
        results.append(run)
    return results


def _install_here(paths: ToolPaths, target: str, installed: str, uv: str, host: Host, vault: Path | None,
                  pin: str | None) -> int:
    outcome = replace_install(paths, target, installed, uv, shim=paths.shim(False), remove_tree=host.remove_tree)
    if not outcome.ok:
        print(f"❌ upgrade: {outcome.text}")
        return 1
    if outcome.warning:
        print(f"⚠️ upgrade: {outcome.warning}")
    off_pin = pin is not None and target != pin
    runs = _run_doctors(paths.shim(False), vault, as_json=off_pin)
    if all(run.ok for run in runs):
        print(f"✅ upgrade: {target} installed")
        return 0
    if off_pin and all(run.ok or run.failing == {"version"} for run in runs):
        print(f"⚠️ upgrade: {target} installed; the vault pins {pin}, so doctor's version check fails until the pin changes")
        return 0
    print(f"❌ upgrade: {target} installed, but a doctor failed (see above)")
    return 1


def _hand_off(paths: ToolPaths, target: str, installed: str, uv: str, chain: list[int], host: Host,
              vault: Path | None) -> int:
    try:
        _write_atomic(paths.script, Path(__file__).read_bytes())
        host.launch(
            [host.base_python(), "-I", str(paths.script), "--tools", str(paths.tools), "--bin", str(paths.bin),
             "--version", target, "--was", installed, "--uv", uv, "--wait", ",".join(str(pid) for pid in chain)],
            vault or paths.tools.parent,
        )
    except OSError as exc:
        print(f"❌ upgrade: couldn't start the background install ({exc}); nothing changed")
        return 1
    print("↷ upgrade: finishing in the background; start no erudition or Claude session for a minute, then run erudition upgrade --check for the result")
    return 0


def _upgrade(args: argparse.Namespace, host: Host) -> int:
    import erudition

    installed = erudition.__version__
    vault = _vault(args.vault)
    pin = _pin(vault, strict=args.to is None)
    target = _target(args.to, pin)
    uv = host.which("uv")
    if uv is None:
        raise Refusal(f"uv not found; install it from {UV_DOCS}")
    paths = ToolPaths(_uv_dir(uv), _uv_dir(uv, "--bin"))
    _report_background_run(paths)
    windows = host.platform == "win32"
    current = _recover_interrupted(paths, windows, args.check)
    held = _leftover_held(paths, host, windows)
    source = _source(paths, host, target, current)
    if target == installed and source == "pypi":
        if target == pin:
            print(f"✅ upgrade: {target} installed (pypi), matches the pin")
        else:
            print(f"✅ upgrade: {target} installed (pypi), as asked (the vault pins {pin or 'nothing'})")
        return 0
    _check_pypi(host, target)
    notes = _notes(target, installed, source)
    others: list[int] = []
    chain: list[int] = []
    if windows:
        try:
            procs = host.processes()
        except OSError as exc:
            raise Refusal(f"couldn't list the running processes ({exc})") from exc
        others = other_erudition_pids(procs, paths, host.pid)
        chain = _own_chain(procs, paths, host.pid)
    if args.check:
        print(f"↷ upgrade: would install {target} (installed {installed}, {source})")
        for note in notes:
            print(f"  {note}")
        if held is not None:
            print(f"  leftover {paths.prev} from an earlier run {'(in use: will refuse)' if held else '(will be removed)'}")
        if windows:
            print(f"  running erudition processes: {len(others)}")
        if others:
            raise Refusal(_busy(others, target))
        if held:
            raise Refusal(_in_use(paths))
        return 0
    if others:
        raise Refusal(_busy(others, target))
    if held:
        raise Refusal(_in_use(paths))
    _clear_leftover(paths, windows, host.remove_tree)
    print(f"↷ upgrade: installing {target} (was {installed}, {source})" + "".join(f", {note}" for note in notes))
    if windows:
        return _hand_off(paths, target, installed, uv, chain, host, vault)
    return _install_here(paths, target, installed, uv, host, vault, pin)


def run(argv: list[str], host: Host | None = None) -> int:
    parser = argparse.ArgumentParser(prog="erudition upgrade", description="Install the erudition version the vault pins.")
    parser.add_argument("--check", action="store_true", help="print what would happen, and install nothing")
    parser.add_argument("--to", help="install this version (x.y.z) instead of the pin")
    parser.add_argument("--vault", help="the vault whose pin to read (default: as erudition doctor finds it)")
    args = parser.parse_args(argv)
    try:
        return _upgrade(args, host or Host())
    except Refusal as exc:
        print(f"❌ upgrade: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(child_main(sys.argv[1:]))
