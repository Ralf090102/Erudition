"""What Erudition starts comes from the PATH, never from the folder it happens
to run in (ticket v21/29).

The stand-ins are harmless: each writes `<its own path>.ran` and prints its
path. Those in the current folder must never have run; those on the PATH stand
in for `claude`, `t3`, `uv`, `gh` and `node`, which are not needed here. git is the
real one where a test needs its answer."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import access_world
import erudition
from conftest import approve
from erudition import access, bootstrap, denyrules, git_utils, installed, programs, sessions, summarise, threadpage, threads, ui

on_windows = pytest.mark.skipif(sys.platform != "win32", reason="only Windows looks in the current folder")

SOURCE = """
using System; using System.IO; using System.Reflection;
class StandIn { static int Main() {
    string me = Assembly.GetExecutingAssembly().Location;
    File.WriteAllText(me + ".ran", Environment.GetEnvironmentVariable("NoDefaultCurrentDirectoryInExePath") ?? "not set");
    if (Environment.GetEnvironmentVariable("STAND_IN_READS") != null) File.WriteAllText(me + ".read", Console.In.ReadToEnd());
    Console.WriteLine(me);
    if (Environment.GetEnvironmentVariable("STAND_IN_STAYS") != null) System.Threading.Thread.Sleep(5000);
    return 0;
} }
"""
SCRIPT = '@>"%~f0.ran" echo ran\r\n@echo %~f0\r\n'
FROM_NPM = SCRIPT + '@node "%~dp0cli.js" %*\r\n'
PLANTED = ("git", "gh", "ssh", "uv", "claude", "t3", "erudition", "tool", "cmd", "taskkill", "node")


# --- find ----------------------------------------------------------------------


def a_program(folder: Path, name: str) -> Path:
    """A file that this system takes for the program `name`."""
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / (f"{name}.cmd" if sys.platform == "win32" else name)
    file.write_text("", encoding="utf-8")
    file.chmod(0o755)
    return file


def found(name: str, *folders: object) -> Path | None:
    """What `find` says of a PATH of `folders`, as a path: on Windows two that
    differ in capitals are then the same."""
    program = programs.find(name, os.pathsep.join(map(str, folders)))
    return None if program is None else Path(program)


@pytest.fixture
def here(tmp_path, monkeypatch):
    """The current folder, which holds a `tool`, as its `bin` does."""
    a_program(tmp_path / "here", "tool")
    a_program(tmp_path / "here/bin", "tool")
    monkeypatch.chdir(tmp_path / "here")
    return tmp_path / "here"


def test_a_program_is_found_in_the_first_folder_of_the_path_that_has_it(tmp_path, here):
    second, third = a_program(tmp_path / "second", "tool"), a_program(tmp_path / "third", "tool")
    empty = tmp_path / "empty"
    empty.mkdir()
    assert found("tool", tmp_path / "gone", empty, second.parent, third.parent) == second
    assert found("tool", third.parent, second.parent) == third
    assert found("other", second.parent, third.parent) is None


@pytest.mark.parametrize("entry", ["", ".", "bin", "./bin", ".."])
def test_an_entry_that_is_no_full_path_does_not_count(tmp_path, here, entry):
    a_program(tmp_path, "tool")
    on_path = a_program(tmp_path / "on-path", "tool")
    assert found("tool", entry) is None
    assert found("tool", entry, on_path.parent) == on_path
    assert found("tool", on_path.parent, entry) == on_path


def test_the_current_folder_counts_when_the_path_names_it_in_full(here):
    assert found("tool", here).parent == here


def test_the_path_is_the_environments_unless_one_is_given(tmp_path, here, monkeypatch):
    on_path = a_program(tmp_path / "on-path", "tool")
    monkeypatch.setenv("PATH", str(on_path.parent))
    assert Path(programs.find("tool")) == on_path
    assert programs.find("tool", "") is None
    monkeypatch.delenv("PATH")
    assert programs.find("tool") is None


def test_a_folder_or_a_file_that_cannot_be_run_is_no_program(tmp_path):
    ending = ".cmd" if sys.platform == "win32" else ""
    (tmp_path / "folder" / f"tool{ending}").mkdir(parents=True)
    a_program(tmp_path / "text", "tool").rename(tmp_path / "text/tool.txt")
    if sys.platform != "win32":
        a_program(tmp_path / "text", "tool").chmod(0o644)
    assert found("tool", tmp_path / "folder", tmp_path / "text") is None
    on_path = a_program(tmp_path / "on-path", "tool")
    assert found("tool", tmp_path / "folder", tmp_path / "text", on_path.parent) == on_path


def test_a_name_with_a_folder_in_it_counts_when_it_is_a_full_path(tmp_path, here):
    elsewhere = a_program(tmp_path / "elsewhere", "tool")
    assert found(str(elsewhere)) == elsewhere
    assert found(str(elsewhere.with_suffix(""))) == elsewhere
    assert found(str(tmp_path / "gone/tool"), elsewhere.parent) is None
    for name in ("bin/tool", "./tool", "../elsewhere/tool", os.path.join("bin", "tool")):
        assert found(name, here, elsewhere.parent) is None


def test_a_program_that_was_found_is_kept_while_it_is_there(tmp_path):
    """Ten questions to git look for it once, and a server that runs for hours
    still finds one that was moved."""
    first, second = tmp_path / "first", a_program(tmp_path / "second", "tool")
    assert found("tool", first, second.parent) == second
    earlier = a_program(first, "tool")
    assert found("tool", first, second.parent) == second
    second.unlink()
    assert found("tool", first, second.parent) == earlier
    earlier.unlink()
    assert found("tool", first, second.parent) is None
    a_program(second.parent, "tool")
    assert found("tool", first, second.parent) == second


@on_windows
@pytest.mark.parametrize(("pathext", "names", "expected"), [
    (".EXE;.CMD", ["tool.cmd", "tool.exe"], "tool.exe"),
    (".cmd;.exe", ["tool.cmd", "tool.exe"], "tool.cmd"),
    (".exe", ["TOOL.EXE"], "tool.exe"),
    (".CMD", ["tool", "tool.exe", "tool.ps1"], None),
    ("", ["tool.bat"], "tool.bat"),
    (None, ["tool.bat"], "tool.bat"),
])
def test_a_name_gets_the_endings_of_pathext(tmp_path, monkeypatch, pathext, names, expected):
    if pathext is None:
        monkeypatch.delenv("PATHEXT")
    else:
        monkeypatch.setenv("PATHEXT", pathext)
    for name in names:
        (tmp_path / name).write_text("", encoding="utf-8")
    assert found("tool", tmp_path) == (tmp_path / expected if expected else None)
    assert found("Tool", tmp_path) == (tmp_path / expected if expected else None)
    if expected:
        assert found(expected, tmp_path) == found(expected.upper(), tmp_path) == tmp_path / expected
    assert found("tool.ps1", tmp_path) is None


@on_windows
def test_a_path_that_hangs_on_the_current_drive_or_its_folder_is_not_full(tmp_path, here):
    drive, folder = os.path.splitdrive(a_program(tmp_path / "on-path", "tool").parent)
    assert found("tool", drive + folder).parent == tmp_path / "on-path"
    for entry in (folder, folder.replace("\\", "/"), drive, f"{drive}bin"):
        assert found("tool", entry) is None
        assert found(f"{entry}{'' if entry == drive else os.sep}tool", here) is None


# --- require -------------------------------------------------------------------


def test_a_missing_program_fails_in_the_systems_own_words(tmp_path, monkeypatch):
    """The words of the system itself, for a program that isn't there."""
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(FileNotFoundError) as own:
        subprocess.run(["no-such-program"], check=False)
    with pytest.raises(FileNotFoundError) as ours:
        programs.require("no-such-program")
    assert (str(ours.value), ours.value.errno) == (str(own.value), own.value.errno)


@on_windows
def test_git_is_an_exe_and_never_a_script_that_would_read_its_arguments_as_commands(tmp_path, monkeypatch, stand_in):
    """cmd.exe takes the `&` of a note's name for the end of the command."""
    put(tmp_path / "scripts", "git.cmd", stand_in)
    put(tmp_path / "bin", "git.exe", stand_in)
    monkeypatch.setenv("PATH", f"{tmp_path / 'scripts'};{tmp_path / 'bin'}")
    monkeypatch.setenv("PATHEXT", ".CMD")
    git_utils.run_git(tmp_path, "add", "--", "a & b.md")
    assert (ran(tmp_path / "scripts"), ran(tmp_path / "bin")) == ([], ["git.exe"])


def test_git_is_looked_for_on_the_path_it_is_given(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(FileNotFoundError):
        git_utils.run_git(tmp_path, "--version")
    given = {**os.environ, "PATH": REAL_PATH}
    assert git_utils.run_git(tmp_path, "--version", env=given).stdout.startswith("git version")


REAL_PATH = os.environ["PATH"]


@pytest.mark.skipif(sys.platform != "darwin", reason="elsewhere a program starts as quickly either way")
@pytest.mark.parametrize("asks", ["one git", "a survey"])
def test_git_starts_without_a_copy_of_this_process(tmp_path, monkeypatch, asks):
    """Counted, not timed: a copy costs 3 to 5 ms for each of a Stop's twenty gits. A hook has one thread, pytest's workers have more."""

    def copies(*_: object) -> int:
        raise OSError("this process was copied")

    git_utils.run_git(tmp_path, "init", "-q", "repo")
    git_utils.run_git(tmp_path / "repo", "remote", "add", "origin", "https://example.com/app.git")
    monkeypatch.setattr(threading, "active_count", lambda: 1)
    monkeypatch.setattr(subprocess, "_fork_exec", copies)
    if asks == "a survey":
        assert denyrules.survey(tmp_path) == [(tmp_path / "repo", "https://example.com/app.git")]
    else:
        assert git_utils.run_git(tmp_path, "--version").stdout.startswith("git version")


@pytest.mark.skipif(sys.platform == "win32", reason="a program is given its files by name there")
def test_git_is_given_no_file_that_this_process_was_started_with(tmp_path, monkeypatch):
    """The guard's command opens one for it, and what a git leaves running would hold it open."""
    monkeypatch.setattr(threading, "active_count", lambda: 1)
    ours, given = (os.open(tmp_path / name, os.O_CREAT | os.O_WRONLY) for name in ("ours", "given"))
    try:
        os.set_inheritable(given, True)
        asks = "alias.has=!for n in $(seq 3 60); do [ -e /dev/fd/$n ] && echo $n; done; echo looked"
        said = git_utils.run_git(tmp_path, "-c", asks, "has").stdout.split()
    finally:
        os.close(ours)
        os.close(given)
    assert said[-1] == "looked" and not {str(ours), str(given)} & {*said}


# --- every start ---------------------------------------------------------------


@pytest.fixture(scope="session")
def stand_in(tmp_path_factory) -> bytes:
    """A program for Windows, built by the compiler that every Windows has."""
    folder = tmp_path_factory.mktemp("stand-in")
    compiler = max(Path(os.environ["SystemRoot"]).glob("Microsoft.NET/Framework*/v4*/csc.exe"))
    (folder / "standin.cs").write_text(SOURCE, encoding="utf-8")
    subprocess.run([str(compiler), "/nologo", f"/out:{folder / 'standin.exe'}", str(folder / "standin.cs")], check=True,
                   capture_output=True, timeout=120)
    return (folder / "standin.exe").read_bytes()


def put(folder: Path, name: str, program: bytes, script: str = SCRIPT) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(program if name.endswith(".exe") else script.encode())


def ran(folder: Path) -> list[str]:
    """The stand-ins of `folder` that ran since the last call."""
    marks = sorted(folder.glob("*.ran"))
    for mark in marks:
        mark.unlink()
    return [mark.name.removesuffix(".ran").lower() for mark in marks]


HOLDS = "import sys, time; held = open(sys.argv[1], 'w'); time.sleep(60)"
STARTS_ONE = f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', {HOLDS!r}, sys.argv[1]]); time.sleep(60)"


def _slow(here: Path) -> None:
    """It is ended with the program it started, which holds a file that can't
    be deleted while that one runs. Both are Pythons, and have started by then
    at the pace of this machine."""
    held, begun = here / "held", time.monotonic()
    subprocess.run([sys.executable, "-c", "import subprocess"], check=True, stdin=subprocess.DEVNULL, timeout=60)
    one_start = time.monotonic() - begun
    with pytest.raises(subprocess.TimeoutExpired):
        summarise.run([sys.executable, "-c", STARTS_ONE, str(held)], "", max(3, 12 * one_start), None, dict(os.environ))
    assert held.exists(), f"nothing held it after {12 * one_start:.0f} s"
    for _ in range(50):
        try:
            return held.unlink()
        except PermissionError:
            time.sleep(0.1)
    raise AssertionError("what it started still runs")


RECORD = sessions.Record("11111111-aaaa-4bbb-8ccc-000000000001")
STARTS = {
    "git": (lambda here: git_utils.run_git(here, "status"), "git.exe"),
    "git that is asked to end": (lambda here: git_utils.run_git(here, "status", grace=1), "git.exe"),
    "the summarizer": (lambda here: summarise.summarise("record", "Amber", "claude -p"), "claude.cmd"),
    "a command's version": (lambda here: installed.cli_version("tool"), "tool.cmd"),
    "the context of a session": (lambda here: sessions.PROVIDERS["claude"].split(dataclasses.replace(RECORD, cwd=str(here)), None, 30), "claude.cmd"),
    "T3 Code for a page": (lambda here: threadpage.t3_thread("t-1"), "t3.cmd"),
    "T3 Code for a hook": (lambda here: threads.show("t-1"), "t3.cmd"),
    "the end of a slow program": (_slow, None),
}


@on_windows
@pytest.mark.parametrize("ending", [".exe", ".cmd"])
@pytest.mark.parametrize("start", STARTS)
def test_what_lies_in_the_current_folder_is_not_started(tmp_path, monkeypatch, stand_in, start, ending):
    here, on_path = tmp_path / "here", tmp_path / "bin"
    for name in PLANTED:
        put(here, name + ending, stand_in)
    for name in ("git.exe", "claude.cmd", "t3.cmd", "tool.cmd"):
        put(on_path, name, stand_in)
    monkeypatch.setenv("PATH", str(on_path))
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    monkeypatch.delenv("T3CODE_CLI_PATH", raising=False)
    monkeypatch.chdir(here)
    run, found = STARTS[start]

    run(here)

    assert (ran(here), ran(on_path)) == ([], [found] if found else [])


@on_windows
def test_ssh_is_not_started_from_the_current_folder(tmp_path, monkeypatch, stand_in):
    here, on_path = tmp_path / "here", tmp_path / "bin"
    for folder in (here, on_path):
        put(folder, "ssh.exe", stand_in)
    monkeypatch.setenv("PATH", str(on_path))
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    monkeypatch.chdir(here)
    access.resolve_ssh_alias("a-host-of-this-test")
    assert (ran(here), ran(on_path)) == ([], ["ssh.exe"])


# --- what a started program does in turn --------------------------------------

SCRIPTS = ("the summarizer", "a command's version", "the context of a session", "T3 Code for a page", "T3 Code for a hook")
ONE_START = "import sys; sys.path.insert(0, sys.argv[1]); import test_programs; test_programs.start(sys.argv[2])"


def start(name: str) -> None:
    """One start of this file, prepared as every command prepares its own, in
    a process that then says what is left on its stdin."""
    programs.leave_out_the_current_folder()
    {**{one: run for one, (run, _) in STARTS.items()}, **READERS, **BROWSERS}[name](Path.cwd())
    print("left:", sys.stdin.read().strip())


def started(name: str, here: Path, said: str = "", **given: str) -> str:
    env = {key: value for key, value in os.environ.items()
           if key.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH" and key != "T3CODE_CLI_PATH"}
    done = subprocess.run([sys.executable, "-c", ONE_START, str(Path(__file__).parent), name], cwd=here, env={**env, **given},
                          input=said, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


@on_windows
@pytest.mark.parametrize("script", SCRIPTS)
def test_a_script_that_is_started_finds_its_node_on_the_path(tmp_path, stand_in, script):
    """`claude.cmd` and `t3.cmd`, as npm makes them, name `node` and leave the
    search to cmd.exe. The summarizer has a working folder of its own."""
    here, own, on_path = tmp_path / "here", tmp_path / "temp" / summarise.WORK_DIR_NAME, tmp_path / "bin"
    for folder in (here, own, on_path):
        put(folder, "node.exe", stand_in)
    for name in ("claude.cmd", "t3.cmd", "tool.cmd"):
        put(on_path, name, stand_in, FROM_NPM)
    started(script, here, PATH=os.pathsep.join([str(on_path), programs.of_windows()]), TEMP=str(own.parent), TMP=str(own.parent))
    assert (ran(here), ran(own), ran(on_path)) == ([], [], sorted(["node.exe", STARTS[script][1]]))


@on_windows
def test_a_script_finds_its_node_on_a_path_that_begins_with_an_empty_entry(tmp_path, stand_in):
    """As `set PATH=%NOT_SET%;%PATH%` leaves it."""
    here, on_path = tmp_path / "here", tmp_path / "bin"
    for folder in (here, on_path):
        put(folder, "node.exe", stand_in)
    put(on_path, "tool.cmd", stand_in, FROM_NPM)
    started("a command's version", here, PATH=os.pathsep.join(["", "", str(on_path), programs.of_windows()]))
    assert (ran(here), ran(on_path)) == ([], ["node.exe", "tool.cmd"])


def _browser(here: Path) -> None:
    assert ui._open(str(here / "browser.exe"))


def _no_default_browser(here: Path) -> None:
    assert ui._open(str(here / "gone.exe"))


BROWSERS = {"the browser": _browser, "a browser that is not the default": _no_default_browser}


@on_windows
@pytest.mark.parametrize(("given", "seen"), [({}, "not set"), ({"NoDefaultCurrentDirectoryInExePath": "1"}, "1")],
                         ids=["not set", "set by the person"])
def test_the_browser_gets_the_environment_that_erudition_was_given(tmp_path, stand_in, given, seen):
    """It runs on for days and hands its environment to what is opened from
    it. The stand-in is opened as Windows opens a link."""
    put(tmp_path, "browser.exe", stand_in)
    started("the browser", tmp_path, **given)
    mark = tmp_path / "browser.exe.ran"
    until = time.monotonic() + 20
    while not (mark.exists() and mark.stat().st_size):
        assert time.monotonic() < until
        time.sleep(0.05)
    assert mark.read_text(encoding="utf-8") == seen


@on_windows
def test_a_browser_that_python_looks_for_comes_from_the_path(tmp_path, stand_in):
    """What Python tries when Windows can't open the link: `firefox` by its
    bare name. It stays for a while: Python takes one that has ended for one
    that didn't open, and goes on to this machine's own browsers, whose folder
    Windows gives every process whatever `PROGRAMFILES` was set to."""
    here, on_path = tmp_path / "here", tmp_path / "bin"
    for folder in (here, on_path):
        put(folder, "firefox.exe", stand_in)
    started("a browser that is not the default", here, PATH=str(on_path), STAND_IN_STAYS="1")
    until = time.monotonic() + 20
    while not (seen := ran(on_path)):
        assert time.monotonic() < until and ran(here) == []
        time.sleep(0.05)
    assert (ran(here), seen) == ([], ["firefox.exe"])


def _git_reads(here: Path, **options) -> None:
    (here / "git.read").write_text(git_utils.run_git(here, "stripspace", **options).stdout, encoding="utf-8")


def _taskkill_reads(here: Path) -> None:
    programs.of_windows = lambda: str(here)
    slow = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], stdin=subprocess.DEVNULL)
    summarise._kill_tree(slow)
    slow.wait(20)


READERS = {
    "git": _git_reads,
    "git that is asked to end": lambda here: _git_reads(here, grace=1),
    "ssh": lambda here: access._ssh_config("a-host-of-this-test"),
    "claude": lambda here: bootstrap.capture([programs.require("claude")]),
    "taskkill": _taskkill_reads,
}


@pytest.mark.parametrize("name", [pytest.param(name, marks=on_windows) if name == "taskkill" else name for name in READERS])
def test_what_is_started_finds_its_stdin_at_its_end(tmp_path, request, name):
    """What waits on the MCP server's stdin is the client's next request. git
    is the real one."""
    given = {"STAND_IN_READS": "1"}
    if not name.startswith("git"):
        given["PATH"] = str(tmp_path)
        if sys.platform == "win32":
            put(tmp_path, f"{name}.exe", request.getfixturevalue("stand_in"))
        else:
            a_program(tmp_path, name).write_text('#!/bin/sh\nexec /bin/cat > "$0.read"\n', encoding="utf-8")
    left = started(name, tmp_path, "for the server\n", **given)
    assert [read.read_text(encoding="utf-8") for read in tmp_path.glob("*.read")] == [""]
    assert left == "left: for the server\n"


# --- the real entry points ----------------------------------------------------

MANIFEST = f"""\
erudition_version = "{erudition.__version__}"

[notes]
interface = "System/note-interface.toml"

[git_sync]
enabled = true

[hosts.testbox]
projects_root = '{{code}}'

[bootstrap]
mcp = true
skills_dir = "System/Claude/skills"

[checks]
untracked = [".obsidian/workspace.json"]

[checks.commands]
claude = "https://example.invalid"
gh = "https://example.invalid"
t3 = "https://example.invalid"
uv = "https://example.invalid"

[access]
schema = 2

[accounts.tundra]
config_dir = "~/.claude-work/.claude"
grants = [{{{{ zone = "professional/tundra", allow = ["read", "write", "log"] }}}}]

[zones."professional/tundra"]
notes = ["01-Projects/Tundra", "00-Inbox/Tundra"]
remotes = ["github.com/tundra"]
"""
NOTE = "01-Projects/Tundra/Tundra.md"


class Folder:
    """A repo of the work account full of stand-ins, where every command and
    hook is started, beside a vault that syncs with a remote."""

    def __init__(self, tmp: Path, stand_in: bytes):
        self.world = access_world.build(tmp, MANIFEST, {"System/Claude/skills/tdd/SKILL.md": "tdd\n"})
        self.vault, self.here, self.on_path, self.remote = self.world.vault, self.world.code / "Playground", tmp / "bin", tmp / "remote.git"
        self.world.work_config.mkdir(parents=True)
        (self.world.home / ".claude").mkdir()
        approve(self.vault)
        access_world.make_repo(self.here, {"README.md": "# Playground\n"})
        access_world.git(self.here, "remote", "add", "origin", "https://github.com/tundra/playground.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True, timeout=60)
        access_world.make_repo(self.vault, {".gitignore": ".erudition/\n"})
        access_world.git(self.vault, "branch", "-M", "main")
        access_world.git(self.vault, "remote", "add", "origin", str(self.remote))
        access_world.git(self.vault, "push", "-q", "-u", "origin", "main")
        of_git = [folder for folder in os.environ["PATH"].split(os.pathsep)
                  if any((Path(folder) / name).is_file() for name in ("git.exe", "sh.exe"))]
        for name in PLANTED:
            for ending in (".exe", ".cmd"):
                put(self.here, name + ending, stand_in)
        put(self.world.home, "node.exe", stand_in)
        for name in ("claude.cmd", "erudition.cmd", "gh.exe", "node.exe", "t3.cmd", "uv.cmd"):
            put(self.on_path, name, stand_in, FROM_NPM if name in ("claude.cmd", "t3.cmd") else SCRIPT)
        self.path = os.pathsep.join([str(self.on_path), *of_git, str(Path(os.environ["SystemRoot"]) / "System32")])

    def env(self, account: str) -> dict[str, str]:
        given = access_world.env(self.world, PATH=self.path, ERUDITION_VAULT_PATH=str(self.vault), ERUDITION_AUTO_COMMIT="true")
        for name in list(given):
            if name.upper() == "NODEFAULTCURRENTDIRECTORYINEXEPATH" or name.startswith("T3CODE_"):
                del given[name]
        return given if account == "personal" else {**given, "CLAUDE_CONFIG_DIR": str(self.world.work_config)}

    def run(self, account: str, *args: str, said: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "erudition", *args], cwd=self.here, env=self.env(account), capture_output=True,
                              input=json.dumps(said or {}), text=True, encoding="utf-8", timeout=120)

    def hook(self, account: str, name: str, **said) -> subprocess.CompletedProcess:
        folder = self.world.work_config if account == "tundra" else self.world.home / ".claude"
        given = {"cwd": str(self.here), "session_id": "s-1", "transcript_path": str(folder / "projects/x/s-1.jsonl"), **said}
        scope = ["--scope", account] if account != "personal" else []
        return self.run(account, "hook", name, *([] if name == "git-guard" else scope), said=given)

    def ran(self) -> list[str]:
        """The stand-ins that must not run: those of the repo, and of the home
        folder, where doctor asks `claude`."""
        return [*ran(self.here), *ran(self.world.home)]

    def note(self, text: str) -> None:
        with (self.vault / NOTE).open("a", encoding="utf-8", newline="\n") as note:
            note.write(f"\n{text}\n")

    def pushed(self) -> str:
        return access_world.git(self.remote, "show", f"main:{NOTE}")


@pytest.fixture
def folder(tmp_path, tmp_path_factory, stand_in):
    assert tmp_path_factory.getbasetemp() in Path.home().parents
    return Folder(tmp_path, stand_in)


GUARDED = {"tool_name": "Bash", "tool_input": {"command": "git push origin topic"}}
EDITED = {"tool_name": "Write", "tool_input": {"file_path": "x.py", "content": ""}}
THREAD = {"tool_name": "mcp__t3-code__t3_thread_read", "tool_input": {"threadId": "t-1"}, "tool_response": "{}"}
HOOKS = {"session-start": {}, "prompt": {"prompt": "what is next?"}, "git-guard": GUARDED, "ticket-gate": EDITED,
         "thread-filter": THREAD, "stop": {}, "session-end": {}}


def _hooks_run(folder: Folder, account: str, hooks: dict[str, dict]) -> tuple[dict, dict]:
    """What each hook started of its own folder, and its exit code. A note
    that waits to be committed gives every hook that syncs something to do."""
    started, codes = {}, {}
    for name, said in hooks.items():
        folder.note(f"written before {name}")
        codes[name] = folder.hook(account, name, **said).returncode
        started[name] = folder.ran()
    return started, codes


@on_windows
def test_no_hook_of_the_personal_account_starts_what_lies_in_its_folder(folder):
    hooks = {**HOOKS, "repo-start": {}, "repo-stop": {}}
    started, codes = _hooks_run(folder, "personal", hooks)

    assert started == dict.fromkeys(hooks, [])
    assert codes == {**dict.fromkeys(hooks, 0), "ticket-gate": 2}
    assert "written before stop" in folder.pushed() and "written before repo-stop" in folder.pushed()
    assert ran(folder.on_path) == ["claude.cmd", "gh.exe", "node.exe", "t3.cmd", "uv.cmd"]


@on_windows
def test_no_hook_of_a_work_account_starts_what_lies_in_its_folder(folder):
    """Its guard lets it push to its own repo, which only the real git names."""
    started, codes = _hooks_run(folder, "tundra", HOOKS)

    assert started == dict.fromkeys(HOOKS, [])
    assert codes == dict.fromkeys(HOOKS, 0)
    assert "written before stop" in folder.pushed()


COMMANDS = {
    "bootstrap": (["bootstrap", "--yes"], ["claude.cmd", "node.exe"]),
    "doctor": (["doctor"], ["claude.cmd", "node.exe"]),
    "doctor of an account": (["doctor", "--scope", "tundra"], ["claude.cmd", "gh.exe", "node.exe"]),
    "upgrade": (["upgrade", "--check"], ["uv.cmd"]),
}


@on_windows
def test_no_command_starts_what_lies_in_its_folder(folder):
    started, on_path = {}, {}
    for name, (args, _) in COMMANDS.items():
        folder.run("personal", *args, "--vault", str(folder.vault))
        started[name], on_path[name] = folder.ran(), ran(folder.on_path)

    assert started == dict.fromkeys(COMMANDS, [])
    assert on_path == {name: found for name, (_, found) in COMMANDS.items()}
    assert (folder.world.home / ".claude/skills/tdd/SKILL.md").read_text(encoding="utf-8") == "tdd\n"


def _written_through_the_server(env: dict[str, str], cwd: Path) -> str:
    """What the MCP server says of a write to NOTE."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def answer() -> str:
        params = StdioServerParameters(command=sys.executable, args=["-m", "erudition"], env=env, cwd=str(cwd))
        async with stdio_client(params, errlog=sys.__stderr__) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("append_to_note", {"path": NOTE, "content": "written by a tool"})
            return "\n".join(part.text for part in result.content if hasattr(part, "text"))

    return asyncio.run(asyncio.wait_for(answer(), timeout=60))


@on_windows
def test_the_mcp_server_starts_nothing_that_lies_in_its_folder(folder, stand_in):
    """A stand-in is its git, too: this is about which one is started, and
    what that one is told about the current folder."""
    put(folder.on_path, "git.exe", stand_in)
    said = _written_through_the_server(folder.env("tundra"), folder.here)
    assert (folder.on_path / "git.exe.ran").read_text(encoding="utf-8") == "1"
    assert (folder.ran(), ran(folder.on_path)) == ([], ["git.exe"]), said


def test_a_write_through_the_mcp_server_is_committed(tmp_path):
    world = access_world.build(tmp_path, MANIFEST)
    approve(world.vault)
    access_world.make_repo(world.vault, {".gitignore": ".erudition/\n"})
    env = access_world.env(world, ERUDITION_VAULT_PATH=str(world.vault), ERUDITION_AUTO_COMMIT="true")
    said = _written_through_the_server(env, tmp_path)
    assert "auto-commit" not in said
    assert "written by a tool" in access_world.git(world.vault, "show", f"HEAD:{NOTE}")
