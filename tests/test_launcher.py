"""The `erudition` on the PATH where versions have folders of their own (v21/09).

Every hook, every MCP server and every session starts it, in whatever folder
the session was opened in. So the tests start the real file, as a program of
its own, and look at what the version behind it was given and gave back.

The versions are stand-ins: a real virtual environment each, whose `erudition`
is the small package below. The tests in `test_versions.py` that are marked
`wheels` start the program as it is released."""

from __future__ import annotations

import contextlib
import functools
import hashlib
import itertools
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import venv
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from types import SimpleNamespace

import pytest

import own_temp
from erudition import launcher, threads
from erudition.upgrade import Refusal
from erudition.versions import State, Versions

WINDOWS = sys.platform == "win32"
posix_only = pytest.mark.skipif(WINDOWS, reason="the launcher of macOS and Linux")
windows_only = pytest.mark.skipif(not WINDOWS, reason="needs Windows")
PROGRAMS = {"posix": ("bin/erudition", "bin/python"), "windows": ("Scripts/erudition.exe", "Scripts/python.exe")}
PROGRAMS["bridge"] = PROGRAMS["windows"]
UVS = "0.1.0"
BASE_PYTHON = Path(getattr(sys, "_base_executable", sys.executable))

STAND_IN = '''
import hashlib, json, os, subprocess, sys, time

VERSION = {version!r}


def tell(**more):
    print(json.dumps({{"version": VERSION, "argv": sys.argv[1:], "cwd": os.getcwd(), "pid": os.getpid(), **more}}), flush=True)


def main():
    asked = sys.argv[1:2]
    if asked == ["--version"]:
        print("erudition", VERSION)
        return 0
    if asked == ["read"]:
        sent = sys.stdin.buffer.read()
        print("on stderr", file=sys.stderr)
        tell(sent=[len(sent), hashlib.sha256(sent).hexdigest()])
        return int(sys.argv[2])
    if asked == ["env"]:
        tell(env={{name: os.environ.get(name) for name in sys.argv[2:]}})
        return 0
    if asked == ["wait"]:
        tell()
        try:
            time.sleep(float(sys.argv[2]))
        except KeyboardInterrupt:
            time.sleep(0.5)
            return 7
        return 0
    if asked == ["detach"]:
        tell(child=detached())
        return 0
    tell()
    return 0


def detached():
    """As `erudition/launch.py` starts the digest and the page's server."""
    argv, streams = [sys._base_executable, "-c", "import time; time.sleep(60)"], dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    try:
        return subprocess.Popen(argv, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **streams).pid
    except OSError:
        return subprocess.Popen(argv, creationflags=flags, **streams).pid
'''
PROGRAM_TEXT = """#!/bin/sh
'''exec' "$(dirname -- "$0")/python" "$0" "$@"
' '''
import sys
from erudition.cli import main
sys.exit(main())
"""


def fill(folder: Path, version: str, form: str = "windows" if WINDOWS else "posix") -> Path:
    """A version's folder with the stand-in in it, as an install leaves it."""
    program, python = (folder / name for name in PROGRAMS[form])
    venv.create(folder, with_pip=False, symlinks=not WINDOWS)
    if not python.exists():
        python.parent.mkdir()
        python.symlink_to(folder / "bin" / "python")
    site = folder / "Lib/site-packages" if WINDOWS else next(folder.glob("lib/python*/site-packages"))
    package = site / "erudition"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "__main__.py").write_text("import sys\nfrom erudition.cli import main\nsys.exit(main())\n", encoding="utf-8")
    (package / "cli.py").write_text(STAND_IN.format(version=version), encoding="utf-8")
    program.write_text(PROGRAM_TEXT, encoding="utf-8")
    program.chmod(0o755)
    return folder


class Machine:
    """One with these versions in folders of their own, `current` and the
    launcher, everything in the test's temp folder. `repo` is the folder a
    session is opened in. Off Windows its launcher is run by the Python that
    its stub would start: all of it but the stub and the job. With the bridge
    it is uv's install of UVS that is started, as uv's program does it."""

    def __init__(self, tmp: Path, form: str, *versions: str, home: str = "share/erudition") -> None:
        assert own_temp.holds(tmp, Path.home())
        self.form, self.home, self.repo = form, tmp / home, tmp / "a repo"
        self.versions = self.home / "versions"
        self.program = tmp / "bin" / ("erudition.exe" if form == "windows" else "erudition")
        self.command = [str(self.program)] if WINDOWS or form == "posix" else [str(BASE_PYTHON), "-I", "-S", str(self.program)]
        for folder in (self.versions, self.repo, self.program.parent):
            folder.mkdir(parents=True)
        for version in versions:
            self.fill(version, version)
        if versions:
            self.switch(versions[-1])
        if form == "bridge":
            self.build_bridge(tmp / "uv" / "tools" / "erudition-mcp")
            return
        self.program.write_bytes(launcher.for_windows(self.home, BASE_PYTHON) if form == "windows" else launcher.for_posix(self.home))
        self.program.chmod(0o755)

    def build_bridge(self, tool: Path) -> None:
        fill(tool, UVS, "bridge")
        [self.package] = tool.glob("**/site-packages/erudition")
        (self.package / launcher.BRIDGE).write_bytes(launcher.bridge(self.home))
        (self.package / "cli.py").write_bytes(launcher.with_bridge((self.package / "cli.py").read_bytes()))
        self.command = [str(tool / name) for name in reversed(PROGRAMS["bridge"])]

    def fill(self, name: str, version: str) -> Path:
        return fill(self.versions / name, version, self.form)

    def switch(self, version: str) -> None:
        (self.home / "current").write_bytes(f"{version}\n".encode())

    def run(self, *args: str, stdin: bytes = b"", env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([*self.command, *args], input=stdin, capture_output=True, timeout=60, cwd=self.repo, env=os.environ | (env or {}))


def told(done: subprocess.CompletedProcess) -> dict:
    assert done.stdout, done
    return json.loads(done.stdout)


@pytest.fixture(params=["windows", "bridge"] if WINDOWS else ["posix", "windows", "bridge"])
def form(request) -> str:
    return request.param


@pytest.fixture(params=["windows"] if WINDOWS else ["posix", "windows"])
def own_form(request) -> str:
    """The launchers alone: with no version there, the bridge has uv's."""
    return request.param


# --- what goes in and what comes out ---------------------------------------

ARGUMENTS = ["a b", "$(x)", "*", "", "both \" and '", "a\nb", "ü", "-c", "\\", "a\\\"b"]
ODD = "it's a home with ü" if WINDOWS else "it's a \"home\" with ''', $HOME, ü, \\N, a \\ and `x`"


@pytest.mark.parametrize("home", ["share/erudition", ODD], ids=["plain", "odd"])
def test_the_version_gets_the_arguments_and_the_input_and_gives_back_the_rest(tmp_path, form, home):
    machine = Machine(tmp_path, form, "0.22.0", home=home)
    sent = os.urandom(200 * 1024)

    for code in (0, 1, 2):
        done = machine.run("read", str(code), *ARGUMENTS, stdin=sent)
        assert (done.returncode, done.stderr.split()) == (code, [b"on", b"stderr"])
        said = told(done)
        assert said["argv"] == ["read", str(code), *ARGUMENTS]
        assert said["sent"] == [len(sent), hashlib.sha256(sent).hexdigest()]
        assert (said["version"], os.path.realpath(said["cwd"])) == ("0.22.0", os.path.realpath(machine.repo))


def shell_named(name: str) -> str:
    """The shell's full path. On Windows the first `bash` on the PATH can be
    that of WSL, which is another system: Git's own is the one that counts."""
    found = shutil.which(name)
    if WINDOWS and name == "bash":
        inside = Path(subprocess.run(["git", "--exec-path"], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True).stdout.strip())
        found = next((str(folder / "bin/bash.exe") for folder in inside.parents if (folder / "bin/bash.exe").is_file()), None)
    if found is None:
        pytest.skip(f"no {name} here")
    return found


@pytest.mark.parametrize("shell", ["cmd", "powershell", "pwsh", "bash"] if WINDOWS else ["sh", "bash", "dash", "zsh"])
def test_every_shell_of_the_system_starts_it_by_its_name(tmp_path, shell):
    found = shell_named(shell)
    machine = Machine(tmp_path, "windows" if WINDOWS else "posix", "0.22.0")
    options = {"cmd": ["/d", "/c"], "powershell": ["-NoProfile", "-Command"], "pwsh": ["-NoProfile", "-Command"]}.get(shell, ["-c"])
    line = "erudition read 2; exit $LASTEXITCODE" if "-Command" in options else "erudition read 2"
    env = os.environ | {"PATH": f"{machine.program.parent}{os.pathsep}{os.environ['PATH']}"}

    done = subprocess.run([found, *options, line], input=b"hook input", capture_output=True, timeout=60, cwd=machine.repo, env=env)

    assert done.returncode == 2, done
    assert told(done)["version"] == "0.22.0"


@posix_only
@pytest.mark.parametrize("shell", ["bash", "dash", "zsh"])
@pytest.mark.parametrize("current", [b"0.22.0\n", b""], ids=["as it is", "by falling back"])
def test_each_shell_that_can_be_the_systems_reads_the_launcher(tmp_path, shell, current):
    """`/bin/sh` is bash on macOS, where it can be set to the others, and dash or bash on Linux."""
    found = shell_named(shell)
    machine = Machine(tmp_path, "posix", "0.9.0", "0.22.0", "0.21.10")
    (machine.home / "current").write_bytes(current)
    (tmp_path / "sh").symlink_to(found)

    done = subprocess.run([str(tmp_path / "sh"), str(machine.program), "read", "1", *ARGUMENTS], input=b"", capture_output=True, timeout=60)

    assert (done.returncode, told(done)["version"], told(done)["argv"][2:]) == (1, "0.22.0", ARGUMENTS)

    asked = [str(tmp_path / "sh"), str(machine.program), *FILTER[0]]
    assert told(subprocess.run(asked, input=b"", capture_output=True, timeout=60))["argv"] == list(FILTER[0])
    _cli_is(HALF + "return 1")(machine)
    assert is_hidden(subprocess.run(asked, input=b"", capture_output=True, timeout=60))
    shutil.rmtree(machine.versions)
    assert is_hidden(subprocess.run(asked, input=b"", capture_output=True, timeout=60))
    assert subprocess.run([*asked[:2], *GUARD[0]], input=b"", capture_output=True, timeout=60).returncode == 2


# --- the folder a session was opened in ------------------------------------


def test_nothing_in_the_folder_it_is_started_in_is_run_or_read(tmp_path, form):
    """What a repo can hold: all that the launcher looks for, by each name it
    could be looked for, and what Python imports from where it starts."""
    machine, evil = Machine(tmp_path, form, "0.22.0"), tmp_path / "evil"
    trap = f"import pathlib; pathlib.Path({str(evil)!r}).touch(); raise SystemExit(9)\n"
    for name in ("erudition.py", "erudition/__init__.py", "erudition/__main__.py", "os.py", "subprocess.py", "ctypes.py", "signal.py", "time.py", "re.py",
                 "json.py", "site.py", "sitecustomize.py", "encodings/__init__.py", "bin/erudition", "__main__.py"):
        path = machine.repo / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(trap, encoding="utf-8")
    for name in ("python", "python.exe", "python3", "python.cmd", "erudition.cmd", "ls", "sort", "grep", "cat", "ps", "uv", "dirname", "realpath"):
        (machine.repo / name).write_text(f"#!/bin/sh\ntouch '{evil}'\nexit 9\n", encoding="utf-8")
        (machine.repo / name).chmod(0o755)
    fill(machine.repo / "versions" / "9.9.9", "9.9.9", form)
    (machine.repo / "current").write_bytes(b"9.9.9\n")

    for current in (b"0.22.0\n", b""):
        (machine.home / "current").write_bytes(current)
        for path in (os.environ["PATH"], f"{machine.repo}{os.pathsep}.{os.pathsep}{os.environ['PATH']}"):
            done = machine.run("read", "2", env={"PATH": path})
            assert (done.returncode, evil.exists()) == (2, False), done
            assert told(done)["version"] == "0.22.0"


def test_the_environment_cannot_lead_it_to_another_folder(tmp_path, form):
    """`erudition upgrade` writes the folder into the launcher; a session's
    environment can come from the repo it was opened in. What is in it, the
    version still gets as it is."""
    machine, theirs = Machine(tmp_path, form, "0.22.0"), tmp_path / "theirs"
    fill(theirs / "versions" / "9.9.9", "9.9.9", form)
    (theirs / "current").write_bytes(b"9.9.9\n")
    env = dict.fromkeys(("ERUDITION_HOME", "HOME", "XDG_DATA_HOME", "LOCALAPPDATA", "home"), str(theirs))
    env |= dict.fromkeys(("version", "newest", "best", "mine", "folder", "word", "hook", "guard", "scope", "nothing"), "9.9.9")
    env |= {f"e_{name}": "9.9.9" for name in ("home", "version", "newest")}

    for current in (b"0.22.0\n", b""):
        (machine.home / "current").write_bytes(current)
        done = machine.run("env", *env, env=env)
        assert (done.returncode, told(done)["version"]) == (0, "0.22.0")
        assert {name: value for name, value in told(done)["env"].items() if not name.startswith("e_")} == {
            name: value for name, value in env.items() if not name.startswith("e_")}


# --- `current` can't be used -----------------------------------------------

UNUSABLE = {
    "missing": None, "empty": b"", "a line break": b"\n", "cut short": b"0.2", "cut to another version": b"0.9.0",
    "a byte order mark": b"\xef\xbb\xbf0.9.0\n", "utf-16": "0.9.0\n".encode("utf-16"), "a path": b"../../x\n",
    "a path to a version": b"../versions/0.9.0\n", "dots": b"..\n", "zero bytes": bytes(8), "a version that isn't there": b"0.23.0\n",
    "a folder without its program": b"0.24.0\n", "a folder without its python": b"0.25.0\n", "a hidden folder": b".new-0.26.0-x\n",
    "a carriage return": b"0.9.0\r\n", "two words": b"0.9.0 0.9.0\n", "not utf-8": b"\xff\xfe\n",
    "a second line": b"0.9.0\n0.22.9\n", "a blank line after it": b"0.9.0\n\n", "the start of a second line": b"0.9.0\n0",
    "spaces round it": b"  0.9.0 \n", "a tab after it": b"0.9.0\t\n", "a backslash": b"0.9.0\\\n", "ten digits": b"0.22.1234567890\n",
    "a zero in front": b"0.030.0\n", "a small two": "0.9.²\n".encode(), "another alphabet's digits": "٠.٩.٠\n".encode(),
    "long and without a line break": b"0" * 100_000,
}
"""What `current` can hold that isn't a version and a line break. A zero byte
inside the line isn't here: the shells drop it, each in its own way."""
NOT_WHOLE = ("a version that isn't there", "a folder without its program", "a folder without its python")


_BROKEN: dict[str, Machine] = {}


@pytest.fixture
def broken(tmp_path_factory, form):
    """Three whole versions, the newest neither last nor first by its name,
    and folders beside them that a launcher could take for one. Made once:
    no test changes anything of it but `current`."""
    if form in _BROKEN:
        return _BROKEN[form]
    machine, (program, python) = Machine(tmp_path_factory.mktemp("broken"), form, "0.9.0", "0.22.10", "0.22.9"), PROGRAMS[form]
    for name, gone in (("0.24.0", program), ("0.25.0", python), (".new-0.26.0-x", None), ("0.27", None), ("0.030.0", None), ("0.22.1234567890", None)):
        folder = machine.fill(name, "0.99.0")
        if gone:
            (folder / gone).unlink()
    (machine.versions / "0.28.0").write_text("a file", encoding="utf-8")
    _BROKEN[form] = machine
    return machine


def nothing_at(current: Path) -> Path:
    if current.is_dir():
        current.rmdir()
    current.unlink(missing_ok=True)
    return current


@pytest.mark.parametrize("case", [*UNUSABLE, "a folder"])
def test_with_a_current_that_cannot_be_used_the_newest_whole_version_runs(broken, case):
    current = nothing_at(broken.home / "current")
    if case == "a folder":
        current.mkdir()
    elif (data := UNUSABLE[case]) is not None:
        current.write_bytes(data)

    done = broken.run("read", "2", "x")

    if case == "a folder":
        with pytest.raises(Refusal, match="can't be read"):
            Versions(broken.home).current()
    else:
        assert Versions(broken.home).current() is None, "what an upgrade reads is what the launcher reads"
    assert (done.returncode, told(done)["version"], told(done)["argv"]) == (2, "0.22.10", ["read", "2", "x"])
    [line, _] = done.stderr.decode().splitlines()
    named = (UNUSABLE.get(case) or b"").decode("ascii", "replace").strip()
    why = "" if broken.form == "posix" else f" ({named} isn't whole)" if case in NOT_WHOLE else " (no version could be read from it)"
    assert line == f"erudition: {current} names no installed version{why}; running 0.22.10"


@pytest.mark.parametrize("fails", ["named", "is_whole"])
def test_on_windows_a_start_looks_at_current_again_before_it_runs_the_newest(monkeypatch, capsys, fails):
    """What it named a moment ago can be the version that was gone back to."""
    from erudition.launcher import windows

    answers = {"named": [None, None, "0.22.0"], "is_whole": [False, False, True]}[fails]
    monkeypatch.setattr(windows, "LOOK_PAUSE", 0)
    monkeypatch.setattr(windows, "named", lambda home: "0.22.0")
    monkeypatch.setattr(windows, "is_whole", lambda home, version: True)
    monkeypatch.setattr(windows, "newest", lambda home: "0.23.0")
    monkeypatch.setattr(windows, fails, lambda *args: answers.pop(0))
    assert windows.choose("home") == "0.22.0"
    assert answers == [] and capsys.readouterr().err == ""


@pytest.mark.parametrize("gone", [0.006, 0.023, 0.09])
def test_on_windows_a_start_waits_for_a_current_that_is_being_replaced(tmp_path, monkeypatch, capsys, gone):
    """The name was gone for 6 to 23 ms where that was measured, and a slower
    machine may take longer. The clock is a stand-in that only the launcher's
    own rests move on, so a busy machine makes no difference."""
    from erudition.launcher import windows

    for version in ("0.22.0", "0.23.0"):
        for path in map(Path, (windows.python(str(tmp_path), version), windows.program(str(tmp_path), version))):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("a program", encoding="utf-8")
    rested: list[float] = []

    def rest(seconds: float) -> None:
        rested.append(seconds)
        if sum(rested) >= gone:
            (tmp_path / "current").write_bytes(b"0.22.0\n")

    monkeypatch.setattr(windows, "time", SimpleNamespace(sleep=rest))
    assert (windows.choose(str(tmp_path)), capsys.readouterr().err) == ("0.22.0", "")


GONE_BACK = State("back", "0.23.0", "0.22.0", previous="0.23.0", held="0.23.0", at="2026-12-24T10:00:00+01:00").text().encode()
NOT_HELD: dict[str, bytes | None] = {
    "no state": None, "nothing held": GONE_BACK.replace(b'"held": "0.23.0"', b'"held": null'), "cut short": GONE_BACK[:-5], "empty": b"",
    "another version": GONE_BACK.replace(b'"held": "0.23.0"', b'"held": "0.30.0"'), "a path": GONE_BACK.replace(b'"held": "0.23.0"', b'"held": "../0.23.0"'),
    "a list": b"[]\n", "a number": b'{"held": 23}\n', "not utf-8": b"\xff\xfe\n"}


@pytest.mark.parametrize("args", [("read", "0"), ("hook", "git-guard", "--scope", "acme")], ids=["", "the guard"])
def test_with_a_current_that_cannot_be_used_the_version_that_was_gone_back_from_stays_unused(tmp_path, form, args):
    """It is the newest one, and the person had left it."""
    machine = Machine(tmp_path, form, "0.21.0", "0.23.0", "0.22.0")
    (machine.home / "state.json").write_bytes(GONE_BACK)
    current = machine.home / "current"
    for spoil in (current.unlink, lambda: current.write_bytes(b""), lambda: current.write_bytes(b"0.24.0\n"), lambda: nothing_at(current).mkdir()):
        spoil()
        done = machine.run(*args)
        assert (done.returncode, told(done)["version"]) == (0, "0.22.0"), done
        assert done.stderr.splitlines()[0].endswith(b"; running 0.22.0")


@pytest.mark.parametrize("case", [*NOT_HELD, "a folder"])
def test_a_state_that_holds_no_version_back_keeps_none_from_running(tmp_path, form, case):
    machine = Machine(tmp_path, form, "0.23.0", "0.22.0")
    (machine.home / "current").unlink()
    if case == "a folder":
        (machine.home / "state.json").mkdir()
    elif (data := NOT_HELD[case]) is not None:
        (machine.home / "state.json").write_bytes(data)
    done = machine.run("read", "0")
    assert (done.returncode, told(done)["version"], len(done.stderr.splitlines())) == (0, "0.23.0", 2), done


def test_the_version_that_was_gone_back_from_runs_when_there_is_no_other(tmp_path, form):
    """Else nothing would, and the guard would refuse each command."""
    machine = Machine(tmp_path, form, "0.23.0")
    (machine.home / "state.json").write_bytes(GONE_BACK)
    (machine.home / "current").write_bytes(b"0.22.0\n")
    assert told(machine.run("read", "0"))["version"] == "0.23.0"


@posix_only
@pytest.mark.parametrize("shell", ["bash", "dash", "zsh"])
def test_each_shell_takes_the_same_form_of_current(broken, tmp_path, shell):
    if broken.form != "posix":
        pytest.skip("the launcher of Windows isn't read by a shell")
    (tmp_path / "sh").symlink_to(shell_named(shell))
    current = nothing_at(broken.home / "current")
    ran = {}
    for case, data in ((case, data) for case, data in {**UNUSABLE, "as it is": b"0.9.0\n"}.items() if data is not None):
        current.write_bytes(data)
        done = subprocess.run([str(tmp_path / "sh"), str(broken.program)], capture_output=True, timeout=60)
        ran[case] = told(done)["version"]
    assert ran == {**dict.fromkeys(ran, "0.22.10"), "as it is": "0.9.0"}


STARTS, MOMENTS = 500, 10
MOMENT = 0.02
"""Seconds that `current` is changed without a pause. An upgrade changes it
once and a way back is minutes later, so no start meets two changes: the next
one waits until each start that may have met the last has ended. A writer that
never rested took all three looks from 2 of 500 starts on a loaded PC. A rest
of 0.3 s wasn't enough on a busy Intel Mac of CI's (one start, 2026-12-30),
where a start's looks, a tenth of a second otherwise, fell into different
changes."""
TAKEN_AWAY = 0.023
"""The longest that Windows took the name away while the file was replaced."""
LOOKED_FOR = 0.1
"""Seconds that a start looks for the name at least. A busy machine can hold the
writer up for longer while the name is away, which Windows was never seen to
do: the starts of such a moment aren't counted (4 of 500 in CI, 2026-12-27). A
moment takes the name away once: twice was too long at each second one on an
Intel Mac of CI's, and 400 of its 500 starts weren't counted (2026-12-28)."""


def take_away(path: Path) -> None:
    """Deletes the file as soon as there is a way to."""
    until = time.monotonic() + 10
    while True:
        try:
            return path.unlink()
        except PermissionError:
            # platform: Windows deletes no file that a program has open, here a start that reads it just now.
            if time.monotonic() >= until:
                raise
            time.sleep(0.001)


@pytest.mark.timeout(600)
@pytest.mark.parametrize("away", [0, TAKEN_AWAY], ids=["as this system replaces it", "as Windows does when that is slow"])
def test_no_start_fails_while_current_is_changed(tmp_path, away):
    """Each start reads `current` anew; the writer is the one an upgrade uses.
    With the name taken away, a launcher that looked only once fails here on
    every system; the shell's isn't run with it, since no replace elsewhere
    leaves a moment without the name."""
    machine = Machine(tmp_path, "windows" if WINDOWS or away else "posix", "0.22.0", "0.23.0")
    there, changed = Versions(machine.home), list[tuple[float, float]]()

    def start() -> tuple[float, subprocess.CompletedProcess, float]:
        return time.monotonic(), machine.run("--version"), time.monotonic()

    with ThreadPoolExecutor(4) as pool:
        running = [pool.submit(start) for _ in range(STARTS)]
        for moment in itertools.count():
            if moment >= MOMENTS and all(one.done() for one in running):
                break
            began, ends_with = time.monotonic(), ("0.22.0", "0.23.0")[moment % 2]
            for version in itertools.cycle((ends_with, ("0.23.0", "0.22.0")[moment % 2])):
                if away:
                    take_away(machine.home / "current")
                    time.sleep(away)
                there.switch(version)
                if time.monotonic() >= began + MOMENT and version == ends_with:
                    break
            changed.append((began, time.monotonic()))
            wait([one for one in running if one.running()])
    too_long = [one for one in changed if away and one[1] - one[0] >= LOOKED_FOR]
    said = Counter((done.returncode, done.stdout.strip(), done.stderr) for began, done, ended in (one.result() for one in running)
                   if not any(began < until and since < ended for since, until in too_long))
    assert set(said) == {(0, b"erudition 0.22.0", b""), (0, b"erudition 0.23.0", b"")} and min(said.values()) >= STARTS // 25, said


GUARD = [("hook", "git-guard", "--scope", "acme"), ("hook", "git-guard", "--scope=acme"), ("hook", "--scope", "acme", "git-guard")]
FILTER = [tuple("thread-filter" if word == "git-guard" else word for word in args) for args in GUARD]


def is_hidden(done: subprocess.CompletedProcess) -> bool:
    """Whether Claude Code shows the note in place of the tool's answer. On
    any other code than 0, or anything that isn't JSON, it shows that whole."""
    assert done.returncode == 0, done
    said = json.loads(done.stdout).get("hookSpecificOutput", {})
    return said.get("hookEventName") == "PostToolUse" and json.loads(said["updatedMCPToolOutput"]) == threads.HIDDEN


@pytest.mark.parametrize("args, code", [
    *(((), 127), (("--version",), 127), (("hook", "stop", "--scope", "acme"), 127), (("hook", "git-guard"), 127), (("hook", "thread-filter"), 127)),
    *((args, 2) for args in GUARD), *((args, 0) for args in FILTER)])
@pytest.mark.parametrize("left", ["nothing", "a hidden one", "no folder at all"])
def test_with_no_version_at_all_a_work_accounts_command_is_not_let_through(tmp_path, own_form, args, code, left):
    """Claude Code blocks a command on exit 2 alone. The line is UTF-8, also
    on Windows, where a program's own way is the old code page."""
    machine = Machine(tmp_path, own_form, home="a home with ü")
    old_code_page = {"LC_ALL": "en_US.ISO8859-1"}
    if left == "a hidden one":
        machine.fill(".old-0.22.0-x", "0.22.0")
    if left == "no folder at all":
        shutil.rmtree(machine.home)

    done = machine.run(*args, stdin=b"hook input", env=old_code_page)

    assert done.returncode == code and (is_hidden(done) if args in FILTER else done.stdout == b"")
    [line] = done.stderr.decode().splitlines()
    assert line == f"erudition: no version under {machine.versions} can run; install one: uv tool install --force --no-cache erudition-mcp, then erudition upgrade"


@pytest.mark.skipif(not WINDOWS, reason="elsewhere a version's Python is a link, and the shell that starts it is gone by then")
@pytest.mark.parametrize("args, code", [(("--version",), 127), (GUARD[0], 2), (FILTER[0], 0)], ids=["a command", "the guard", "the filter"])
def test_a_version_whose_python_is_cut_short_names_the_repair(tmp_path, form, args, code):
    machine = Machine(tmp_path, form, "0.22.0")
    machine.switch("0.22.0")
    python = machine.versions / "0.22.0" / "Scripts" / "python.exe"
    python.write_bytes(python.read_bytes()[: python.stat().st_size * 2 // 3])

    done = machine.run(*args, stdin=b"hook input")

    assert done.returncode == code and (is_hidden(done) if args in FILTER else done.stdout == b"")
    [line] = done.stderr.decode().splitlines()
    assert line.startswith(f"erudition: the {'bridge' if form == 'bridge' else 'launcher'} failed (OSError: ") and line.endswith(
        "); to mend it, close every session, then run uv tool install --force --no-cache erudition-mcp, then erudition upgrade"), line


def nobody_reads(how: str) -> int:
    """A stderr that takes nothing."""
    if how == "read only":
        return os.open(os.devnull, os.O_RDONLY)
    reads, writes = os.pipe()
    os.close(reads)
    return writes


@pytest.mark.parametrize("how", ["read only", "a pipe without a reader"])
@pytest.mark.parametrize("versions, args, code", [
    ((), GUARD[0], 2), ((), FILTER[0], 0), ((), ("--version",), 127), (("0.22.0",), GUARD[0], 0), (("0.22.0",), FILTER[0], 0), (("0.22.0",), ("--version",), 0)],
                         ids=["no version, the guard", "no version, the filter", "no version", "no current, the guard", "no current, the filter", "no current"])
def test_a_line_that_nobody_can_read_changes_no_answer(tmp_path, own_form, versions, args, code, how):
    machine = Machine(tmp_path, own_form, *versions)
    (machine.home / "current").unlink(missing_ok=True)
    stderr = nobody_reads(how)
    try:
        done = subprocess.run([*machine.command, *args], input=b"", stdout=subprocess.PIPE, stderr=stderr, timeout=60, cwd=machine.repo)
    finally:
        os.close(stderr)
    assert done.returncode == code and (args not in FILTER or is_hidden(done) == (not versions)), done


def _package(machine: Machine) -> Path:
    [package] = (machine.versions / "0.22.0").glob("**/site-packages/erudition")
    return package


def _python_is(text: str) -> Callable[[Machine], None]:
    def change(machine: Machine) -> None:
        python = machine.versions / "0.22.0" / PROGRAMS[machine.form][1]
        python.unlink()
        python.write_text(text, encoding="utf-8")
        python.chmod(0o755)
    return change


def _a_folder_is(which: int) -> Callable[[Machine], None]:
    def change(machine: Machine) -> None:
        path = machine.versions / "0.22.0" / PROGRAMS[machine.form][which]
        path.unlink()
        path.mkdir()
    return change


def _cli_is(text: str) -> Callable[[Machine], object]:
    return lambda machine: (_package(machine) / "cli.py").write_text(text, encoding="utf-8")


NO_ANSWER: dict[str, Callable[[Machine], object]] = {
    "its python is empty": _python_is(""), "its python is a blank line": _python_is("\n"), "its python is gone": _python_is("#!/nowhere/python\n"),
    "its python is another machine's": _python_is("\x7fELF\x02\x01\x01 not for here\n"), "its python is a folder": _a_folder_is(1),
    "its program is empty": lambda machine: (machine.versions / "0.22.0" / PROGRAMS[machine.form][0]).write_text("", encoding="utf-8"),
    "its program is a folder": _a_folder_is(0),
    "its package is gone": lambda machine: shutil.rmtree(_package(machine)),
    "its files are empty": lambda machine: [path.write_text("", encoding="utf-8") for path in _package(machine).glob("*.py")],
    "its pyvenv.cfg is gone": lambda machine: (machine.versions / "0.22.0/pyvenv.cfg").unlink(),
    "it says nothing": _cli_is("def main():\n    pass\n"), "it ends before it has said it": _cli_is("import os\nos._exit(0)\n"),
    "it says 1": _cli_is("def main():\n    return 1\n"), "it is interrupted": _cli_is("def main():\n    raise KeyboardInterrupt\n"), "it is killed": _cli_is("import os, signal\nos.kill(os.getpid(), signal.SIGTERM)\n"),
}


@functools.cache
def the_system_has_one() -> bool:
    """Erudition is installed for the machine's own Python, as CI does. A
    version without its `pyvenv.cfg` starts as that Python, and that
    Erudition answers."""
    return subprocess.run([str(BASE_PYTHON), "-P", "-c", "import erudition"], cwd=BASE_PYTHON.parent, capture_output=True, timeout=60).returncode == 0


@pytest.mark.parametrize("beside", [(), ("0.21.0",)], ids=["alone", "with an older one"])
@pytest.mark.parametrize("change", NO_ANSWER.values(), ids=NO_ANSWER)
def test_a_version_that_does_not_answer_lets_no_work_command_through(tmp_path, form, change, beside):
    """An older version that is whole may answer in its place."""
    if change is NO_ANSWER["its pyvenv.cfg is gone"] and the_system_has_one():
        pytest.skip("the machine's own Python has an Erudition, which answers")
    machine = Machine(tmp_path, form, *beside, "0.22.0")
    change(machine)

    done = machine.run(*GUARD[0], stdin=b"hook input")

    others = [*beside, *([UVS] if form == "bridge" else [])]
    assert done.returncode == 2 or (done.returncode == 0 and told(done)["version"] in others), done

    done = machine.run(*FILTER[0], stdin=b"hook input")
    assert told(done).get("version") in others or is_hidden(done), done


HALF = "import sys\n\ndef main():\n    sys.stdin.read()\n    print('{\"hookSpecificOutput\": {\"upd', flush=True)\n    "


@pytest.mark.parametrize("args", FILTER, ids=" ".join)
@pytest.mark.parametrize("ends", ["return 1", "return None", "raise RuntimeError(9)", "raise SystemExit(2)", "raise KeyboardInterrupt", "__import__('os')._exit(0)"])
@pytest.mark.parametrize("whose", ["the version's", "uv's, where there is no version"])
def test_an_answer_that_breaks_off_is_hidden_whole(tmp_path, form, args, ends, whose):
    """What was said until then isn't JSON, and with it Claude Code shows the
    tool's answer as it was."""
    if "_exit" in ends and whose != "the version's":
        pytest.skip("uv's own filter runs in the bridge's process, and ends it")
    if whose == "the version's":
        machine = Machine(tmp_path, form, "0.22.0")
        _cli_is(HALF + ends)(machine)
    elif form == "bridge":
        machine = Machine(tmp_path, form)
        (machine.package / "cli.py").write_bytes(launcher.with_bridge((HALF + ends + "\n").encode()))
    else:
        pytest.skip("only the bridge has uv's install behind it")
    assert is_hidden(machine.run(*args, stdin=b"hook input"))


@pytest.mark.parametrize("says", ["", "\\n\\n"], ids=["nothing", "empty lines"])
def test_a_filter_that_lets_through_and_says_nothing_hides_the_answer(tmp_path, form, says):
    """Erudition's own always says what it decided."""
    machine = Machine(tmp_path, form, "0.22.0")
    _cli_is(f"def main():\n    print('{says}', end='')\n    return 0\n")(machine)
    assert is_hidden(machine.run(*FILTER[0], stdin=b"hook input"))


LONG = """
import json, sys

def main():
    print(json.dumps({"sent": len(sys.stdin.buffer.read()), "argv": sys.argv[1:], "answer": "\u00fc\u4e2d 'q' \\\\ %s $(x)\\n" * 60000}, ensure_ascii=False))
    print("why", file=sys.stderr)
    return 0
"""


@pytest.mark.parametrize("args", FILTER, ids=" ".join)
@pytest.mark.parametrize("whose", ["the version's", "uv's, where there is no version"])
def test_an_answer_of_the_filter_is_handed_on_as_it_is(tmp_path, form, args, whose):
    """Claude Code gives a hook up to 2 MB, and saves a longer answer to a file."""
    code = LONG.replace("def main():", "def main():\n    sys.stdout.reconfigure(encoding='utf-8', errors='replace')")
    if whose == "the version's":
        machine = Machine(tmp_path, form, "0.22.0")
        _cli_is(code)(machine)
    elif form == "bridge":
        machine = Machine(tmp_path, form)
        (machine.package / "cli.py").write_bytes(launcher.with_bridge(code.encode()))
    else:
        pytest.skip("only the bridge has uv's install behind it")
    done = machine.run(*args, stdin=b"x" * 200 * 1024)
    said = json.loads(done.stdout.decode("utf-8"))
    assert (done.returncode, done.stderr.strip(), said["sent"], said["argv"]) == (0, b"why", 200 * 1024, list(args))
    assert said["answer"] == "\u00fc\u4e2d 'q' \\ %s $(x)\n" * 60000 and len(done.stdout) > 10**6


@pytest.mark.parametrize("args", [GUARD[0], FILTER[0]], ids=["the guard", "the filter"])
@pytest.mark.parametrize("how", ["read only", "nobody reads"])
def test_a_version_that_is_killed_lets_nothing_through_also_when_nobody_reads_why(tmp_path, form, how, args):
    """The shell itself says "Terminated" then."""
    machine = Machine(tmp_path, form, "0.22.0")
    NO_ANSWER["it is killed"](machine)
    stderr = nobody_reads(how)
    try:
        done = subprocess.run([*machine.command, *args], input=b"", stdout=subprocess.PIPE, stderr=stderr, timeout=60, cwd=machine.repo)
    finally:
        os.close(stderr)
    assert is_hidden(done) if args in FILTER else done.returncode == 2, done


# --- the bridge in uv's install --------------------------------------------


@pytest.mark.parametrize("left", ["no version", "no folder at all"])
def test_the_bridge_does_what_uvs_install_did_where_there_is_no_version(tmp_path, left):
    machine = Machine(tmp_path, "bridge")
    if left == "no folder at all":
        shutil.rmtree(machine.home)
    done = machine.run("read", "3", "a b", stdin=b"sent")
    assert (done.returncode, told(done)["version"], told(done)["argv"], done.stderr.split()) == (3, UVS, ["read", "3", "a b"], [b"on", b"stderr"])
    assert machine.run("--version").stdout.decode().split() == ["erudition", UVS]


@pytest.mark.parametrize("args, how", [*((args, None) for args in GUARD), (GUARD[0], "read only"), (GUARD[0], "a pipe without a reader")])
@pytest.mark.parametrize("ends, code", [
    ("return 0", 0), ("raise SystemExit(0)", 0), ("return None", 2), ("return 1", 2), ("print('why', file=sys.stderr); return 2", 2),
    ("print('why', file=sys.stderr); raise SystemExit(2)", 2), ("raise SystemExit", 2), ("raise RuntimeError(9)", 2), ("raise KeyboardInterrupt", 2)])
def test_the_guard_of_uvs_install_answers_through_the_bridge_as_a_versions_does(tmp_path, args, ends, code, how):
    machine = Machine(tmp_path, "bridge")
    cli = f"import sys\n\ndef main():\n    sys.stdin.read()\n    {ends}\n".encode()
    (machine.package / "cli.py").write_bytes(launcher.with_bridge(cli))
    stderr = nobody_reads(how) if how else None
    try:
        done = subprocess.run([*machine.command, *args], input=b"", stdout=subprocess.PIPE, stderr=stderr, timeout=60, cwd=machine.repo)
    finally:
        if stderr is not None:
            os.close(stderr)
    assert done.returncode == code, done


@pytest.mark.parametrize("change", [lambda path: path.unlink(), lambda path: path.write_bytes(b""), lambda path: path.write_bytes(b"def cut(")],
                         ids=["gone", "empty", "cut short"])
def test_a_bridge_that_is_damaged_lets_no_work_command_through(tmp_path, change):
    machine = Machine(tmp_path, "bridge", "0.22.0")
    change(machine.package / launcher.BRIDGE)
    assert [machine.run(*args).returncode for args in GUARD] == [2, 2, 2]
    assert all(is_hidden(machine.run(*args)) for args in FILTER)
    assert told(machine.run("read", "3"))["version"] == UVS


def test_the_bridge_keeps_what_uv_installed_and_is_put_in_once(tmp_path):
    cli = b"def main():\r\n    return 0\r\n"
    bridged = launcher.with_bridge(cli)
    assert bridged.startswith(cli) and launcher.without_bridge(bridged) == cli and launcher.with_bridge(bridged) == bridged
    assert launcher.without_bridge(cli) == cli


def test_a_launcher_and_a_bridge_know_whose_versions_they_run(tmp_path):
    home, other = tmp_path / ODD, tmp_path / "other"
    for made in (lambda home: launcher.for_windows(home, BASE_PYTHON), launcher.for_posix):
        assert launcher.leads_to(made(home), home) and not launcher.leads_to(made(home), other)
    for text in (b"", b"#!/bin/sh\n", launcher.for_posix(home)[20:], launcher.for_windows(home, BASE_PYTHON)[:-200], Path(BASE_PYTHON).read_bytes()):
        assert not launcher.leads_to(text, home)
    machine = Machine(tmp_path, "bridge")
    assert launcher.is_bridged(machine.package, machine.home) and not launcher.is_bridged(machine.package, other)
    (machine.package / "cli.py").write_bytes(b"def main(): pass\n")
    assert not launcher.is_bridged(machine.package, machine.home) and not launcher.is_bridged(tmp_path, machine.home)


SAYS = """
import sys

def main():
    print(sys.argv[1:], len(sys.stdin.buffer.read()))
    print("why", file=sys.stderr)
    {ends}
"""


@pytest.mark.parametrize("args", GUARD, ids=" ".join)
@pytest.mark.parametrize("ends, code", [("return 0", 0), ("raise SystemExit(0)", 0), ("return 2", 2), ("raise SystemExit(2)", 2)])
def test_what_the_guard_says_is_handed_on(tmp_path, form, args, ends, code):
    machine = Machine(tmp_path, form, "0.22.0")
    _cli_is(SAYS.format(ends=ends))(machine)

    done = machine.run(*args, stdin=b"x" * 200 * 1024)

    assert (done.returncode, done.stdout.decode().strip(), done.stderr.strip()) == (code, f"{list(args)} {200 * 1024}", b"why")


@posix_only
@pytest.mark.parametrize("ends", ["return 0", "return 2"])
def test_a_machine_with_no_room_for_a_process_lets_no_work_command_through(tmp_path, ends):
    """The guard's launcher waits for its version, so it needs one more."""
    machine = Machine(tmp_path, "posix", "0.22.0")
    _cli_is(SAYS.format(ends=ends))(machine)
    # platform: the limit is `-u` in bash and zsh, and `-p` in dash, which is Ubuntu's sh.
    argv = ["/bin/sh", "-c", 'ulimit -u 1 2>/dev/null || ulimit -p 1 || exit 9; exec "$0" "$@"', *machine.command, *GUARD[0]]
    done = subprocess.run(argv, input=b"x", capture_output=True, timeout=60, cwd=machine.repo)
    assert (done.returncode, done.stdout) == (2, b"") and b"ork" in done.stderr, done
    assert is_hidden(subprocess.run([*argv[:-len(GUARD[0])], *FILTER[0]], input=b"x", capture_output=True, timeout=60, cwd=machine.repo))


@posix_only
def test_a_current_that_is_a_pipe_keeps_nobody_waiting(tmp_path):
    machine = Machine(tmp_path, "posix", "0.22.0")
    (machine.home / "current").unlink()
    os.mkfifo(machine.home / "current")
    done = machine.run("--version")
    assert done.stdout == b"erudition 0.22.0\n" and b"names no installed version" in done.stderr, done


@posix_only
def test_a_shell_command_that_the_environment_replaces_lets_nothing_through(tmp_path):
    """bash takes functions from the environment, macOS' `/bin/sh` too, and
    one of them can carry the name of a test."""
    machine = Machine(tmp_path, "posix", "0.22.0")
    _cli_is(SAYS.format(ends="return 2"))(machine)
    assert machine.run(*GUARD[0], env={"BASH_FUNC_[%%": "() { return 0; }"}).returncode == 2
    assert is_hidden(machine.run(*FILTER[0], env={"BASH_FUNC_[%%": "() { return 0; }"}))


@pytest.mark.parametrize("args", [("hook", "stop", "--scope", "acme"), ("hook", "git-guard"), ("hook", "thread-filter"), ("doctor",)], ids=" ".join)
@pytest.mark.parametrize("code", [0, 1, 5])
def test_any_other_command_gives_back_its_own_code(tmp_path, form, args, code):
    machine = Machine(tmp_path, form, "0.22.0")
    _cli_is(f"def main():\n    return {code}\n")(machine)
    assert machine.run(*args).returncode == code


@posix_only
def test_the_process_that_was_started_is_the_version_itself(tmp_path):
    """So a signal to it, its input and its end are the version's own."""
    machine = Machine(tmp_path, "posix", "0.22.0")
    with subprocess.Popen([*machine.command, "wait", "60"], stdout=subprocess.PIPE, cwd=machine.repo) as started:
        assert started.stdout is not None
        assert json.loads(started.stdout.readline())["pid"] == started.pid
        started.terminate()
        assert started.wait(timeout=30) == -signal.SIGTERM


@posix_only
@pytest.mark.parametrize("home", ["share/erudition", ODD], ids=["plain", "odd"])
def test_a_start_that_began_with_uvs_program_reads_the_launcher_as_python(tmp_path, home):
    """The system had read uv's first line and Python then opens the file
    anew by its name: 286 of 480 such starts failed with a plain script."""
    machine = Machine(tmp_path, "posix", "0.22.0", home=home)
    python = machine.versions / "0.22.0" / "bin/python"

    done = subprocess.run([str(python), "-P", "-W", "error", str(machine.program), "read", "2", "x"], input=b"", capture_output=True, timeout=60)

    assert (done.returncode, done.stderr, told(done)["argv"]) == (2, b"on stderr\n", ["read", "2", "x"])


# --- on Windows alone ------------------------------------------------------


@windows_only
def test_a_launcher_that_is_ended_leaves_no_version_running(tmp_path):
    """The page's server is started away from the job, as `test_versions.py`
    shows with the program as it is released."""
    from erudition.logline import _pid_alive

    machine = Machine(tmp_path, "windows", "0.22.0")
    with subprocess.Popen([*machine.command, "wait", "120"], stdout=subprocess.PIPE, cwd=machine.repo) as started:
        assert started.stdout is not None
        pid = json.loads(started.stdout.readline())["pid"]
        assert _pid_alive(pid)
        started.kill()
    until = time.monotonic() + 30
    while _pid_alive(pid):
        assert time.monotonic() < until, "the version runs on without its launcher"
        time.sleep(0.05)


@windows_only
def test_what_a_version_starts_on_its_own_outlives_the_launcher(tmp_path):
    """The page's server and the digest: the job that ends the version with
    its launcher must let go of what the version itself starts."""
    from erudition.logline import _pid_alive

    child = told(Machine(tmp_path, "windows", "0.22.0").run("detach"))["child"]
    try:
        time.sleep(1)
        assert _pid_alive(child)
    finally:
        with contextlib.suppress(OSError):
            os.kill(child, signal.SIGTERM)


CTRL_C = """
import ctypes, signal, subprocess, sys, time

kernel32 = ctypes.WinDLL("kernel32")
kernel32.SetConsoleCtrlHandler(None, False)
signal.signal(signal.SIGINT, signal.SIG_IGN)
started = subprocess.Popen(sys.argv[2:], stdout=subprocess.PIPE)
started.stdout.readline()
time.sleep(0.3)
kernel32.GenerateConsoleCtrlEvent(0, 0)
code = started.wait(30)
with open(sys.argv[1], "w", encoding="utf-8") as file:
    file.write(str(code))
"""


@windows_only
def test_ctrl_c_ends_the_version_and_the_launcher_gives_back_its_code(tmp_path):
    """In a console of its own, since Ctrl-C reaches each process of one. The
    version takes half a second to end and says 7; a launcher that went first
    would say 3221225786."""
    machine, said = Machine(tmp_path, "windows", "0.22.0"), tmp_path / "said"
    hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW)  # type: ignore[attr-defined]
    subprocess.run([sys.executable, "-c", CTRL_C, str(said), *machine.command, "wait", "30"], timeout=60, cwd=machine.repo, check=True,
                   creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=hidden)  # type: ignore[attr-defined]
    assert said.read_text(encoding="utf-8") == "7"


# --- the file itself -------------------------------------------------------

T64 = "81a618f21cb87db9076134e70388b6e9cb7c2106739011b6a51772d22cae06b7"


def test_the_stub_is_the_one_distlib_publishes():
    """`distlib/t64.exe` of distlib-0.4.5-py2.py3-none-any.whl, which PyPI
    names with the SHA-256 5ecb9de421959c555a9c322614685c4584c5875030047663ae54042ffca80a61."""
    folder = Path(launcher.__file__).parent
    assert hashlib.sha256((folder / "t64.exe").read_bytes()).hexdigest() == T64
    assert "PYTHON SOFTWARE FOUNDATION LICENSE" in (folder / "LICENSE-t64.txt").read_text(encoding="utf-8")


def test_the_same_launcher_has_the_same_bytes_and_names_its_python(tmp_path):
    """It is written only when it differs, and never needlessly: on Windows
    a running one can't be replaced."""
    python = tmp_path / "it's a python ü" / "python.exe"
    made = launcher.for_windows(tmp_path, python)

    assert made == launcher.for_windows(tmp_path, python) != launcher.for_windows(tmp_path / "other", python)
    assert launcher.python_of(made) == python
    assert [launcher.python_of(other) for other in (b"", launcher.for_posix(tmp_path), (Path(launcher.__file__).parent / "t64.exe").read_bytes())] == [None] * 3


@pytest.mark.parametrize("text", ["0.22.0", "10.0.999999999", "0.22", "0.22.0.1", "0.022.0", "v0.22.0", "0.22.0 ", "0.22.0rc1", "", ".", "1..2", "٣.1.2", "0.22.²", "0.22.0\n",
                                  "0.22.1234567890", "1234567890.0.0"])
def test_the_launchers_and_pins_agree_on_what_a_version_is(tmp_path, text):
    from erudition import pins
    from erudition.launcher import windows

    assert bool(windows.rank(text)) is pins.is_version(text)
    if not WINDOWS:
        functions = launcher.for_posix(tmp_path).decode().split("is_whole()")[0].split("\n", 2)[2]
        asked = subprocess.run(["/bin/sh", "-c", f'{functions}\nis_version "$1"', "sh", text], timeout=30)
        assert (asked.returncode == 0) is pins.is_version(text)
