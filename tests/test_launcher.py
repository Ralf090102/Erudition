"""The `erudition` on the PATH where versions have folders of their own (v21/09).

Every hook, every MCP server and every session starts it, in whatever folder
the session was opened in. So the tests start the real file, as a program of
its own, and look at what the version behind it was given and gave back.

The versions are stand-ins: a real virtual environment each, whose `erudition`
is the small package below. The tests in `test_versions.py` that are marked
`wheels` start the program as it is released."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import venv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from erudition import launcher
from erudition.versions import Versions

WINDOWS = sys.platform == "win32"
posix_only = pytest.mark.skipif(WINDOWS, reason="the launcher of macOS and Linux")
windows_only = pytest.mark.skipif(not WINDOWS, reason="needs Windows")
PROGRAMS = {"posix": ("bin/erudition", "bin/python"), "windows": ("Scripts/erudition.exe", "Scripts/python.exe")}
BASE_PYTHON = Path(getattr(sys, "_base_executable", sys.executable))

STAND_IN = '''
import hashlib, json, os, sys, time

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
        time.sleep(float(sys.argv[2]))
        return 0
    tell()
    return 0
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
    its stub would start: all of it but the stub and the job."""

    def __init__(self, tmp: Path, form: str, *versions: str, home: str = "share/erudition") -> None:
        assert "pytest-of" in str(tmp) and "pytest-of" in str(Path.home())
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
        self.program.write_bytes(launcher.for_windows(self.home, BASE_PYTHON) if form == "windows" else launcher.for_posix(self.home))
        self.program.chmod(0o755)

    def fill(self, name: str, version: str) -> Path:
        return fill(self.versions / name, version, self.form)

    def switch(self, version: str) -> None:
        (self.home / "current").write_bytes(f"{version}\n".encode())

    def run(self, *args: str, stdin: bytes = b"", env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([*self.command, *args], input=stdin, capture_output=True, timeout=60, cwd=self.repo, env=os.environ | (env or {}))


def told(done: subprocess.CompletedProcess) -> dict:
    assert done.stdout, done
    return json.loads(done.stdout)


@pytest.fixture(params=["windows"] if WINDOWS else ["posix", "windows"])
def form(request) -> str:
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


@pytest.mark.parametrize("shell", ["cmd", "powershell", "pwsh", "bash"] if WINDOWS else ["sh", "bash", "dash", "zsh"])
def test_every_shell_of_the_system_starts_it_by_its_name(tmp_path, shell):
    found = shutil.which(shell)
    if found is None:
        pytest.skip(f"no {shell} here")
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
    found = shutil.which(shell)
    if found is None:
        pytest.skip(f"no {shell} here")
    machine = Machine(tmp_path, "posix", "0.9.0", "0.22.0", "0.21.10")
    (machine.home / "current").write_bytes(current)
    (tmp_path / "sh").symlink_to(found)

    done = subprocess.run([str(tmp_path / "sh"), str(machine.program), "read", "1", *ARGUMENTS], input=b"", capture_output=True, timeout=60)

    assert (done.returncode, told(done)["version"], told(done)["argv"][2:]) == (1, "0.22.0", ARGUMENTS)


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
}


_BROKEN: dict[str, Machine] = {}


@pytest.fixture
def broken(tmp_path_factory, form):
    """Three whole versions, the newest neither last nor first by its name,
    and folders beside them that a launcher could take for one. Made once:
    no test changes anything of it but `current`."""
    if form in _BROKEN:
        return _BROKEN[form]
    machine, (program, python) = Machine(tmp_path_factory.mktemp("broken"), form, "0.9.0", "0.22.10", "0.22.9"), PROGRAMS[form]
    for name, gone in (("0.24.0", program), ("0.25.0", python), (".new-0.26.0-x", None), ("0.27", None), ("0.030.0", None)):
        folder = machine.fill(name, "0.99.0")
        if gone:
            (folder / gone).unlink()
    (machine.versions / "0.28.0").write_text("a file", encoding="utf-8")
    _BROKEN[form] = machine
    return machine


@pytest.mark.parametrize("case", [*UNUSABLE, "a folder"])
def test_with_a_current_that_cannot_be_used_the_newest_whole_version_runs(broken, case):
    current = broken.home / "current"
    if current.is_dir():
        current.rmdir()
    current.unlink(missing_ok=True)
    if case == "a folder":
        current.mkdir()
    elif (data := UNUSABLE[case]) is not None:
        current.write_bytes(data)

    done = broken.run("read", "2", "x")

    assert (done.returncode, told(done)["version"], told(done)["argv"]) == (2, "0.22.10", ["read", "2", "x"])
    [line, _] = done.stderr.decode().splitlines()
    assert line == f"erudition: {current} names no installed version; running 0.22.10"


STARTS, SWITCHES = 500, 100


@pytest.mark.timeout(600)
def test_no_start_fails_while_current_is_changed(tmp_path):
    """Each start reads `current` anew; the writer is the one an upgrade uses."""
    machine = Machine(tmp_path, "windows" if WINDOWS else "posix", "0.22.0", "0.23.0")
    there = Versions(machine.home)
    with ThreadPoolExecutor(4) as pool:
        running = [pool.submit(machine.run, "--version") for _ in range(STARTS)]
        for turn in range(SWITCHES):
            while sum(one.done() for one in running) < turn * STARTS // SWITCHES:
                time.sleep(0.001)
            there.switch(("0.22.0", "0.23.0")[turn % 2])
    said = Counter((done.returncode, done.stdout.strip(), done.stderr) for done in (one.result() for one in running))
    assert set(said) == {(0, b"erudition 0.22.0", b""), (0, b"erudition 0.23.0", b"")} and min(said.values()) >= STARTS // 10, said


GUARD = [("hook", "git-guard", "--scope", "acme"), ("hook", "git-guard", "--scope=acme"), ("hook", "--scope", "acme", "git-guard")]


@pytest.mark.parametrize("args, code", [
    *(((), 127), (("--version",), 127), (("hook", "stop", "--scope", "acme"), 127), (("hook", "git-guard"), 127)), *((args, 2) for args in GUARD)])
@pytest.mark.parametrize("left", ["nothing", "a hidden one", "no folder at all"])
def test_with_no_version_at_all_a_work_accounts_command_is_not_let_through(tmp_path, form, args, code, left):
    """Claude Code blocks a command on exit 2 alone."""
    machine = Machine(tmp_path, form)
    if left == "a hidden one":
        machine.fill(".old-0.22.0-x", "0.22.0")
    if left == "no folder at all":
        shutil.rmtree(machine.home)

    done = machine.run(*args, stdin=b"hook input")

    assert (done.returncode, done.stdout) == (code, b"")
    [line] = done.stderr.decode().splitlines()
    assert line == f"erudition: no version under {machine.versions} can run; install one: uv tool install --force erudition-mcp"


@pytest.mark.parametrize("args, code", [(GUARD[0], 2), (("hook", "stop"), 127)], ids=["git-guard", "another hook"])
def test_on_windows_a_version_that_does_not_start_lets_no_work_command_through(tmp_path, args, code):
    """On macOS and Linux the launcher has become the version by then."""
    machine = Machine(tmp_path, "windows", "0.22.0")
    python = machine.versions / "0.22.0" / PROGRAMS["windows"][1]
    python.unlink()
    python.write_text("#!/nowhere/python\n", encoding="utf-8")
    python.chmod(0o755)

    done = machine.run(*args)

    assert (done.returncode, done.stdout) == (code, b"")
    assert done.stderr.startswith(b"erudition: the launcher failed (")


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
@pytest.mark.parametrize("ended", ["the launcher", "its parent"])
def test_a_launcher_that_is_ended_leaves_no_version_running(tmp_path, ended):
    """The page's server and the digest start theirs away from the job, as
    `test_versions.py` shows with the program as it is released."""
    from erudition.logline import _pid_alive

    machine = Machine(tmp_path, "windows", "0.22.0")
    argv = [*machine.command, "wait", "120"]
    if ended == "its parent":
        argv = [sys.executable, "-c", "import subprocess, sys; subprocess.run(sys.argv[1:])", *argv]
    with subprocess.Popen(argv, stdout=subprocess.PIPE, cwd=machine.repo) as started:
        assert started.stdout is not None
        pid = json.loads(started.stdout.readline())["pid"]
        assert _pid_alive(pid)
        started.kill()
    if ended == "its parent":
        return
    until = time.monotonic() + 30
    while _pid_alive(pid):
        assert time.monotonic() < until, "the version runs on without its launcher"
        time.sleep(0.05)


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


@pytest.mark.parametrize("text", ["0.22.0", "10.0.999999999", "0.22", "0.22.0.1", "0.022.0", "v0.22.0", "0.22.0 ", "0.22.0rc1", "", ".", "1..2", "٣.1.2", "0.22.0\n"])
def test_the_launchers_and_pins_agree_on_what_a_version_is(tmp_path, text):
    from erudition import pins
    from erudition.launcher import windows

    assert bool(windows.rank(text)) is pins.is_version(text)
    if not WINDOWS:
        functions = launcher.for_posix(tmp_path).decode().split("is_whole()")[0].split("\n", 2)[2]
        asked = subprocess.run(["/bin/sh", "-c", f'{functions}\nis_version "$1"', "sh", text], timeout=30)
        assert (asked.returncode == 0) is pins.is_version(text)
