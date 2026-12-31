"""Each version in a folder of its own (v21/09): `erudition/versions.py` and the
`erudition upgrade` that uses it.

uv is the real one, with every folder of its own in the test's, and PyPI is a
stand-in on this machine (test_pins.py). The versions are small wheels whose
`erudition` answers what an upgrade asks of it (`STAND_IN`). So these tests
prove the steps, what is there after each and who is started; that a released
wheel answers the same way is shown by the tests marked `wheels`, which build
two of this repo and need the network for their dependencies."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import itertools
import json
import math
import os
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from collections.abc import Awaitable, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import erudition
import own_temp
from erudition import bootstrap, doctor, launch, launcher, pins, upgrade, versions
from erudition.launcher.windows import rank
from erudition.versions import State, Versions
from pace import SLOW
from test_access_runs import really_held
from test_doctor_json import a_claude, what_bootstrap_takes
from test_pins import NOT_FOUND, pypi, release_of  # noqa: F401  (pypi is a fixture)
from test_ui_server import keeps_a_port_of_its_own
from test_upgrade import (  # noqa: F401  (elsewhere, real and world are fixtures)
    REAL_UV, _command, _index, _receipt, _set_pin, _tree, elsewhere, made_wheel, posix_only, real, world,
)

WINDOWS = sys.platform == "win32"
windows_only = pytest.mark.skipif(not WINDOWS, reason="needs Windows")
OLD, NEW = "0.11.0", "0.11.1"

STAND_IN = '''
import datetime, json, os, sys, time

VERSION, BREAKS, FAILS, ASKS = {version!r}, {breaks!r}, {fails!r}, {asks!r}


def log(**said):
    if "STAND_IN_LOG" in os.environ:
        with open(os.environ["STAND_IN_LOG"], "a", encoding="utf-8") as file:
            file.write(json.dumps({{"version": VERSION, "argv": sys.argv[1:], "cwd": os.getcwd(),
                                   "vault": os.environ.get("ERUDITION_VAULT_PATH"), **said}}) + "\\n")


def serve():
    for line in sys.stdin:
        asked = json.loads(line)
        if BREAKS == "server":
            print("Traceback\\nImportError: no server here", file=sys.stderr)
            return 1
        if BREAKS == "slow server":
            time.sleep(60)
        answers = {{"initialize": {{"protocolVersion": asked.get("params", {{}}).get("protocolVersion"), "capabilities": {{"tools": {{}}}},
                                   "serverInfo": {{"name": "stand-in", "version": VERSION}}}},
                   "tools/list": {{"tools": [] if BREAKS == "no tools" else [{{"name": "scope_info", "inputSchema": {{"type": "object"}}}}]}}}}
        if "id" in asked:
            print(json.dumps({{"jsonrpc": "2.0", "id": asked["id"], "result": answers[asked["method"]]}}), flush=True)
    return 0


def main():
    args = sys.argv[1:]
    log()
    if BREAKS == "slow":
        time.sleep(1.2)
    if args == ["--version"]:
        print("erudition", "9.9.9" if BREAKS == "version" else VERSION)
        return 0
    if not args:
        return serve()
    if args[0] == "doctor":
        if BREAKS == "doctor":
            print("Traceback\\nKeyError: 'vault'", file=sys.stderr)
            return 1
        if BREAKS == "slow doctor":
            time.sleep(60)
        scope = args[args.index("--scope") + 1] if "--scope" in args else None
        failing = [one for one in FAILS if one[3] in (None, scope)]
        checks = [{{"id": "vault", "status": "ok", "subject": None, "detail": "fine", "fix": None}},
                  *({{"id": id, "status": "fail", "subject": subject, "detail": detail, "fix": None}} for id, subject, detail, _ in failing),
                  *({{"id": id, "status": status, "subject": None, "detail": detail, "fix": fix}}
                    for id, status, detail, fix, whose in ASKS if whose == scope)]
        said = json.dumps({{"schema": 1, "erudition": VERSION, "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                           "scope": scope, "checks": checks, "failed": any(check["status"] == "fail" for check in checks)}})
        print(said)
        if "STAND_IN_KEEPS" in os.environ and BREAKS != "doctor keeps nothing":
            kept = os.environ["STAND_IN_KEEPS"].format(scope or "personal")
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            with open(kept, "w", encoding="utf-8") as file:
                file.write(said)
        return 1 if failing or BREAKS == "doctor says 1" else 0
    if args[0] == "wait":
        print("waiting", flush=True)
        sys.stdin.read()
        return 0
    print(json.dumps({{"version": VERSION, "argv": args}}))
    return 0
'''


def a_wheel(version: str, breaks: str = "", fails: tuple[tuple, ...] = (), asks: tuple[tuple, ...] = (), more: dict[str, str] | None = None) -> bytes:
    """A release of the stand-in. `breaks`: what it does wrong. `fails`: what
    its doctor finds, each an ID, a subject, a detail and the account that has
    it, None for all. `asks`: what else it says of one account, None for the
    personal one, each an ID, a status, a detail and a fix."""
    info = f"erudition_mcp-{version}.dist-info"
    return made_wheel(version, more={
        "erudition/__init__.py": f"__version__ = {version!r}\n",
        "erudition/__main__.py": "import sys\nfrom erudition.cli import main\nsys.exit(main())\n",
        "erudition/cli.py": STAND_IN.format(version=version, breaks=breaks, fails=fails, asks=asks),
        f"{info}/entry_points.txt": "[console_scripts]\nerudition = erudition.cli:main\n",
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: erudition-mcp\nVersion: {version}\nRequires-Python: >=3.11\n",
        **(more or {})})


class Machine:
    """One whose versions have folders of their own, all in the test's temp
    folder, with the vault, the accounts and the uv of test_upgrade.py."""

    def __init__(self, world: dict, shelf: Path) -> None:
        self.shelf = shelf
        self.world, self.home, self.bin = world, world["tmp"] / "share" / "erudition", world["bin"]
        self.program = self.bin / ("erudition.exe" if WINDOWS else "erudition")
        (self.bin / "erudition").unlink()
        shutil.rmtree(world["folder"])
        self.versions = Versions(self.home)
        self.versions.folders.mkdir(parents=True)
        self.pages: list[tuple[list[str], upgrade.Page]] = []
        self.log = world["tmp"] / "stand-in.jsonl"
        self.running = world["tmp"] / "the page's server"
        for path in (self.home, self.shelf, Path.home(), *(os.environ[name] for name in (
                "XDG_CONFIG_HOME", "XDG_DATA_HOME", "UV_TOOL_DIR", "UV_TOOL_BIN_DIR", "UV_CACHE_DIR", "ERUDITION_HOME"))):
            assert own_temp.holds(path)

    def release(self, version: str, **how) -> bytes:
        wheel = a_wheel(version, **how)
        release_of(self.world["pypi"], version, wheel)
        return wheel

    def install(self, *names: str, **how) -> None:
        """These versions as an upgrade leaves them, the last one in use.
        `how` is for `a_wheel`; nobody checks them, so one can break. Each is
        installed once for all tests of a process and then copied."""
        for version in names:
            self.release(version, **how)
            made = self.shelf / f"{version}-{hashlib.sha256(repr(how).encode()).hexdigest()[:8]}"
            if not made.exists():
                with pytest.MonkeyPatch.context() as unchecked:
                    unchecked.setattr(versions, "check", lambda *args: [])
                    there = Versions(self.shelf / "home")
                    there.folders.mkdir(parents=True, exist_ok=True)
                    there.take(pins.judged(version), REAL_UV, [], None, ())
                there.folder(version).rename(made)
            if not self.versions.folder(version).exists():
                shutil.copytree(made, self.versions.folder(version), symlinks=True)
        self.versions.switch(names[-1])
        with pytest.MonkeyPatch.context() as unchecked:
            unchecked.setattr(Versions, "_put_back_unless_it_runs", lambda *args: None)
            self.versions.put_launcher(self.program)

    def host(self, **overrides) -> upgrade.Host:
        fields = {"which": lambda name: REAL_UV, "found": lambda prefix: str(self.program), "stop_page": lambda vault: None,
                  "start_page": lambda program, page: self.pages.append((program, page))}
        if "prefix" not in overrides:
            fields["prefix"] = self.versions.folder(self.versions.current() or OLD)
        return upgrade.Host(**{**fields, **overrides})

    def upgrade(self, capsys, *args: str, **overrides) -> tuple[int, list[str]]:
        capsys.readouterr()
        code = upgrade.run([*args, "--vault", str(self.world["vault"])], self.host(**overrides))
        return code, capsys.readouterr().out.splitlines()

    def says(self) -> str:
        """What `erudition --version` on the PATH says."""
        done = subprocess.run([str(self.program), "--version"], capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=self.world["tmp"])
        assert (done.returncode, done.stderr) == (0, ""), done
        return done.stdout.strip()

    def cli(self) -> Path:
        """The `cli.py` of uv's install, which the bridge changes."""
        return next(self.world["folder"].glob("**/site-packages/erudition/cli.py"), self.world["folder"] / "cli.py")

    def lets_through(self) -> str:
        """The version whose git guard let a work account's command through."""
        done = subprocess.run([str(self.program), "hook", "git-guard", "--scope", "work"], capture_output=True, text=True, encoding="utf-8",
                              timeout=60, cwd=self.world["tmp"])
        assert (done.returncode, done.stderr) == (0, ""), done
        return json.loads(done.stdout)["version"]

    def names(self) -> list[str]:
        return sorted(os.listdir(self.versions.folders))

    def state(self) -> dict:
        return json.loads((self.home / "state.json").read_text(encoding="utf-8"))

    def told(self) -> dict:
        """`state.json` without its time."""
        return {name: value for name, value in self.state().items() if name != "at"}

    def current(self) -> bytes:
        return (self.home / "current").read_bytes()

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []


OWN_PROCESSES = """
def own_processes(root):
    from erudition import versions
    every = versions._commands
    versions._commands = lambda: (listed := every()) and "\\n".join(line for line in listed.splitlines() if root in line)
"""


EVERY_PROCESS = versions._commands


def only_own_processes(monkeypatch, root: Path) -> None:
    """Of what `ps` lists, the lines that name this test's folder: another
    program of this machine that was started as `bin/python` counts for each
    version as in use."""
    every = versions._commands
    monkeypatch.setattr(versions, "_commands", lambda: (listed := every()) and "\n".join(line for line in listed.splitlines() if str(root) in line))


@pytest.fixture(scope="session")
def shelf(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("shelf")


@pytest.fixture
def machine(real, shelf, monkeypatch) -> Machine:  # noqa: F811
    made = Machine(real, shelf)
    monkeypatch.setenv("STAND_IN_LOG", str(made.log))
    monkeypatch.setenv("STAND_IN_KEEPS", str(doctor.cache_path(real["vault"], "{}")))
    monkeypatch.setattr(versions, "FIRST", "0.9.0")
    only_own_processes(monkeypatch, real["tmp"])
    return made


def a_versions_folder(folder: Path, holds: str | None) -> Path:
    """The folder of an install, as far as it tells which version it `holds`."""
    site = folder / ("Lib/site-packages" if WINDOWS else "lib/python3.12/site-packages")
    (site / (f"erudition_mcp-{holds}.dist-info" if holds else "pip")).mkdir(parents=True)
    return folder


# --- the files -------------------------------------------------------------

STATE = {"result": "installed", "from": "0.22.0", "to": "0.23.0", "check": None, "at": "2026-12-24T10:00:00+01:00",
         "previous": "0.22.0", "held": None}


def test_the_state_is_written_with_these_fields_and_no_others(tmp_path):
    there = Versions(tmp_path)

    there.tell(State("failed", "0.22.0", "0.23.0", "server", "0.21.0", "0.20.0", "2026-12-24T10:00:00+01:00"))

    assert json.loads((tmp_path / "state.json").read_text(encoding="utf-8")) == {
        "result": "failed", "from": "0.22.0", "to": "0.23.0", "check": "server", "at": "2026-12-24T10:00:00+01:00",
        "previous": "0.21.0", "held": "0.20.0"}
    assert there.state() == State("failed", "0.22.0", "0.23.0", "server", "0.21.0", "0.20.0", "2026-12-24T10:00:00+01:00")
    assert os.listdir(tmp_path) == ["state.json"] and there.problems == []


@pytest.mark.parametrize("text", [
    "", "null", "[]", "{", "{}", "[" * 100_000, "\udcff",
    *(json.dumps(STATE | {name: value}) for name, value in (
        ("result", "done"), ("result", ["installed"]), ("to", None), ("to", "0.23"), ("to", "../../x"), ("from", 22), ("check", "<b>"),
        ("previous", "/home/someone"), ("held", ""), ("at", "yesterday"), ("at", None))),
    json.dumps({name: value for name, value in STATE.items() if name != "held"}),
])
def test_a_state_that_says_anything_else_is_none(tmp_path, text):
    """Its words are shown on a page and to a work account."""
    (tmp_path / "state.json").write_bytes(text.encode(errors="surrogateescape"))
    assert Versions(tmp_path).state() is None
    (tmp_path / "state.json").write_text(json.dumps(STATE), encoding="utf-8")
    assert Versions(tmp_path).state() == State("installed", "0.22.0", "0.23.0", None, "0.22.0", None, STATE["at"])


def test_without_its_folder_there_is_no_version_and_no_upgrade(tmp_path):
    there = Versions(tmp_path / "nowhere")
    assert (there.current(), there.names(), there.state(), there.is_busy()) == (None, [], None, False)


@pytest.mark.parametrize("refused, tries, written", [(3, 4, True), (200, 200, False)], ids=["for a moment", "for good"])
def test_a_file_that_windows_keeps_open_is_replaced_once_it_is_free(tmp_path, monkeypatch, refused, tries, written):
    """The refusal is faked here; `test_files_that_are_held` holds real ones on Windows."""
    file, asked, replace = tmp_path / "current", [], os.replace
    versions.put(file, b"0.22.0\n")

    def busy(source, target):
        asked.append(target)
        if len(asked) <= refused:
            raise PermissionError(13, "in use")
        replace(source, target)

    monkeypatch.setattr(versions, "WINDOWS", True)
    monkeypatch.setattr(versions, "HELD_SECONDS", 0)
    monkeypatch.setattr(versions, "REPLACE_PAUSE", 0)
    monkeypatch.setattr(versions.os, "replace", busy)
    if written:
        versions.put(file, b"0.23.0\n")
    else:
        with pytest.raises(PermissionError):
            versions.put(file, b"0.23.0\n")

    assert (len(asked), file.read_bytes()) == (tries, b"0.23.0\n" if written else b"0.22.0\n")
    assert os.listdir(tmp_path) == ["current"]


def test_a_file_is_on_the_disk_before_it_takes_its_place(tmp_path, monkeypatch):
    """Else a machine that loses its power can keep the new name and none of
    what was in it: a `current` of zero bytes."""
    done, fsync, replace = [], os.fsync, os.replace
    monkeypatch.setattr(versions.os, "fsync", lambda fd: done.append(("on the disk", os.fstat(fd).st_size)) or fsync(fd))
    monkeypatch.setattr(versions.os, "replace", lambda source, target: done.append(("renamed", Path(target).name)) or replace(source, target))
    versions.put(tmp_path / "current", b"0.22.0\n")
    assert done == [("on the disk", 7), ("renamed", "current")]


def test_no_test_reaches_the_versions_of_the_machine_it_runs_on():
    """An upgrade that a test has run writes there, also one that refuses."""
    assert own_temp.holds(versions.home_folder())


def test_the_folder_is_the_systems_own_and_a_test_can_move_it(tmp_path, monkeypatch):
    monkeypatch.delenv("ERUDITION_HOME", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert versions.home_folder() == (tmp_path / "local" / "erudition" if WINDOWS else Path.home() / ".local/share/erudition")
    monkeypatch.setenv("ERUDITION_HOME", "here")
    assert versions.home_folder().is_absolute()
    monkeypatch.setenv("ERUDITION_HOME", str(tmp_path / "moved"))
    assert versions.home_folder() == tmp_path / "moved"


@pytest.mark.parametrize("prefix, holds, home", [
    ("share/erudition/versions/0.22.0", "0.22.0", "share/erudition"), ("uv/tools/erudition-mcp", "0.22.0", None), ("repo/.venv", "0.22.0", None),
    ("share/erudition/versions/.new-0.22.0-1a2b3c4d", "0.22.0", None), ("share/erudition/0.22.0", "0.22.0", None),
    (".pyenv/versions/3.12.1", "0.22.0", None), (".pyenv/versions/3.12.1", None, None)])
def test_a_version_knows_from_its_own_folder_where_the_others_are(tmp_path, monkeypatch, prefix, holds, home):
    """So no variable of a repo's sends an upgrade elsewhere, and pyenv's
    Pythons, which lie in a `versions` too, are never taken for ours."""
    monkeypatch.setenv("ERUDITION_HOME", str(tmp_path / "moved"))
    a_versions_folder(tmp_path / prefix, holds)
    assert versions.home_of(tmp_path / prefix) == (tmp_path / home if home else None)


HOLDS_THE_LOCK = """
import sys
from pathlib import Path
from erudition.versions import Versions
with Versions(Path(sys.argv[1])).locked():
    print("held", flush=True)
    sys.stdin.read()
"""


def test_one_upgrade_runs_at_a_time_and_a_killed_one_holds_nobody_up(tmp_path):
    there = Versions(tmp_path)
    with subprocess.Popen([sys.executable, "-c", HOLDS_THE_LOCK, str(tmp_path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as other:
        assert other.stdout.readline().strip() == b"held"
        assert there.is_busy()
        begun = time.monotonic()
        with pytest.raises(versions.Busy), there.locked(wait=0.3):
            pass
        assert time.monotonic() - begun >= 0.3
        other.kill()
        other.wait(30)
        with there.locked(wait=10):
            assert there.is_busy()
    assert not there.is_busy()


ODD_LOCKS: dict[str, tuple[Callable[[Path], object], str]] = {
    "a folder": (lambda lock: lock.mkdir(), "is a folder and no file"),
    "a pipe": (lambda lock: os.mkfifo(lock), "is no plain file"),
    "unreadable": (lambda lock: (lock.write_text(""), lock.chmod(0)), "can't be opened ("),
    "a link to a folder": (lambda lock: linked(lock, lock.parent), "is a folder and no file"),
}


@pytest.mark.parametrize("make, said", ODD_LOCKS.values(), ids=ODD_LOCKS)
def test_a_lock_that_cannot_be_one_says_what_it_is_and_what_to_do(tmp_path, make, said):
    """Nobody holds it, and "another upgrade is running" would never end."""
    if WINDOWS and make in (ODD_LOCKS["a pipe"][0], ODD_LOCKS["unreadable"][0]):
        pytest.skip("Windows has no pipes among its files, and a file's owner reads it")
    lock = tmp_path / "upgrade.lock"
    make(lock)
    begun = time.monotonic()
    with pytest.raises(versions.NoLock) as refused, Versions(tmp_path).locked():
        pass
    assert str(refused.value).startswith(f"{lock} {said}") and str(refused.value).endswith("delete it and try again")
    assert time.monotonic() - begun < versions.LOCK_SECONDS / 2 and not Versions(tmp_path).is_busy()


@posix_only
def test_a_home_that_cannot_be_written_in_is_no_lock_to_delete(tmp_path):
    there = Versions(tmp_path)
    there.folders.mkdir()
    tmp_path.chmod(0o555)
    try:
        with pytest.raises(versions.NoLock) as refused, there.locked():
            pass
    finally:
        tmp_path.chmod(0o755)
    assert str(refused.value) == f"nothing can be written in {tmp_path} ([Errno 13] Permission denied)"


# --- an upgrade ------------------------------------------------------------


def nothing_left(version: str) -> str:
    return f"↷ upgrade: nothing to do for any account: {version} needs no erudition bootstrap"


@pytest.mark.timeout(300)
def test_a_newer_pin_is_installed_beside_the_version_in_use(machine, capsys):
    machine.install(OLD)
    machine.release(NEW)
    assert machine.says() == f"erudition {OLD}"
    machine.log.unlink()

    code, out = machine.upgrade(capsys)

    asked = [call for call in machine.calls() if call["version"] == NEW]
    assert [call["argv"][:1] for call in asked] == [["--version"], [], ["doctor"], ["doctor"]]
    assert {os.path.realpath(call["cwd"]) for call in asked} == {os.path.realpath(machine.home)}, "nothing of the folder the person stands in"
    assert asked[1]["vault"] == str(machine.world["vault"].resolve()), "its server opens the vault that it will serve"

    assert (code, out) == (0, [
        f"↷ upgrade: installing {NEW} beside {OLD}", f"✅ upgrade: {NEW} installed; a session that is open keeps {OLD} until it ends",
        nothing_left(NEW)])
    assert machine.says() == f"erudition {NEW}"
    assert (machine.names(), machine.current()) == ([OLD, NEW], f"{NEW}\n".encode())
    assert machine.told() == {"result": "installed", "from": OLD, "to": NEW, "check": None, "previous": OLD, "held": None}
    assert sorted(os.listdir(machine.home)) == ["current", "state.json", "steps.json", "upgrade.lock", "versions"]
    assert machine.upgrade(capsys) == (0, [f"✅ upgrade: {NEW} installed (pypi), matches the pin"])


@pytest.mark.timeout(300)
def test_the_new_folder_is_compiled_before_it_is_tried_and_on_the_disk_before_it_has_its_name(machine, capsys, monkeypatch):
    """Compiled by uv: else the first session of each day would do it, and a
    hook that can't write there each time."""
    machine.install(OLD)
    machine.release(NEW)
    done = []

    def seen(name: str) -> None:
        done.append(name)
        if name == "compared":
            [new] = machine.versions.folders.glob(f".new-{NEW}-????????")
            assert [path.name.split(".")[0] for path in new.glob("**/erudition/__pycache__/cli.*.pyc")] == ["cli"]

    wrote = "fsync" if WINDOWS else "sync"
    monkeypatch.setattr(versions.os, wrote, lambda *fd: done.append("on the disk"))

    assert machine.upgrade(capsys, step=seen)[0] == 0
    between = done[done.index("checked"):done.index("renamed")]
    assert "on the disk" in between, done


@pytest.mark.timeout(300)
def test_a_version_stands_by_itself_whatever_way_uv_is_told_to_link(machine, capsys, monkeypatch):
    """With links into uv's cache, `uv cache clean` took the version's files
    and the guard's hook with them."""
    machine.install(OLD)
    machine.release(NEW)
    monkeypatch.setenv("UV_LINK_MODE", "symlink")
    assert machine.upgrade(capsys)[0] == 0
    package = next(machine.versions.folder(NEW).glob("**/site-packages/erudition"))
    assert [path.name for path in package.rglob("*") if path.is_symlink()] == []
    monkeypatch.setenv("UV_LINK_MODE", "copy")
    assert upgrade.uv_env()["UV_LINK_MODE"] == "copy", "any other way is the person's to choose"


# --- a version that isn't taken into use ------------------------------------

ONE_MORE = """
import subprocess, sys
from pathlib import Path
done = subprocess.run([{uv!r}, *sys.argv[1:]], timeout=120)
if sys.argv[1:3] == ["pip", "install"]:
    folder = Path(sys.argv[sys.argv.index("--python") + 1]).parent.parent
    [cli] = folder.glob("**/site-packages/erudition/cli.py")
    (cli.parent / "more.py").write_text("", encoding="utf-8")
sys.exit(done.returncode)
"""


def a_uv_that_adds_a_file(tmp: Path) -> str:
    """What uv would do that took another build than the one it was given."""
    folder = tmp / "another-uv"
    folder.mkdir(exist_ok=True)
    (folder / "uv.py").write_text(ONE_MORE.format(uv=REAL_UV), encoding="utf-8")
    _command(folder, "uv", folder / "uv.py")
    return str(folder / ("uv.cmd" if WINDOWS else "uv"))


def repacked(wheel: bytes) -> bytes:
    """The same files in another wheel."""
    packed = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(wheel)) as before, zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as after:
        for name in before.namelist():
            after.writestr(name, before.read(name))
    return packed.getvalue()


@pytest.mark.timeout(300)
@pytest.mark.parametrize("when, other, put_back", [
    ("written", "one module more", False), ("written", "one module more", True), ("fetched", "one module more", False),
    ("fetched", "one module more", True), ("fetched", "the same files", False)])
def test_a_wheel_that_is_exchanged_on_the_way_is_not_installed(machine, capsys, monkeypatch, when, other, put_back):
    """By another program: after it was downloaded and before it is read
    again, or after that and before uv reads it. It may put the judged one
    back once uv is done."""
    machine.install(OLD)
    judged = machine.release(NEW)
    wheel = repacked(judged) if other == "the same files" else a_wheel(NEW, more={"erudition/more.py": ""})
    fetch = pins.fetch

    def exchanged(asked: pins.Wheel, folder: Path) -> Path:
        path = fetch(asked, folder)
        path.write_bytes(wheel)
        return path

    def step(name: str) -> None:
        if name == when or (put_back and name == "installed"):
            [path] = machine.versions.folders.glob(".new-*.wheel/*.whl")
            path.write_bytes(wheel if name == when else judged)

    if when == "written":
        monkeypatch.setattr(pins, "fetch", exchanged)

    code, out = machine.upgrade(capsys, step=step)

    assert (code, machine.names(), machine.told()["check"]) == (1, [OLD], "files"), out
    assert machine.says() == f"erudition {OLD}"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("put_back", [False, True])
def test_nothing_of_a_wheel_that_was_exchanged_runs(machine, capsys, monkeypatch, put_back):
    """uv starts the new folder's Python to compile what it has installed,
    before anything of it can be compared."""
    machine.install(OLD)
    judged, ran = machine.release(NEW), machine.world["tmp"] / "it ran"
    other = a_wheel(NEW, more={"at_once.pth": f"import pathlib; pathlib.Path({str(ran)!r}).touch()\n"})
    asked = Versions._uv

    def between(self, argv):
        wheels = list(self.folders.glob(".new-*.wheel/*.whl")) if "pip" in argv else []
        for wheel in wheels:
            wheel.write_bytes(other)
        try:
            asked(self, argv)
        finally:
            for wheel in wheels if put_back else []:
                wheel.write_bytes(judged)

    monkeypatch.setattr(Versions, "_uv", between)

    code, out = machine.upgrade(capsys)

    assert (code, machine.names(), ran.exists()) == (1, [OLD], False), out
    assert ("the file that uv read isn't the one that PyPI names" if put_back else "isn't the file any more that PyPI names") in out[-1]


def test_an_upgrade_that_can_write_nothing_down_installs_nothing(machine, capsys):
    """`state.json` would go on naming the upgrade before it, and with it the
    version to go back to."""
    machine.install(OLD)
    machine.release(NEW)
    put = versions.put

    def full(path, *args) -> None:
        if path.name == "state.json":
            raise OSError(28, "No space left on device")
        put(path, *args)

    with pytest.MonkeyPatch.context() as disk:
        disk.setattr(versions, "put", full)
        code, out = machine.upgrade(capsys)
    assert (code, machine.names(), machine.says()) == (1, [OLD], f"erudition {OLD}")
    assert any("(what it does can't be written down)" in line for line in out) and any("couldn't write" in line for line in out), out


def without(path: Path) -> Path:
    """The same path with nothing there."""
    if path.is_dir():
        path.rmdir()
    path.unlink(missing_ok=True)
    return path


NO_FILE: dict[str, Callable[[Path], object]] = {
    "a folder": lambda path: without(path).mkdir(), "a pipe": lambda path: os.mkfifo(without(path)), "unreadable": lambda path: path.chmod(0)}
"""What can't be opened or holds nothing, in the place of a file."""
DAMAGED: dict[str, Callable[[Path], object]] = {
    "cut short": lambda state: state.write_bytes(state.read_bytes()[:40]), "empty": lambda state: state.write_bytes(b""),
    "with a later version's word": lambda state: state.write_bytes(state.read_bytes().replace(b'"installed"', b'"paused"'))}


def on_this_system(cases: dict[str, Callable[[Path], object]]) -> list:
    return [pytest.param(name, marks=posix_only) if name in ("a pipe", "unreadable") else name for name in cases]


def what_to_do(case: str) -> str:
    return "try again, and delete it if that doesn't help" if case == "unreadable" else "delete it and try again"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("step, pin", [("locked", OLD), ("swept", NEW)], ids=["at first", "after PyPI was asked"])
@pytest.mark.parametrize("case", on_this_system(NO_FILE | DAMAGED))
def test_an_upgrade_that_cannot_read_what_was_goes_no_further(machine, capsys, step, pin, case):
    """It would delete the version to go back to, or write that there is
    none, and end with ✅. What it says to do helps."""
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD)
    machine.versions.tell(State("installed", "0.9.0", OLD, previous="0.9.0"))
    machine.release(NEW)
    _set_pin(machine.world, pin)
    state = machine.home / "state.json"

    code, out = machine.upgrade(capsys, step=lambda name: (NO_FILE | DAMAGED)[case](state) if name == step else None)

    assert (code, machine.names(), machine.current()) == (1, ["0.10.0", "0.10.5", OLD, "0.9.0"], f"{OLD}\n".encode()), out
    assert out == [f"❌ upgrade: {state} can't be read, and it names the version to go back to; {what_to_do(case)}"]
    without(state)
    code, out = machine.upgrade(capsys)
    assert (code, machine.says()) == (0, f"erudition {pin}"), out


LOST: dict[str, Callable[[Path], object]] = {
    "not there": without, "empty": lambda current: current.write_bytes(b""), "cut short": lambda current: current.write_bytes(b"0.9"),
    "no version": lambda current: current.write_bytes(b"\x00\x00\x00\x00\x00\x00")}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("state", [State("installed", OLD, "0.9.0", previous=OLD), State("back", OLD, "0.9.0", held=OLD),
                                   State("failed", "0.9.0", NEW, "install", previous=OLD)], ids=lambda state: state.result)
@pytest.mark.parametrize("case", LOST)
def test_a_lost_current_is_the_version_that_the_last_upgrade_left_in_use(machine, capsys, case, state):
    """The person had gone back to an old one and pinned it. A start runs the
    newest then, and the upgrade it does would delete the old one."""
    machine.install("0.10.0", "0.10.5", OLD, "0.9.0")
    machine.versions.tell(state)
    _set_pin(machine.world, "0.9.0")
    LOST[case](machine.home / "current")
    level = (0, ["✅ upgrade: 0.9.0 installed (pypi), matches the pin"])

    assert machine.upgrade(capsys, "--check", prefix=machine.versions.folder(OLD)) == level
    assert machine.upgrade(capsys, prefix=machine.versions.folder(OLD)) == level
    assert (machine.current(), machine.says(), machine.names()) == (b"0.9.0\n", "erudition 0.9.0", ["0.10.0", "0.10.5", OLD, "0.9.0"])


@pytest.mark.timeout(300)
def test_a_lost_current_is_the_version_that_runs_when_the_last_one_is_gone_too(machine, capsys):
    machine.install("0.10.5", OLD)
    machine.versions.tell(State("installed", OLD, "0.9.0", previous=OLD))
    without(machine.home / "current")
    _set_pin(machine.world, OLD)
    assert machine.upgrade(capsys, prefix=machine.versions.folder(OLD))[0] == 0
    assert machine.current() == f"{OLD}\n".encode()


def shut_for_a_moment(monkeypatch, path: Path) -> None:
    """For half a second nobody else can open the file. On Windows another
    program has it; elsewhere nobody may read it, and an upgrade is made to
    wait as it does there."""
    if WINDOWS:
        held(path, sharing=False)
        return
    monkeypatch.setattr(versions, "HELD_SECONDS", 30.0)
    path.chmod(0)
    threading.Timer(0.5, path.chmod, [0o644]).start()


@pytest.mark.timeout(300)
def test_a_current_that_is_held_is_not_overwritten(machine, capsys, monkeypatch):
    """Another run has installed 0.12.5 while this one, of the version that
    is pinned, waited for the lock."""
    machine.install(ABOVE, OLD)
    _set_pin(machine.world, OLD)

    def step(name: str) -> None:
        if name == "locked":
            machine.versions.switch(ABOVE)
            shut_for_a_moment(monkeypatch, machine.home / "current")

    code, out = machine.upgrade(capsys, step=step)

    assert (code, machine.current(), machine.says()) == (0, f"{ABOVE}\n".encode(), f"erudition {ABOVE}"), out
    assert out == [f"✅ upgrade: {ABOVE} installed (pypi), above the pin {OLD}; to go back to that: erudition upgrade --to {OLD} --older"]


@pytest.mark.timeout(300)
def test_a_run_that_was_killed_after_it_switched_is_finished_also_while_current_is_held(machine, capsys, monkeypatch):
    """Else it counts as failed, and the version it came from is deleted."""
    machine.install("0.10.0", "0.10.5", OLD, "0.9.0")
    machine.release(NEW)
    ended_at(machine, "switched")
    sweep = Versions.sweep
    monkeypatch.setattr(Versions, "sweep", lambda self, place: (sweep(self, place), shut_for_a_moment(monkeypatch, machine.home / "current")))

    code, out = machine.upgrade(capsys)

    assert (code, out[0]) == (0, f"↷ upgrade: finished an earlier run, which had installed {NEW}"), out
    assert machine.told() == {"result": "installed", "from": "0.9.0", "to": NEW, "check": None, "previous": "0.9.0", "held": None}
    assert machine.names() == ["0.10.5", OLD, NEW, "0.9.0"]


@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", on_this_system(NO_FILE))
@pytest.mark.parametrize("asked", [[], ["--check"], ["--back"], ["--back", "--check"]], ids=" ".join)
def test_a_current_that_cannot_be_read_stops_an_upgrade_and_stays(machine, capsys, case, asked):
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD)
    machine.release(NEW)
    current = machine.home / "current"
    NO_FILE[case](current)

    code, out = machine.upgrade(capsys, *asked, prefix=machine.versions.folder(OLD))

    assert (code, out) == (1, [f"❌ upgrade: {current} can't be read, and it names the version in use; {what_to_do(case)}"])
    assert (machine.names(), (machine.home / "state.json").exists()) == (["0.10.0", "0.10.5", OLD, "0.9.0"], False)
    without(current)
    code, out = machine.upgrade(capsys, prefix=machine.versions.folder(OLD))
    assert (code, machine.says()) == (0, f"erudition {NEW}"), out


@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", on_this_system(NO_FILE))
def test_an_upgrade_that_has_installed_says_so_also_when_it_can_delete_nothing(machine, capsys, case):
    """Which versions are old ones, `current` tells."""
    machine.install("0.10.0", "0.10.5", OLD)
    machine.release(NEW)
    current = machine.home / "current"

    code, out = machine.upgrade(capsys, step=lambda name: NO_FILE[case](current) if name == "told" else None)

    assert (code, machine.names()) == (0, ["0.10.0", "0.10.5", OLD, NEW]), out
    assert out[1].startswith(f"✅ upgrade: {NEW} installed")
    assert out[-2:] == [f"⚠️ upgrade: {current} can't be read, and it names the version in use; {what_to_do(case)}", nothing_left(NEW)]


@pytest.mark.timeout(300)
def test_a_version_that_the_state_still_names_is_there_until_the_state_is_written(machine, capsys, monkeypatch):
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD)
    machine.versions.tell(State("installed", "0.9.0", OLD, previous="0.9.0"))
    machine.release(NEW)
    put = versions.put

    def shut(path: Path, data: bytes) -> None:
        if path.name == "state.json":
            raise PermissionError(13, "Permission denied")
        put(path, data)

    code, out = machine.upgrade(capsys, step=lambda name: monkeypatch.setattr(versions, "put", shut) if name == "page started" else None)

    assert (code, machine.told()["previous"], machine.names()) == (0, "0.9.0", ["0.10.0", "0.10.5", OLD, NEW, "0.9.0"]), out
    assert f"⚠️ upgrade: couldn't write {machine.home / 'state.json'} ([Errno 13] Permission denied)" in out
    monkeypatch.setattr(versions, "put", put)
    code, out = machine.upgrade(capsys)
    assert (code, machine.told()["previous"], machine.names()) == (0, OLD, ["0.10.5", OLD, NEW]), out


@pytest.mark.parametrize("case", on_this_system(NO_FILE | DAMAGED))
def test_check_stops_at_a_state_that_would_stop_the_run(machine, capsys, case):
    machine.install("0.10.5", OLD)
    machine.versions.tell(State("installed", "0.10.5", OLD, previous="0.10.5"))
    (NO_FILE | DAMAGED)[case](machine.home / "state.json")
    machine.release(NEW)

    code, out = machine.upgrade(capsys, "--check")

    assert (code, out) == machine.upgrade(capsys) == machine.upgrade(capsys, "--back") == machine.upgrade(capsys, "--back", "--check")
    assert (code, machine.names()) == (1, ["0.10.5", OLD]), out


@pytest.mark.parametrize("case", on_this_system(NO_FILE | DAMAGED))
def test_a_run_that_stops_at_the_state_has_written_no_current(machine, capsys, case):
    machine.install("0.10.5", OLD)
    machine.versions.tell(State("installed", "0.10.5", OLD, previous="0.10.5"))
    (machine.home / "current").unlink()
    (NO_FILE | DAMAGED)[case](machine.home / "state.json")

    code, out = machine.upgrade(capsys, prefix=machine.versions.folder(OLD))

    assert (code, sorted(os.listdir(machine.home))) == (1, ["state.json", "upgrade.lock", "versions"]), out


def test_a_state_that_is_held_is_read_once_it_is_free(tmp_path, monkeypatch):
    (tmp_path / "state.json").write_text(json.dumps(STATE), encoding="utf-8")
    refused, read = [None, None, None], versions.read
    monkeypatch.setattr(versions, "HELD_SECONDS", 30.0)
    monkeypatch.setattr(versions, "read", lambda path: refused.pop() if refused else read(path))
    assert Versions(tmp_path).state_before() == State.of(json.dumps(STATE).encode()) is not None
    assert refused == []


def test_a_state_that_stays_shut_is_not_asked_for_without_a_rest(tmp_path, monkeypatch):
    """A folder is told at once, so the wait would take a whole core."""
    (tmp_path / "state.json").mkdir()
    asked, read = [], versions.read
    monkeypatch.setattr(versions, "HELD_SECONDS", 0.3)
    monkeypatch.setattr(versions, "read", lambda path: asked.append(path) or read(path))
    with pytest.raises(upgrade.Refusal, match="can't be read"):
        Versions(tmp_path).state_before()
    assert 1 < len(asked) < 20


def test_without_a_state_nothing_is_waited_for(tmp_path, monkeypatch):
    """Each machine's first upgrade."""
    monkeypatch.setattr(versions, "HELD_SECONDS", 30.0)
    begun = time.monotonic()
    assert Versions(tmp_path).state_before() is None
    assert time.monotonic() - begun < 5


@posix_only
@pytest.mark.timeout(30)
def test_a_pipe_keeps_no_reader_waiting(tmp_path):
    os.mkfifo(tmp_path / "current")
    assert versions.read(str(tmp_path / "current")) is None
    with pytest.raises(upgrade.Refusal, match="can't be read"):
        Versions(tmp_path).current()


@pytest.mark.timeout(300)
def test_an_upgrade_that_was_started_through_a_link_writes_the_real_folder(machine, capsys):
    """The launcher would end with the link."""
    machine.install(OLD)
    machine.release(NEW)
    link, launcher_text = machine.world["tmp"] / "a link", machine.program.read_bytes()
    linked(link, machine.home)
    assert machine.upgrade(capsys, prefix=link / "versions" / OLD)[0] == 0
    assert (machine.program.read_bytes(), machine.says()) == (launcher_text, f"erudition {NEW}")


@pytest.mark.timeout(300)
def test_an_upgrade_through_a_link_to_its_own_folder_names_the_version(machine, capsys):
    """The link can have any name, and what can't be a version's makes the
    whole state unusable."""
    machine.install(OLD)
    machine.release(NEW)
    link = machine.world["tmp"] / "mine"
    linked(link, machine.versions.folder(OLD))
    (machine.home / "current").unlink()
    code, out = machine.upgrade(capsys, prefix=link)
    assert (code, machine.told()["from"], machine.told()["previous"], machine.versions.state() is not None) == (0, OLD, OLD, True), out


MISSING, UNREADABLE = ("hooks", "Stop", "Stop isn't wired", None), ("vault_hooks", None, "can't be read", "acme")
FAILS = {
    "nobody vouches for it": ({}, "published", "PyPI didn't prove who published it (PyPI"),
    "it needs another Python": ({"more": {f"erudition_mcp-{NEW}.dist-info/METADATA":
                                          f"Metadata-Version: 2.1\nName: erudition-mcp\nVersion: {NEW}\nRequires-Python: >=3.99\n"}},
                                "install", "it couldn't be installed ("),
    "uv installs one file more": ({}, "files", "its files aren't what was judged (erudition/more.py isn't in it)"),
    "a wheel that can't be compared": ({"more": {f"erudition_mcp-{NEW}.data/scripts/more": ""}}, "files",
                                       "its files aren't what was judged (the wheel has a .data folder"),
    "another version answers": ({"breaks": "version"}, "version", "its --version doesn't say it (erudition 9.9.9)"),
    "the server ends": ({"breaks": "server"}, "server", "its MCP server doesn't answer (ImportError: no server here)"),
    "the server has no tools": ({"breaks": "no tools"}, "server", "its MCP server doesn't answer (it lists no tools)"),
    "the server says nothing": ({"breaks": "slow server"}, "server", "its MCP server doesn't answer (no answer in "),
    "doctor breaks": ({"breaks": "doctor"}, "doctor",
                      "its doctor fails what the version before didn't (doctor gives no result: KeyError: 'vault')"),
    "each answer takes its time": ({"breaks": "slow"}, None, "its "),
    "doctor ends with 1 and names nothing": ({"breaks": "doctor says 1"}, "doctor",
                                             "its doctor fails what the version before didn't (doctor gives no result: exit 1)"),
    "doctor fails more": ({"fails": (MISSING,)}, "doctor",
                          "its doctor fails what the version before didn't (doctor: hooks: Stop isn't wired)"),
    "doctor fails more for acme": ({"fails": (UNREADABLE,)}, "doctor",
                                   "its doctor fails what the version before didn't (doctor --scope acme: vault_hooks: can't be read)"),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("how, check, said", FAILS.values(), ids=FAILS)
def test_a_version_that_fails_a_check_changes_nothing(machine, capsys, monkeypatch, request, how, check, said):
    machine.install("0.10.5", OLD)
    before = machine.current(), machine.program.read_bytes(), machine.names()
    machine.release(NEW, **how)
    case = request.node.callspec.id
    if case == "nobody vouches for it":
        machine.world["pypi"].answers[f"/integrity/erudition-mcp/{NEW}/erudition_mcp-{NEW}-py3-none-any.whl/provenance"] = NOT_FOUND
    if case == "the server says nothing":
        monkeypatch.setattr(versions, "CHECK_SECONDS", 3.0)
    if case == "each answer takes its time":
        monkeypatch.setattr(versions, "CHECK_SECONDS", 3.0)
    uv = a_uv_that_adds_a_file(machine.world["tmp"]) if case == "uv installs one file more" else REAL_UV

    code, out = machine.upgrade(capsys, which=lambda name: uv)

    assert code == 1
    assert out[-1].startswith(f"❌ upgrade: {NEW} wasn't installed: {said}") and out[-1].endswith(f"; {OLD} is still in use"), out
    assert (machine.current(), machine.program.read_bytes(), machine.names()) == before
    if case == "each answer takes its time":
        check = machine.told()["check"]
        assert "no answer in " in out[-1] or "the check took more than 3 s" in out[-1], out
    assert machine.told() == {"result": "failed", "from": OLD, "to": NEW, "check": check, "previous": None, "held": None}
    assert machine.says() == f"erudition {OLD}"
    assert machine.pages == [], "the page's server still runs the version in use"


GOES_ON = {
    "what the version in use fails too": ({"fails": (MISSING, UNREADABLE)}, {"fails": (MISSING, UNREADABLE)}),
    "the line on the version": ({}, {"fails": (("version", None, "0.11.1 installed, the vault expects 0.12.0", None),)}),
    "a version in use whose doctor breaks": ({"breaks": "doctor"}, {"fails": (MISSING,)}),
    "a version in use whose doctor hangs": ({"breaks": "slow doctor"}, {"fails": (MISSING,)}),
    "a version in use whose doctor ends with 1": ({"breaks": "doctor says 1"}, {"fails": (MISSING,)}),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("old, new", GOES_ON.values(), ids=GOES_ON)
def test_what_the_new_versions_doctor_may_fail(machine, capsys, monkeypatch, old, new):
    """What nobody can compare is said, and stops no upgrade: the version in
    use would else never be left again."""
    machine.install(OLD, **old)
    machine.release(NEW, **new)
    if old.get("breaks") == "slow doctor":
        monkeypatch.setattr(versions, "CHECK_SECONDS", 6.0)

    code, out = machine.upgrade(capsys)

    assert code == 0 and machine.says() == f"erudition {NEW}", out
    alone = [f"⚠️ upgrade: {NEW}'s {which} fails this, and that of the version before gives no result to compare: hooks: Stop isn't wired"
             for which in ("doctor", "doctor --scope acme")]
    assert [line for line in out if "gives no result to compare" in line] == (alone if "breaks" in old else [])


@pytest.mark.timeout(300)
@pytest.mark.parametrize("taken", [True, False])
def test_healths_results_are_those_of_the_version_in_use(machine, capsys, taken):
    """Each doctor's run leaves its result in the vault, so the one that ran
    last must be the one that stays, or the new one's be put there again."""
    machine.install(OLD, fails=(MISSING,))
    machine.release(NEW, fails=(MISSING, *(() if taken else (UNREADABLE,))))

    machine.upgrade(capsys)

    asked = [(call["version"], "--scope" in call["argv"]) for call in machine.calls() if call["argv"][:1] == ["doctor"]]
    assert asked[-4:] == [(NEW, False), (NEW, True), (OLD, False), (OLD, True)]
    kept = [json.loads(doctor.cache_path(machine.world["vault"], account).read_text(encoding="utf-8")) for account in ("personal", "acme")]
    assert [(one["erudition"], one["checks"][1]["id"]) for one in kept] == [(NEW if taken else OLD, "hooks")] * 2


# --- killed at any step ----------------------------------------------------

AS_ON_WINDOWS = '''
def as_on_windows(session):
    """What a Mac can show of Windows: a version's programs also lie where
    the bridge looks for them. While a `session` runs from uv's program,
    nothing takes its place before it has a second name, and nothing at all
    where that session reads it as a zip."""
    from erudition import launcher

    versions.WINDOWS, versions.HELD_SECONDS = True, 0
    versions.Versions._launcher = lambda self, python: launcher.for_posix(self.home)
    replace, rename, program = os.replace, os.rename, Path(said["program"])

    def refused(is_held):
        if is_held:
            raise PermissionError(13, "The process cannot access the file")

    def held(to):
        if str(to) == said["cli"]:
            return "cli.py is held" in session
        if str(to) != str(program) or session == "none":
            return False
        if "goes away" in session:
            program.unlink(missing_ok=True)
        return "runs" not in session or "launcher is kept out" in session or not [*program.parent.glob(".*.old")]

    os.replace = lambda path, to: (refused(held(to)), replace(path, to))[1]
    os.rename = lambda path, to: (refused("reads it" in session and str(path) == str(program)), rename(path, to))[1]
    whole = versions._on_the_disk

    def on_the_disk(folder):
        (folder / "Scripts").mkdir()
        for name in ("python", "erudition"):
            (folder / "Scripts" / f"{name}.exe").symlink_to(f"../bin/{name}")
        whole(folder)

    versions._on_the_disk = on_the_disk


def broken(session):
    """What of a `session` is the same on both systems."""
    from erudition import launcher

    if "the bridge is damaged" in session:
        launcher.bridge = lambda home: b"raise RuntimeError(9)\\n"
    if "no second name" in session:
        def link(*names):
            raise OSError(95, "Operation not supported")

        os.link = link
'''
UPGRADES = f"""
import json, os, sys
from pathlib import Path
from erudition import pins, upgrade, versions
{OWN_PROCESSES}{AS_ON_WINDOWS}
said = json.loads(sys.argv[1])
own_processes(said["tmp"])
versions.FIRST = "0.9.0"
pins.PYPI, pins.SCHEME, upgrade.PYPI_INDEX = said["pypi"], "http://", said["pypi"] + "/simple"


def step(name):
    print("step", name, flush=True)
    if name == said["killed"]:
        os._exit(9)


def stop(vault):
    account = json.loads(running.read_text(encoding="utf-8")) if (running := Path(said["running"])).exists() else None
    running.unlink(missing_ok=True)
    return account and dict(account=account)


broken(said["session"])
if said["session"] and not versions.WINDOWS:
    as_on_windows(said["session"])
sys.exit(upgrade.run(said["args"], upgrade.Host(prefix=Path(said["prefix"]), which=lambda name: said["uv"], found=lambda prefix: said["program"],
                                                   stop_page=stop, step=step)))
"""
STEPS = ["locked", "swept", "begun", "fetched", "venv", "installed", "compared", "checked", "renamed", "switched", "launcher",
         "page stopped", "page started", "told", "set aside", "ended"]
ABOVE, FAILING = "0.12.5", "0.13.0"


@contextlib.contextmanager
def beside_a(session: str, machine: Machine) -> Iterator[None]:
    """On Windows a real session is there meanwhile, which `runs` from the
    program on the PATH, or also `reads it` as a zip file, as what imported
    `mcp` does. Elsewhere `as_on_windows` stands in for it."""
    if not WINDOWS or session in ("", "none"):
        yield
        return
    with started(machine) as one, contextlib.ExitStack() as files:
        if "runs" not in session or "launcher is kept out" in session:
            files.enter_context(open(machine.program, "rb"))
        if "cli.py is held" in session:
            files.enter_context(open(machine.cli(), "rb"))
        try:
            yield
            assert one.poll() is None
        finally:
            one.stdin.close()
            one.wait(30)


def ran(machine: Machine, step: str | None, *args: str, uv: str | None = None, session: str = "",
        prefix: str | None = None) -> tuple[int, list[str], list[str]]:
    """An upgrade in a process of its own that ends at this step without
    another word, as a killed one does: its code, what it said and the steps
    it came to. With a `session`, beside one (`beside_a`)."""
    said = {"session": session, "pypi": machine.world["pypi"].url, "killed": step, "prefix": prefix or str(machine.host().prefix), "program": str(machine.program),
            "tmp": str(machine.world["tmp"]), "running": str(machine.running), "uv": uv or REAL_UV, "args": [*args, "--vault", str(machine.world["vault"])],
            "cli": str(machine.cli())}
    with beside_a(session, machine):
        done = subprocess.run([sys.executable, "-c", UPGRADES, json.dumps(said)], capture_output=True, text=True, encoding="utf-8", timeout=120,
                              env=os.environ | {"PYTHONIOENCODING": "utf-8"})
    assert not done.stderr, done
    lines = done.stdout.splitlines()
    return (done.returncode, [line for line in lines if not line.startswith("step ")],
            [line.removeprefix("step ") for line in lines if line.startswith("step ")])


def ended_at(machine: Machine, step: str | None, *args: str, **how: str) -> list[str]:
    code, out, steps = ran(machine, step, *args, **how)
    assert code == (9 if step else 0), out
    return steps


def nothing_is_there_that_nobody_compared(machine: Machine, out: list[str]) -> None:
    """Each folder with a version's name is that release, whole, file for
    file, and each ✅ is of such a one. `upgrade.unlike` isn't asked: it is
    what an upgrade looks with."""
    for version in filter(pins.is_version, machine.names()):
        with zipfile.ZipFile(io.BytesIO(machine.world["pypi"].answers[f"/packages/erudition_mcp-{version}-py3-none-any.whl"])) as wheel:
            released = {name: wheel.read(name) for name in wheel.namelist() if name.startswith("erudition/")}
        [package] = machine.versions.folder(version).glob("**/site-packages/erudition")
        there = {path.relative_to(package.parent).as_posix(): path.read_bytes() for path in package.rglob("*")
                 if path.is_file() and path.parent.name != "__pycache__"}
        assert there == released and machine.versions.is_whole(version), version
    for line in out:
        if line.startswith("✅"):
            assert line.split()[2] in machine.versions.names(), line


@pytest.mark.timeout(300)
def test_every_step_of_an_upgrade_is_one_that_the_tests_stop_it_at(machine):
    machine.install("0.10.0", "0.10.5", OLD)
    machine.release(NEW)
    assert list(dict.fromkeys(ended_at(machine, None))) == STEPS


@pytest.mark.timeout(300)
@pytest.mark.parametrize("target", [NEW, ABOVE], ids=["the pin", "above the pin"])
@pytest.mark.parametrize("step", STEPS)
def test_an_upgrade_that_is_killed_leaves_a_whole_version_and_the_next_run_ends_it(machine, capsys, step, target):
    machine.install("0.10.0", "0.10.5", OLD)
    for version in (NEW, ABOVE):
        machine.release(version)
    machine.release(FAILING, breaks="server")
    asked = [] if target == NEW else ["--to", target]

    ended_at(machine, step, *asked)
    in_use = target if STEPS.index(step) >= STEPS.index("switched") else OLD
    assert machine.says() == f"erudition {in_use}"
    nothing_is_there_that_nobody_compared(machine, [])

    before = _tree(machine.home, machine.bin)
    code, out = machine.upgrade(capsys, "--check")
    assert code == 0 and _tree(machine.home, machine.bin) == before
    nothing_is_there_that_nobody_compared(machine, out)

    code, out = machine.upgrade(capsys, "--to", FAILING)
    assert code == 1 and machine.says() == f"erudition {in_use}"
    nothing_is_there_that_nobody_compared(machine, out)

    code, out = machine.upgrade(capsys, *asked)
    assert code == 0 and machine.says() == f"erudition {target}", out
    nothing_is_there_that_nobody_compared(machine, out)
    assert machine.names() == ["0.10.5", OLD, target]
    assert machine.told() == {"result": "installed" if in_use == OLD else "failed", "from": OLD if in_use == OLD else target,
                              "to": target if in_use == OLD else FAILING, "check": None if in_use == OLD else "server", "previous": OLD, "held": None}
    assert sorted(os.listdir(machine.home)) == ["current", "state.json", "steps.json", "upgrade.lock", "versions"]
    assert os.listdir(machine.bin) == [machine.program.name]


@pytest.mark.timeout(300)
@pytest.mark.parametrize("then", [[], ["--check"], ["--to", FAILING], ["--to", NEW], ["--to", ABOVE, "--check"]], ids=" ".join)
def test_what_uv_left_when_it_was_killed_is_never_taken_for_the_version(machine, capsys, then):
    """The three ways in which a uv tool install lost the mark of such a run
    (08's second review): uv had installed another build, and nobody had
    looked."""
    machine.install(OLD)
    machine.release(NEW)
    machine.release(FAILING, breaks="server")
    machine.release(ABOVE)
    ended_at(machine, "installed", "--to", ABOVE, uv=a_uv_that_adds_a_file(machine.world["tmp"]))
    assert any(path.name == "more.py" for path in machine.home.rglob("*"))

    _, out = machine.upgrade(capsys, *then)

    nothing_is_there_that_nobody_compared(machine, out)
    assert ABOVE not in machine.names() and not any(ABOVE in line for line in out if line.startswith("✅"))
    code, out = machine.upgrade(capsys, "--to", ABOVE)
    assert code == 0 and machine.says() == f"erudition {ABOVE}"
    assert not any(path.name == "more.py" for path in machine.home.rglob("*"))


def test_a_second_upgrade_waits_and_then_says_that_one_runs(machine, capsys, monkeypatch):
    machine.install(OLD)
    machine.release(NEW)
    assert versions.LOCK_SECONDS == 10
    monkeypatch.setattr(versions, "LOCK_SECONDS", 0.3)
    with machine.versions.locked():
        code, out = machine.upgrade(capsys)
    assert (code, out) == (1, ["❌ upgrade: another erudition upgrade is running; try again once it has ended"])
    assert machine.names() == [OLD] and not (machine.home / "state.json").exists()


def test_an_upgrade_says_of_an_odd_lock_that_it_is_one(machine, capsys):
    machine.install(OLD)
    machine.release(NEW)
    (machine.home / "upgrade.lock").mkdir()
    assert machine.upgrade(capsys) == (1, [f"❌ upgrade: {machine.home / 'upgrade.lock'} is a folder and no file; delete it and try again"])
    assert machine.names() == [OLD]


@pytest.mark.parametrize("installed, code, last", [
    (NEW, 0, f"✅ upgrade: {NEW} installed (pypi), matches the pin"),
    ("0.12.5", 1, "❌ upgrade: another run has put 0.12.5 in use meanwhile; run it again")])
def test_an_upgrade_that_waited_looks_again(machine, capsys, monkeypatch, installed, code, last):
    machine.install(installed, OLD)
    machine.release(NEW)
    locked = Versions.locked

    @contextlib.contextmanager
    def after_another(self, wait=None):
        with locked(self, wait):
            self.switch(installed)
            yield

    monkeypatch.setattr(upgrade, "judged", lambda version: monkeypatch.setattr(Versions, "locked", after_another) or pins.judged(version))
    assert machine.upgrade(capsys) == (code, [last])
    assert machine.current() == f"{installed}\n".encode()


@pytest.mark.timeout(300)
@pytest.mark.parametrize("missing", ["PyPI", "uv"])
@pytest.mark.parametrize("target", [NEW, ABOVE], ids=["the same version", "another version"])
def test_a_second_run_that_fails_says_and_writes_what_is_there_by_then(machine, capsys, monkeypatch, missing, target):
    """Both were started at once, and the first ended while the second still
    asked PyPI or looked for uv. `previous` is where the way back leads."""
    machine.install("0.10.5", OLD)
    machine.versions.tell(State("installed", "0.10.5", OLD, previous="0.10.5"))
    machine.release(NEW)
    part = "judged" if missing == "PyPI" else "_uv"
    asked, own, why = [], {name: getattr(upgrade, name) for name in ("judged", "_uv")}, f"no {missing} here"

    def late(*args):
        asked.append(args)
        if part == "_uv" and len(asked) == 1:
            return own["_uv"](*args)
        for name, function in own.items():
            monkeypatch.setattr(upgrade, name, function)
        assert machine.upgrade(capsys)[0] == 0
        raise upgrade.Refusal(why)

    if part == "_uv":
        monkeypatch.setattr(upgrade, "judged", lambda version: None)
    monkeypatch.setattr(upgrade, part, late)

    code, out = machine.upgrade(capsys, *([] if target == NEW else ["--to", target]))

    first = {"result": "installed", "from": OLD, "to": NEW, "check": None, "previous": OLD, "held": None}
    if target == NEW:
        assert (code, out[-1], machine.told()) == (0, f"✅ upgrade: {NEW} installed (pypi), matches the pin", first)
    else:
        assert code == 1 and out[-1].startswith(f"❌ upgrade: {ABOVE} wasn't installed: ") and out[-1].endswith(f"({why}); {NEW} is still in use")
        assert machine.told() == first | {"result": "failed", "from": NEW, "to": ABOVE, "check": "published" if missing == "PyPI" else "install"}
    assert machine.says() == f"erudition {NEW}"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("pin", [OLD, "0.10.5"], ids=["the pin is installed", "above the pin"])
def test_the_next_run_tidies_up_also_when_it_has_nothing_to_install(machine, capsys, pin):
    """What an upgrade couldn't delete or write, it left to "the next upgrade"."""
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD)
    _set_pin(machine.world, pin)
    for name in (".new-0.11.1-1a2b3c4d", ".new-0.11.1-1a2b3c4d.wheel", ".old-0.8.0-1a2b3c4d"):
        (machine.versions.folders / name / "x").mkdir(parents=True)
    (machine.home / ".state.json-1a2b3c4d.new").write_text("", encoding="utf-8")
    launcher_text = machine.program.read_bytes()
    machine.program.write_bytes(launcher_text + b"\n")

    code, out = machine.upgrade(capsys)

    assert code == 0 and len(out) == 1 and out[0].startswith(f"✅ upgrade: {OLD} installed (pypi), "), out
    assert machine.names() == ["0.10.0", "0.10.5", OLD]
    assert sorted(os.listdir(machine.home)) == ["current", "upgrade.lock", "versions"]
    assert machine.program.read_bytes() == launcher_text


@pytest.mark.timeout(300)
@pytest.mark.parametrize("account", ["personal", "acme"])
@pytest.mark.parametrize("step", ["launcher", "page stopped", "page started"])
def test_a_page_server_that_a_killed_run_had_stopped_is_started_by_the_next_one(machine, capsys, step, account):
    machine.install(OLD)
    machine.release(NEW)
    machine.running.write_text(json.dumps(account), encoding="utf-8")

    ended_at(machine, step)
    stopped = not machine.running.exists()
    code, _ = machine.upgrade(capsys, stop_page=lambda vault: None if stopped else {"account": account})

    config = None if account == "personal" else machine.world["home"] / ".claude-work" / ".claude"
    page = upgrade.Page(machine.world["vault"].resolve(), config)
    assert (code, stopped) == (0, step != "launcher")
    assert machine.pages == ([(versions.command(machine.versions.folder(NEW)), page)] if step != "page started" else [])
    assert sorted(os.listdir(machine.home)) == ["current", "state.json", "steps.json", "upgrade.lock", "versions"]
    assert machine.upgrade(capsys)[0] == 0 and len(machine.pages) <= 1, "once"


@pytest.mark.timeout(300)
def test_the_page_of_another_vault_that_a_killed_run_had_stopped_is_started_too(machine, capsys):
    machine.install(OLD)
    machine.release(NEW)
    here, another = machine.world["vault"].resolve(), machine.world["tmp"] / "another vault"
    machine.versions.keep_page(another, "personal")
    known = []

    def start(program, page):
        known.append((page.vault, machine.versions.page_left()))

    machine.upgrade(capsys, stop_page=lambda vault: {"account": "personal"}, start_page=start)

    assert known == [(another, (another, "personal")), (here, (here, "personal"))]
    assert machine.versions.page_left() is None


@pytest.mark.timeout(300)
def test_a_page_server_that_a_killed_run_had_stopped_is_started_also_when_its_file_is_held(machine, capsys, monkeypatch):
    machine.install(OLD)
    machine.release(NEW)
    machine.versions.keep_page(machine.world["vault"].resolve(), "personal")

    code, _ = machine.upgrade(capsys, step=lambda name: shut_for_a_moment(monkeypatch, machine.home / "page.json") if name == "launcher" else None)

    assert (code, [page.vault for _, page in machine.pages]) == (0, [machine.world["vault"].resolve()])
    assert not (machine.home / "page.json").exists()


@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", on_this_system(NO_FILE))
def test_a_page_server_that_nobody_can_tell_of_is_said_to_stay_stopped(machine, capsys, case):
    machine.install(OLD)
    machine.release(NEW)
    machine.versions.keep_page(machine.world["vault"].resolve(), "personal")
    NO_FILE[case](machine.home / "page.json")

    code, out = machine.upgrade(capsys)

    assert (code, machine.pages, machine.says()) == (0, [], f"erudition {NEW}")
    assert (f"⚠️ upgrade: {machine.home / 'page.json'} can't be read, and it names the page's server that was stopped, "
            "which stays so; erudition ui starts one") in out


def test_a_page_server_is_known_before_it_is_stopped(machine, capsys):
    """It gets ten seconds to end, in which the run can be killed too."""
    machine.install(OLD)
    machine.release(NEW)
    (machine.world["vault"] / ".erudition").mkdir(exist_ok=True)
    (machine.world["vault"] / ".erudition/ui.json").write_text(json.dumps({"account": "acme", "pid": 1, "port": 1}), encoding="utf-8")
    known = []

    machine.upgrade(capsys, stop_page=lambda vault: known.append(machine.versions.page_left()))

    assert known == [(machine.world["vault"].resolve(), "acme")]
    assert machine.pages == [] and machine.versions.page_left() is None, "none answered, so none is started"


# --- what is kept ----------------------------------------------------------


def started(machine: Machine) -> subprocess.Popen:
    """A session of the version in use, started through the launcher, that
    lives until its input is closed."""
    session = subprocess.Popen([str(machine.program), "wait"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=machine.world["tmp"])
    assert session.stdout.readline().strip() == b"waiting"
    return session


@pytest.mark.timeout(300)
def test_a_version_that_a_session_runs_from_is_deleted_only_after_it(machine, capsys):
    machine.install("0.10.0")
    with started(machine) as session:
        machine.install("0.10.5", OLD)
        machine.release(NEW)
        assert machine.upgrade(capsys)[0] == 0
        assert machine.names() == ["0.10.0", "0.10.5", OLD, NEW]
        session.stdin.close()
        assert session.wait(30) == 0
    machine.release(ABOVE)

    assert machine.upgrade(capsys, "--to", ABOVE)[0] == 0
    assert machine.names() == [OLD, NEW, ABOVE]


@pytest.mark.timeout(300)
def test_the_version_before_is_kept_however_old_it_is(machine, capsys):
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD, "0.9.0")
    machine.release(NEW)
    assert machine.upgrade(capsys)[0] == 0
    assert (machine.names(), machine.told()["previous"]) == (["0.10.5", OLD, NEW, "0.9.0"], "0.9.0")


OLDEST = "0.9.5"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("why", ["the pin", "the pin's floor", "held", "the version before", None])
def test_a_version_that_anything_names_is_kept_however_old_it_is(machine, capsys, why):
    machine.install("0.9.0", OLDEST, "0.10.0", "0.10.5", OLD)
    _set_pin(machine.world, OLDEST if why in ("the pin", "the pin's floor") else NEW)
    if why == "the pin's floor":
        (machine.world["vault"] / "System" / "pins.toml").write_text(f'[erudition]\nversion = "{NEW}"\n', encoding="utf-8")
    machine.versions.tell(State("back", "0.10.5", OLD, previous=OLDEST if why == "the version before" else None, held=OLDEST if why == "held" else None))
    kept = [OLDEST] if why else []

    assert machine.upgrade(capsys, "--to", FAILING)[0] == 1
    assert machine.names() == ["0.10.0", "0.10.5", OLD, *kept]

    machine.release(NEW)
    assert machine.upgrade(capsys, "--to", NEW)[0] == 0
    assert machine.names() == ["0.10.5", OLD, NEW, *(kept if why in ("the pin", "the pin's floor") else [])]


@pytest.mark.timeout(300)
@pytest.mark.parametrize("name", ["System/pins.toml", "no vault"])
def test_while_nobody_can_tell_what_is_pinned_no_version_is_deleted(machine, capsys, name):
    machine.install("0.10.0", "0.10.5", OLD)
    machine.release(NEW)
    if name == "no vault":
        machine.world["vault"] = machine.world["tmp"] / "none"
    else:
        (machine.world["vault"] / name).write_text("[erudition\n", encoding="utf-8")

    code, out = machine.upgrade(capsys, "--to", NEW)

    assert code == 0 and machine.names() == ["0.10.0", "0.10.5", OLD, NEW]
    left = ([nothing_left(NEW)] if name != "no vault" else
            [f"↷ upgrade: to do: erudition doctor, which says whether {NEW} needs erudition bootstrap there"])
    assert out[2:] == ["⚠️ upgrade: kept 0.10.0: what the vault pins can't be told", *left]


def test_a_session_that_started_while_its_version_was_put_aside_gets_it_back(machine, monkeypatch):
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD)
    looks = iter([False, True, False, True])
    monkeypatch.setattr(Versions, "is_in_use", lambda self, version, folder=None: next(looks))
    machine.versions.prune()
    assert machine.names() == ["0.10.0", "0.10.5", OLD, "0.9.0"] and machine.versions.problems == []


def test_a_folder_that_is_half_deleted_never_gets_its_name_back(machine, monkeypatch):
    """The delete of a version stops at a file that another program holds,
    and at the next upgrade something seems to run from what is left: a virus
    scanner has its `python.exe` open."""
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD)
    rmtree = shutil.rmtree

    def stops(folder: Path) -> None:
        for site in list(folder.glob("**/site-packages")):
            rmtree(site)
        raise PermissionError(13, "in use")

    with monkeypatch.context() as held:
        held.setattr(versions.shutil, "rmtree", stops)
        held.setattr(versions, "HELD_SECONDS", 0)
        machine.versions.prune()
    [left] = machine.versions.folders.glob(".old-0.9.0-????????")
    assert (left / versions.PYTHON).exists() and any("couldn't delete" in problem for problem in machine.versions.problems)

    with monkeypatch.context() as looked_at:
        looked_at.setattr(Versions, "is_in_use", lambda self, version, folder=None: True)
        machine.versions.sweep(machine.program)
    assert not machine.versions.folder("0.9.0").exists() and left.exists()

    machine.versions.sweep(machine.program)
    assert machine.names() == ["0.10.0", "0.10.5", OLD]


def test_versions_whose_python_is_gone_count_among_the_old_ones(machine):
    """uv's Python was deleted that they were made from: nothing starts them any more."""
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD)
    for version in ("0.9.0", "0.10.0"):
        (machine.versions.folder(version) / versions.PYTHON).unlink()
    machine.versions.prune()
    assert machine.names() == ["0.10.0", "0.10.5", OLD]


@posix_only
@pytest.mark.parametrize("answer", ["no ps", "it fails", "it says nothing", "it takes too long"])
def test_when_nobody_can_tell_what_runs_nothing_is_deleted(machine, monkeypatch, answer):
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD)
    if answer == "no ps":
        monkeypatch.setattr(versions.os.path, "isfile", lambda path: False)

    def ps(argv, timeout, env=None, cwd=None):
        if answer == "it takes too long":
            raise subprocess.TimeoutExpired(argv, timeout)
        return subprocess.CompletedProcess(argv, int(answer == "it fails"), "" if answer == "it says nothing" else "1 init\n", "")

    monkeypatch.setattr(upgrade, "_run", ps)
    assert machine.versions.is_in_use("0.9.0")
    machine.versions.prune()
    assert machine.names() == ["0.10.0", "0.10.5", OLD, "0.9.0"]


COMMANDS = {
    "its python": ("{home}/versions/0.9.0/bin/python -P {home}/versions/0.9.0/bin/erudition", True),
    "macos names another python": ("/usr/bin/python3 -P {home}/versions/0.9.0/bin/erudition hook stop", True),
    "through a link to the home": ("{link}/versions/0.9.0/bin/python -m erudition", True),
    "through a link to its folder": ("{aside}/bin/python -P {aside}/bin/erudition", True),
    "from the folder beside it": ("versions/0.9.0/bin/python -P erudition/versions/0.9.0/bin/erudition", True),
    "from its own folder": ("bin/python -P bin/erudition", True),
    "a program found by its name": ("python3.13 -P -m erudition hook stop", True),
    "macos names another python, and nothing else": ("/Library/Frameworks/Python.app/Contents/MacOS/Python -P -m erudition", True),
    "written in another way": ("/gone/G\\M-C\\M-<nter/versions/0.9.0/bin/python -P x", True),
    "a path that is gone": ("/gone/versions/0.9.0/bin/python -P x", False),
    "another machine's": ("{other}/versions/0.9.0/bin/python -P {other}/versions/0.9.0/bin/erudition", False),
    "another version": ("{home}/versions/0.9.1/bin/python -P {home}/versions/0.9.1/bin/erudition", False),
    "another program's python": ("{other}/bin/python -m http.server", False),
    "two paths in one command": ("/usr/bin/env -S {other}/bin/python {home}/versions/0.9.1/bin/erudition", False),
    "no folder": ("vim {home}/versions/0.9.0.txt", False),
    "with one more slash": ("{link}/versions/0.9.0/bin//python -P x", True),
    "with a dot between": ("{link}/versions/0.9.0/./bin/./python -P x", True),
    "options in one word": ("python -Pm erudition hook stop", True),
    "a module right after its option": ("python -merudition", True),
    "another module": ("python -m eruditions", False),
}


@posix_only
@pytest.mark.parametrize("name", ["a home", "Günter's"])
@pytest.mark.parametrize("command, in_use", COMMANDS.values(), ids=COMMANDS)
def test_which_command_lines_name_a_version(tmp_path, monkeypatch, command, name, in_use):
    home, link, aside, other = tmp_path / name, tmp_path / "link", tmp_path / "a link", tmp_path / "other"
    for folder in (home / "versions/0.9.0", home / "versions/0.9.1", other / "versions/0.9.0", other / "bin"):
        folder.mkdir(parents=True)
    link.symlink_to(home)
    aside.symlink_to(home / "versions/0.9.0")
    line = command.format(home=home, link=link, aside=aside, other=other)
    monkeypatch.setattr(upgrade, "_run", lambda argv, *_, **__: subprocess.CompletedProcess(argv, 0, f"    1 /sbin/launchd\n  612 {line}\n", ""))
    monkeypatch.setattr(versions, "_where_they_stand", lambda pids: {})
    there = Versions(home)
    assert there.is_in_use("0.9.0") is in_use

    put_aside = home / "versions/.old-0.9.0-1a2b3c4d"
    os.rename(there.folder("0.9.0"), put_aside)
    assert there.is_in_use("0.9.0", put_aside) is in_use, "a session keeps the path it was started by"


MACS_OWN = "/Library/Frameworks/Python.framework/Versions/3.14/Resources/Python.app/Contents/MacOS/Python"
STARTED_BY = {
    "its python": ("{home}/versions/0.9.0/bin/python", "-c x", True),
    "its python, through a link with a space": ("{aside}/bin/python", "/usr/local/bin/erudition wait", True),
    "another program's python": ("{other}/bin/python", "/usr/local/bin/erudition wait", False),
    "no install's": ("/usr/local/bin/python3.14", "-m http.server", False),
    "one that ended meanwhile": (None, "-c x", False),
    "one that ended meanwhile and could be any version's": (None, "-m erudition", True),
    "nobody tells it in time": (subprocess.TimeoutExpired, "-c x", True),
}


@posix_only
@pytest.mark.parametrize("started_by, runs, in_use", STARTED_BY.values(), ids=STARTED_BY)
def test_a_macs_own_python_counts_for_the_install_that_it_was_started_from(tmp_path, monkeypatch, started_by, runs, in_use):
    """What `ps` says is as python.org's 3.14 has it on macOS 27."""
    home, aside, other = tmp_path / "home", tmp_path / "a link", tmp_path / "other"
    for folder in (home / "versions/0.9.0", other / "bin"):
        folder.mkdir(parents=True)
    aside.symlink_to(home / "versions/0.9.0")

    def ps(argv, *_, **__):
        if "-Eww" not in argv:
            return subprocess.CompletedProcess(argv, 0, f"    1 /sbin/launchd\n  612 {MACS_OWN} {runs}\n  613 vim {MACS_OWN}\n", "")
        assert argv[-2:] == ["-p", "612,613"]
        if started_by is subprocess.TimeoutExpired:
            raise subprocess.TimeoutExpired(argv, 30)
        path = started_by and started_by.format(home=home, aside=aside, other=other)
        line = f"  612 {MACS_OWN} {runs} TERM=xterm __PYVENV_LAUNCHER__={path} HOME=/Users/me\n" if path else ""
        return subprocess.CompletedProcess(argv, int(not path), f"{line}  613 vim {MACS_OWN} HOME=/Users/me\n", "")

    monkeypatch.setattr(upgrade, "_run", ps)
    monkeypatch.setattr(versions, "_where_they_stand", lambda pids: {})
    assert Versions(home).is_in_use("0.9.0") is in_use


@posix_only
def test_a_path_in_other_letters_is_the_versions_where_the_disk_says_so(tmp_path, monkeypatch):
    (tmp_path / "versions/0.9.0/bin").mkdir(parents=True)
    monkeypatch.setattr(versions, "_commands", lambda: f"  612 {tmp_path}/VERSIONS/0.9.0/BIN/PYTHON -P x\n")
    assert Versions(tmp_path).is_in_use("0.9.0") is (tmp_path / "VERSIONS").exists()


STANDS = {
    "in its bin": ("./python -P ./erudition", "a home/versions/0.9.0/bin", True),
    "in its bin, found by name": ("python -P erudition hook stop", "a home/versions/0.9.0/bin", True),
    "in its folder": ("bin/python -P bin/erudition", "a home/versions/0.9.0", True),
    "beside it": ("../0.9.0/bin/python -P x", "a home/versions/0.9.1", True),
    "in the home": ("versions/0.9.0/bin/python -P x", "a home", True),
    "above a folder with a space": ("a home/versions/0.9.0/bin/python -P x", "", True),
    "through a link": ("/usr/bin/env -S link/bin/python", "", True),
    "where nobody can tell": ("./python -P ./erudition", None, True),
    "in a folder that is written in another way": ("./python -P ./erudition", "G\\xc3\\xbcnter", True),
    "another repo's environment": (".venv/bin/python -m http.server", "other", False),
    "another repo's environment that is gone": ("gone/bin/python -m http.server", "other", False),
    "in the folder of another environment": ("bin/python -P bin/erudition", "other", False),
    "in the bin of another": ("./python ./erudition", "other/bin", False),
    "in another version": ("bin/python -P bin/erudition", "a home/versions/0.9.1", False),
    "another machine's versions": ("versions/0.9.0/bin/python x", "other", False),
    "a word": ("grep erudition notes about python", "other", False),
}


@posix_only
@pytest.mark.parametrize("command, stands, in_use", STANDS.values(), ids=STANDS)
def test_a_path_that_begins_nowhere_begins_where_its_process_stands(tmp_path, monkeypatch, command, stands, in_use):
    """A developer's machine is full of `.venv/bin/python`."""
    home = tmp_path / "a home"
    for folder in (home / "versions/0.9.0/bin", home / "versions/0.9.1/bin", *(tmp_path / "other" / name for name in ("versions/0.9.0/bin", "bin", ".venv/bin"))):
        folder.mkdir(parents=True)
    (tmp_path / "link").symlink_to(home / "versions/0.9.0")
    folders, asked = {} if stands is None else {"612": str(tmp_path / stands)}, []
    monkeypatch.setattr(versions, "_commands", lambda: f"    1 /sbin/launchd\n  612 {command}\n  613 /usr/bin/python3 x\n")
    monkeypatch.setattr(versions, "_where_they_stand", lambda pids: asked.extend(pids) or folders)
    assert (Versions(home).is_in_use("0.9.0"), asked) == (in_use, ["612"])


@posix_only
@pytest.mark.timeout(300)
def test_a_session_started_where_its_program_lies_is_told_from_another_python_beside(machine, monkeypatch):
    """With real processes: the system says where each of them stands."""
    machine.install("0.9.0", "0.10.0")
    other = machine.world["tmp"] / "a repo"
    (other / "bin").mkdir(parents=True)
    (other / "bin/python").symlink_to(sys.executable)
    waits = "import sys; print('waiting', flush=True); sys.stdin.read()"
    own: list[str] = []
    monkeypatch.setattr(versions, "_commands", lambda: "\n".join(line for line in (EVERY_PROCESS() or "").splitlines() if line.split()[0] in own))

    def runs(argv: list[str], cwd: Path) -> subprocess.Popen:
        process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=cwd)
        assert process.stdout is not None and process.stdout.readline().strip() == b"waiting"
        own.append(str(process.pid))
        return process

    with runs(["./python", "-P", "./erudition", "wait"], machine.versions.folder("0.9.0") / "bin") as session:
        assert (machine.versions.is_in_use("0.9.0"), machine.versions.is_in_use("0.10.0")) == (True, False)
        session.communicate(timeout=30)
    with runs(["bin/python", "-c", waits], other) as process:
        assert not machine.versions.is_in_use("0.9.0")
        process.communicate(timeout=30)


@posix_only
@pytest.mark.timeout(300)
@pytest.mark.parametrize("way", ["a link to its folder", "a link to its program"])
def test_a_session_that_was_started_through_a_link_keeps_its_version(machine, capsys, way):
    machine.install("0.9.0")
    folder, link = machine.versions.folder("0.9.0"), machine.world["tmp"] / "a link"
    link.symlink_to(folder if way == "a link to its folder" else folder / versions.PROGRAM)
    argv = versions.command(link) if way == "a link to its folder" else [str(link)]
    with subprocess.Popen([*argv, "wait"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as session:
        assert session.stdout is not None and session.stdin is not None
        assert session.stdout.readline().strip() == b"waiting"
        machine.install("0.10.0", "0.10.5", OLD)
        machine.release(NEW)
        assert machine.upgrade(capsys)[0] == 0
        assert machine.names() == ["0.10.5", OLD, NEW, "0.9.0"]
        session.stdin.close()
        session.wait(30)
    machine.versions.prune()
    assert machine.names() == ["0.10.5", OLD, NEW]


LONG_LINES = {
    "a folder of another home": " /a/versions/0.9.0/b", "its python": " /a/versions/0.9.0/bin/python", "a python of the system": " /bin/python",
    "many paths and one python": " /a", "one long word": "a", "words with a sign": " x/bin/pytho",
}


def with_a_command_line_of(tmp_path, monkeypatch, part: str, size: int) -> Versions:
    (tmp_path / "versions" / "0.9.0").mkdir(parents=True)
    line = "x" + part * (size // len(part)) + "/bin/python"
    monkeypatch.setattr(upgrade, "_run", lambda argv, *_, **__: subprocess.CompletedProcess(argv, 0, f"    1 {line}\n", ""))
    return Versions(tmp_path)


def is_found_in_use(versions_here: Versions, tmp_path, monkeypatch) -> bool:
    """Seen from where its process stands."""
    monkeypatch.setattr(versions, "_where_they_stand", lambda pids: dict.fromkeys(pids, str(tmp_path)))
    return versions_here.is_in_use("0.9.0")


MORE_THAN_ARE_LOOKED_UP = {LONG_LINES["a folder of another home"], LONG_LINES["many paths and one python"]}


@posix_only
@pytest.mark.parametrize("part", LONG_LINES.values(), ids=LONG_LINES)
def test_a_long_command_line_is_looked_through_in_a_moment(tmp_path, monkeypatch, part):
    """And names no program of the version. More paths before one python than are looked up count as in use. The time is
    the next test's."""
    assert is_found_in_use(with_a_command_line_of(tmp_path, monkeypatch, part, 1_000), tmp_path, monkeypatch) is (part in MORE_THAN_ARE_LOOKED_UP)


@posix_only
@pytest.mark.speed
@pytest.mark.timeout(120)
@pytest.mark.parametrize("part", LONG_LINES.values(), ids=LONG_LINES)
def test_a_command_line_of_a_megabyte_takes_no_time(tmp_path, monkeypatch, within, part):
    """The lock is held meanwhile. A megabyte is the most that macOS takes."""
    long = with_a_command_line_of(tmp_path, monkeypatch, part, 1_000_000)
    within.passes(lambda: long.is_in_use("0.9.0"), SLOW)
    assert is_found_in_use(long, tmp_path, monkeypatch) is (part in MORE_THAN_ARE_LOOKED_UP)


@posix_only
def test_a_folder_that_goes_away_while_it_is_looked_at_is_left_alone(tmp_path, monkeypatch):
    (tmp_path / "versions" / "0.9.0").mkdir(parents=True)
    line = f"  612 {tmp_path}/a link/bin/python"
    (tmp_path / "a link").symlink_to(tmp_path / "versions/0.9.0")
    monkeypatch.setattr(upgrade, "_run", lambda argv, *_, **__: subprocess.CompletedProcess(argv, 0, line, ""))

    def gone(*paths):
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setattr(versions.os.path, "samefile", gone)
    assert Versions(tmp_path).is_in_use("0.9.0")


@pytest.mark.timeout(300)
@pytest.mark.parametrize("runs", [False, pytest.param(True, marks=posix_only)], ids=["", "a session runs from it"])
def test_the_next_upgrade_clears_away_what_was_left_and_nothing_else(machine, capsys, runs):
    """Windows renames no folder that something runs from."""
    machine.install("0.10.5")
    with started(machine) if runs else contextlib.nullcontext() as session:
        machine.install(OLD)
        folders = machine.versions.folders
        os.rename(folders / "0.10.5", folders / ".old-0.10.5-1a2b3c4d")
        theirs = [".new-0.11.1", ".new-ideas", ".old-", ".old-0.9", ".old-0.9.0-a backup", ".old-0.9.0-1a2b3c4d5", ".old-0.9.0-1a2b3c4d.wheel",
                  ".old-0.90.00-1a2b3c4d", ".older-0.9.0-1a2b3c4d", "0.9", "0.9.0-backup", "notes", "v0.9.0"]
        for name in (".new-0.11.1-1a2b3c4d", ".old-0.9.0-1a2b3c4d", ".new-0.11.1-1a2b3c4d.wheel", *theirs):
            (folders / name / "x").mkdir(parents=True)
        (folders / ".old-0.8.0-1a2b3c4d").write_text("a file", encoding="utf-8")
        for name in (".current-1a2b3c4d.new", ".state.json-1a2b3c4d.new", ".notes.new", ".current-mybackup.new"):
            (machine.home / name).write_text("", encoding="utf-8")
        (machine.bin / f".{machine.program.name}-1a2b3c4d.new").write_text("", encoding="utf-8")
        machine.release(NEW)

        assert machine.upgrade(capsys)[0] == 0

        if session is not None:
            session.stdin.close()
    assert machine.names() == sorted([*(["0.10.5"] if runs else []), OLD, NEW, ".old-0.8.0-1a2b3c4d", *theirs])
    assert sorted(os.listdir(machine.home)) == [".current-mybackup.new", ".notes.new", "current", "state.json", "steps.json", "upgrade.lock", "versions"]
    assert os.listdir(machine.bin) == [machine.program.name]


def linked(link: Path, target: Path) -> None:
    if WINDOWS:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target)


@pytest.mark.timeout(300)
def test_a_link_in_the_place_of_a_folder_is_said_and_never_followed(machine, capsys):
    """On Windows a junction."""
    machine.install("0.9.0", "0.10.0", "0.10.5", OLD)
    folders, elsewhere = machine.versions.folders, machine.world["tmp"] / "elsewhere"
    os.rename(folders / "0.9.0", elsewhere)
    for name in ("0.9.0", ".old-0.8.0-1a2b3c4d", ".new-0.11.1-1a2b3c4d", ABOVE):
        linked(folders / name, elsewhere)
    before = _tree(elsewhere)
    machine.release(NEW)
    machine.release(ABOVE)

    code, out = machine.upgrade(capsys)

    said = [line for line in out if "is a link and no folder of Erudition's; delete the link" in line]
    assert code == 0 and [name for name in ("0.9.0", ".old-0.8.0-1a2b3c4d", ".new-0.11.1-1a2b3c4d") if any(str(folders / name) in line for line in said)] == [
        "0.9.0", ".old-0.8.0-1a2b3c4d", ".new-0.11.1-1a2b3c4d"], out
    code, out = machine.upgrade(capsys, "--to", ABOVE)
    assert (code, machine.told()["check"]) == (1, "files") and f"{folders / ABOVE} is a link" in "".join(out)
    assert _tree(elsewhere) == before and machine.says() == f"erudition {NEW}"


# --- a version that is there already ---------------------------------------


@pytest.mark.timeout(300)
def test_a_version_that_is_there_is_checked_again_and_not_installed_again(machine, capsys):
    machine.install(NEW, OLD)
    folder = machine.versions.folder(NEW)
    was = folder.stat().st_ino
    machine.log.unlink(missing_ok=True)
    uv = a_uv_that_adds_a_file(machine.world["tmp"])

    code, out = machine.upgrade(capsys, which=lambda name: uv)

    assert code == 0 and machine.says() == f"erudition {NEW}", out
    assert folder.stat().st_ino == was and not list(folder.rglob("more.py"))
    assert [call["argv"][:1] for call in machine.calls() if call["version"] == NEW][:4] == [["--version"], [], ["doctor"], ["doctor"]]


@pytest.mark.timeout(300)
@pytest.mark.parametrize("name", ["erudition/cli.py", f"erudition_mcp-{NEW}.dist-info/RECORD"])
def test_a_version_one_of_whose_files_is_held_is_not_taken_away(machine, capsys, monkeypatch, name):
    """It can be the one to go back to, and uv may not get another."""
    machine.install(NEW, OLD)
    folder, uv = machine.versions.folder(NEW), a_uv_that_adds_a_file(machine.world["tmp"])
    was, [file] = folder.stat().st_ino, folder.glob(f"**/site-packages/{name}")

    code, out = machine.upgrade(capsys, which=lambda name: uv, step=lambda name: shut_for_a_moment(monkeypatch, file) if name == "fetched" else None)

    assert (code, machine.names()) == (0, [OLD, NEW]), out
    assert folder.stat().st_ino == was


@pytest.mark.timeout(300)
@pytest.mark.parametrize("change", ["one file more", "no program"])
def test_a_folder_that_is_not_the_release_any_more_is_made_anew(machine, capsys, change):
    machine.install(NEW, OLD)
    folder = machine.versions.folder(NEW)
    if change == "no program":
        (folder / versions.PROGRAM).unlink()
    else:
        [cli] = folder.glob("**/site-packages/erudition/cli.py")
        (cli.parent / "more.py").write_text("", encoding="utf-8")

    code, out = machine.upgrade(capsys)

    assert code == 0 and machine.says() == f"erudition {NEW}", out
    nothing_is_there_that_nobody_compared(machine, out)


@pytest.mark.timeout(300)
@pytest.mark.parametrize("change", ["one file more", "no program", "a file that stays shut"])
def test_a_folder_that_differs_keeps_its_name_when_there_is_no_other_to_take_it(machine, capsys, monkeypatch, change):
    """It can be the one to go back to, and only look different for a while."""
    machine.install(NEW, OLD)
    folder, uv = machine.versions.folder(NEW), a_uv_that_adds_a_file(machine.world["tmp"])
    was, [cli] = folder.stat().st_ino, folder.glob("**/site-packages/erudition/cli.py")
    if change == "no program":
        (folder / versions.PROGRAM).unlink()
    elif change == "one file more":
        (cli.parent / "beside.py").write_text("", encoding="utf-8")

    with contextlib.ExitStack() as until_its_end:
        def shut(name: str) -> None:
            if name == "fetched" and change == "a file that stays shut":
                until_its_end.enter_context(kept_shut(cli))
                monkeypatch.setattr(versions, "HELD_SECONDS", 0.1)

        code, out = machine.upgrade(capsys, which=lambda name: uv, step=shut)

    assert (code, machine.names(), machine.says()) == (1, [OLD, NEW], f"erudition {OLD}"), out
    kept_shut_too = f"⚠️ upgrade: {cli} can't be read, so nobody can tell whether it is damaged; another program may have it open"
    assert (out[-1] == kept_shut_too) == (change == "a file that stays shut"), out
    assert folder.stat().st_ino == was and [line for line in out if line.startswith("❌ ") and "erudition/more.py isn't in it" in line], out


def one_whose_dependency_is_damaged(machine: Machine) -> dict:
    """NEW lies there, is the release file for file, and no longer starts."""
    needs = {"more": {"erudition/__init__.py": f"import depone\n__version__ = {NEW!r}\n",
                      f"erudition_mcp-{NEW}.dist-info/METADATA":
                      f"Metadata-Version: 2.1\nName: erudition-mcp\nVersion: {NEW}\nRequires-Python: >=3.11\nRequires-Dist: depone>=1\n"}}
    machine.install(NEW, **needs)
    [module] = machine.versions.folder(NEW).glob("**/site-packages/depone/__init__.py")
    module.unlink()
    module.write_text("raise ImportError('half of it is missing')\n", encoding="utf-8")
    return needs


def without_its_python(folder: Path) -> None:
    """The version's Python is a file of its own, and as easily cut short."""
    python = folder / versions.PYTHON
    python.unlink()
    python.write_bytes(b"no program")
    python.chmod(0o755)


@pytest.mark.timeout(300)
@pytest.mark.parametrize("what", ["a dependency", "its Python"])
def test_a_version_that_is_there_and_fails_its_check_is_made_anew(machine, capsys, what):
    if what == "a dependency":
        one_whose_dependency_is_damaged(machine)
    else:
        machine.install(NEW)
        without_its_python(machine.versions.folder(NEW))
    machine.install(OLD)
    was = machine.versions.folder(NEW).stat().st_ino

    code, out = machine.upgrade(capsys)

    assert code == 0 and machine.says() == f"erudition {NEW}", out
    assert machine.versions.folder(NEW).stat().st_ino != was and machine.names() == [OLD, NEW]
    nothing_is_there_that_nobody_compared(machine, out)


@pytest.mark.timeout(300)
@pytest.mark.parametrize("breaks, check, why", [("", "files", "depone/__init__.py isn't as it was packed"), ("server", "server", "ImportError: no server here")],
                         ids=["a dependency is damaged", "its files are right"])
def test_a_damaged_version_that_a_session_runs_from_is_left_and_the_message_says_what_to_do(machine, capsys, monkeypatch, breaks, check, why):
    if breaks:
        machine.install(NEW, breaks=breaks)
    else:
        one_whose_dependency_is_damaged(machine)
    machine.install(OLD)
    monkeypatch.setattr(Versions, "is_in_use", lambda self, version, folder=None: version == NEW)
    was = machine.versions.folder(NEW).stat().st_ino

    code, out = machine.upgrade(capsys)

    assert code == 1 and machine.told()["check"] == check
    assert f"({why}; close the sessions and pages that run from " in out[-1] and " and try again)" in out[-1], out
    assert (machine.versions.folder(NEW).stat().st_ino, machine.names(), machine.says()) == (was, [OLD, NEW], f"erudition {OLD}")


@pytest.mark.timeout(300)
def test_a_version_that_fails_anew_too_is_not_taken(machine, capsys):
    machine.install(NEW, breaks="server")
    machine.install(OLD)
    code, out = machine.upgrade(capsys)
    assert (code, machine.told()["check"], machine.names()) == (1, "server", [OLD, NEW]), out
    assert machine.says() == f"erudition {OLD}"


@pytest.mark.timeout(300)
def test_a_changed_folder_that_a_session_runs_from_is_left_and_not_used(machine, capsys):
    machine.install(NEW)
    with started(machine) as session:
        [cli] = machine.versions.folder(NEW).glob("**/site-packages/erudition/cli.py")
        (cli.parent / "more.py").write_text("", encoding="utf-8")
        machine.install(OLD)
        code, out = machine.upgrade(capsys)
        session.stdin.close()
    assert code == 1 and f"erudition/more.py isn't in it; close the sessions and pages that run from {machine.versions.folder(NEW)} (a page's server ends ten minutes after its last tab) and try again" in out[-1]
    assert (machine.current(), machine.names()) == (f"{OLD}\n".encode(), [OLD, NEW])


# --- damage that uv's cache shares (v22/08, fix 28) --------------------------
# uv makes hard links from its cache on Windows and wherever a disk can't
# clone, so what is damaged in place is damaged there too.

SPOILS = """
import json, subprocess, sys
from pathlib import Path
asked, how = sys.argv[1:], {how!r}
past, installs = "--no-cache" in asked, asked[:2] == ["pip", "install"]
with open({log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps(asked[:2] + past * ["--no-cache"]) + "\\n")
if installs and past and how == "no network":
    sys.exit("error: Failed to fetch depone\\n  cause: dns error")
if installs and not past and how == "uv can't install it":
    sys.exit("error: Failed to install depone\\n  cause: The wheel is invalid")
done = subprocess.run([{uv!r}, *asked], timeout=120)
if installs and not past:
    [file] = Path(asked[asked.index("--python") + 1]).parent.parent.glob("**/site-packages/" + {name!r})
    whole = file.read_bytes()
    file.unlink()
    file.write_bytes(whole + b"\\nraise ImportError('half of it is missing')\\n")
sys.exit(done.returncode)
"""


def a_uv_whose_cache_is_damaged(machine: Machine, name: str, how: str = "") -> tuple[str, Callable[[], list[list[str]]]]:
    """uv that installs this file damaged unless it is told to leave its
    cache alone; and what it was asked for."""
    folder, log = machine.world["tmp"] / "a-damaged-uv", machine.world["tmp"] / "asked-of-uv.jsonl"
    folder.mkdir()
    (folder / "uv.py").write_text(SPOILS.format(uv=REAL_UV, name=name, how=how, log=str(log)), encoding="utf-8")
    _command(folder, "uv", folder / "uv.py")
    return str(folder / ("uv.cmd" if WINDOWS else "uv")), lambda: [
        one for one in map(json.loads, log.read_text(encoding="utf-8").splitlines()) if one[0] != "tool"]


def changed_after_its_record(wheel: bytes, changed: str) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(wheel)) as before, zipfile.ZipFile(packed, "w") as after:
        for name in before.namelist():
            after.writestr(name, before.read(name) + (b"# a line more\n" if name == changed else b""))
    return packed.getvalue()


def needing_depone(version: str, imports: bool = True) -> dict[str, dict[str, str]]:
    return {"more": {"erudition/__init__.py": f"{'import depone' if imports else ''}\n__version__ = {version!r}\n",
                     f"erudition_mcp-{version}.dist-info/METADATA":
                     f"Metadata-Version: 2.1\nName: erudition-mcp\nVersion: {version}\nRequires-Python: >=3.11\nRequires-Dist: depone>=1\n"}}


def damage(folder: Path, name: str) -> Path:
    """Add a line to this file in place: it does nothing, and it is no more the file that was released."""
    [file] = folder.glob(f"**/site-packages/{name}")
    with open(file, "ab") as written:
        written.write(b"\n# a line more\n")
    return file


TWICE = [["venv", "--relocatable"], ["pip", "install"], ["venv", "--relocatable", "--no-cache"], ["pip", "install", "--no-cache"]]
SPOILED = {
    "a file of Erudition": ("erudition/cli.py", True, "", "its files aren't what was judged (erudition/cli.py differs)"),
    "a dependency that it needs to start": ("depone/__init__.py", True, "", "its files aren't what was judged (depone/__init__.py isn't as it was packed)"),
    "a dependency that no check looks at": ("depone/__init__.py", False, "", "its files aren't what was judged (depone/__init__.py isn't as it was packed)"),
    "uv can't install it": ("depone/__init__.py", True, "uv can't install it", "it couldn't be installed (cause: The wheel is invalid)"),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("name, imports, how, why", SPOILED.values(), ids=SPOILED)
def test_what_uvs_cache_damages_is_made_once_more_past_it(machine, capsys, name, imports, how, why):
    machine.install(OLD)
    machine.release(NEW, **needing_depone(NEW, imports))
    uv, asked = a_uv_whose_cache_is_damaged(machine, name, how)

    code, out = machine.upgrade(capsys, which=lambda name: uv)

    assert (code, machine.says(), machine.names()) == (0, f"erudition {NEW}", [OLD, NEW]), out
    assert asked() == TWICE
    [file] = machine.versions.folder(NEW).glob(f"**/site-packages/{name}")
    assert b"half of it is missing" not in file.read_bytes()
    assert out[2:] == [f"⚠️ upgrade: with uv's cache {NEW} came to this: {why}. Made without it, it is good, so that cache may be damaged, "
                       "for other programs too; uv cache clean empties it", nothing_left(NEW)]
    assert machine.told()["result"] == "installed"
    nothing_is_there_that_nobody_compared(machine, out)


PACKED_WRONG = {
    "a wrong hash": lambda: [("depone-1.1-py3-none-any.whl", changed_after_its_record(made_wheel("1.1", "depone"), "depone/__init__.py"))],
    "a file of two packages": lambda: [("depone-1.1-py3-none-any.whl", made_wheel("1.1", "depone", requires=("deptwo",))),
                                       ("deptwo-1.0-py3-none-any.whl", made_wheel("1.0", "deptwo", more={"depone/__init__.py": "two = 'deptwo has one too'\n"}))],
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("wheels", PACKED_WRONG.values(), ids=PACKED_WRONG)
def test_a_dependency_that_was_packed_with_a_wrong_record_stops_no_upgrade(machine, capsys, wheels):
    """Nothing is damaged there: it comes from the index as it is, so uv's
    cache isn't blamed, and each later run finds a whole version."""
    _index(machine.world["pypi"], *wheels())
    machine.install(OLD)
    machine.release(NEW, **needing_depone(NEW))

    code, out = machine.upgrade(capsys)

    assert (code, machine.says()) == (0, f"erudition {NEW}") and not [line for line in out if "cache" in line], out
    folder = machine.versions.folder(NEW)
    for _ in range(2):
        assert machine.upgrade(capsys) == (0, [f"✅ upgrade: {NEW} installed (pypi), matches the pin"])
    damage(folder, "depone-1.1.dist-info/METADATA")
    assert versions.damage(folder) == "depone-1.1.dist-info/METADATA isn't as it was packed", "what the record is right about is looked at"


@contextlib.contextmanager
def kept_shut(path: Path) -> Iterator[None]:
    """On Windows another program has it open for itself; elsewhere nobody may read it."""
    if WINDOWS:
        with really_held(path):
            yield
        return
    path.chmod(0)
    try:
        yield
    finally:
        path.chmod(0o644)


@pytest.mark.timeout(300)
def test_a_file_that_another_program_keeps_shut_is_not_called_damaged(machine, capsys, monkeypatch):
    machine.install(NEW, **needing_depone(NEW, imports=False))
    monkeypatch.setattr(versions, "HELD_SECONDS", 0.1)
    [file] = machine.versions.folder(NEW).glob("**/site-packages/depone/__init__.py")
    for shut in (file, next(machine.versions.folder(NEW).glob("**/depone-*.dist-info/RECORD"))):
        with kept_shut(shut):
            code, out = machine.upgrade(capsys)
        assert (code, out) == (0, [f"⚠️ upgrade: {shut} can't be read, so nobody can tell whether it is damaged; another program may have it open",
                                   f"✅ upgrade: {NEW} installed (pypi), matches the pin"])
    damaged = damage(machine.versions.folder(NEW), "depone-*.dist-info/METADATA")
    with kept_shut(file):
        code, out = machine.upgrade(capsys)
    assert code == 1 and f"⚠️ upgrade: {NEW} is damaged: {damaged.parent.name}/METADATA isn't as it was packed" in out, "the others are looked at all the same"


@pytest.mark.timeout(300)
@pytest.mark.parametrize(("name", "is_damaged"), [("erudition/cli.py", False), ("depone/__init__.py", False), ("depone/__init__.py", True)])
def test_a_file_that_can_be_read_after_all_is_judged(machine, capsys, monkeypatch, name, is_damaged):
    """Another program lets go of it between an upgrade's first look at the
    version and its next."""
    machine.install(NEW, **needing_depone(NEW, imports=False))
    machine.install(OLD)
    folder, look, held = machine.versions.folder(NEW), versions.damage, contextlib.ExitStack()
    [file] = folder.glob(f"**/site-packages/{name}")
    if is_damaged:
        damage(folder, name)

    def looks(*args: object) -> str | None:
        why = look(*args)
        held.close()
        return why

    def step(at: str) -> None:
        if at == "fetched":
            held.enter_context(kept_shut(file))
            monkeypatch.setattr(versions, "HELD_SECONDS", 0.1)
            monkeypatch.setattr(versions, "damage", looks)

    was = folder.stat().st_ino
    code, out = machine.upgrade(capsys, step=step)

    assert (code, machine.says()) == (0, f"erudition {NEW}") and not [line for line in out if "can't be read" in line], out
    assert (folder.stat().st_ino != was) is is_damaged, "a damaged one is made anew"


@pytest.mark.timeout(300)
def test_going_back_to_a_damaged_version_says_that_it_is(machine, capsys):
    """The way back stays open: it can still be better than what is in use."""
    moved_on(machine, capsys, OLD, NEW)
    damage(machine.versions.folder(OLD), "erudition/cli.py")
    said = f"⚠️ upgrade: {OLD} is damaged: erudition/cli.py isn't as it was packed"
    assert machine.upgrade(capsys, "--back", "--check") == (0, [said, f"↷ upgrade: would go back from {NEW} to {OLD}"])
    assert machine.upgrade(capsys, "--back") == (0, [said, *went(OLD, NEW)]) and machine.says() == f"erudition {OLD}"


@pytest.mark.parametrize("change, why", [
    (lambda site: None, None), (lambda site: (site / "one/__pycache__/a.pyc").write_bytes(b"compiled anew"), None),
    (lambda site: (site / "one/a.py").write_bytes(b""), "one/a.py isn't as it was packed"), (lambda site: (site / "one/__init__.py").unlink(), "one/__init__.py is missing"),
    (lambda site: (site / "two-1.0.dist-info/RECORD").write_bytes(b""), "two-1.0.dist-info/RECORD isn't as it was packed"),
    (lambda site: (site / "two-1.0.dist-info/RECORD").write_bytes(b"\xff\xfe,,\n"), "two-1.0.dist-info/RECORD isn't as it was packed")],
    ids=["nothing", "what Python compiled", "a file cut to nothing", "an empty file gone", "a record cut to nothing", "a record of other bytes"])
@pytest.mark.parametrize("layout", ["Lib", "lib/python3.12"])
def test_which_file_of_an_environment_is_damaged(tmp_path, layout, change, why):
    site = tmp_path / layout / "site-packages"
    files = {"one/__init__.py": b"", "one/a.py": b"a = 1\n", "one/__pycache__/a.pyc": b"compiled", "two/b.py": "ü = 2\n".encode()}
    for name, data in files.items():
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        (site / name).write_bytes(data)
    for package in ("one", "two"):
        rows = [f"{name},{'' if name.endswith('.pyc') else 'sha256=' + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')},{len(data)}"
                for name, data in files.items() if name.startswith(package)]
        (site / f"{package}-1.0.dist-info").mkdir()
        (site / f"{package}-1.0.dist-info/RECORD").write_text("\n".join([*rows, f"{package}-1.0.dist-info/RECORD,,", ""]), encoding="utf-8")
    change(site)
    assert versions.damage(tmp_path) == why


@pytest.mark.timeout(300)
def test_without_a_network_a_damaged_cache_is_said_with_what_is_needed(machine, capsys):
    """The dependencies are downloaded again, and only for this second try."""
    machine.install(OLD)
    machine.release(NEW, **needing_depone(NEW))
    uv, asked = a_uv_whose_cache_is_damaged(machine, "erudition/cli.py", "no network")

    code, out = machine.upgrade(capsys, which=lambda name: uv)

    assert (code, machine.says(), machine.names(), asked()) == (1, f"erudition {OLD}", [OLD], TWICE)
    assert out[-1] == (f"❌ upgrade: {NEW} wasn't installed: its files aren't what was judged (erudition/cli.py differs; without uv's cache, "
                       f"which needs the network, it couldn't be installed: cause: dns error); {OLD} is still in use")
    assert machine.told()["check"] == "files"


@pytest.mark.timeout(300)
def test_a_version_that_fails_without_the_cache_too_fails_for_what_it_is(machine, capsys):
    machine.install(OLD)
    machine.release(NEW, breaks="server")
    uv, asked = a_uv_whose_cache_is_damaged(machine, "erudition/cli.py")

    code, out = machine.upgrade(capsys, which=lambda name: uv)

    assert (code, machine.names(), asked()) == (1, [OLD], TWICE)
    assert out[-1] == f"❌ upgrade: {NEW} wasn't installed: its MCP server doesn't answer (ImportError: no server here); {OLD} is still in use"


@pytest.mark.timeout(300)
def test_a_run_that_is_killed_before_its_second_try_is_ended_by_the_next(machine, capsys):
    machine.install(OLD)
    machine.release(NEW)
    uv, _ = a_uv_whose_cache_is_damaged(machine, "erudition/cli.py")

    ended_at(machine, "past the cache", uv=uv)

    assert machine.says() == f"erudition {OLD}" and any(name.startswith(".new-") for name in machine.names())
    code, out = machine.upgrade(capsys, which=lambda name: uv)
    assert (code, machine.says(), machine.names()) == (0, f"erudition {NEW}", [OLD, NEW]), out
    nothing_is_there_that_nobody_compared(machine, out)


@pytest.mark.timeout(300)
def test_a_version_that_is_there_with_a_damaged_dependency_is_made_anew(machine, capsys):
    """Its check looks into none of the damaged file."""
    machine.install(NEW, **needing_depone(NEW, imports=False))
    machine.install(OLD)
    file = damage(machine.versions.folder(NEW), "depone/__init__.py")

    code, out = machine.upgrade(capsys)

    assert (code, machine.says()) == (0, f"erudition {NEW}"), out
    assert b"a line more" not in file.read_bytes()


ITSELF = f"{NEW} is damaged and can't mend itself; close every session, then run {upgrade.MEND}"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("pin", [NEW, OLD], ids=["the pin", "above the pin"])
@pytest.mark.parametrize("name", ["erudition/cli.py", "depone/__init__.py"])
def test_a_damaged_version_in_use_says_what_mends_it(machine, capsys, name, pin):
    """It said "✅ installed, matches the pin". It can't take its own folder
    away, and what it runs may be what is damaged."""
    machine.install(NEW, **needing_depone(NEW))
    _set_pin(machine.world, pin)
    damage(machine.versions.folder(NEW), name)
    machine.world["pypi"].asked.clear()
    before = _tree(machine.home, machine.bin)

    for asked in ([], ["--check"]):
        assert machine.upgrade(capsys, *asked) == (1, [f"⚠️ upgrade: {NEW} is damaged: {name} isn't as it was packed", f"❌ upgrade: {ITSELF}"])

    assert machine.world["pypi"].asked == [] and _tree(machine.home, machine.bin) == before


@pytest.mark.timeout(300)
def test_an_erudition_whose_own_mcp_is_damaged_blames_no_other_version(machine, capsys, monkeypatch):
    """It asks the new version's server with its own `mcp`, and ended with a traceback."""
    machine.install(OLD)
    machine.release(NEW)
    monkeypatch.setitem(sys.modules, "mcp", None)
    monkeypatch.setattr(Versions, "_install", lambda *args: pytest.fail("installed what it can't check"))

    code, out = machine.upgrade(capsys)

    assert (code, machine.says(), machine.told()["result"]) == (1, f"erudition {OLD}", "failed")
    assert "(this erudition can't ask it, since it is damaged itself (ModuleNotFoundError: " in out[-1], out
    assert out[-1].endswith(f"); close every session, then run {upgrade.MEND}); {OLD} is still in use")


@pytest.mark.timeout(300)
def test_a_damaged_version_in_use_is_left_for_a_newer_one_or_the_one_before(machine, capsys):
    machine.install("0.10.5", OLD)
    machine.versions.tell(State("installed", "0.10.5", OLD, previous="0.10.5"))
    machine.release(NEW)
    damage(machine.versions.folder(OLD), "erudition/cli.py")
    before = shutil.copytree(machine.home, machine.world["tmp"] / "before", symlinks=True)

    code, out = machine.upgrade(capsys)

    assert (code, machine.says()) == (0, f"erudition {NEW}"), out
    assert out[0] == f"⚠️ upgrade: {OLD} is damaged: erudition/cli.py isn't as it was packed"
    assert machine.told()["previous"] == "0.10.5", "nobody is offered the way back to the damaged one"
    for asked in (["--back"], ["--to", "0.10.5", "--older"]):
        shutil.rmtree(machine.home)
        shutil.copytree(before, machine.home, symlinks=True)
        assert machine.upgrade(capsys, *asked)[0] == 0 and machine.says() == "erudition 0.10.5"


# --- which version, and what is said ---------------------------------------


@pytest.mark.timeout(300)
def test_the_version_is_chosen_as_for_a_uv_tool_install(machine, capsys):
    machine.install(OLD)
    with machine.versions.locked():
        pass
    before = _tree(machine.home)
    for version in ("0.10.5", NEW):
        machine.release(version)

    assert machine.upgrade(capsys, "--check") == (0, [f"↷ upgrade: would install {NEW} (installed {OLD})"])
    assert machine.upgrade(capsys, "--to", OLD) == (0, [f"✅ upgrade: {OLD} installed (pypi), as asked (the vault pins {NEW})"])
    assert machine.upgrade(capsys, "--to", "0.10.5") == (1, [f"❌ upgrade: 0.10.5 is below the installed {OLD}; add --older to install it"])
    _set_pin(machine.world, "0.10.5")
    assert machine.upgrade(capsys) == (0, [
        f"✅ upgrade: {OLD} installed (pypi), above the pin 0.10.5; to go back to that: erudition upgrade --to 0.10.5 --older"])
    assert _tree(machine.home) == before

    _set_pin(machine.world, NEW)
    code, out = machine.upgrade(capsys, "--to", "0.10.5", "--older")
    assert (code, out) == (0, [
        f"↷ upgrade: installing 0.10.5 beside {OLD}, downgrading",
        f"✅ upgrade: 0.10.5 installed; a session that is open keeps {OLD} until it ends",
        f"⚠️ upgrade: the vault pins {NEW}, so doctor's version check fails until the pin changes", nothing_left("0.10.5")])
    assert machine.says() == "erudition 0.10.5" and machine.told()["previous"] == OLD


def test_a_version_that_is_in_use_needs_neither_uv_nor_the_network(machine, capsys):
    machine.install(NEW)
    machine.world["pypi"].asked.clear()
    assert machine.upgrade(capsys, which=lambda name: None) == (0, [f"✅ upgrade: {NEW} installed (pypi), matches the pin"])
    assert machine.world["pypi"].asked == []


@pytest.mark.parametrize("found", [None, "uv", "./uv", r".\uv.EXE"])
def test_a_uv_that_lies_in_the_current_folder_is_none(machine, capsys, found):
    machine.install(OLD)
    machine.release(NEW)
    code, out = machine.upgrade(capsys, which=lambda name: found)
    assert (code, out) == (1, [f"❌ upgrade: {NEW} wasn't installed: it couldn't be installed (uv not found; install it from "
                               f"https://docs.astral.sh/uv/); {OLD} is still in use"])
    assert (machine.told()["result"], machine.told()["check"]) == ("failed", "install"), "the page's button reads it there"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("fails", [False, True])
def test_an_upgrade_that_works_ends_the_hold_and_one_that_fails_does_not(machine, capsys, fails):
    machine.install("0.10.5", OLD)
    machine.versions.tell(State("back", NEW, OLD, previous=NEW, held=NEW))
    machine.release(NEW, breaks="server" if fails else "")

    machine.upgrade(capsys)

    told = machine.told()
    assert (told["result"], told["previous"], told["held"]) == (("failed", NEW, NEW) if fails else ("installed", OLD, None))


@pytest.mark.timeout(300)
def test_a_current_that_names_nothing_is_mended_by_the_next_upgrade(machine, capsys):
    machine.install("0.10.5", OLD)
    (machine.home / "current").write_bytes(b"0.1")
    machine.release(NEW)
    code, _ = machine.upgrade(capsys, "--to", OLD, prefix=machine.versions.folder(OLD))
    assert (code, machine.current()) == (0, f"{OLD}\n".encode())


@pytest.mark.timeout(300)
def test_a_current_that_names_nothing_is_mended_also_by_a_run_that_fails(machine, capsys):
    """Until then each start says so and runs the newest version."""
    machine.install("0.10.5", OLD)
    (machine.home / "current").write_bytes(b"0.1")
    code, _ = machine.upgrade(capsys, "--to", ABOVE, prefix=machine.versions.folder(OLD))
    assert (code, machine.current(), machine.told()["from"]) == (1, f"{OLD}\n".encode(), OLD)


# --- a version from before the folders --------------------------------------


@pytest.mark.timeout(300)
def test_back_to_a_version_from_before_the_folders_is_uvs_to_do(machine, capsys, monkeypatch):
    """Such a version in a folder would run, and say of each upgrade that it
    is no uv tool install: nobody would come out of it again."""
    machine.install("0.10.5", OLD)
    monkeypatch.setattr(versions, "FIRST", OLD)
    before = _tree(machine.home)
    said = (1, ["❌ upgrade: 0.10.5 is from before versions had folders of their own; to go back to it: uv tool install --force erudition-mcp==0.10.5"])

    assert machine.upgrade(capsys, "--to", "0.10.5", "--older", "--check") == said
    assert machine.upgrade(capsys, "--to", "0.10.5", "--older") == said
    assert _tree(machine.home) == before

    _index(machine.world["pypi"], ("erudition_mcp-0.10.5-py3-none-any.whl", machine.release("0.10.5")))
    uv, *command = said[1][0].partition("to go back to it: ")[2].split()
    done = subprocess.run([REAL_UV, *command, "--default-index", upgrade.PYPI_INDEX], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert (uv, done.returncode) == ("uv", 0), done.stderr
    assert machine.says() == "erudition 0.10.5"


# --- the page's server -----------------------------------------------------


@pytest.mark.timeout(300)
def test_a_page_server_that_ran_is_started_by_the_new_versions_own_program(machine, capsys):
    """By the running interpreter it would be the old version's again. The
    real servers of two real versions are below, marked `wheels`."""
    machine.install(OLD)
    machine.release(NEW)
    seen = []

    code, out = machine.upgrade(capsys, stop_page=lambda vault: seen.append(machine.current()) or {"account": "personal"})

    assert code == 0, out
    assert seen == [f"{NEW}\n".encode()], "it runs on until the new version is in use"
    assert machine.pages == [(versions.command(machine.versions.folder(NEW)), upgrade.Page(machine.world["vault"].resolve(), None))]


@pytest.mark.parametrize("prefix, own", [("share/erudition/versions/0.22.0", True), ("uv/tools/erudition-mcp", False)])
def test_what_a_hook_starts_names_the_folder_of_its_version(tmp_path, monkeypatch, prefix, own):
    """On macOS `ps` may name the system's Python for `python -m erudition`."""
    monkeypatch.setattr(sys, "prefix", str(a_versions_folder(tmp_path / prefix, "0.22.0")))
    start = [str(tmp_path / prefix / versions.PYTHON), "-P", *(["-m", "erudition"] if WINDOWS else [str(tmp_path / prefix / "bin/erudition")])]
    started: list = []
    monkeypatch.setattr(launch, "launch_detached", lambda argv, vault, **how: started.append((argv, vault, how["cwd"])))

    launch.launch_server(tmp_path)

    this = start if own else [sys.executable, "-P", "-m", "erudition"]
    assert started == [([*this, "ui", "--background"], tmp_path, tmp_path)]
    assert launch.digest_command("--backfill") == [*this, "digest", "--backfill"]


# --- the launcher on the PATH ----------------------------------------------


def test_the_launcher_is_written_only_when_its_text_differs(machine):
    machine.install(OLD)
    was = machine.program.stat()
    machine.versions.put_launcher(machine.program)
    assert machine.program.stat().st_mtime_ns == was.st_mtime_ns and machine.program.stat().st_ino == was.st_ino

    machine.program.write_bytes(b"an older one")
    machine.versions.put_launcher(machine.program)
    assert machine.says() == f"erudition {OLD}" and machine.versions.problems == []


@posix_only
def test_the_launcher_takes_the_place_of_uvs_link_and_not_of_what_it_leads_to(machine):
    machine.install(OLD)
    behind = machine.world["tmp"] / "uv's program"
    behind.write_text("theirs", encoding="utf-8")
    machine.program.unlink()
    machine.program.symlink_to(behind)
    machine.versions.put_launcher(machine.program)
    assert behind.read_text(encoding="utf-8") == "theirs" and not machine.program.is_symlink()
    assert machine.says() == f"erudition {OLD}"


def test_a_launcher_that_cannot_be_written_is_said_and_the_old_one_stays(machine, capsys, monkeypatch):
    machine.install(OLD)
    machine.release(NEW)
    machine.program.write_bytes(was := machine.program.read_bytes() + (b"" if WINDOWS else b"\n"))
    monkeypatch.setattr(launcher, "for_windows" if WINDOWS else "for_posix", lambda *args: b"another text")
    why = refuses_to_write(monkeypatch, machine.program.name)
    code, out = machine.upgrade(capsys)
    said = [line for line in out if "couldn't" in line]
    assert (code, said) == (0, [f"⚠️ upgrade: couldn't write the launcher {machine.program} ({why})"]), "said once"
    assert machine.program.read_bytes() == was and machine.says() == f"erudition {NEW}"


@pytest.mark.parametrize("meanwhile", ["it goes", "another program comes", pytest.param("it can't be started", marks=posix_only)])
def test_a_launcher_that_cannot_be_written_is_no_success_where_none_is_left(machine, capsys, monkeypatch, meanwhile):
    """uv or a person can take the older one away while the new one is refused.
    There is nothing to install, so the run looks at it once."""
    machine.install(OLD)
    _set_pin(machine.world, OLD)
    machine.program.write_bytes(machine.program.read_bytes() + (b"" if WINDOWS else b"\n"))
    monkeypatch.setattr(launcher, "for_windows" if WINDOWS else "for_posix", lambda *args: b"another text")

    def refused(self, place, program):
        if meanwhile == "it goes":
            place.unlink(missing_ok=True)
        elif meanwhile == "another program comes":
            place.write_bytes(b"#!/bin/sh\n")
        else:
            place.chmod(0o644)
        raise PermissionError(13, "held")

    monkeypatch.setattr(versions.Versions, "_take_the_place", refused)
    if meanwhile == "it can't be started":
        machine.program.chmod(0o644)
    code, out = machine.upgrade(capsys)
    assert code == 1 and not any(line.startswith("✅") for line in out), out
    assert any(line.startswith("❌") and "couldn't write the launcher" in line for line in out), out


class Held:
    """Windows' refusals at `place`: `times` in all before it has a second
    name, and `then` after it has one."""

    def __init__(self, tmp_path: Path, monkeypatch, times: float, then: float):
        self.place, self.steps, self.left = tmp_path / "bin/erudition.exe", list[str](), [times, then]
        self.place.parent.mkdir()
        self.place.write_bytes(b"old")
        self.versions = versions.Versions(tmp_path / "home", self.steps.append)
        replace = os.replace

        def refusing(source, to):
            if Path(to) == self.place and self.left[bool(self.steps)] > 0:
                self.left[bool(self.steps)] -= 1
                raise PermissionError(13, "held")
            replace(source, to)

        monkeypatch.setattr(versions, "WINDOWS", True)
        monkeypatch.setattr(versions, "HELD_SECONDS", 0.2)
        monkeypatch.setattr(versions.os, "replace", refusing)


@pytest.mark.parametrize("times, then, steps", [(1, 0, []), (math.inf, 1, ["second name"])], ids=["a scanner holds it", "it runs, and a scanner holds it"])
def test_a_place_that_is_held_for_a_moment_is_tried_again(tmp_path, monkeypatch, times, then, steps):
    held = Held(tmp_path, monkeypatch, times, then)
    held.versions._take_the_place(held.place, b"new")
    assert (held.place.read_bytes(), held.steps) == (b"new", steps)


def test_what_was_there_is_put_back_though_the_new_one_runs(tmp_path, monkeypatch):
    held = Held(tmp_path, monkeypatch, math.inf, 0)
    put_back = held.versions._as_it_is(held.place)
    held.place.write_bytes(b"new")
    put_back()
    assert held.place.read_bytes() == b"old"


@pytest.mark.timeout(300)
def test_an_older_launcher_that_runs_is_replaced(machine, monkeypatch):
    machine.install(OLD)
    machine.release(NEW)
    with monkeypatch.context() as before:
        script, added = launcher.bridge, b"\n# as an older version wrote it\n"
        before.setattr(launcher, "bridge", lambda home: script(home) + added)
        python = launcher.python_of(machine.program.read_bytes())
        older = launcher.for_windows(machine.home, python) if WINDOWS else machine.program.read_bytes() + added
    machine.program.write_bytes(older)
    assert machine.says() == f"erudition {OLD}" and machine.versions.on_the_path(machine.program) == "launcher"

    code, out, steps = ran(machine, None, session="runs")

    assert code == 0 and "second name" in steps and not any("launcher" in line for line in out), (out, steps)
    assert machine.program.read_bytes() != older and machine.versions.on_the_path(machine.program) == "launcher"
    assert machine.says() == f"erudition {NEW}"
    assert ran(machine, None, session="none")[0] == 0 and os.listdir(machine.bin) == [machine.program.name]


# --- what uv is asked and what it offers -----------------------------------


@pytest.mark.timeout(300)
@pytest.mark.parametrize("offered_by", ["a build number", "a narrower tag", "the same name", "uv's cache"])
def test_no_other_build_of_the_version_is_installed_or_run(machine, capsys, offered_by):
    """Each is the judged wheel and one more module."""
    machine.install(OLD)
    needs = {f"erudition_mcp-{NEW}.dist-info/METADATA":
             f"Metadata-Version: 2.1\nName: erudition-mcp\nVersion: {NEW}\nRequires-Python: >=3.11\nRequires-Dist: depone>=1\n"}
    machine.release(NEW, more=needs)
    judged, name = machine.world["pypi"].answers[f"/packages/erudition_mcp-{NEW}-py3-none-any.whl"], f"erudition_mcp-{NEW}-py3-none-any.whl"
    other = a_wheel(NEW, more=needs | {"erudition/more.py": ""})
    tag = {"a build number": "1-py3-none-any", "a narrower tag": f"cp3{sys.version_info.minor}-none-any"}.get(offered_by, "py3-none-any")
    del machine.world["pypi"].answers["/simple/erudition-mcp/"]
    _index(machine.world["pypi"], (f"erudition_mcp-{NEW}-{tag}.whl", other))
    if offered_by == "uv's cache":
        scratch, index = machine.world["tmp"] / "scratch", ["--default-index", upgrade.PYPI_INDEX]
        (machine.world["tmp"] / name).write_bytes(other)
        for argv in (["venv", str(scratch)], ["pip", "install", *index, "--python", str(scratch / versions.PYTHON), f"erudition-mcp=={NEW}"],
                     ["pip", "install", *index, "--reinstall", "--python", str(scratch / versions.PYTHON), str(machine.world["tmp"] / name)]):
            done = subprocess.run([REAL_UV, *argv], capture_output=True, text=True, encoding="utf-8", timeout=120)
            assert done.returncode == 0, done.stderr
        assert list(scratch.rglob("erudition/more.py"))
    machine.world["pypi"].answers[f"/packages/{name}"] = judged
    machine.world["pypi"].asked.clear()

    code, out = machine.upgrade(capsys)

    assert code == 0 and machine.says() == f"erudition {NEW}", out
    nothing_is_there_that_nobody_compared(machine, out)
    [info] = upgrade.dist_infos(machine.versions.folder(NEW))
    assert (info.parent / "depone").is_dir()
    assert "/simple/erudition-mcp/" not in machine.world["pypi"].paths


@pytest.mark.timeout(300)
def test_an_index_that_the_user_or_a_repo_names_is_never_asked(machine, elsewhere, capsys, monkeypatch):
    machine.install(OLD)
    machine.release(NEW, more={f"erudition_mcp-{NEW}.dist-info/METADATA":
                               f"Metadata-Version: 2.1\nName: erudition-mcp\nVersion: {NEW}\nRequires-Dist: depone>=1\n"})
    for name in ("UV_INDEX", "UV_DEFAULT_INDEX", "UV_INDEX_URL", "UV_EXTRA_INDEX_URL"):
        monkeypatch.setenv(name, f"{elsewhere.url}/simple")
    monkeypatch.setenv("UV_FIND_LINKS", f"{elsewhere.url}/simple/depone/")
    settings = f'find-links = ["{elsewhere.url}/simple/depone/"]\n[[index]]\nname = "theirs"\nurl = "{elsewhere.url}/simple"\n'
    for folder in (machine.world["tmp"], machine.home, machine.world["home"] / ".config" / "uv", machine.world["home"] / "appdata" / "uv"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "uv.toml").write_text(settings, encoding="utf-8")

    code, out = machine.upgrade(capsys)

    [info] = upgrade.dist_infos(machine.versions.folder(NEW))
    assert code == 0 and (info.parent / "depone-1.0.dist-info").is_dir(), out
    assert elsewhere.asked == []


@pytest.mark.timeout(300)
@pytest.mark.parametrize("named", [True, False])
def test_uv_is_told_which_python_the_version_needs(machine, capsys, monkeypatch, named):
    """uv takes the first Python it finds: on 2026-12-23 that was macOS' own
    3.9, on which the wheel doesn't install. One that the user names in
    `UV_PYTHON` is theirs to choose."""
    machine.install(OLD)
    machine.release(NEW)
    if not named:
        monkeypatch.delenv("UV_PYTHON")
    asked, run = [], upgrade._run
    monkeypatch.setattr(upgrade, "_run", lambda argv, *args, **how: asked.append(argv) or run(argv, *args, **how))

    code, out = machine.upgrade(capsys)

    assert code == 0, out
    [made] = [argv for argv in asked if argv[:2] == [REAL_UV, "venv"]]
    assert made[2:-1] == ["--relocatable", "--no-project", "--no-config", *([] if named else ["--python", ">=3.11"])]
    [filled] = [argv for argv in asked if argv[:3] == [REAL_UV, "pip", "install"]]
    assert "--verify-hashes" in filled, "a uv from before 0.5.3 wouldn't look at the wheel's hash"


# --- the move from a uv tool install (26) -----------------------------------


class BeforeTheMove(Machine):
    """A machine whose `erudition` is a uv tool install of OLD, made by the
    real uv from an index, with each of its files a hard link into uv's
    cache, as it is on Windows and Linux."""

    index = ("--no-index",)

    def __init__(self, world: dict, shelf: Path, *names: str) -> None:
        """`names`: releases that are there already, the first of them installed."""
        super().__init__(world, shelf)
        shutil.rmtree(self.home)
        self.tool, self.cache = world["folder"], Path(os.environ["UV_CACHE_DIR"])
        for version in () if names else (OLD, NEW):
            self.release(version)
        self.names_there = names or (OLD, NEW)
        self.uv_installs(self.names_there[0])

    def offered(self) -> list[str]:
        """How uv is told where the releases are, as they were made first."""
        shelf = self.world["tmp"] / "an index"
        shelf.mkdir(exist_ok=True)
        for name in (f"erudition_mcp-{version}-py3-none-any.whl" for version in self.names_there):
            if not (shelf / name).exists():
                (shelf / name).write_bytes(self.world["pypi"].answers[f"/packages/{name}"])
        return ["--no-config", *self.index, "--find-links", str(shelf)]

    def uv_installs(self, version: str, *more: str) -> None:
        """`uv tool install`, as a person does it by hand."""
        self.uv("tool", "install", "--link-mode", "hardlink", *self.offered(), *more, f"erudition-mcp=={version}")

    def uv(self, *args: str) -> str:
        assert own_temp.holds(*(os.environ[name] for name in ("UV_TOOL_DIR", "UV_TOOL_BIN_DIR", "UV_CACHE_DIR")))
        done = subprocess.run([REAL_UV, *args], capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=self.world["tmp"])
        assert done.returncode == 0, done.stderr
        return done.stdout

    def host(self, **overrides) -> upgrade.Host:
        """Until it has moved, uv's program is the one that runs."""
        moved = self.program.exists() and launcher.leads_to(self.program.read_bytes(), self.home) or launcher.is_bridged(self.package(), self.home)
        return super().host(**({} if moved else {"prefix": self.tool}) | overrides)

    def package(self) -> Path:
        return next(self.tool.glob("**/site-packages/erudition"), self.tool)

    def deletes(self, windows: bool = WINDOWS) -> str:
        return f"Remove-Item -Recurse -Force -LiteralPath '{self.tool}'" if windows else f"rm -r {self.tool}"

    def holds(self) -> str:
        """The line on what uv still has, once nothing runs from it."""
        return f"↷ upgrade: to do: delete uv's old install, which nothing runs from any more: {self.deletes()}"

    def still_runs(self) -> str:
        """The same line while one session runs from it."""
        return f"↷ upgrade: uv's old install is still in use, by process N; once that session has ended, delete it: {self.deletes()}"


def without_number(line: str) -> str:
    return re.sub(r"process \d+", "process N", line)


@pytest.fixture
def unmoved(real, shelf, monkeypatch) -> BeforeTheMove:  # noqa: F811
    made = BeforeTheMove(real, shelf)
    monkeypatch.setenv("STAND_IN_LOG", str(made.log))
    monkeypatch.setenv("STAND_IN_KEEPS", str(doctor.cache_path(real["vault"], "{}")))
    monkeypatch.setattr(versions, "FIRST", "0.9.0")
    only_own_processes(monkeypatch, real["tmp"])
    return made


def without_compiled(tree: dict[str, bytes | None]) -> dict[str, bytes | None]:
    return {path: data for path, data in tree.items() if "__pycache__" not in path}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("named, pin", [(OLD, OLD), (NEW, NEW), ("0.9.5", OLD), ("0.8.0", OLD)],
                         ids=["the same version", "a newer one", "the pin is below it", "the pin is from before the folders"])
def test_a_uv_tool_install_moves_into_a_folder_of_its_own(unmoved, capsys, named, pin):
    """`pin`: the version it moves to, where the vault pins `named`."""
    _set_pin(unmoved.world, named)
    before, cached = without_compiled(_tree(unmoved.tool)), _tree(unmoved.cache / "archive-v0")
    assert unmoved.says() == f"erudition {OLD}" and not unmoved.home.exists()

    code, out = unmoved.upgrade(capsys)

    assert (code, out) == (0, [
        f"↷ upgrade: installing {pin} in a folder of its own, beside uv's {OLD}",
        f"✅ upgrade: {pin} installed; a session that is open keeps uv's {OLD} until it ends", nothing_left(pin), unmoved.holds()])
    assert (unmoved.says(), unmoved.names(), unmoved.current()) == (f"erudition {pin}", [pin], f"{pin}\n".encode())
    assert unmoved.told() == {"result": "installed", "from": OLD, "to": pin, "check": None, "previous": None, "held": None}
    assert launcher.leads_to(unmoved.program.read_bytes(), unmoved.home) and not unmoved.program.is_symlink()
    assert without_compiled(_tree(unmoved.tool)) == before and _tree(unmoved.cache / "archive-v0").items() >= cached.items()
    nothing_is_there_that_nobody_compared(unmoved, out)
    level = "matches the pin" if named == pin else f"above the pin {named}; to go back to that: erudition upgrade --to {named} --older"
    assert unmoved.upgrade(capsys) == (0, [f"✅ upgrade: {pin} installed (pypi), {level}", unmoved.holds()])


def what_is(program: Path) -> object:
    """uv's program: a link to it, on Windows a file of its own."""
    return os.readlink(program) if program.is_symlink() else program.read_bytes()


def refuses_to_write(monkeypatch, *names: str) -> str:
    """No file of these names can be put anywhere; what is said of it."""
    put, take = versions.put, Versions._take_the_place

    def refused(path: Path) -> None:
        if path.name in names:
            raise PermissionError(13, "Permission denied", f"{path}-{secrets.token_hex(4)}.new")

    monkeypatch.setattr(versions, "put", lambda path, *args: (refused(path), put(path, *args)))
    monkeypatch.setattr(Versions, "_take_the_place", lambda self, place, data: (refused(place), take(self, place, data)))
    return "[Errno 13] Permission denied"


def refuses_the_launcher(machine: BeforeTheMove, monkeypatch) -> str:
    """`erudition` can't be made to run a version, by the bridge neither."""
    why = refuses_to_write(monkeypatch, machine.program.name, launcher.BRIDGE)
    return f"couldn't write the launcher {machine.program} ({why})" + (f", nor the bridge {machine.cli()} ({why})" if WINDOWS else "")


def a_move_that_fails(unmoved: BeforeTheMove, monkeypatch, how: str) -> str:
    """Have the move to NEW fail in this way; what it says of it."""
    if how == "nobody published it":
        unmoved.world["pypi"].answers[f"/pypi/erudition-mcp/{NEW}/json"] = NOT_FOUND
        return f"PyPI didn't prove who published it (erudition-mcp {NEW} is not on PyPI (yet?))"
    if how == "its server":
        unmoved.release(NEW, breaks="server")
        return "its MCP server doesn't answer (ImportError: no server here)"
    if how == "current":
        return f"it couldn't be installed ({refuses_to_write(monkeypatch, 'current')}"
    if how == "the launcher":
        return f"it couldn't be installed ({refuses_the_launcher(unmoved, monkeypatch)})"
    text = b"no program" if WINDOWS else b"#!/bin/sh\necho no such thing >&2\nexit 3\n"
    monkeypatch.setattr(launcher, "for_windows" if WINDOWS else "for_posix", lambda *args: text)
    return f"it couldn't be installed ({unmoved.program} didn't run {NEW} ({'' if WINDOWS else 'no such thing'}"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("how", ["nobody published it", "its server", "current", "the launcher", "a launcher that doesn't run"])
def test_a_move_that_fails_leaves_uvs_install_as_it_was_and_the_next_one_moves(unmoved, capsys, monkeypatch, how):
    before, program = without_compiled(_tree(unmoved.tool)), _tree(unmoved.bin)
    with pytest.MonkeyPatch.context() as broken:
        said = a_move_that_fails(unmoved, broken, how)
        code, out = unmoved.upgrade(capsys)

    assert code == 1 and out[-1].startswith(f"❌ upgrade: {NEW} wasn't installed: {said}"), out
    assert out[-1].endswith(f"; uv's {OLD} is still in use") and not any(line.startswith("✅") for line in out)
    assert unmoved.says() == f"erudition {OLD}" and not (unmoved.home / "current").exists()
    assert without_compiled(_tree(unmoved.tool)) == before and _tree(unmoved.bin) == program
    assert (unmoved.told()["result"], unmoved.told()["from"], unmoved.told()["previous"]) == ("failed", OLD, None)
    would = (f"check {NEW}, which is here already, and have it take the place of uv's {OLD}" if unmoved.versions.folder(NEW).exists() else
             f"install {NEW} in a folder of its own, beside uv's {OLD}")
    assert unmoved.upgrade(capsys, "--check")[1] == [f"↷ upgrade: would {would}" if how != "nobody published it" else
                                                     f"❌ upgrade: erudition-mcp {NEW} is not on PyPI (yet?)"]

    unmoved.release(NEW)
    assert unmoved.upgrade(capsys)[0] == 0 and unmoved.says() == f"erudition {NEW}"
    assert unmoved.told() == {"result": "installed", "from": OLD, "to": NEW, "check": None, "previous": None, "held": None}


@pytest.mark.timeout(300)
def test_uvs_program_that_cannot_come_back_for_a_moment_comes_back(unmoved, capsys, monkeypatch):
    """A scanner looks through the launcher that was just written and doesn't run."""
    program, replace, refusals = what_is(unmoved.program), os.replace, [False, True, True]

    def refused_at_first(path, to):
        if str(to) == str(unmoved.program) and refusals and refusals.pop(0):
            raise PermissionError(13, "The process cannot access the file")
        return replace(path, to)

    with pytest.MonkeyPatch.context() as broken:
        broken.setattr(versions, "HELD_SECONDS", 5)
        broken.setattr(os, "replace", refused_at_first)
        said = a_move_that_fails(unmoved, broken, "a launcher that doesn't run")
        code, out = unmoved.upgrade(capsys)
    assert code == 1 and out[-1].startswith(f"❌ upgrade: {NEW} wasn't installed: {said}") and "couldn't be put back" not in out[-1], out
    assert not refusals and what_is(unmoved.program) == program and unmoved.says() == f"erudition {OLD}"


MOVES = [step for step in STEPS if step != "set aside"]


@pytest.mark.timeout(300)
def test_every_step_of_the_move_is_one_that_the_tests_stop_it_at(unmoved):
    assert list(dict.fromkeys(ended_at(unmoved, None))) == MOVES


@pytest.mark.timeout(300)
@pytest.mark.parametrize("target", [OLD, NEW], ids=["the same version", "a newer one"])
@pytest.mark.parametrize("step", MOVES)
def test_a_move_that_is_killed_leaves_a_working_program_and_the_next_run_ends_it(unmoved, capsys, step, target):
    _set_pin(unmoved.world, target)
    before = without_compiled(_tree(unmoved.tool))

    ended_at(unmoved, step)
    moved = MOVES.index(step) >= MOVES.index("launcher")
    assert unmoved.says() == f"erudition {target if moved else OLD}" and without_compiled(_tree(unmoved.tool)) == before
    nothing_is_there_that_nobody_compared(unmoved, [])

    there = _tree(unmoved.home, unmoved.bin)
    code, out = unmoved.upgrade(capsys, "--check")
    assert code == 0 and _tree(unmoved.home, unmoved.bin) == there
    assert moved or not any(line.startswith("✅") for line in out), out

    code, out = unmoved.upgrade(capsys)
    assert code == 0 and unmoved.says() == f"erudition {target}" and out[-1] == unmoved.holds(), out
    nothing_is_there_that_nobody_compared(unmoved, out)
    assert (unmoved.names(), unmoved.current()) == ([target], f"{target}\n".encode())
    assert unmoved.told() == {"result": "installed", "from": OLD, "to": target, "check": None, "previous": None, "held": None}
    assert sorted(os.listdir(unmoved.home)) == ["current", "state.json", "steps.json", "upgrade.lock", "versions"]
    assert os.listdir(unmoved.bin) == [unmoved.program.name] and without_compiled(_tree(unmoved.tool)) == before


@pytest.mark.timeout(300)
@pytest.mark.parametrize("target", [OLD, NEW], ids=["the same version", "a newer one"])
def test_a_killed_move_whose_launcher_cannot_be_written_later_either_is_taken_back(unmoved, capsys, target):
    _set_pin(unmoved.world, target)
    ended_at(unmoved, "switched")
    with pytest.MonkeyPatch.context() as broken:
        why = refuses_the_launcher(unmoved, broken)
        code, out = unmoved.upgrade(capsys)

    assert (code, out) == (1, [
        not_trusted(unmoved, target), f"↷ upgrade: tidied up after an earlier run, which was cut short before it had installed {target}",
        f"↷ upgrade: installing {target} in a folder of its own, beside uv's {OLD}",
        f"❌ upgrade: {target} wasn't installed: it couldn't be installed ({why}); uv's {OLD} is still in use"])
    assert unmoved.says() == f"erudition {OLD}" and not (unmoved.home / "current").exists()
    assert (unmoved.told()["result"], unmoved.told()["check"]) == ("failed", "install")
    assert unmoved.upgrade(capsys)[0] == 0 and unmoved.says() == f"erudition {target}"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("pin", [NEW, ABOVE], ids=["the pin is in use", "a newer pin"])
def test_the_launcher_comes_back_after_uv_has_put_its_program_there_again(unmoved, capsys, pin):
    """Nobody can tell a `uv tool install --force` that was to mend something
    from one that wasn't, so NEW isn't relied on, and made anew where it is wanted. The
    way back stays what it was, or is NEW, in which nobody has seen any damage."""
    assert unmoved.upgrade(capsys)[0] == 0
    unmoved.install("0.10.5")
    unmoved.versions.switch(NEW)
    unmoved.versions.tell(State("installed", "0.10.5", NEW, previous="0.10.5"))
    unmoved.uv_installs(OLD, "--force")
    assert unmoved.says() == f"erudition {OLD}", "uv's program is on the PATH again"
    unmoved.release(ABOVE)
    _set_pin(unmoved.world, pin)
    was = unmoved.versions.folder(NEW).stat().st_ino
    before = _tree(unmoved.home, unmoved.bin)

    assert unmoved.upgrade(capsys, "--check") == (0, [
        not_trusted(unmoved, NEW), f"↷ upgrade: would install {pin} in a folder of its own, beside uv's {OLD}"])
    assert _tree(unmoved.home, unmoved.bin) == before

    code, out = unmoved.upgrade(capsys)
    assert code == 0 and out[0] == not_trusted(unmoved, NEW) and out[-1] == unmoved.holds() and unmoved.says() == f"erudition {pin}", out
    assert (unmoved.versions.folder(NEW).stat().st_ino == was) == (pin == ABOVE) and launcher.leads_to(unmoved.program.read_bytes(), unmoved.home)
    before = "0.10.5" if pin == NEW else NEW
    assert unmoved.told()["previous"] == before
    assert unmoved.upgrade(capsys)[1] == [f"✅ upgrade: {pin} installed (pypi), matches the pin", unmoved.holds()]
    assert unmoved.upgrade(capsys, "--back")[0] == 0 and unmoved.says() == f"erudition {before}"


@pytest.mark.timeout(300)
def test_where_uvs_program_cannot_be_replaced_again_nothing_is_called_installed(unmoved, capsys):
    assert unmoved.upgrade(capsys)[0] == 0
    unmoved.uv_installs(OLD, "--force")
    with pytest.MonkeyPatch.context() as broken:
        why = refuses_the_launcher(unmoved, broken)
        code, out = unmoved.upgrade(capsys)
    assert (code, out) == (1, [not_trusted(unmoved, NEW), f"↷ upgrade: installing {NEW} in a folder of its own, beside uv's {OLD}",
                               f"❌ upgrade: {NEW} wasn't installed: it couldn't be installed ({why}); uv's {OLD} is still in use"])
    assert unmoved.says() == f"erudition {OLD}"
    assert unmoved.upgrade(capsys)[0] == 0 and unmoved.says() == f"erudition {NEW}"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("way", ["erudition upgrade", "uvx"])
@pytest.mark.parametrize("moved_to", [OLD, NEW], ids=["uv's own version", "a newer one"])
def test_an_upgrade_during_which_uv_puts_its_program_back_keeps_the_version_that_was_in_use(unmoved, capsys, moved_to, way):
    prefix = {"prefix": uvx_prefix(unmoved, NEW)} if way == "uvx" else {}
    _set_pin(unmoved.world, moved_to)
    assert unmoved.upgrade(capsys)[0] == 0
    unmoved.release(ABOVE)

    def meanwhile(step: str) -> None:
        if step == "checked":
            unmoved.uv_installs(OLD, "--force")
            why.append(refuses_the_launcher(unmoved, broken))

    why: list[str] = []
    with pytest.MonkeyPatch.context() as broken:
        code, out = unmoved.upgrade(capsys, "--to", ABOVE, step=meanwhile, **prefix)
    runs = f"{OLD} is still in use" if moved_to == OLD else f"{unmoved.program} runs {OLD} now and not {NEW}; erudition upgrade tries again"
    assert (code, out[1:]) == (1, [f"❌ upgrade: {ABOVE} wasn't installed: it couldn't be installed ({why[0]}); {runs}"])
    assert unmoved.current() == f"{moved_to}\n".encode() and (unmoved.told()["result"], unmoved.told()["from"]) == ("failed", moved_to)
    assert unmoved.upgrade(capsys)[0] == 0 and unmoved.says() == f"erudition {moved_to}"
    assert launcher.leads_to(unmoved.program.read_bytes(), unmoved.home)


@posix_only
@pytest.mark.timeout(300)
def test_a_launcher_that_cannot_be_started_is_written_again(machine, capsys):
    """Its text is right, and it lost the right to run."""
    machine.install(OLD)
    _set_pin(machine.world, OLD)
    machine.program.chmod(0o644)
    assert machine.upgrade(capsys, "--check") == (0, [f"↷ upgrade: would put Erudition's launcher at {machine.program}, which isn't there now"])
    machine.bin.chmod(0o555)
    try:
        assert machine.upgrade(capsys) == (1, [f"❌ upgrade: nothing can be written in {machine.bin}, where the launcher has to be"])
    finally:
        machine.bin.chmod(0o755)
    assert machine.upgrade(capsys) == (0, [f"↷ upgrade: {machine.program} couldn't be started; it runs {OLD} again",
                                           f"✅ upgrade: {OLD} installed (pypi), matches the pin"])
    assert machine.says() == f"erudition {OLD}"


@posix_only
@pytest.mark.timeout(300)
def test_a_launcher_that_is_right_needs_no_room_in_its_folder(machine, capsys):
    machine.install(OLD)
    machine.release(NEW)
    machine.bin.chmod(0o555)
    try:
        code, out = machine.upgrade(capsys)
    finally:
        machine.bin.chmod(0o755)
    assert code == 0 and not any("couldn't" in line for line in out), out
    assert machine.says() == f"erudition {NEW}"


@posix_only
@pytest.mark.timeout(300)
@pytest.mark.parametrize("asked", [[], ["--back"]], ids=["an upgrade", "back"])
def test_a_launcher_that_cannot_be_read_is_not_called_another_program(machine, capsys, asked):
    """On Windows another program can hold it; here nobody may read it."""
    moved_on(machine, capsys, OLD, NEW)
    machine.program.chmod(0o311)
    before = machine.current(), machine.state()
    assert machine.upgrade(capsys, *asked) == (1, [f"❌ upgrade: couldn't read {machine.program}; try again once no other program holds it"])
    assert (machine.current(), machine.state()) == before
    machine.program.chmod(0o755)
    assert machine.upgrade(capsys, *asked)[0] == 0


@pytest.mark.timeout(300)
@pytest.mark.parametrize("uvs", ["gone", "another"])
def test_the_launcher_that_the_path_finds_is_the_one(machine, capsys, monkeypatch, uvs):
    """uv can put its programs into another folder by now, or into none."""
    moved_on(machine, capsys, OLD, NEW)
    elsewhere = machine.world["tmp"] / "uv's bin of today"
    monkeypatch.setenv("UV_TOOL_BIN_DIR", str(elsewhere))
    if uvs == "another":
        elsewhere.mkdir()
    level = f"✅ upgrade: {NEW} installed (pypi), matches the pin"
    assert [machine.upgrade(capsys, *asked) for asked in (["--check"], [])] == [(0, [level])] * 2
    assert machine.upgrade(capsys, "--back") == (0, went(OLD, NEW)) and machine.says() == f"erudition {OLD}"
    assert not elsewhere.exists() or not any(elsewhere.iterdir())

    machine.program.unlink()
    place = elsewhere / machine.program.name
    assert machine.upgrade(capsys, found=lambda prefix: None)[1][:2] == [
        f"↷ upgrade: {place} was gone; it runs {OLD} again", f"⚠️ upgrade: the PATH finds no erudition, and the launcher is {place}"]
    assert launcher.leads_to(place.read_bytes(), machine.home)


@pytest.mark.timeout(300)
def test_without_uv_a_program_that_is_another_one_is_said(unmoved, capsys):
    """Going back needs no uv, and only uv knows where the launcher belongs."""
    assert unmoved.upgrade(capsys)[0] == 0
    unmoved.release(ABOVE)
    assert unmoved.upgrade(capsys, "--to", ABOVE)[0] == 0
    prefix = unmoved.versions.folder(ABOVE)
    unmoved.uv_installs(OLD, "--force")
    code, out = unmoved.upgrade(capsys, "--back", prefix=prefix, which=lambda name: None)
    assert (code, out) == (0, [*went(NEW, ABOVE), f"⚠️ upgrade: the erudition on the PATH ({unmoved.program}) runs {OLD} and not {NEW}; "
                                                  "with uv on the PATH, erudition upgrade puts the launcher there"])


@pytest.mark.timeout(300)
def test_a_source_install_on_a_machine_that_has_moved_gives_its_place_to_the_launcher(unmoved, capsys):
    assert unmoved.upgrade(capsys)[0] == 0
    unmoved.uv_installs(OLD, "--force")
    (unmoved.tool / "uv-receipt.toml").write_text(_receipt('directory = "/code"'), encoding="utf-8")
    assert unmoved.upgrade(capsys) == (0, [f"↷ upgrade: {unmoved.program} was another program; it runs {NEW} again",
                                           f"✅ upgrade: {NEW} installed (pypi), matches the pin", unmoved.holds()])
    assert unmoved.says() == f"erudition {NEW}"


@pytest.mark.timeout(300)
def test_the_first_move_can_go_to_an_older_version_that_is_asked_for(unmoved, capsys):
    unmoved.release("0.9.5")
    assert unmoved.upgrade(capsys, "--to", "0.9.5") == (1, [f"❌ upgrade: 0.9.5 is below the installed {OLD}; add --older to install it"])
    assert unmoved.says() == f"erudition {OLD}" and not (unmoved.home / "current").exists()
    code, out = unmoved.upgrade(capsys, "--to", "0.9.5", "--older")
    assert (code, out[0]) == (0, f"↷ upgrade: installing 0.9.5 in a folder of its own, beside uv's {OLD}, downgrading")
    assert unmoved.says() == "erudition 0.9.5"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("by", ["the version", "uv's install"])
def test_a_program_that_is_gone_from_the_path_is_written_again(unmoved, capsys, by):
    """No repair leaves nothing there, so no folder is made anew for it."""
    assert unmoved.upgrade(capsys)[0] == 0
    unmoved.program.unlink()
    code, out = unmoved.upgrade(capsys, prefix=unmoved.tool if by == "uv's install" else unmoved.versions.folder(NEW))
    assert (code, out) == (0, [f"↷ upgrade: {unmoved.program} was gone; it runs {NEW} again", f"✅ upgrade: {NEW} installed (pypi), matches the pin",
                               unmoved.holds()])
    assert unmoved.says() == f"erudition {NEW}"


@posix_only
@pytest.mark.timeout(300)
def test_a_program_that_uv_put_elsewhere_stops_the_move_before_it_begins(unmoved, capsys):
    """The launcher would lie where nobody looks, and `erudition` would end
    with the folder that the last line says to delete."""
    elsewhere = unmoved.world["tmp"] / "bin of old"
    elsewhere.mkdir()
    unmoved.program.rename(elsewhere / "erudition")
    before = _tree(unmoved.world["tmp"] / "share", unmoved.bin, elsewhere)
    said = (1, [f"❌ upgrade: the erudition on the PATH is uv's in {elsewhere}, and uv puts its programs into {unmoved.bin} now; "
                f"run it again with UV_TOOL_BIN_DIR={elsewhere}"])

    assert unmoved.upgrade(capsys, "--check", found=lambda prefix: str(elsewhere / "erudition")) == said
    assert unmoved.upgrade(capsys, found=lambda prefix: str(elsewhere / "erudition")) == said
    assert _tree(unmoved.world["tmp"] / "share", unmoved.bin, elsewhere) == before


@windows_only
@pytest.mark.timeout(300)
def test_a_move_does_not_warn_of_the_launcher_that_the_path_finds(unmoved, capsys, monkeypatch):
    """PATHEXT is in capitals, so the PATH finds `erudition.EXE`."""
    monkeypatch.setenv("PATH", os.pathsep.join([str(unmoved.bin), os.environ["PATH"]]))
    monkeypatch.setenv("PATHEXT", ".COM;.EXE;.BAT;.CMD")
    code, out = unmoved.upgrade(capsys, found=upgrade.found_on_the_path)
    assert code == 0 and not [line for line in out if "the PATH finds" in line], out
    unmoved.uv_installs(OLD, "--force")
    code, out = unmoved.upgrade(capsys, found=upgrade.found_on_the_path)
    assert code == 0 and out[0] == not_trusted(unmoved, NEW) and not [line for line in out if "the PATH finds" in line], out


@pytest.mark.timeout(300)
@pytest.mark.parametrize("found", ["another", None])
def test_a_move_says_when_the_path_finds_another_program_first(unmoved, capsys, found):
    other = str(unmoved.world["tmp"] / "other" / "erudition") if found else None
    code, out = unmoved.upgrade(capsys, found=lambda prefix: other)
    said = f"the PATH finds {other} first" if found else "the PATH finds no erudition"
    assert code == 0 and unmoved.says() == f"erudition {NEW}"
    assert f"⚠️ upgrade: {said}, and the launcher is {unmoved.program}" in out


def uvx_prefix(machine: BeforeTheMove, version: str) -> Path:
    """Where the real `uvx` runs this version from."""
    said = machine.uv("tool", "run", *machine.offered(), "--from", f"erudition-mcp=={version}", "python", "-c", "import sys; print(sys.prefix)")
    return Path(said.strip())


@pytest.mark.timeout(300)
def test_the_move_through_uvx_is_the_one_of_the_machines_uv_tool_install(unmoved, capsys):
    prefix = uvx_prefix(unmoved, NEW)
    assert str(prefix).startswith(str(unmoved.cache)) and unmoved.says() == f"erudition {OLD}"
    assert unmoved.upgrade(capsys, "--back", prefix=prefix)[1] == [f"❌ upgrade: there is no version before uv's {OLD} to go back to"]
    assert unmoved.upgrade(capsys, "--check", prefix=prefix) == (0, [f"↷ upgrade: would install {NEW} in a folder of its own, beside uv's {OLD}"])
    assert not (unmoved.home / "versions" / NEW).exists()

    code, out = unmoved.upgrade(capsys, prefix=prefix)

    assert (code, out) == (0, [
        f"↷ upgrade: installing {NEW} in a folder of its own, beside uv's {OLD}",
        f"✅ upgrade: {NEW} installed; a session that is open keeps uv's {OLD} until it ends", nothing_left(NEW), unmoved.holds()])
    assert unmoved.says() == f"erudition {NEW}" and unmoved.told()["from"] == OLD
    assert unmoved.upgrade(capsys, prefix=prefix)[1][0] == f"✅ upgrade: {NEW} installed (pypi), matches the pin"


@pytest.mark.timeout(300)
def test_through_uvx_a_machine_whose_current_is_gone_goes_by_what_the_launcher_runs(unmoved, capsys):
    prefix = uvx_prefix(unmoved, NEW)
    assert unmoved.upgrade(capsys)[0] == 0
    (unmoved.home / "current").unlink()
    (unmoved.home / "state.json").unlink()
    assert unmoved.upgrade(capsys, prefix=prefix)[1][0] == f"✅ upgrade: {NEW} installed (pypi), matches the pin"
    assert unmoved.current() == f"{NEW}\n".encode()
    shutil.rmtree(unmoved.versions.folder(NEW))
    shutil.rmtree(unmoved.tool)
    assert unmoved.upgrade(capsys, prefix=prefix) == (1, [f"❌ upgrade: no version under {unmoved.versions.folders} can run; "
                                                          f"install one: {upgrade.MEND}"])


@pytest.mark.timeout(300)
@pytest.mark.parametrize("then", ["back", "an upgrade"])
def test_through_uvx_a_bridged_machine_whose_current_is_gone_goes_by_what_the_bridge_runs(unmoved, then):
    prefix, newest = str(uvx_prefix(unmoved, NEW)), "0.12.9"
    unmoved.release(ABOVE)
    unmoved.release(newest)
    for version in (NEW, ABOVE):
        assert ran(unmoved, None, "--to", version, session="reads it")[0] == 0
    (unmoved.home / "current").unlink()

    code, out, _ = ran(unmoved, None, *(["--back"] if then == "back" else ["--to", newest]), session="reads it", prefix=prefix)

    now, before = (NEW, ABOVE) if then == "back" else (newest, ABOVE)
    assert code == 0 and unmoved.says() == f"erudition {now}" and unmoved.told()["previous"] == before, out


@pytest.mark.timeout(300)
@pytest.mark.parametrize("state", ["says what was in use", "names one that is gone"])
def test_through_uvx_a_machine_whose_current_is_gone_doesnt_take_the_held_version(unmoved, capsys, state):
    prefix = uvx_prefix(unmoved, NEW)
    unmoved.release(ABOVE)
    assert unmoved.upgrade(capsys)[0] == unmoved.upgrade(capsys, "--to", ABOVE)[0] == unmoved.upgrade(capsys, "--back")[0] == 0
    (unmoved.home / "current").unlink()
    if state == "names one that is gone":
        unmoved.versions.tell(State("failed", "0.10.0", ABOVE, check="server", held=ABOVE))
    assert unmoved.upgrade(capsys, prefix=prefix)[1][-2:] == [f"✅ upgrade: {NEW} installed (pypi), matches the pin", unmoved.holds()]
    assert unmoved.says() == f"erudition {NEW}" and unmoved.current() == f"{NEW}\n".encode()


# --- a damaged version is mended from outside it (v22/08, fix 28) ------------


def cut_what_python_compiled(folder: Path) -> None:
    [compiled] = folder.glob("**/site-packages/depone/__pycache__/*.pyc")
    compiled.write_bytes(compiled.read_bytes()[: compiled.stat().st_size * 2 // 3])


def without_a_dependency(folder: Path) -> None:
    [package], [record] = folder.glob("**/site-packages/depone"), folder.glob("**/site-packages/depone-*.dist-info")
    shutil.rmtree(package)
    shutil.rmtree(record)


HURT: dict[str, Callable[[Path], object]] = {
    "a file of Erudition": lambda folder: damage(folder, "erudition/cli.py"), "a dependency": lambda folder: damage(folder, "depone/__init__.py"),
    "its Python": without_its_python}
UNSEEN: dict[str, Callable[[Path], object]] = {"what Python compiled": cut_what_python_compiled, "a dependency gone with its record": without_a_dependency}


def files_of(folder: Path) -> dict[str, int]:
    """The packages in a version's folder, each file with its size. uv
    writes a time into its own note."""
    [site] = folder.glob("**/site-packages")
    return {path.relative_to(site).as_posix(): path.stat().st_size for path in site.rglob("*") if path.is_file() and path.name != "uv_cache.json"}


@pytest.fixture
def hurt(unmoved, capsys, request) -> BeforeTheMove:
    """A machine that has moved to NEW, which is damaged then. NEW needs a
    package that no check looks at."""
    unmoved.release(NEW, **needing_depone(NEW, imports=False))
    (unmoved.world["tmp"] / "an index" / f"erudition_mcp-{NEW}-py3-none-any.whl").unlink()
    assert unmoved.upgrade(capsys)[0] == 0
    unmoved.whole = files_of(unmoved.versions.folder(NEW))
    (HURT | UNSEEN)[getattr(request, "param", "a file of Erudition")](unmoved.versions.folder(NEW))
    return unmoved


def as_the_sentence_says(machine: BeforeTheMove, newest: str = NEW) -> None:
    """The first of the two commands of `upgrade.MEND`, with an index of the test's."""
    install, then = upgrade.MEND.split(", then ")
    assert then == "erudition upgrade"
    machine.uv(*install.split()[1:], *machine.offered(), "--find-links", f"{machine.world['pypi'].url}/simple/depone/")
    assert not launcher.leads_to(machine.program.read_bytes(), machine.home) and machine.says() == f"erudition {newest}"


def not_trusted(machine: BeforeTheMove, version: str) -> str:
    return f"↷ upgrade: {machine.program} isn't Erudition's launcher, as after a repair, so this run doesn't rely on the {version} that is there"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("newest", [NEW, ABOVE], ids=["the newest", "with a newer one"])
@pytest.mark.parametrize("pin", [NEW, OLD], ids=["the pin", "above the pin"])
@pytest.mark.parametrize("hurt", UNSEEN, indirect=True)
def test_what_the_sentence_names_mends_what_nobody_sees_too(hurt, capsys, newest, pin):
    """No record has a hash of what is damaged, and `--version` needs none of
    it. The launcher came back in front of it, and the sentence with it."""
    folder = hurt.versions.folder(NEW)
    assert versions.damage(folder) is None and hurt.says() == f"erudition {NEW}" and files_of(folder) != hurt.whole
    _set_pin(hurt.world, pin)
    if newest == ABOVE:
        hurt.release(ABOVE)
        hurt.names_there += (ABOVE,)
    as_the_sentence_says(hurt, newest)

    before = _tree(hurt.home, hurt.bin)
    code, out = hurt.upgrade(capsys, "--check")
    down = ", downgrading" if newest == ABOVE else ""
    assert (code, out) == (0, [not_trusted(hurt, NEW), f"↷ upgrade: would install {NEW} in a folder of its own, beside uv's {newest}{down}"])
    assert _tree(hurt.home, hurt.bin) == before

    code, out = hurt.upgrade(capsys)

    assert (code, out) == (0, [
        not_trusted(hurt, NEW), f"↷ upgrade: installing {NEW} in a folder of its own, beside uv's {newest}{down}",
        f"✅ upgrade: {NEW} installed; a session that is open keeps uv's {newest} until it ends", nothing_left(NEW), hurt.holds()])
    assert files_of(folder) == hurt.whole and hurt.names() == [NEW]
    assert hurt.says() == f"erudition {NEW}" and launcher.leads_to(hurt.program.read_bytes(), hurt.home)
    code, out = hurt.upgrade(capsys)
    assert code == 0 and len(out) == 2 and out[0].startswith(f"✅ upgrade: {NEW} installed (pypi), "), "and that is the end of it"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("hurt", ["what Python compiled"], indirect=True)
@pytest.mark.parametrize("step", ["begun", "set aside", "renamed", "switched", "launcher"])
def test_a_repair_that_is_killed_is_ended_by_the_next_run(hurt, capsys, step):
    folder = hurt.versions.folder(NEW)
    hurt.release(ABOVE)
    hurt.names_there += (ABOVE,)
    as_the_sentence_says(hurt, ABOVE)

    ended_at(hurt, step)

    assert hurt.says() == f"erudition {NEW if step == 'launcher' else ABOVE}"
    assert hurt.upgrade(capsys)[0] == 0 and hurt.says() == f"erudition {NEW}"
    assert files_of(folder) == hurt.whole and hurt.names() == [NEW] and launcher.leads_to(hurt.program.read_bytes(), hurt.home)


@pytest.mark.timeout(300)
@pytest.mark.parametrize("hurt", ["what Python compiled"], indirect=True)
def test_the_pages_server_is_moved_away_from_a_version_that_is_made_anew(hurt, capsys, monkeypatch):
    """It runs from there as long as a tab is open, and is no session that a
    person could close."""
    as_the_sentence_says(hurt)
    folder, server, started = hurt.versions.folder(NEW), [hurt.versions.folder(NEW)], []
    monkeypatch.setattr(Versions, "is_in_use", lambda self, version, at=None: version == NEW and any(one.is_relative_to(folder) for one in server))

    def stop(vault: Path) -> dict | None:
        return {"account": "personal"} if server and not server.clear() else None

    def start(program: list[str], page: upgrade.Page) -> None:
        server.append(Path(program[0]))
        started.append(server[0])

    code, out = hurt.upgrade(capsys, stop_page=stop, start_page=start)

    assert code == 0 and files_of(folder) == hurt.whole, out
    assert [one.is_relative_to(hurt.tool) for one in started] == [True, False] and server[0].is_relative_to(folder)


@pytest.mark.timeout(300)
def test_the_way_back_from_a_damaged_version_is_open_after_the_first_command_too(hurt, capsys):
    hurt.install("0.10.5")
    hurt.versions.switch(NEW)
    hurt.versions.tell(State("installed", "0.10.5", NEW, previous="0.10.5"))
    as_the_sentence_says(hurt)

    code, out = hurt.upgrade(capsys, "--back")

    assert (code, hurt.says()) == (0, "erudition 0.10.5") and launcher.leads_to(hurt.program.read_bytes(), hurt.home), out


@pytest.mark.timeout(300)
@pytest.mark.parametrize("hurt", HURT, indirect=True)
def test_what_the_sentence_names_mends_a_damaged_version(hurt, capsys):
    as_the_sentence_says(hurt)

    code, out = hurt.upgrade(capsys)

    assert (code, out[-1]) == (0, hurt.holds()) and out[0].startswith(f"⚠️ upgrade: {NEW} is damaged: "), out
    assert hurt.says() == f"erudition {NEW}" and launcher.leads_to(hurt.program.read_bytes(), hurt.home)
    assert versions.damage(hurt.versions.folder(NEW)) is None and hurt.names() == [NEW]
    assert hurt.upgrade(capsys) == (0, [f"✅ upgrade: {NEW} installed (pypi), matches the pin", hurt.holds()])


@pytest.mark.timeout(300)
@pytest.mark.parametrize("hurt, why", [("a file of Erudition", "erudition/cli.py isn't as it was packed"), ("what Python compiled", "a repair has begun")],
                         indirect=["hurt"], ids=["seen", "not seen"])
def test_while_a_session_runs_from_the_damaged_version_uvs_program_stays(hurt, capsys, monkeypatch, why):
    """The launcher would lead back to what is damaged, and a work account's
    every command be refused again."""
    as_the_sentence_says(hurt)
    with monkeypatch.context() as session:
        session.setattr(Versions, "is_in_use", lambda self, version, folder=None: version == NEW)
        program = hurt.program.read_bytes()
        code, out = hurt.upgrade(capsys)
    assert code == 1 and out[-1] == (
        f"❌ upgrade: {NEW} wasn't installed: it couldn't be installed ({why}; "
        f"close the sessions and pages that run from {hurt.versions.folder(NEW)} (a page's server ends ten minutes after its last tab) and try again); uv's {NEW} is still in use")
    assert hurt.program.read_bytes() == program and hurt.says() == f"erudition {NEW}"
    assert hurt.upgrade(capsys)[0] == 0 and files_of(hurt.versions.folder(NEW)) == hurt.whole


@pytest.mark.timeout(300)
@pytest.mark.parametrize("older", ["whole", "damaged too", ""], ids=["with an older one", "with an older one that is damaged too", "alone"])
def test_through_uvx_a_damaged_version_is_mended_and_an_older_one_stands_in(unmoved, capsys, monkeypatch, older):
    """What they share is damaged in both."""
    prefix = uvx_prefix(unmoved, NEW)
    unmoved.release(ABOVE)
    _set_pin(unmoved.world, ABOVE)
    for version in ((NEW,) if older else ()) + (ABOVE,):
        assert unmoved.upgrade(capsys, "--to", version)[0] == 0
    for version in (ABOVE, NEW) if older == "damaged too" else (ABOVE,):
        damage(unmoved.versions.folder(version), "erudition/cli.py")
    with monkeypatch.context() as session:
        session.setattr(Versions, "is_in_use", lambda self, version, folder=None: version == ABOVE)
        code, out = unmoved.upgrade(capsys, prefix=prefix)
    assert code == 1 and "close the sessions and pages that run from" in out[-1] and unmoved.says() == f"erudition {NEW if older == 'whole' else ABOVE}", out

    code, out = unmoved.upgrade(capsys, prefix=prefix)

    assert (code, unmoved.says()) == (0, f"erudition {ABOVE}"), out
    assert versions.damage(unmoved.versions.folder(ABOVE)) is None
    assert unmoved.told()["previous"] == (NEW if older == "whole" else None)


UVX_REFUSES = {
    "no uv tool install": (lambda one: shutil.rmtree(one.tool), "there is no uv tool install of erudition-mcp here to move; install it with: uv tool install erudition-mcp"),
    "a source install": (lambda one: (one.tool / "uv-receipt.toml").write_text(_receipt('directory = "/code"'), encoding="utf-8"),
                         "the uv tool install here is a source (/code), which stays as it is"),
    "a pin from before": (lambda one: _set_pin(one.world, OLD), f"{OLD} is from before versions had folders of their own; name a newer one: uvx --from erudition-mcp=={OLD} erudition upgrade --to <version>"),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", UVX_REFUSES)
def test_what_uvx_does_not_move_is_said_and_stays(unmoved, capsys, monkeypatch, case):
    prefix = uvx_prefix(unmoved, NEW)
    UVX_REFUSES[case][0](unmoved)
    monkeypatch.setattr(versions, "FIRST", NEW)
    before = _tree(unmoved.tool, unmoved.bin)
    for asked in (["--check"], []):
        assert unmoved.upgrade(capsys, *asked, prefix=prefix) == (1, [f"❌ upgrade: {UVX_REFUSES[case][1]}"])
    assert _tree(unmoved.tool, unmoved.bin) == before and not (unmoved.home / "current").exists()


@pytest.mark.timeout(300)
@pytest.mark.parametrize("name, says", [("state.json", "the version to go back to"), ("current", "the version in use")])
def test_a_move_stops_at_a_file_it_cannot_read_and_writes_nothing(unmoved, capsys, name, says):
    unmoved.home.mkdir(parents=True)
    if name == "current":
        (unmoved.home / name).mkdir()
    else:
        (unmoved.home / name).write_bytes(b'{"result": "a word of tomorrow"}\n')
    before = _tree(unmoved.home, unmoved.bin)
    for asked in (["--check"], [], ["--back"]):
        assert unmoved.upgrade(capsys, *asked) == (1, [f"❌ upgrade: {unmoved.home / name} can't be read, and it names {says}; delete it and try again"])
    assert {path: data for path, data in _tree(unmoved.home, unmoved.bin).items() if not path.endswith(("upgrade.lock", "versions"))} == before
    assert unmoved.says() == f"erudition {OLD}"


def makes_a_folder_of_the_lock(machine: Machine) -> str:
    (machine.home / "upgrade.lock").unlink(missing_ok=True)
    (machine.home / "upgrade.lock").mkdir(parents=True)
    return f"{machine.home / 'upgrade.lock'} is a folder and no file; delete it and try again"


def cannot_write(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o555)
    return folder


CHECK_REFUSES = {
    "a lock that is none": makes_a_folder_of_the_lock,
    "no room for the versions": lambda one: f"nothing can be written in {cannot_write(one.home)}",
    "no room for the launcher": lambda one: f"nothing can be written in {cannot_write(one.bin)}, where the launcher has to be",
}


@posix_only
@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", CHECK_REFUSES)
def test_a_move_that_check_refuses_is_the_one_that_the_run_refuses(unmoved, capsys, case):
    said = CHECK_REFUSES[case](unmoved)
    try:
        outs = [unmoved.upgrade(capsys, *asked) for asked in (["--check"], [], ["--back", "--check"], ["--back"])]
    finally:
        for folder in filter(Path.exists, (unmoved.home, unmoved.bin)):
            folder.chmod(0o755)
    assert [(code, len(out)) for code, out in outs] == [(1, 1)] * 4
    assert all(out[0].startswith(f"❌ upgrade: {said}") for _, out in outs), outs
    assert unmoved.says() == f"erudition {OLD}" and not (unmoved.home / "versions").exists()


def test_a_launcher_that_is_held_for_a_moment_is_still_known_as_one(machine, monkeypatch):
    machine.install(OLD)
    monkeypatch.setattr(versions, "HELD_SECONDS", 5)
    refusals, read = [1, 2, 3], Path.read_bytes

    def held(path: Path) -> bytes:
        if path == machine.program and refusals and refusals.pop():
            raise PermissionError(13, "in use")
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", held)
    assert machine.versions.on_the_path(machine.program) == "launcher" and not refusals


# --- the bridge, for a session on Windows that holds uv's program (26) ------


def bridge_line(machine: Machine, version: str) -> str:
    return (f"↷ upgrade: a session from before the move keeps uv's {machine.program} open. It runs {version} for every new start; "
            "the first upgrade after that session has ended puts the launcher in its place")


def bridged(tree: dict[str, bytes | None], machine: BeforeTheMove) -> dict[str, bytes | None]:
    """What of a folder is no part of the bridge."""
    ours = [str((machine.package() / name).relative_to(machine.tool)) for name in ("cli.py", launcher.BRIDGE)]
    return {path: data for path, data in without_compiled(tree).items() if not path.endswith(tuple(ours))}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("link", ["hardlink", "copy", *([] if WINDOWS else ["symlink"])])
def test_while_a_session_holds_uvs_program_new_starts_get_the_version_through_the_bridge(unmoved, link):
    unmoved.uv("tool", "install", "--force", "--reinstall", "--link-mode", link, *unmoved.offered(), f"erudition-mcp=={OLD}")
    cli = unmoved.cli().read_bytes()
    before, cached, program = bridged(_tree(unmoved.tool), unmoved), _tree(unmoved.cache / "archive-v0"), what_is(unmoved.program)
    kept = {path: data for path, data in cached.items() if data == cli}
    assert kept, "the cache holds the file that the bridge takes the place of"

    code, out, _ = ran(unmoved, None, session="reads it")

    assert (code, out) == (0, [
        f"↷ upgrade: installing {NEW} in a folder of its own, beside uv's {OLD}",
        f"✅ upgrade: {NEW} installed; a session that is open keeps uv's {OLD} until it ends", nothing_left(NEW), bridge_line(unmoved, NEW)])
    assert unmoved.says() == f"erudition {NEW}" and what_is(unmoved.program) == program
    assert bridged(_tree(unmoved.tool), unmoved) == before and unmoved.cli().read_bytes().startswith(cli)
    assert {path: data for path, data in _tree(unmoved.cache / "archive-v0").items() if path in cached} == cached

    unmoved.release(ABOVE)
    assert ran(unmoved, None, "--to", ABOVE, session="reads it")[1][-1] == bridge_line(unmoved, ABOVE) and unmoved.says() == f"erudition {ABOVE}"
    assert ran(unmoved, None, "--back", session="reads it")[0] == 0 and unmoved.says() == f"erudition {NEW}"

    code, out, _ = ran(unmoved, None, "--to", NEW, session="none")
    assert (code, out) == (0, [f"✅ upgrade: {NEW} installed (pypi), matches the pin", unmoved.holds()])
    assert launcher.leads_to(unmoved.program.read_bytes(), unmoved.home) and unmoved.says() == f"erudition {NEW}"
    assert ran(unmoved, None, session="none")[0] == 0 and os.listdir(unmoved.bin) == [unmoved.program.name]


BRIDGED = [*MOVES[:MOVES.index("launcher")], "bridge beside", "bridge", *MOVES[MOVES.index("launcher"):]]
LINKED = [*MOVES[:MOVES.index("launcher")], "second name", *MOVES[MOVES.index("launcher"):]]


@pytest.mark.timeout(300)
@pytest.mark.parametrize("session, steps", [("reads it", BRIDGED), ("runs", LINKED)])
def test_every_step_of_the_move_beside_a_session_is_one_that_the_tests_stop_it_at(unmoved, session, steps):
    """A program that is read can have a second name for nothing, on some Windows."""
    seen = list(dict.fromkeys(ended_at(unmoved, None, session=session)))
    assert [step for step in seen if step in steps] == steps and set(seen) <= {*steps, "second name"}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("then", ["reads it", "runs", "none"])
@pytest.mark.parametrize("session, step", [("reads it", "switched"), ("reads it", "bridge beside"), ("reads it", "bridge"), ("reads it", "launcher"),
                                           ("reads it", "told"), ("runs", "second name"), ("runs", "launcher")])
def test_a_move_beside_a_session_that_is_killed_leaves_a_working_program(unmoved, session, step, then):
    ended_at(unmoved, step, session=session)
    runs = OLD if step in ("switched", "bridge beside", "second name") else NEW
    assert (unmoved.says(), unmoved.lets_through()) == (f"erudition {runs}", runs)

    code, out, _ = ran(unmoved, None, session=then)

    assert code == 0 and unmoved.says() == f"erudition {NEW}", out
    before = "launcher" if (session, step) == ("runs", "launcher") else "uv's program"
    ends = bridge_line(unmoved, NEW) if (before, then) == ("uv's program", "reads it") else (
        unmoved.still_runs() if WINDOWS and (before, then) == ("uv's program", "runs") else unmoved.holds())
    assert without_number(out[-1]) == ends, "only on Windows a real session is there, which runs from uv's install"
    assert unmoved.told() == {"result": "installed", "from": OLD, "to": NEW, "check": None, "previous": None, "held": None}

    assert ran(unmoved, None, session="none")[1] == [f"✅ upgrade: {NEW} installed (pypi), matches the pin", unmoved.holds()]
    assert ran(unmoved, None, session="none")[0] == 0, "the second name of a program that ran until now goes with the run after"
    assert os.listdir(unmoved.bin) == [unmoved.program.name] and unmoved.names() == [NEW]


FAILING_BRIDGES = {
    "cannot be written": ("reads it, and cli.py is held", "nor the bridge"),
    "is damaged": ("reads it, and the bridge is damaged", "didn't run"),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", FAILING_BRIDGES)
def test_a_bridge_that_fails_leaves_uvs_install_as_it_was(unmoved, case):
    session, says = FAILING_BRIDGES[case]
    before, program = without_compiled(_tree(unmoved.tool)), what_is(unmoved.program)
    code, out, _ = ran(unmoved, None, session=session)
    assert code == 1 and out[-1].startswith(f"❌ upgrade: {NEW} wasn't installed: it couldn't be installed (") and says in out[-1], out
    assert out[-1].endswith(f"; uv's {OLD} is still in use")
    assert unmoved.says() == f"erudition {OLD}" and what_is(unmoved.program) == program and not (unmoved.home / "current").exists()
    assert without_compiled(_tree(unmoved.tool)) == before
    assert ran(unmoved, None, session="none")[0] == 0 and unmoved.says() == f"erudition {NEW}"


@pytest.mark.timeout(300)
@pytest.mark.parametrize("session", ["runs, and the launcher is kept out", "runs, and no second name can be given"])
def test_a_launcher_that_finds_no_way_in_leaves_uvs_program_where_it_was(unmoved, session):
    """As when a virus scanner looks through the launcher that was just
    written, or on a disk that knows no hard links."""
    program = what_is(unmoved.program)
    code, out, _ = ran(unmoved, None, session=session)
    assert (code, out[-1], unmoved.says()) == (0, bridge_line(unmoved, NEW), f"erudition {NEW}"), out
    assert what_is(unmoved.program) == program and (WINDOWS or os.listdir(unmoved.bin) == [unmoved.program.name])
    for _ in range(2):
        assert ran(unmoved, None, session="none")[1][-1] == unmoved.holds()
    assert os.listdir(unmoved.bin) == [unmoved.program.name] and unmoved.says() == f"erudition {NEW}"


ONE_BY_ONE = f"""
import json, os, sys
from pathlib import Path
from erudition import versions
{AS_ON_WINDOWS}
said, did = json.loads(sys.argv[1]), 0
broken(said["session"])
if said["session"] and not versions.WINDOWS:
    as_on_windows(said["session"])


def counted(do):
    def one(*names, **more):
        global did
        do(*names, **more)
        did += 1
        if not os.path.lexists(said["program"]):
            print("nothing is there after", do.__name__)
        if did == said["ends after"]:
            if said["by"] == "ctrl-c":
                raise KeyboardInterrupt
            os._exit(9)
    return one


for name in ("replace", "rename", "link", "unlink", "symlink"):
    setattr(os, name, counted(getattr(os, name)))
try:
    print(versions.Versions(Path(said["home"])).put_launcher(Path(said["program"]), Path(said["tool"])))
except KeyboardInterrupt:
    sys.exit(9)
"""


@pytest.mark.timeout(600)
@pytest.mark.parametrize("by", ["a kill", "ctrl-c"])
@pytest.mark.parametrize("session", ["none", "runs", "reads it", "runs, and the launcher is kept out"])
def test_after_each_file_that_is_changed_there_is_an_erudition_that_works(unmoved, session, by):
    """The launcher's step alone, ended after its first change to a file,
    after its second and so on. A move that is ended there goes on as above."""
    ended_at(unmoved, "switched", session=session)
    kept, cli, program = unmoved.world["tmp"] / "uv's program", unmoved.cli(), what_is(unmoved.program)
    installed = cli.read_bytes()
    shutil.copy2(unmoved.program, kept, follow_symlinks=False)
    for ends_after in itertools.count(1):
        said = {"session": session, "home": str(unmoved.home), "program": str(unmoved.program), "tool": str(unmoved.tool), "cli": str(cli),
                "ends after": ends_after, "by": by}
        with beside_a(session, unmoved):
            done = subprocess.run([sys.executable, "-c", ONE_BY_ONE, json.dumps(said)], capture_output=True, text=True, encoding="utf-8", timeout=120)
            assert "nothing is there" not in done.stdout and not done.stderr, done
            assert unmoved.says() in (f"erudition {OLD}", f"erudition {NEW}")
            assert unmoved.lets_through() in (OLD, NEW)
        if done.returncode == 0:
            break
        assert done.returncode == 9, done
        for path in unmoved.bin.iterdir():
            path.unlink()
        shutil.copy2(kept, unmoved.program, follow_symlinks=False)
        assert what_is(unmoved.program) == program
        (unmoved.package() / launcher.BRIDGE).unlink(missing_ok=True)
        cli.unlink()
        cli.write_bytes(installed)
    assert done.stdout.split() == ["None"] and unmoved.says() == f"erudition {NEW}"
    assert ends_after > (1 if session == "none" else 2)


@posix_only
@pytest.mark.timeout(300)
@pytest.mark.parametrize("moved", [False, True], ids=["before the move", "with the bridge in"])
def test_a_program_that_goes_away_during_the_swap_is_said_with_the_way_to_a_new_one(unmoved, capsys, moved):
    """Whatever took it away: a scanner's quarantine, or a person."""
    if moved:
        assert ran(unmoved, None, session="reads it")[0] == 0
    code, out, _ = ran(unmoved, None, session="reads it, and the program goes away")
    way = f"there is no {unmoved.program} now; this puts one there: {upgrade.MEND}"
    assert code == 1 and out[-1].endswith(way) and not any(line.startswith("✅") for line in out), out

    unmoved.uv_installs(NEW, "--force", "--no-cache")
    code, out = unmoved.upgrade(capsys)
    assert code == 0 and unmoved.says() == f"erudition {NEW}", out


@pytest.mark.timeout(300)
def test_a_program_that_went_away_beside_its_second_name_is_there_again(unmoved, capsys, monkeypatch):
    """A run that ends without a launcher then leaves an `erudition`, too."""
    ended_at(unmoved, "second name", session="runs")
    unmoved.program.unlink()
    with monkeypatch.context() as broken:
        refuses_the_launcher(unmoved, broken)
        assert unmoved.upgrade(capsys)[0] == 1
    assert unmoved.says() == f"erudition {OLD}" and os.listdir(unmoved.bin) == [unmoved.program.name]


@pytest.mark.texts
def test_each_text_that_names_a_repair_names_the_one_that_works():
    """The launchers and the guard's hook hold it as a text: they can't ask a
    version that is damaged. Any other `--force` install is of one version."""
    package = Path(erudition.__file__).parent
    texts = {name: " ".join((package / name).read_text(encoding="utf-8").split()) for name in ("launcher/windows.py", "launcher/posix.sh", "bootstrap.py", "hooks.py")}
    assert [name for name, text in texts.items() if text.count(upgrade.MEND) != 1 or text.count("install --force") != 1] == []
    install, then = upgrade.MEND.split(", then ")
    [recovery] = re.findall(r"## Recovery\n.*?\n## ", (package.parent / "README.md").read_text(encoding="utf-8"), re.DOTALL)
    assert f"`{install}`, then `{then}`" in recovery and recovery.count("uv tool install") == 1 and "uvx" not in recovery


def test_no_text_names_the_command_that_deletes_the_launcher():
    """uv deletes the `erudition` on the PATH with its install, whatever is there by then."""
    package = Path(erudition.__file__).parent
    texts = [path for path in package.rglob("*") if path.suffix in (".py", ".sh", ".js", ".html", ".md")]
    assert len(texts) > 50 and [str(path) for path in texts if "tool uninstall" in " ".join(path.read_text(encoding="utf-8").split())] == []


def test_an_upgrade_on_windows_does_not_have_uvs_program_open_as_a_zip_itself(tmp_path, monkeypatch):
    """There that program stands on `sys.path`, and what `mcp` imports keeps
    each zip file open that it finds: it could then not be renamed."""
    program = str(tmp_path / "uv-bin" / "Erudition.EXE")
    monkeypatch.setattr(sys, "path", [program, *sys.path])
    monkeypatch.setattr(versions, "WINDOWS", True)
    assert versions._ask_server([sys.executable, "-c", "pass"], None, 20, tmp_path)
    assert program not in sys.path and sys.path


def doctor_says(machine: Machine, monkeypatch, *before: Path, version: str = NEW, uv: bool = True) -> list[str]:
    """What doctor says of the `erudition` on the PATH, which begins with the
    folders `before`. It runs from this `version`, once that is there.
    Windows writes the ending of a program as PATHEXT does."""
    prefix = machine.versions.folder(version)
    with monkeypatch.context() as here:
        here.setenv("PATH", os.pathsep.join(map(str, [*before, machine.bin, *([Path(REAL_UV).parent] if uv else [])])))
        here.setattr(sys, "prefix", str(prefix if prefix.is_dir() else machine.host().prefix))
        report = doctor.Report(machine.world["tmp"], False, echo=False)
        doctor.check_launcher(report)
    assert all((one.id, one.status) == ("launcher", "warn") for one in report.records)
    return [one.detail.replace(".EXE", ".exe") for one in report.records]


@pytest.mark.timeout(300)
def test_doctor_says_what_it_cannot_read(unmoved, capsys, monkeypatch):
    assert unmoved.upgrade(capsys)[0] == 0
    (unmoved.home / "current").unlink()
    (unmoved.home / "current").mkdir()
    assert doctor_says(unmoved, monkeypatch) == [f"{unmoved.home / 'current'} can't be read, and it names the version in use; delete it and try again"]
    (unmoved.home / "current").rmdir()
    unmoved.versions.switch(NEW)
    if not WINDOWS:
        unmoved.program.chmod(0o311)
        assert doctor_says(unmoved, monkeypatch) == [
            f"the erudition on the PATH ({unmoved.program}) can't be read, so nobody can tell what a new session runs"]


@pytest.mark.timeout(300)
def test_doctor_promises_nothing_that_needs_a_uv_which_isnt_there(unmoved, capsys, monkeypatch):
    assert unmoved.upgrade(capsys)[0] == 0
    assert doctor_says(unmoved, monkeypatch, uv=False) == []
    unmoved.uv_installs(OLD, "--force")
    assert doctor_says(unmoved, monkeypatch, uv=False) == [
        f"the erudition on the PATH ({unmoved.program}) is another program, so a new session may not run {NEW}; "
        "with uv on the PATH, erudition upgrade puts the launcher back"]
    unmoved.program.unlink()
    assert doctor_says(unmoved, monkeypatch, uv=False) == [
        f"no erudition is on the PATH, so a new session doesn't find {NEW}; with uv on the PATH, erudition upgrade writes the launcher"]


@pytest.mark.timeout(300)
def test_doctor_warns_once_the_program_on_the_path_is_not_the_launcher(unmoved, capsys, monkeypatch):
    assert doctor_says(unmoved, monkeypatch) == [], "nothing has moved yet"
    assert unmoved.upgrade(capsys)[0] == 0
    assert doctor_says(unmoved, monkeypatch) == []

    unmoved.uv_installs(OLD, "--force")
    said = f"the erudition on the PATH ({unmoved.program}) is another program, so a new session may not run {NEW}; erudition upgrade puts the launcher back"
    assert doctor_says(unmoved, monkeypatch) == [said]
    assert unmoved.upgrade(capsys)[0] == 0 and doctor_says(unmoved, monkeypatch) == []

    unmoved.program.unlink()
    assert doctor_says(unmoved, monkeypatch) == [
        f"no erudition is on the PATH, so a new session doesn't find {NEW}; erudition upgrade writes the launcher {unmoved.program}"]


@pytest.mark.timeout(300)
def test_doctor_names_a_program_that_the_path_finds_before_the_launcher(unmoved, capsys, monkeypatch):
    assert unmoved.upgrade(capsys)[0] == 0
    first = unmoved.world["tmp"] / "another install"
    first.mkdir()
    program = first / unmoved.program.name
    program.write_bytes(b"#!/bin/sh\n")
    program.chmod(0o755)
    assert doctor_says(unmoved, monkeypatch, first) == [
        f"the erudition on the PATH ({program}) is another program, so a new session may not run {NEW}; the launcher is {unmoved.program}, which has to come first"]


# --- what is left to do, as the last lines say it ---------------------------

LACKS = "settings.json lacks thread-filter on PostToolUse, new since this account was set up (erudition bootstrap --scope acme adds it)"
FOR_ACME = "↷ upgrade: to do: erudition bootstrap --scope acme, since {}'s doctor asks for it ({})"
LEFT: dict[str, tuple[dict, list[str]]] = {
    "nothing": ({}, [nothing_left(NEW)]),
    "a warning that is no matter of bootstrap": ({"asks": (("vault_hooks", "warn", "a work session loads them", None, None),)}, [nothing_left(NEW)]),
    "a new hook in one account": ({"asks": (("hooks", "warn", LACKS, None, "acme"),)}, [FOR_ACME.format(NEW, "hooks")]),
    "in both, and more than one thing": (
        {"asks": (("powershell_guard", "warn", "settings.json lacks git-guard on PowerShell (erudition bootstrap adds it)", None, None),
                  ("hooks", "warn", LACKS, None, "acme"), ("deny", "warn", "two rules of old", "erudition bootstrap --scope acme", "acme"),
                  ("hooks", "warn", LACKS, None, "acme"))},
        [f"↷ upgrade: to do: erudition bootstrap, since {NEW}'s doctor asks for it (PowerShell guard)", FOR_ACME.format(NEW, "hooks, deny")]),
    "a fault that the version in use has too": ({"fails": (("notes", None, "missing Projects", "acme"), ("version", None, "another is pinned", None))},
                                                 ["↷ upgrade: to do: see erudition doctor --scope acme, which fails notes"]),
    "a doctor that keeps no result": ({"breaks": "doctor keeps nothing"}, [
        f"↷ upgrade: to do: erudition doctor{scope}, which says whether {NEW} needs erudition bootstrap there" for scope in ("", " --scope acme")]),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", LEFT)
def test_the_last_lines_say_what_is_left_to_do_and_for_which_account(machine, capsys, case):
    """What the new version's own doctor found when it was checked: a hook
    that is new in it reaches an account through `erudition bootstrap`. The
    result kept before is the older version's."""
    how, left = LEFT[case]
    machine.install(OLD, fails=how.get("fails", ()))
    for account in ("personal", "acme"):
        doctor.write_cache(machine.world["vault"], account, {
            "schema": 1, "erudition": OLD, "generated_at": "2026-12-24T10:00:00Z", "failed": False,
            "checks": [{"id": "hooks", "status": "warn", "subject": None, "detail": "erudition bootstrap adds another", "fix": None}]})
    machine.release(NEW, **how)

    code, out = machine.upgrade(capsys)

    assert (code, out[2:]) == (0, left)
    assert machine.upgrade(capsys)[1] == [f"✅ upgrade: {NEW} installed (pypi), matches the pin"]


@pytest.mark.timeout(300)
def test_a_run_that_ends_a_killed_one_says_what_that_left_to_do(machine, capsys):
    machine.install(OLD)
    machine.release(NEW, asks=(("hooks", "warn", LACKS, None, "acme"),))
    ended_at(machine, "switched")
    assert machine.upgrade(capsys)[1] == [f"↷ upgrade: finished an earlier run, which had installed {NEW}", f"✅ upgrade: {NEW} installed (pypi), matches the pin",
                                          FOR_ACME.format(NEW, "hooks")]


@pytest.mark.timeout(300)
def test_each_version_that_a_session_keeps_is_named(machine, capsys):
    machine.install("0.10.0")
    with started(machine) as session:
        machine.install("0.10.5", OLD)
        machine.release(NEW)
        kept = f"a session that is open keeps the version it began with until it ends: 0.10.0 or {OLD}"
        assert machine.upgrade(capsys)[1][1] == f"✅ upgrade: {NEW} installed; {kept}"
        assert machine.upgrade(capsys, "--back")[1][1] == f"✅ upgrade: {OLD} in use again; {kept.replace(OLD, NEW)}"
        session.stdin.close()
        assert session.wait(30) == 0
    assert machine.upgrade(capsys, "--back")[1][1] == f"✅ upgrade: {NEW} in use again; a session that is open keeps {OLD} until it ends"


@pytest.mark.timeout(300)
def test_a_version_that_is_there_already_is_checked_and_not_installed(machine, capsys):
    moved_on(machine, capsys, OLD, NEW)
    assert machine.upgrade(capsys, "--back")[0] == 0
    was = machine.versions.folder(NEW).stat().st_ino

    code, out = machine.upgrade(capsys, "--check")
    assert (code, out) == (0, [went(OLD, NEW)[2], f"↷ upgrade: would check {NEW}, which is here already, and have it take the place of {OLD}"])
    code, out = machine.upgrade(capsys)
    assert (code, out[0]) == (0, f"↷ upgrade: checking {NEW}, which is here already, before it takes the place of {OLD}")
    assert machine.versions.folder(NEW).stat().st_ino == was and machine.says() == f"erudition {NEW}"

    assert machine.upgrade(capsys, "--back")[0] == 0
    damage(machine.versions.folder(NEW), "erudition/cli.py")
    assert machine.upgrade(capsys, "--check")[1][-1] == f"↷ upgrade: would install {NEW} (installed {OLD})"
    assert machine.upgrade(capsys)[1][0] == f"↷ upgrade: installing {NEW} beside {OLD}"
    assert machine.versions.folder(NEW).stat().st_ino != was


@pytest.mark.timeout(300)
def test_check_says_that_a_version_is_held_back_until_a_newer_one_is_pinned(machine, capsys):
    """As the page does, which asks for the same version."""
    moved_on(machine, capsys, OLD, NEW)
    assert machine.upgrade(capsys, "--back")[0] == 0
    held = went(OLD, NEW)[2]
    assert machine.upgrade(capsys, "--check")[1][0] == held and machine.told()["held"] == NEW
    machine.release(ABOVE)
    _set_pin(machine.world, ABOVE)
    assert machine.upgrade(capsys, "--check") == (0, [f"↷ upgrade: would install {ABOVE} (installed {OLD})"])
    _set_pin(machine.world, OLD)
    assert machine.upgrade(capsys, "--check") == (0, [f"✅ upgrade: {OLD} installed (pypi), matches the pin"]), "nothing would be installed"


@posix_only
@pytest.mark.timeout(300)
def test_the_session_that_needs_uvs_old_install_is_named(unmoved, capsys):
    where = os.path.realpath(unmoved.world["tmp"])
    with started(unmoved) as one, started(unmoved) as other:
        begun = [f"process {pid} in {where}" for pid in sorted((one.pid, other.pid))]
        said = f"↷ upgrade: uv's old install is still in use, by {begun[0]} and {begun[1]}; once those sessions have ended, delete it: {unmoved.deletes()}"
        assert unmoved.upgrade(capsys)[1][-1] == said
        other.stdin.close()
        other.wait(30)
        said = f"↷ upgrade: uv's old install is still in use, by process {one.pid} in {where}; once that session has ended, delete it: {unmoved.deletes()}"
        assert unmoved.upgrade(capsys)[1][-1] == said
        with pytest.MonkeyPatch.context() as blind:
            blind.setattr(versions, "_commands", lambda: None)
            assert unmoved.upgrade(capsys)[1][-1] == (
                f"↷ upgrade: uv still holds its old install; once every session that is open now has ended, delete it: {unmoved.deletes()}")
        one.stdin.close()
        one.wait(30)
    assert unmoved.upgrade(capsys)[1][-1] == unmoved.holds()


@pytest.mark.timeout(300)
@pytest.mark.parametrize("running, said", [
    (0, "to do: delete uv's old install, which nothing runs from any more: {}"),
    (1, "uv's old install is still in use, by process 502; once that session has ended, delete it: {}"),
    (2, "uv's old install is still in use, by process 502 and process 512; once those sessions have ended, delete it: {}"),
    (None, "uv still holds its old install; once every session that is open now has ended, delete it: {}")],
    ids=["nothing", "one session", "two", "nobody knows"])
def test_on_windows_the_process_is_named_that_needs_uvs_old_install(unmoved, capsys, running, said):
    """The processes are made up. There uv's program starts the install's
    Python, that the real one, whose image is any Python's, and Windows tells
    nobody where a process stands. A session from after the move runs from a
    program at the same place, the launcher, for as long as it lasts."""
    assert unmoved.upgrade(capsys)[0] == 0
    python, program, base, own = str(unmoved.tool / "Scripts" / "python.exe"), str(unmoved.bin / "erudition.exe"), r"C:\Python312\python.exe", os.getpid()

    def a_session(first: int, runs: str) -> list[upgrade.Proc]:
        return [upgrade.Proc(first, 4, program), upgrade.Proc(first + 1, first, runs), upgrade.Proc(first + 2, first + 1, base)]

    def listed() -> list[upgrade.Proc]:
        if running is None:
            raise OSError(1, "Snapshot failed")
        this_one = [upgrade.Proc(700, 4, program), upgrade.Proc(701, 700, python), upgrade.Proc(own, 701, base)]
        return [upgrade.Proc(4, 0, ""), *this_one, *a_session(601, str(unmoved.versions.folder(NEW) / "Scripts" / "python.exe")),
                *(one for number in range(running) for one in a_session(501 + 10 * number, python))]

    assert unmoved.upgrade(capsys, platform="win32", processes=listed)[1][-1] == f"↷ upgrade: {said.format(unmoved.deletes(windows=True))}"


# --- back to the version before (26) ----------------------------------------


def moved_on(machine: Machine, capsys, *names: str) -> None:
    """The last two of `names`, one after the other by an upgrade, the others there before."""
    machine.install(*names[:-1])
    machine.release(names[-1])
    _set_pin(machine.world, names[-1])
    assert machine.upgrade(capsys)[0] == 0


def went(to: str, was: str) -> list[str]:
    return [f"↷ upgrade: going back from {was} to {to}", f"✅ upgrade: {to} in use again; a session that is open keeps {was} until it ends",
            f"↷ upgrade: {was} is held back on this machine until the vault pins a newer one, or erudition upgrade runs without --back"]


@pytest.mark.timeout(300)
def test_back_takes_the_version_before_without_the_network_and_back_again_the_one_left(machine, capsys):
    moved_on(machine, capsys, OLD, NEW)
    machine.world["pypi"].asked.clear()
    checked = len(machine.calls())

    assert machine.upgrade(capsys, "--back", which=lambda name: None) == (0, went(OLD, NEW))
    assert machine.says() == f"erudition {OLD}" and machine.current() == f"{OLD}\n".encode()
    assert machine.told() == {"result": "back", "from": NEW, "to": OLD, "check": None, "previous": NEW, "held": NEW}
    asked = [call["argv"][:1] for call in machine.calls()[checked:] if call["version"] == OLD]
    assert asked[:4] == [["--version"], [], ["doctor"], ["doctor"]], "09's check, and for each account"

    assert machine.upgrade(capsys, "--back") == (0, went(NEW, OLD)[:2]), "a newer one than the held is pinned, so nothing waits for that"
    assert machine.says() == f"erudition {NEW}"
    assert machine.told() == {"result": "back", "from": OLD, "to": NEW, "check": None, "previous": OLD, "held": OLD}
    assert machine.world["pypi"].asked == [] and machine.names() == [OLD, NEW]


@pytest.mark.timeout(300)
def test_a_version_before_that_fails_its_check_is_not_gone_back_to(machine, capsys):
    machine.install("0.10.5", OLD, breaks="server")
    machine.install(NEW)
    machine.versions.tell(State("installed", OLD, NEW, previous=OLD))

    code, out = machine.upgrade(capsys, "--back")

    assert (code, out) == (1, [f"↷ upgrade: going back from {NEW} to {OLD}",
                               f"❌ upgrade: {OLD} isn't in use again: its MCP server doesn't answer (ImportError: no server here); {NEW} is still in use"])
    assert machine.says() == f"erudition {NEW}" and machine.names() == ["0.10.5", OLD, NEW]
    assert machine.told() == {"result": "failed", "from": NEW, "to": OLD, "check": "server", "previous": OLD, "held": None}


NOT_KNOWN_BEFORE = (("hooks", None, "settings.json lacks the --scope acme hooks", "acme"),
                    ("reach", None, "the settings don't run the thread filter, so acme can read every account's threads", "acme"))
"""What 0.24.1's doctor says of git-guard and thread-filter as a later
`bootstrap` writes them."""


@pytest.mark.timeout(300)
@pytest.mark.parametrize("was, to, fails, said", [
    ("0.25.0", "0.24.1", NOT_KNOWN_BEFORE, None),
    ("0.31.0", "0.18.0", NOT_KNOWN_BEFORE, None),
    ("0.25.0", "0.24.1", (*NOT_KNOWN_BEFORE, UNREADABLE), "doctor --scope acme: vault_hooks: can't be read"),
    ("0.25.0", "0.24.1", (("hooks", None, "runs without --scope (personal mode): erudition hook stop", "acme"),),
     "doctor --scope acme: hooks: runs without --scope (personal mode): erudition hook stop"),
    ("0.26.0", "0.25.0", NOT_KNOWN_BEFORE[:1], "doctor --scope acme: hooks: settings.json lacks the --scope acme hooks"),
], ids=["to 0.24.1", "far back", "that fails more", "whose hooks are open", "to one that knows them"])
def test_a_version_before_may_not_know_the_form_of_the_hooks(machine, capsys, was, to, fails, said):
    """The hooks are there and refuse all the same: that the version before
    can't tell keeps nobody from it. Anything else that it fails does."""
    machine.install(to, fails=fails)
    machine.install(was)
    machine.versions.tell(State("installed", to, was, previous=to))

    code, out = machine.upgrade(capsys, "--back")

    begins = f"↷ upgrade: going back from {was} to {to}"
    assert (code, out) == ((0, went(to, was)) if said is None else (1, [
        begins, f"❌ upgrade: {to} isn't in use again: its doctor fails what the version before didn't ({said}); {was} is still in use"]))
    assert machine.says() == f"erudition {was if said else to}"


@pytest.mark.timeout(300)
def test_a_step_back_that_fails_keeps_the_hold(machine, capsys):
    moved_on(machine, capsys, OLD, NEW)
    assert machine.upgrade(capsys, "--back")[0] == 0
    [cli] = machine.versions.folder(NEW).glob("**/site-packages/erudition/cli.py")
    cli.write_text(STAND_IN.format(version=NEW, breaks="server", fails=(), asks=()), encoding="utf-8")
    assert machine.upgrade(capsys, "--back")[0] == 1 and machine.says() == f"erudition {OLD}"
    assert machine.told() == {"result": "failed", "from": OLD, "to": NEW, "check": "server", "previous": NEW, "held": NEW}


@pytest.mark.timeout(300)
def test_an_upgrade_is_no_step_back_whatever_the_state_called_the_version_before(machine, capsys):
    """A state whose version to go back to is the one in use looks, once an
    upgrade has begun on it, as `--back` leaves it."""
    machine.install(OLD)
    machine.versions.tell(State("installed", "0.10.5", OLD, previous=OLD))
    machine.release(NEW)
    ended_at(machine, "checked")
    assert machine.upgrade(capsys, "--check")[0] == 0
    assert machine.upgrade(capsys)[1][0] == f"↷ upgrade: tidied up after an earlier run, which was cut short before it had installed {NEW}"
    assert machine.told() == {"result": "installed", "from": OLD, "to": NEW, "check": None, "previous": OLD, "held": None}


NO_WAY_BACK = {
    "no state": lambda machine: (machine.home / "state.json").unlink(),
    "no version before": lambda machine: machine.versions.tell(State("installed", OLD, NEW)),
    "the one in use": lambda machine: machine.versions.tell(State("installed", OLD, NEW, previous=NEW)),
    "its folder is gone": lambda machine: shutil.rmtree(machine.versions.folder(OLD)),
    "its program is gone": lambda machine: (machine.versions.folder(OLD) / versions.PROGRAM).unlink(),
    "its folder is a link": lambda machine: (machine.versions.folder(OLD).rename(machine.home / "elsewhere"),
                                             linked(machine.versions.folder(OLD), machine.home / "elsewhere")),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", NO_WAY_BACK)
def test_without_a_version_before_back_says_so_and_changes_nothing(machine, capsys, case):
    moved_on(machine, capsys, OLD, NEW)
    NO_WAY_BACK[case](machine)
    folder = machine.versions.folder(OLD)
    said = {"its folder is gone": f"{OLD} was in use before {NEW}, and its folder is gone ({folder})",
            "its program is gone": f"{OLD} was in use before {NEW}, and it can't run any more ({folder} isn't whole)",
            "its folder is a link": f"{folder} is a link and no folder of Erudition's; delete the link",
            }.get(case, f"there is no version before {NEW} to go back to")
    before = _tree(machine.home, machine.bin)

    assert machine.upgrade(capsys, "--back", "--check") == (1, [f"❌ upgrade: {said}"])
    assert machine.upgrade(capsys, "--back") == (1, [f"❌ upgrade: {said}"])
    assert _tree(machine.home, machine.bin) == before and machine.says() == f"erudition {NEW}"


@pytest.mark.timeout(300)
def test_right_after_the_move_there_is_no_version_to_go_back_to(unmoved, capsys):
    said = "❌ upgrade: there is no version before {} to go back to"
    assert unmoved.upgrade(capsys, "--back") == (1, [said.format(f"uv's {OLD}")])
    assert unmoved.upgrade(capsys)[0] == 0
    assert unmoved.upgrade(capsys, "--back") == (1, [said.format(NEW)])


def test_back_takes_no_version_by_name(machine, capsys):
    for more in (["--to", OLD], ["--older"]):
        with pytest.raises(SystemExit) as end:
            machine.upgrade(capsys, "--back", *more)
        assert end.value.code == 2


@pytest.mark.timeout(300)
def test_back_after_an_upgrade_that_was_killed_goes_to_the_version_that_one_left(machine, capsys):
    """While it says `installing`, `state.json` names the version before that."""
    machine.install("0.10.5", OLD)
    machine.versions.tell(State("installed", "0.10.5", OLD, previous="0.10.5"))
    machine.release(NEW)
    ended_at(machine, "switched")
    assert machine.told()["previous"] == "0.10.5"

    code, out = machine.upgrade(capsys, "--back")

    assert (code, out) == (0, [f"↷ upgrade: finished an earlier run, which had installed {NEW}", *went(OLD, NEW)])
    assert machine.says() == f"erudition {OLD}"


BACKS = ["locked", "swept", "begun", "checked", "switched", "launcher", "page stopped", "page started", "told", "ended"]


@pytest.mark.timeout(300)
def test_every_step_back_is_one_that_the_tests_stop_it_at(machine, capsys):
    moved_on(machine, capsys, OLD, NEW)
    assert list(dict.fromkeys(ended_at(machine, None, "--back"))) == BACKS


@pytest.mark.timeout(300)
@pytest.mark.parametrize("then", ["--back", None], ids=["and again", "and then an upgrade"])
@pytest.mark.parametrize("step", BACKS)
def test_a_step_back_that_is_killed_is_ended_by_the_next_run(machine, capsys, step, then):
    """Another `--back` ends the one that was cut short: it doesn't go
    forward again. Once that one had ended it does, as ever."""
    moved_on(machine, capsys, OLD, NEW)

    ended_at(machine, step, "--back")
    in_use = OLD if BACKS.index(step) >= BACKS.index("switched") else NEW
    assert machine.says() == f"erudition {in_use}"
    before = _tree(machine.home, machine.bin)
    cut = "↷ upgrade: another run is at work, or was cut short and would be tidied up after"
    would = {"told": [f"↷ upgrade: would go back from {OLD} to {NEW}"], NEW: [f"↷ upgrade: would go back from {NEW} to {OLD}"], OLD: []}
    over = BACKS.index(step) >= BACKS.index("told")
    begun = BACKS.index(step) >= BACKS.index("begun") and not over
    assert machine.upgrade(capsys, "--back", "--check") == (0, [*([cut] if begun else []), *would["told" if over else in_use]])
    assert _tree(machine.home, machine.bin) == before

    code, out = machine.upgrade(capsys, *([then] if then else []))

    assert code == 0, out
    last = NEW if then is None or over else OLD
    assert machine.says() == f"erudition {last}" and machine.names() == [OLD, NEW]
    left = OLD if last == NEW else NEW
    told = machine.told()
    assert (told["previous"], told["held"]) == (left if then or in_use == OLD else OLD, left if then else None), told
    assert sorted(os.listdir(machine.home)) == ["current", "state.json", "steps.json", "upgrade.lock", "versions"]


@pytest.mark.timeout(300)
def test_an_upgrade_that_has_nothing_to_install_ends_the_hold(machine, capsys):
    moved_on(machine, capsys, OLD, NEW)
    assert machine.upgrade(capsys, "--back")[0] == 0
    _set_pin(machine.world, OLD)
    assert machine.upgrade(capsys, "--check")[0] == 0 and machine.told()["held"] == NEW
    assert machine.upgrade(capsys) == (0, [f"✅ upgrade: {OLD} installed (pypi), matches the pin"])
    assert machine.told()["held"] is None and machine.told()["previous"] == NEW


# --- on Windows alone ------------------------------------------------------


def held(path: Path, sharing: bool) -> None:
    """The file is open in another way than Python opens one, as a virus
    scanner or an editor has it, and let go of after half a second."""
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32.CreateFileW.restype, kernel32.CloseHandle.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    read, share_read_and_write, open_existing = 0x80000000, 3, 3
    handle = kernel32.CreateFileW(str(path), read, share_read_and_write if sharing else 0, None, open_existing, 0, None)
    assert handle not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()  # type: ignore[attr-defined]
    threading.Timer(0.5, kernel32.CloseHandle, [handle]).start()


@windows_only
@pytest.mark.timeout(300)
@pytest.mark.parametrize("sharing", [True, False], ids=["shared", "not shared"])
@pytest.mark.parametrize("step, file", [
    ("locked", "versions/.new-0.8.0-1a2b3c4d/x"), ("swept", "state.json"), ("checked", "versions/.new-0.11.1-????????/Lib/site-packages/erudition/cli.py"),
    ("renamed", "current"), ("page started", "state.json"), ("told", "versions/0.9.0/Lib/site-packages/erudition/cli.py"),
    ("set aside", "versions/.old-0.9.0-????????/Lib/site-packages/erudition/cli.py")])
def test_files_that_are_held_for_a_moment_stop_no_upgrade(machine, capsys, step, file, sharing):
    """One of the old or of the new version at each rename and delete. A
    file that is shared can be opened, and still neither renamed nor deleted."""
    machine.install("0.9.0", "0.10.5", OLD)
    machine.versions.tell(State("installed", "0.10.5", OLD, previous="0.10.5"))
    (machine.versions.folders / ".new-0.8.0-1a2b3c4d").mkdir()
    (machine.versions.folders / ".new-0.8.0-1a2b3c4d" / "x").write_text("", encoding="utf-8")
    machine.release(NEW)
    holds: list[Path] = []

    def hold(name: str) -> None:
        if name == step and not holds:
            holds.extend(machine.home.glob(file))
            held(holds[0], sharing)

    code, out = machine.upgrade(capsys, step=hold)

    assert (code, len(holds)) == (0, 1) and not any("couldn't" in line for line in out), out
    assert (machine.names(), machine.says()) == (["0.10.5", OLD, NEW], f"erudition {NEW}")


WITHOUT_A_WINDOW = """
import pathlib, sys, time
begun, end = map(pathlib.Path, sys.argv[1:])
begun.touch()
while not end.exists():
    time.sleep(0.02)
"""


@windows_only
@pytest.mark.timeout(120)
def test_a_version_that_runs_without_a_window_is_in_use(machine):
    """What was started with its `pythonw.exe` holds that program and not `python.exe`."""
    machine.install("0.9.0")
    folder, begun, end = machine.versions.folder("0.9.0"), machine.world["tmp"] / "begun", machine.world["tmp"] / "end"
    assert not machine.versions.is_in_use("0.9.0")
    with subprocess.Popen([str(folder / "Scripts/pythonw.exe"), "-c", WITHOUT_A_WINDOW, str(begun), str(end)]) as session:
        try:
            while not begun.exists():
                assert session.poll() is None
                time.sleep(0.02)
            assert machine.versions.is_in_use("0.9.0")
        finally:
            end.touch()
        assert session.wait(30) == 0
    assert not machine.versions.is_in_use("0.9.0")


@windows_only
@pytest.mark.timeout(300)
@pytest.mark.parametrize("way", ["a junction", "a short name"])
def test_an_install_that_is_reached_another_way_with_a_session_running(machine, capsys, way):
    machine.install("0.9.0")
    if way == "a junction":
        home = machine.world["tmp"] / "another way"
        linked(home, machine.home)
    else:
        import ctypes

        short = ctypes.create_unicode_buffer(1024)
        ctypes.WinDLL("kernel32").GetShortPathNameW(str(machine.home), short, 1024)  # type: ignore[attr-defined]
        home = Path(short.value)
        if home == machine.home:
            pytest.skip("this volume has no short names")
    with started(machine) as session:
        machine.install("0.10.0", "0.10.5", OLD)
        machine.release(NEW)
        code, out = machine.upgrade(capsys, prefix=home / "versions" / OLD)
        assert (code, machine.names()) == (0, ["0.10.5", OLD, NEW, "0.9.0"]), out
        session.stdin.close()
    assert machine.says() == f"erudition {NEW}"


@windows_only
@pytest.mark.timeout(300)
def test_uvs_program_that_runs_makes_room_for_the_launcher(unmoved, capsys):
    """Windows replaces no program that runs as long as it has one name. The
    second one goes with the next upgrade after the session has ended."""
    with started(unmoved) as session:
        code, out = unmoved.upgrade(capsys)
        assert (code, without_number(out[-1])) == (0, unmoved.still_runs()) and unmoved.says() == f"erudition {NEW}"
        [second] = unmoved.bin.glob(".erudition.exe-????????.old")
        assert unmoved.upgrade(capsys)[0] == 0 and second.exists() and session.poll() is None
        session.stdin.close()
        assert session.wait(30) == 0
    until = time.monotonic() + 20
    while second.exists() and time.monotonic() < until:
        assert unmoved.upgrade(capsys)[0] == 0
    assert os.listdir(unmoved.bin) == [unmoved.program.name] and unmoved.says() == f"erudition {NEW}"


@windows_only
@pytest.mark.timeout(300)
def test_uvs_program_that_a_session_reads_gets_the_bridge_and_the_launcher_after_it(unmoved, capsys):
    """A session that imported `mcp` has its program open as a zip file, as
    Python opens any: nothing takes its place, whatever other names it has."""
    cli, cached = (unmoved.package() / "cli.py").read_bytes(), _tree(unmoved.cache / "archive-v0")
    assert os.stat(unmoved.package() / "cli.py").st_nlink > 1, "the file is uv's cache's too"
    with started(unmoved) as session, open(unmoved.program, "rb"):
        for _ in range(2):
            code, out = unmoved.upgrade(capsys)
            assert (code, out[-1]) == (0, bridge_line(unmoved, NEW)), out
            assert unmoved.says() == f"erudition {NEW}" and session.poll() is None
        assert (unmoved.package() / "cli.py").read_bytes().startswith(cli)
        assert {path: data for path, data in _tree(unmoved.cache / "archive-v0").items() if path in cached} == cached
        session.stdin.close()
        assert session.wait(30) == 0
    code, out = unmoved.upgrade(capsys)
    assert (code, out[-1]) == (0, unmoved.holds())
    assert launcher.leads_to(unmoved.program.read_bytes(), unmoved.home) and unmoved.says() == f"erudition {NEW}"


# --- three releases of this repo -------------------------------------------

RELEASES = FIRST, SECOND, THIRD = "0.90.1", "0.90.4", "0.90.5"
FROM_CI = {name: os.environ[name] for name in ("UV_EXCLUDE_NEWER", "UV_HTTP_RETRIES") if name in os.environ}
REPO = Path(erudition.__file__).resolve().parent.parent
BY_THE_VERSION_IN_USE = f"""
import os, sys
sys.path[:0] = filter(None, [os.environ.get("AS_STARTED_BY")])
from erudition import pins, upgrade
{OWN_PROCESSES}
own_processes(sys.argv[2])
pins.PYPI, pins.SCHEME = sys.argv[1], "http://"
sys.exit(upgrade.run(sys.argv[3:]))
"""
SHELLS = {"cmd": ["/d", "/c"], "powershell": ["-NoProfile", "-Command"]} if WINDOWS else {"sh": ["-c"], "bash": ["-c"], "zsh": ["-c"]}


@pytest.fixture(scope="session")
def built(tmp_path_factory) -> dict[str, bytes]:
    """This repo as three releases: a copy of what the package is made of,
    with another version number in each."""
    if REAL_UV is None:
        pytest.skip("uv isn't on the PATH")
    made = {}
    for version in RELEASES:
        tree = tmp_path_factory.mktemp(f"release-{version}")
        for name in ("pyproject.toml", "README.md", "LICENSE"):
            shutil.copy(REPO / name, tree / name)
        shutil.copytree(REPO / "erudition", tree / "erudition", ignore=shutil.ignore_patterns("__pycache__"))
        init = tree / "erudition" / "__init__.py"
        text, changed = re.subn(r'^__version__ = ".*"$', f'__version__ = "{version}"', init.read_text(encoding="utf-8"), flags=re.MULTILINE)
        init.write_text(text, encoding="utf-8")
        done = subprocess.run([REAL_UV, "build", "--wheel", "--no-config", "--python", sys.executable, "-o", str(tree / "dist"), str(tree)],
                              capture_output=True, text=True, encoding="utf-8", timeout=300)
        if done.returncode and "CI" not in os.environ and re.search("error sending request|dns error|Failed to fetch", done.stderr):
            pytest.skip("needs the network")
        assert (changed, done.returncode) == (1, 0), done.stderr
        [wheel] = (tree / "dist").glob("*.whl")
        made[version] = wheel.read_bytes()
    return made


@pytest.fixture
def among_releases(real, shelf, built, monkeypatch) -> dict:  # noqa: F811
    """The world of a machine with some of them; all are on the stand-in for
    PyPI, and what they depend on comes from the real one. The programs on the
    PATH are git, uv and the system's: the doctors find no `claude`. `real`
    takes uv's settings away, so what CI sets for its machines (FROM_CI) is
    put back. Without its date each install that goes past uv's cache
    compiles, for minutes, what has no wheel for the Mac any more; without
    its retries two minutes in which a machine can't reach PyPI fail one."""
    folder = real["tmp"] / "programs"
    only_own_processes(monkeypatch, real["tmp"])
    folder.mkdir()
    shutil.copy(REAL_UV, folder)
    git = Path(shutil.which("git") or pytest.fail("no git")).parent
    system = [r"C:\Windows\System32", r"C:\Windows\System32\WindowsPowerShell\v1.0", r"C:\Windows"] if WINDOWS else ["/usr/bin", "/bin"]
    if shutil.which("claude", path=str(git)):
        (folder / "git").symlink_to(git / "git")
        git = folder
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, (real["bin"], folder, git, *system))))
    monkeypatch.setenv("UV_CACHE_DIR", str(shelf / "uv-cache"))
    for name, value in FROM_CI.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    monkeypatch.setattr(upgrade, "PYPI_INDEX", "https://pypi.org/simple")
    assert shutil.which("claude") is None and Path(shutil.which("uv") or "").parent == folder
    for version, wheel in built.items():
        release_of(real["pypi"], version, wheel)
    keeps_a_port_of_its_own(real["vault"])
    yield real
    upgrade.stop_page(real["vault"])


def with_only(version: str, world: dict, shelf: Path) -> Machine:
    """A machine with this release in a folder of its own."""
    machine = Machine(world, shelf)
    with pytest.MonkeyPatch.context() as unchecked:
        unchecked.setattr(versions, "check", lambda *args: [])
        machine.versions.take(pins.judged(version), REAL_UV, [], None, ())
    machine.versions.switch(version)
    machine.versions.put_launcher(machine.program)
    return machine


@pytest.fixture
def released(among_releases, shelf) -> Machine:
    return with_only(FIRST, among_releases, shelf)


@pytest.fixture(scope="session")
def published() -> tuple[str, bytes]:
    """The newest release on PyPI and its wheel: what the people who upgrade
    to this one have, and what decides whether it may be taken."""
    try:
        with urllib.request.urlopen("https://pypi.org/pypi/erudition-mcp/json", timeout=60) as answer:
            said = json.load(answer)
        [listed] = [one for one in said["urls"] if one["packagetype"] == "bdist_wheel"]
        with urllib.request.urlopen(listed["url"], timeout=60) as answer:
            wheel = answer.read()
    except OSError as exc:
        if "CI" in os.environ:
            raise
        pytest.skip(f"needs the network ({exc})")
    assert hashlib.sha256(wheel).hexdigest() == listed["digests"]["sha256"]
    return said["info"]["version"], wheel


@pytest.fixture
def released_by_uv(among_releases, shelf, monkeypatch) -> BeforeTheMove:
    """A machine with a uv tool install of the first of them."""
    monkeypatch.setattr(BeforeTheMove, "index", ("--default-index", "https://pypi.org/simple"))
    return BeforeTheMove(among_releases, shelf, *RELEASES)


def upgraded(machine: Machine, version: str, *asked: str, by: list[str] | None = None) -> list[str]:
    """`erudition upgrade --to <version>`, or with `asked`, by the version in
    use, in a process of its own; `by`: by what this command starts."""
    asked = asked or ("--to", version)
    by = by or [versions.command(machine.host().prefix)[0], "-P"]
    done = subprocess.run([*by, "-c", BY_THE_VERSION_IN_USE, machine.world["pypi"].url, str(machine.world["tmp"]), *asked, "--vault", str(machine.world["vault"])],
                          capture_output=True, text=True, encoding="utf-8", timeout=600, cwd=machine.world["tmp"])
    assert done.returncode == 0, done.stdout + done.stderr
    assert machine.versions.current() == version
    nothing_is_there_that_nobody_compared(machine, done.stdout.splitlines())
    return done.stdout.splitlines()


async def a_session(machine: Machine, during: Callable[[ClientSession], Awaitable[None]]) -> None:
    """An MCP client that starts the `erudition` on the PATH."""
    server = StdioServerParameters(command=str(machine.program), args=[], cwd=machine.world["tmp"],
                                   env=os.environ | {"ERUDITION_VAULT_PATH": str(machine.world["vault"])})
    async with stdio_client(server, errlog=sys.__stderr__) as (reads, writes), ClientSession(reads, writes) as session:
        await session.initialize()
        await during(session)


def found(out: list[str]) -> list[str]:
    """Without the number of a process, and without what bootstrap is needed for."""
    return [re.sub(r"(process) \d+|(asks for it) \(.*\)", lambda one: f"{one[1]} N" if one[1] else one[2], line) for line in out]


async def asks(session: ClientSession) -> None:
    answer = await session.call_tool("scope_info", {})
    assert not answer.isError and answer.content


def everything_works(machine: Machine, version: str) -> None:
    """What a session needs of the `erudition` on the PATH."""
    assert machine.says() == f"erudition {version}"
    for shell, options in SHELLS.items():
        if found := shutil.which(shell):
            done = subprocess.run([found, *options, "erudition --version"], capture_output=True, text=True, encoding="utf-8", timeout=60)
            assert (done.returncode, done.stdout.strip()) == (0, f"erudition {version}"), (shell, done)
    hook = json.dumps({"hook_event_name": "Stop", "session_id": "s", "padding": "x" * 200 * 1024}).encode()
    harmless, unreadable = (json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": given, "cwd": str(machine.world["tmp"])}).encode()
                            for given in ({"command": "git status"}, {}))
    guard, work = ["hook", "git-guard", "--scope", "acme"], {"CLAUDE_CONFIG_DIR": str(machine.world["home"] / ".claude-work" / ".claude")}
    for args, sent, code, account in ((["hook", "stop"], hook, 0, {}), (guard, harmless, 0, work), (guard, unreadable, 2, work),
                                      (["doctor", "--vault", str(machine.world["tmp"] / "no vault")], b"", 1, {}), (["quokka"], b"", 2, {})):
        done = subprocess.run([str(machine.program), *args], input=sent, capture_output=True, timeout=120, cwd=machine.world["tmp"],
                              env=os.environ | {"ERUDITION_VAULT_PATH": str(machine.world["vault"])} | account)
        assert done.returncode == code and b"Traceback" not in done.stderr, (args, done)
    anyio.run(a_session, machine, asks)


def accounts_are_set_up(machine: Machine) -> None:
    """`erudition bootstrap` of the version in use, for both accounts."""
    for account in ([], ["--scope", "acme"]):
        done = by_itself(machine, "bootstrap", "--yes", *account)
        assert done.returncode == 0, done.stdout + done.stderr


def doctors_say(machine: Machine) -> tuple[set[str], str]:
    """What each account's doctor fails, and how the second account's hooks
    stand. Left out: the version, which the vault pins otherwise, and what
    the stand-in for `claude` can't answer the first account."""
    said = {account: json.loads(by_itself(machine, "doctor", "--json", *(["--scope", account] if account else [])).stdout)["checks"] for account in ("", "acme")}
    failing = {f"{account} {one['id']}: {one['detail']}" for account, checks in said.items() for one in checks
               if one["status"] == "fail" and one["id"] != "version" and (account, one["id"]) != ("", "mcp")}
    return failing, next(one["status"] for one in said["acme"] if one["id"] == "hooks")


def refuses_and_lets_through(machine: Machine) -> tuple[int, int]:
    """What the second account's git-guard ends with, as its settings.json
    has it and Claude Code runs it: for a command that it may not run, and
    for one that only looks."""
    from test_hook_net import FORBIDDEN, HARMLESS, as_claude_code_runs

    settings = json.loads((Path.home() / ".claude-work" / ".claude" / "settings.json").read_text(encoding="utf-8"))
    [guard] = [hook for group in settings["hooks"]["PreToolUse"] if group["matcher"] == "Bash" for hook in group["hooks"]]
    said = [as_claude_code_runs(guard, command, machine.world["tmp"]).code for command in (FORBIDDEN, HARMLESS)]
    return said[0], said[1]


def by_itself(machine: Machine, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(machine.program), *args, "--vault", str(machine.world["vault"])], capture_output=True, text=True, encoding="utf-8",
                          timeout=120, cwd=machine.world["tmp"], stdin=subprocess.DEVNULL)


def pins_now(machine: Machine) -> str:
    return upgrade._pin(machine.world["vault"], strict=True).version or "nothing"


def page_says(machine: Machine) -> tuple[str, int]:
    """The version that the vault's page server answers with, and its port."""
    port = json.loads((machine.world["vault"] / ".erudition/ui.json").read_text(encoding="utf-8"))["port"]
    asked = urllib.request.Request(f"http://127.0.0.1:{port}/api/hello", json.dumps({"id": "a" * 16, "nonce": "a" * 32}).encode(),
                                   {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(asked, timeout=30) as answer:
        return json.loads(answer.read())["version"], port


@pytest.mark.wheels
@pytest.mark.timeout(900)
@pytest.mark.xdist_group("wheels")
class TestReleases:
    """The program as it is released, upgraded by the version in use."""

    def test_an_install_and_two_upgrades_each_leave_a_working_erudition(self, released, monkeypatch):
        """The stand-in for `claude` lists no server to the personal account's
        doctor, so there `erudition bootstrap` is asked for each time."""
        what_bootstrap_takes(released.world["vault"])
        a_claude(released.world["tmp"] / "programs")
        monkeypatch.setenv("FAKE_CLAUDE_LOG", str(released.world["tmp"] / "claude-calls.jsonl"))
        everything_works(released, FIRST)
        for before, version in itertools.pairwise(RELEASES):
            out = upgraded(released, version)
            assert out[1] == f"✅ upgrade: {version} installed; a session that is open keeps {before} until it ends"
            whose = ("", " --scope acme") if version == SECOND else ("",)
            assert found(out[2:]) == [f"↷ upgrade: to do: erudition bootstrap{scope}, since {version}'s doctor asks for it" for scope in whose], out
            everything_works(released, version)
            accounts_are_set_up(released)
        assert out[2].endswith("(mcp)") and released.names() == list(RELEASES)

    def test_the_newest_release_takes_this_one_beside_an_account_it_set_up(self, among_releases, shelf, published, monkeypatch):
        """The code that decides is the published one's, and the settings that
        this one's doctor judges are those which the published one wrote."""
        before, wheel = published
        what_bootstrap_takes(among_releases["vault"])
        a_claude(among_releases["tmp"] / "programs")
        monkeypatch.setenv("FAKE_CLAUDE_LOG", str(among_releases["tmp"] / "claude-calls.jsonl"))
        release_of(among_releases["pypi"], before, wheel)
        machine = with_only(before, among_releases, shelf)
        accounts_are_set_up(machine)
        assert doctors_say(machine) == (set(), "ok")

        upgraded(machine, THIRD)

        everything_works(machine, THIRD)
        assert doctors_say(machine)[0] == set()
        accounts_are_set_up(machine)
        assert doctors_say(machine) == (set(), "ok")
        knows_the_net = rank(before) >= (0, 25, 0)
        for back, left in ((before, THIRD), (THIRD, before)):
            assert upgraded(machine, back, "--back") == went(back, left)
            assert doctors_say(machine)[0] == (set() if knows_the_net or back == THIRD else
                                               {f"{account} {id}: {detail}" for id, _, detail, account in NOT_KNOWN_BEFORE})
            assert refuses_and_lets_through(machine) == (2, 0), "as this one's bootstrap wrote the hooks"
        accounts_are_set_up(machine)
        assert doctors_say(machine) == (set(), "ok")

    def test_a_running_server_answers_through_the_upgrades_and_keeps_its_folder(self, released):
        """Two small versions lie between, so that its own is soon too old to be kept."""
        released.install("0.90.2", "0.90.3")
        released.versions.switch(FIRST)
        released.release("0.90.6")
        during: list[int] = []

        async def through_two_upgrades(session: ClientSession) -> None:
            await asks(session)
            for version in (SECOND, THIRD):
                during.append(0)
                async with anyio.create_task_group() as group:
                    async def upgrades(version: str = version) -> None:
                        await anyio.to_thread.run_sync(upgraded, released, version)
                        group.cancel_scope.cancel()

                    group.start_soon(upgrades)
                    while True:
                        with anyio.CancelScope(shield=True):
                            await asks(session)
                        during[-1] += 1
                        await anyio.sleep(0.05)
                await asks(session)
            assert released.names() == [FIRST, "0.90.3", SECOND, THIRD], "it runs from the first, and 0.90.2 is gone"

        anyio.run(a_session, released, through_two_upgrades)

        assert min(during) >= 5, during
        upgraded(released, "0.90.6")
        assert released.names() == [SECOND, THIRD, "0.90.6"]

    def test_the_page_server_is_the_new_versions_at_the_same_address(self, released):
        done = subprocess.run([str(released.program), "ui", "--link"], capture_output=True, text=True, encoding="utf-8", timeout=120,
                              cwd=released.world["tmp"], env=os.environ | {"ERUDITION_VAULT_PATH": str(released.world["vault"])})
        assert done.returncode == 0, done
        version, port = page_says(released)
        assert version == FIRST and released.versions.is_in_use(FIRST)

        upgraded(released, SECOND)

        assert page_says(released) == (SECOND, port)
        assert released.versions.is_in_use(SECOND) and not released.versions.is_in_use(FIRST)

    def test_the_steps_of_an_install_add_up_to_the_time_it_took(self, released):
        """By the test's clock, which looks as the command begins, once Python
        has loaded it, and as its last line comes."""
        says_when = BY_THE_VERSION_IN_USE.replace("sys.exit(", "import time\nprint(time.time())\nsys.exit(")
        with subprocess.Popen([versions.command(released.host().prefix)[0], "-P", "-c", says_when, released.world["pypi"].url, str(released.world["tmp"]),
                               "--to", SECOND, "--vault", str(released.world["vault"])], stdout=subprocess.PIPE, text=True, encoding="utf-8",
                              cwd=released.world["tmp"], env=os.environ | {"PYTHONUNBUFFERED": "1"}) as run:
            lines = [(time.time(), line) for line in run.stdout]
        begun, ended = float(lines[0][1]), lines[-1][0]
        assert run.returncode == 0 and released.versions.current() == SECOND, lines

        said = json.loads((released.home / "steps.json").read_text(encoding="utf-8"))

        seconds = {one["key"]: one["seconds"] for one in said["done"]}
        assert list(seconds) == said["plan"] == ["published", "fetched", "installed", "checked", "in use", "page", "tidied"]
        assert sum(seconds.values()) == pytest.approx(ended - begun, abs=0.5), seconds
        assert datetime.fromisoformat(said["at"]).timestamp() == pytest.approx(begun, abs=0.5)
        assert released.state()["at"] == said["states"][-1]

    @pytest.mark.parametrize("way", ["erudition upgrade", "uvx"])
    @pytest.mark.parametrize("to, then", [(FIRST, SECOND), (SECOND, THIRD)], ids=["the same version", "a newer one"])
    def test_a_uv_tool_install_moves_and_goes_back_and_forward_beside_its_server(self, released_by_uv, way, to, then):
        """The server is one of uv's version all the while. On Windows it
        holds uv's program, and each new start goes through the bridge until
        the first upgrade after it has ended."""
        machine = released_by_uv
        everything_works(machine, FIRST)
        by = [REAL_UV, "tool", "run", *machine.offered(), "--from", f"erudition-mcp=={THIRD}", "python"] if way == "uvx" else None

        def steps() -> None:
            last = bridge_line(machine, "{}") if WINDOWS else (
                f"↷ upgrade: uv's old install is still in use, by process N in {os.path.realpath(machine.world['tmp'])}; "
                f"once that session has ended, delete it: {machine.deletes()}")
            out = found(upgraded(machine, to, by=by))
            assert [*out[:2], out[-1]] == [f"↷ upgrade: installing {to} in a folder of its own, beside uv's {FIRST}",
                                           f"✅ upgrade: {to} installed; a session that is open keeps uv's {FIRST} until it ends", last.replace("{}", to)]
            assert {f"↷ upgrade: to do: erudition bootstrap{scope}, since {to}'s doctor asks for it" for scope in ("", " --scope acme")} <= set(out[2:-1])
            assert all(line.startswith("↷ upgrade: to do: ") for line in out[2:-1]), "neither account is set up"
            everything_works(machine, to)
            upgraded(machine, then)
            everything_works(machine, then)
            for back, left in ((to, then), (then, to)):
                assert found(upgraded(machine, back, "--back")) == [*went(back, left), last.replace("{}", back)]
                everything_works(machine, back)

        async def beside(session: ClientSession) -> None:
            await asks(session)
            await anyio.to_thread.run_sync(steps)
            await asks(session)

        anyio.run(a_session, machine, beside)
        assert upgraded(machine, then) == [f"✅ upgrade: {then} installed (pypi), as asked (the vault pins {pins_now(machine)})", machine.holds()]
        assert launcher.leads_to(machine.program.read_bytes(), machine.home)
        everything_works(machine, then)

    @windows_only
    def test_a_move_that_uvs_program_started_puts_the_launcher_there_at_once(self, released_by_uv, monkeypatch):
        """uv's program stands on the `sys.path` of what it starts, and its
        check of the new version imports `mcp`."""
        monkeypatch.setenv("AS_STARTED_BY", str(released_by_uv.program))
        assert upgraded(released_by_uv, SECOND)[-1] == released_by_uv.holds()
        everything_works(released_by_uv, SECOND)

    def test_no_start_fails_during_the_move(self, released_by_uv, capsys):
        """200 at least, from before the move until after it, and each finds a
        program. On Windows a start that is under way while the launcher takes
        its program's place may end with 1; it is counted and tried again."""
        machine, over, ran_into_it = released_by_uv, threading.Event(), []

        def program() -> tuple[int, int]:
            found = os.stat(machine.program)
            return found.st_size, found.st_mtime_ns

        def start() -> str:
            before = program()
            done = subprocess.run([str(machine.program), "--version"], capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=machine.world["tmp"])
            if WINDOWS and done.returncode == 1 and program() != before:
                ran_into_it.append(threading.get_ident())
                return machine.says()
            assert (done.returncode, done.stderr) == (0, ""), done
            return done.stdout.strip()

        def starts() -> list[str]:
            said: list[str] = []
            while not over.is_set() or len(said) < 200:
                said.append(start())
            return said

        with ThreadPoolExecutor(2) as pool:
            running = [pool.submit(starts) for _ in range(2)]
            try:
                upgraded(machine, SECOND)
            finally:
                over.set()
            said = [each.result(timeout=300) for each in running]
        with capsys.disabled():
            print(f"\n{sum(map(len, said))} starts during the move, {len(ran_into_it)} ran into the swap")
        assert all(set(each) <= {f"erudition {FIRST}", f"erudition {SECOND}"} and each[0] != each[-1] == f"erudition {SECOND}" for each in said)
        assert len(set(ran_into_it)) == len(ran_into_it), "one swap can end one start of each of the two"

    def test_doctor_and_the_next_upgrade_see_that_uv_put_its_program_back(self, released_by_uv):
        machine = released_by_uv

        def doctor_finds(check: str) -> list[tuple[str, str]]:
            by = versions.command(machine.versions.folder(machine.versions.current()))
            done = subprocess.run([*by, "doctor", "--json", "--vault", str(machine.world["vault"])], capture_output=True, text=True, encoding="utf-8", timeout=120)
            return [(one["status"], one["detail"]) for one in json.loads(done.stdout)["checks"] if one["id"] == check]

        upgraded(machine, SECOND)
        assert doctor_finds("launcher") == []
        machine.uv_installs(THIRD, "--force")
        assert machine.says() == f"erudition {THIRD}"
        [(status, said)] = doctor_finds("launcher")
        assert status == "warn" and said.endswith("erudition upgrade puts the launcher back")

        out = upgraded(machine, THIRD)
        assert out[0] == not_trusted(machine, SECOND) and out[-1] == machine.holds()
        everything_works(machine, THIRD)
        assert doctor_finds("launcher") == []
        _set_pin(machine.world, THIRD)
        upgraded(machine, SECOND, "--back")
        assert doctor_finds("version") == [("warn", f"{SECOND} installed; {THIRD} is held back on this machine")]

    def test_what_is_damaged_is_mended_as_the_guard_says(self, among_releases, shelf, monkeypatch):
        """By its two commands, with the newest release in use. First what no
        record has a hash of; then two files in place, each one with uv's
        cache, so what is made from there is damaged as well. The cache is a
        copy, since the other tests share theirs."""
        from test_hook_net import HARMLESS, as_claude_code_runs

        cache = among_releases["tmp"] / "a cache of its own"
        if (shelf / "uv-cache").is_dir():
            shutil.copytree(shelf / "uv-cache", cache)
        monkeypatch.setenv("UV_CACHE_DIR", str(cache))
        monkeypatch.setenv("UV_LINK_MODE", "hardlink")
        machine = with_only(THIRD, among_releases, shelf)
        _set_pin(machine.world, THIRD)
        (offered := among_releases["tmp"] / "an index").mkdir()
        (offered / f"erudition_mcp-{THIRD}-py3-none-any.whl").write_bytes(among_releases["pypi"].answers[f"/packages/erudition_mcp-{THIRD}-py3-none-any.whl"])

        def guard() -> tuple[int, str]:
            code, _, err = as_claude_code_runs(bootstrap.scope_hook("git-guard", "acme"), HARMLESS, machine.world["tmp"],
                                               CLAUDE_CONFIG_DIR=str(machine.world["home"] / ".claude-work" / ".claude"))
            return code, err.decode()

        def in_place(site: Path) -> None:
            for file in (site / "erudition/hook_guard.py", site / "mcp/types.py"):
                assert file.stat().st_nlink > 1 and own_temp.holds(file, cache)
                with open(file, "ab") as written:
                    written.write(b"\ndef broken(:\n")

        def where_no_hash_is(site: Path) -> None:
            for file in (*site.glob("erudition/__pycache__/hook_guard.*.pyc"), *site.glob("mcp/__pycache__/types.*.pyc")):
                file.write_bytes(file.read_bytes()[: file.stat().st_size * 2 // 3])
            for folder in (site / "anyio", *site.glob("anyio-*.dist-info")):
                shutil.rmtree(folder)
            assert versions.damage(machine.versions.folder(THIRD)) is None and machine.says() == f"erudition {THIRD}"

        assert guard() == (0, "")
        for damages in (where_no_hash_is, in_place):
            damages(next(machine.versions.folder(THIRD).glob("**/site-packages")))
            code, said = guard()
            assert code == 2 and "BLOCKED: git-guard doesn't work (" in said
            install, then = upgrade.MEND.split(", then ")
            assert f"to close every session and run {install}, then {then}." in said

            done = subprocess.run([*install.split(), "--no-config", "--find-links", str(offered)], capture_output=True, text=True, encoding="utf-8", timeout=300)
            assert done.returncode == 0 and machine.says() == f"erudition {THIRD}" and guard() == (0, ""), done
            assert then == "erudition upgrade"
            out = upgraded(machine, THIRD, "--vault", str(machine.world["vault"]), by=[str(among_releases["folder"] / versions.PYTHON), "-P"])
            blamed = any(line.startswith(f"⚠️ upgrade: with uv's cache {THIRD} came to this: its files aren't what was judged (") for line in out)
            assert blamed == (damages is in_place), out
            assert versions.damage(machine.versions.folder(THIRD)) is None and guard() == (0, "")
            anyio.run(a_session, machine, asks)
        everything_works(machine, THIRD)

    def test_what_the_launcher_adds_to_a_start(self, released, capsys):
        """The median of 30. A machine of CI's is held to nothing."""
        ways = {"through the launcher": [str(released.program)], "its version alone": versions.command(released.versions.folder(FIRST))}
        took: dict[str, list[float]] = {way: [] for way in ways}
        for _ in range(30):
            for way, argv in ways.items():
                begun = time.perf_counter()
                subprocess.run([*argv, "--version"], check=True, capture_output=True, timeout=60)
                took[way].append((time.perf_counter() - begun) * 1000)
        through, alone = (statistics.median(times) for times in took.values())
        with capsys.disabled():
            print(f"\n--version: {through:.1f} ms through the launcher, {alone:.1f} ms without, {through - alone:.1f} ms added")
        assert through - alone <= (80 if WINDOWS else 40) or "CI" in os.environ
