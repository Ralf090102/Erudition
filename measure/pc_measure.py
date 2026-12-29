"""The numbers of v23's tickets 10 to 13 on Windows, on made-up vaults alone.

    python measure/pc_measure.py <work folder> build hooks stops tabs bare starts

Each part writes <work folder>/out/<name>.txt and prints it. Nothing of this machine's vault, settings or installed
Erudition is read or changed: every version is built here and lies in an environment of its own in the work folder."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
REFS = {"v0.25.0": "v0.25.0", "lean": "29e5cbd815a7930be729f633df643ca82f55db6d", "stop": "9e93cc51a836e706c83e854480bd1c047d8a2500"}
PYTHON = "3.15"
BUSY = 0.15
WAIT_FOR_QUIET = 300

work = Path(sys.argv[1]).resolve()
out = work / "out"
env = {name: value for name, value in os.environ.items() if name not in ("CLAUDE_CONFIG_DIR", "ERUDITION_VAULT_PATH", "ERUDITION_SCOPE", "VIRTUAL_ENV")}


def done(argv: list[str], cwd: Path, **more: str) -> str:
    ran = subprocess.run(argv, cwd=cwd, env={**env, **more}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", timeout=1800)
    return ran.stdout + (f"\nended with {ran.returncode}\n" if ran.returncode else "")


def busy(seconds: float = 3) -> float:
    """The share of all cores that something used."""
    def times() -> tuple[int, int]:
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        return idle.value, kernel.value + user.value
    if sys.platform != "win32":
        return os.getloadavg()[0] / (os.cpu_count() or 1)
    idle, all_ = times()
    time.sleep(seconds)
    later_idle, later_all = times()
    return 1 - (later_idle - idle) / max(later_all - all_, 1)


def keep(name: str, says: str) -> None:
    (out / f"{name}.txt").write_text(says, encoding="utf-8")
    print(f"===== {name}, {time.strftime('%H:%M:%S')}\n{says}", flush=True)


def quiet(name: str) -> None:
    until = time.monotonic() + WAIT_FOR_QUIET
    while (share := busy()) > BUSY and time.monotonic() < until:
        time.sleep(10)
    print(f"{time.strftime('%H:%M:%S')} {name}: {share:.0%} of the machine is busy", flush=True)


def program(name: str) -> Path:
    return work / "envs" / name / ("Scripts/erudition.exe" if sys.platform == "win32" else "bin/erudition")


def python_of(name: str) -> Path:
    return program(name).with_name("python.exe" if sys.platform == "win32" else "python")


def build() -> None:
    said = []
    for name, ref in REFS.items():
        tree = work / "trees" / name
        shutil.rmtree(tree, ignore_errors=True)
        tree.mkdir(parents=True)
        subprocess.run(["git", "archive", "-o", str(work / f"{name}.tar"), ref], cwd=REPO, check=True)
        shutil.unpack_archive(str(work / f"{name}.tar"), tree, "tar")
        shutil.rmtree(work / "dist" / name, ignore_errors=True)
        said.append(done(["uv", "build", "-q", "--wheel", "-o", str(work / "dist" / name)], tree))
        if not program(name).exists():
            said.append(done(["uv", "venv", "-q", "--python", PYTHON, str(work / "envs" / name)], tree))
        [wheel] = (work / "dist" / name).glob("*.whl")
        said.append(done(["uv", "pip", "install", "-q", "--reinstall", "--python", str(python_of(name)), str(wheel)], tree))
        said.append(f"{name} {ref}: {done([str(program(name)), '--version'], tree).strip()}, {done([str(python_of(name)), '-V'], tree).strip()}\n")
    said.append(done(["uv", "sync", "-q", "--python", PYTHON], REPO))
    keep("build", "".join(said))


def hooks() -> None:
    for n in range(1, 4):
        for name in ("v0.25.0", "lean", "stop"):
            quiet(f"hooks {name} {n}")
            keep(f"hooks-{name}-{n}", done([str(python_of(name)), str(REPO / "scripts/hook_speed.py"), "--run", "--program", str(program(name))], REPO))


def _measured(test: str, name: str, **more: str) -> None:
    """One of the tests here, which needs the suite's helpers beside it."""
    copy = REPO / "tests" / test
    shutil.copyfile(HERE / test, copy)
    try:
        keep(name, done(["uv", "run", "--no-sync", "pytest", "-q", "-s", "-n", "0", str(copy)], REPO, **more))
    finally:
        copy.unlink()


def stops() -> None:
    programs = json.dumps({name: str(program(name)) for name in ("v0.25.0", "stop")})
    quiet("stops, the remote on the same disk")
    _measured("test_zz_stops.py", "stops", STOP_PROGRAMS=programs, STOP_TIMES="15")
    quiet("stops, a remote that takes 1.1 s")
    _measured("test_zz_stops.py", "stops-remote", STOP_PROGRAMS=programs, STOP_TIMES="8", STOP_REMOTE_WAITS="1.1")


def tabs() -> None:
    for n in range(1, 4):
        quiet(f"tabs {n}")
        ways = {"used": [], "17": ["--quiet", "17"], "18": ["--quiet", "18"]}
        running = {way: subprocess.Popen(["uv", "run", "--no-sync", "python", "scripts/tabs_replay.py", *more], cwd=REPO, env=env, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace") for way, more in ways.items()}
        for way, one in running.items():
            keep(f"tabs-{way}-{n}", one.communicate(timeout=600)[0])


def bare() -> None:
    for n in range(1, 4):
        quiet(f"bare starts {n}")
        keep(f"bare-{n}", done(["uv", "run", "--no-sync", "pytest", "-q", "-s", "-n", "0", "tests/test_hook_loads.py", "-k", "few_bare_starts"], REPO))


def starts() -> None:
    quiet("starts by what the remote does")
    _measured("test_zz_times.py", "starts", CATCHUP_TIMES="8")
    quiet("the program behind a start")
    keep("catchup", done(["uv", "run", "--no-sync", "pytest", "-q", "-n", "2", "tests/test_catchup.py"], REPO, CATCHUP_ROUNDS="20", CATCHUP_MOMENTS="10"))


out.mkdir(parents=True, exist_ok=True)
for part in sys.argv[2:]:
    {"build": build, "hooks": hooks, "stops": stops, "tabs": tabs, "bare": bare, "starts": starts}[part]()
print("all parts are done", flush=True)
