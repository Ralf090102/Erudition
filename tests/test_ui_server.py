"""`erudition ui` (v13/05): the real process on `ui_world`, spoken to over
HTTP. `Ui` starts `ui.run` in a child with short limits and a stand-in
doctor that counts its runs; one test uses the real doctor. What a browser
does with its login, reloads and closed tabs is checked in scripts/ui_check.py."""

from __future__ import annotations

import ast
import contextlib
import dataclasses
import datetime as dt
import functools
import gc
import http.client
import itertools
import json
import os
import re
import secrets
import shutil
import signal
import socket
import ssl
import stat
import struct
import subprocess
import sys
import threading
import time
import uuid
import weakref
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest

import erudition
import pace
import page_world
import ui_world
import update_world
from erudition import accesspage, doctor, door, home, logline, tailscale, ui, updates
from erudition.access import write_lock
from erudition.manifest import DEFAULT_MANIFEST_PATH, load_manifest

CHILD = """\
import json, os, signal, sys
if "UI_PID" in os.environ:
    with open(os.environ["UI_PID"], "w", encoding="utf-8") as told:
        told.write(str(os.getpid()))
if "UI_WORLD_CLOCK" in os.environ:
    import ui_world
    ui_world.shift_clock()
from erudition import tailscale, ui
tailscale.installed = lambda: None
ui.PORTS = range(*json.loads(os.environ["UI_PORTS"]))
if "UI_WATCHED" in os.environ:
    def note(event, args):
        opened = str(args[0]) if event == "open" else ""
        if event == "subprocess.Popen" or opened.endswith(".jsonl"):
            os.write(watched, f"{event} {args[0] or args[1]}\\n".encode())
    watched = os.open(os.environ["UI_WATCHED"], os.O_CREAT | os.O_APPEND | os.O_WRONLY)
    sys.addaudithook(note)
limits, doctor, argv = (json.loads(arg) for arg in sys.argv[1:])
way = None
if "UI_TAILNET" in os.environ:
    import ui_world
    way = ui_world.its_way()
sys.exit(ui.run(argv, ui.Limits(**limits), tuple(doctor) or ui.DOCTOR, way))
"""
STUB = """\
import os, sys
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
with open(os.environ["STUB_LOG"] + ".env", "a", encoding="utf-8") as f:
    f.write(" ".join(sorted(n for n in os.environ if n == "CLAUDE_CONFIG_DIR" or n.startswith("ERUDITION_"))) + "\\n")
print(os.environ.get("STUB_PRINTS", "{}"))
sys.exit(1)
"""


STARTER = """\
import subprocess, sys
sys.exit(subprocess.call([sys.executable, *sys.argv[1:]]))
"""
"""Python as Windows has it in a virtual environment: the program that is
started starts the real one and ends when that has ended."""


class Taken:
    """Other programs that listen on `ports` of `host`."""

    def __init__(self, *ports: int, host: str = "127.0.0.1", queue: int = 128):
        self.sockets = [socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) for _ in ports]
        try:
            for listener, port in zip(self.sockets, ports, strict=True):
                if sys.platform != "win32":
                    # platform: only Windows lets SO_REUSEADDR take a port somebody listens on
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                if listener.family == socket.AF_INET6:
                    # platform: a listener on :: takes IPv4 connections too unless told not to, which is Windows' default
                    listener.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                listener.bind((host, port))
                listener.listen(queue)
        except OSError:
            self.__exit__()
            raise

    def __enter__(self) -> Taken:
        return self

    def __exit__(self, *_: object) -> None:
        for listener in self.sockets:
            listener.close()


def taken_from_the_dead(port: int) -> contextlib.AbstractContextManager:
    """Another program listens on the port of a server that was killed, as
    soon as there is a way to."""
    until = time.monotonic() + 5
    while time.monotonic() < until:
        with contextlib.suppress(OSError):
            return Taken(port)
        time.sleep(0.05)
    # platform: Windows gives a port that a server had for itself to nobody while an end of a connection to it is left, which can be minutes.
    return contextlib.nullcontext()


def claimed(blocks: list[range], locks: range) -> tuple[socket.socket, range]:
    """One of the `blocks` of ports, for this process alone while it runs: it
    listens on the lock port that goes with the block, so a test worker beside
    it, of this run or of another on the same machine, finds that one taken and
    goes on to the next. A block that some other program listens in is left out."""
    for turn in range(len(blocks)):
        at = (os.getpid() + turn) % len(blocks)
        lock = socket.socket()
        try:
            lock.bind(("127.0.0.1", locks[at]))
            lock.listen()
            with Taken(*blocks[at]):
                return lock, blocks[at]
        except OSError:
            lock.close()
    raise RuntimeError("every block of ports is taken")


_CLAIM, _OWN = claimed([range(first, first + 25) for first in range(31_000, 32_400, 25)], range(32_400, 32_500))
OWN_PORTS = (_OWN.start, _OWN.stop)
"""Where this process's servers look for a port, so that no test beside it
takes the one that a stopped server is to come back on."""


@functools.cache
def _own_real_port() -> tuple[socket.socket, range]:
    return claimed([range(port, port + 1) for port in ui.PORTS], range(32_500, 32_600))


def keeps_a_port_of_its_own(vault: Path) -> None:
    """For a server that a hook or a command starts as a user's: it looks in
    the real range, first at a port that no other test's vault is given."""
    ui_world.write(vault, ".erudition/ui-address.json", json.dumps({"port": _own_real_port()[1].start}))


class Ui:
    """One `erudition ui` process and a client that knows its link."""

    def __init__(self, tmp: Path, *argv: str, cwd: Path | None = None, real_doctor: bool = False,
                 env: dict[str, str] | None = None, starter: bool = False, **limits: float):
        stub = tmp / "stub.py"
        stub.write_text(STUB, encoding="utf-8")
        self.log, self.told = tmp / "doctor-runs.txt", tmp / f"server-{secrets.token_hex(4)}.pid"
        command = [] if real_doctor else [sys.executable, str(stub)]
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
        self.process = subprocess.Popen(
            [sys.executable, *(["-c", STARTER] if starter else []), "-c", CHILD, json.dumps({"tick": 0.05, **limits}), json.dumps(command),
             json.dumps(argv or ["--no-open"])],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", cwd=cwd or tmp,
            env={"UI_PORTS": json.dumps(OWN_PORTS), **(env or os.environ), "STUB_LOG": str(self.log), "UI_PID": str(self.told), "PYTHONIOENCODING": "utf-8"},
            creationflags=flags)
        self.link, self.key, self.port = "", "", 0
        self.said: list[str] = []

    @property
    def pid(self) -> int:
        """The server's own number, as it says it. `process` can be a starter."""
        return int(self.told.read_text(encoding="utf-8"))

    def kill(self) -> None:
        """Ends the server as a crash does, and is back once it has ended: what
        started it ends then too, and until then the server can still answer."""
        try:
            if self.process.poll() is None:
                with contextlib.suppress(OSError, ValueError):
                    os.kill(self.pid, signal.SIGTERM if sys.platform == "win32" else signal.SIGKILL)
                    self.process.wait(10)
        finally:
            self.process.kill()
            self.process.wait(10)

    def ready(self) -> Ui:
        seen = self.said
        assert self.process.stdout is not None
        for line in self.process.stdout:
            seen.append(line)
            if line.startswith("http://"):
                self.link = line.strip()
                self.port = int(self.link.split(":")[2].split("/")[0])
                return self
        raise AssertionError(f"no link: {''.join(seen)}")

    @property
    def token(self) -> str:
        start, token = self.link.split("#login=")
        assert start == f"http://127.0.0.1:{self.port}/"
        return token

    def ask(self, method: str, path: str, body: object = None, **headers: str | None) -> tuple[int, str, dict[str, str]]:
        host = f"127.0.0.1:{self.port}"
        sent: dict[str, str | None] = {"Host": host, "X-Erudition-Key": self.key or None}
        if method == "POST":
            sent |= {"Origin": f"http://{host}", "Content-Type": "application/json"}
        sent |= {name.replace("_", "-"): value for name, value in headers.items()}
        data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            for name, value in sent.items():
                if value is not None:
                    connection.putheader(name, value)
            if method == "POST":
                connection.putheader("Content-Length", str(len(data or b"")))
            connection.endheaders(data)
            answer = connection.getresponse()
            return answer.status, answer.read().decode(), {k.lower(): v for k, v in answer.getheaders()}
        finally:
            connection.close()

    def login(self) -> Ui:
        self.ready()
        status, text, _ = self.use_link()
        assert status == 200, text
        self.key = json.loads(text)["key"]
        return self

    def use_link(self) -> tuple[int, str, dict[str, str]]:
        return self.ask("POST", "/api/login", {"token": self.token}, X_Erudition_Key=None)

    def home(self) -> dict:
        status, text, _ = self.ask("GET", "/api/home")
        assert status == 200, text
        return json.loads(text)

    def settled(self) -> dict:
        """The document once no doctor runs."""
        for _ in range(400):
            document = self.home()
            if not document["doctor_running"]:
                return document
            time.sleep(0.05)
        raise AssertionError("doctor never ended")

    def runs(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def ends(self, within: float = 15) -> int:
        return self.process.wait(within)


def result_from(vault: Path, hours_ago: float, failed: bool = True, account: str = "personal", host: str = ui_world.HOST) -> None:
    """This machine's doctor result, dated from the real clock the server uses."""
    stamp = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours_ago)).strftime(doctor.CACHE_TIME)
    checks = [ui_world.check("skills", "fail" if failed else "ok", "not linked: recipes", "erudition bootstrap")]
    doctor.write_cache(vault, account, {
        "schema": 1, "erudition": "0.13.0", "generated_at": stamp, "checks": checks, "host": host,
        "scope": None if account == "personal" else account, "vault": str(vault), "failed": failed})


@pytest.fixture
def vault(tmp_path, monkeypatch):
    vault = ui_world.build(tmp_path, monkeypatch)
    result_from(vault, hours_ago=1)
    return vault


@pytest.fixture
def start(request, tmp_path, vault):
    started: list[Ui] = []

    def _start(*argv: str, **options) -> Ui:
        started.append(Ui(tmp_path, *argv, starter=getattr(request, "param", False), **options))
        return started[-1]

    yield _start
    for running in started:
        running.kill()
        if running.process.stdout:
            running.process.stdout.close()


EITHER_WAY = pytest.mark.parametrize("start", [False, True], indirect=True, ids=["started itself", "by a starter"])
"""For a test that asks which process the server is, or whether that ended:
on Windows, inside a virtual environment, it isn't the one that was started."""


def state(vault: Path) -> dict:
    return json.loads((vault / ".erudition/ui.json").read_text(encoding="utf-8"))


# --- login and refusals ----------------------------------------------------------


def test_the_link_works_once_and_gives_the_page(start):
    server = start().login()

    document = server.home()
    assert document["schema"] == 2 and document["activity"]["state"] == "ok" and document["doctor_running"] is False
    status, text, headers = server.ask("GET", "/")
    assert status == 200 and "<title>Erudition</title>" in text
    assert headers["content-security-policy"] == "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'"
    assert (headers["cache-control"], headers["x-content-type-options"], headers["referrer-policy"]) == (
        "no-store", "nosniff", "no-referrer")

    again, text, _ = server.use_link()
    assert again == 403 and json.loads(text)["reason"] == "login" and "key" not in json.loads(text)


def test_each_login_has_its_own_key_and_no_answer_sets_a_cookie(start):
    first = start().login()
    second = start().login()
    assert first.key != second.key
    first.home()
    second.home()
    for method, path, body in (("GET", "/", None), ("GET", "/api/home", None), ("POST", "/api/ping", {"page": "a"})):
        assert "set-cookie" not in first.ask(method, path, body)[2]
    again = start().ready()
    assert "set-cookie" not in again.use_link()[2]


@pytest.mark.parametrize("path", ["/", "/app.js", "/style.css", "/icon.svg"])
def test_the_pages_files_need_no_login(start, path):
    assert start().ready().ask("GET", path)[0] == 200


@pytest.mark.parametrize("headers", [{}, {"X_Erudition_Key": "wrong"}, {"Cookie": "erudition_{port}={key}"}])
@pytest.mark.parametrize("method, path", [
    ("GET", "/api/home"), ("GET", "/api/nothing"), ("POST", "/api/refresh"), ("POST", "/api/drafts"),
    ("POST", "/api/ping"), ("POST", "/api/bye"), ("POST", "/api/look"), ("POST", "/api/settings"), ("GET", "/api/install"), ("POST", "/api/upgrade")])
def test_the_vaults_answers_need_this_tabs_key(start, method, path, headers):
    server = start().login()
    headers = {"X_Erudition_Key": None} | {name: value.format(port=server.port, key=server.key) for name, value in headers.items()}
    status, text, _ = server.ask(method, path, {} if method == "POST" else None, **headers)
    assert status == 403 and json.loads(text)["reason"] == "login"


@pytest.mark.parametrize("body, headers, status", [
    (None, {"Origin": "http://evil.example"}, 403),
    (None, {"Origin": None}, 403),
    (None, {"Host": "evil.example"}, 403),
    (None, {"Content_Type": "text/plain"}, 415),
    (b'{"token": "' + b"a" * 70_000 + b'"}', {}, 413),
    (b"[1]", {}, 400),
    ({"token": 3}, {}, 403),
    ({}, {}, 403),
    ({"token": "wrong"}, {}, 403),
])
def test_a_login_that_is_refused_leaves_the_link_working(start, body, headers, status):
    server = start().ready()
    got, text, _ = server.ask("POST", "/api/login", {"token": server.token} if body is None else body, **headers)
    assert got == status and "key" not in json.loads(text)
    assert server.use_link()[0] == 200


def test_a_login_link_expires(start):
    server = start(login=0.1).ready()
    time.sleep(0.3)
    assert server.use_link()[0] == 403


@pytest.mark.parametrize("method, path, body, headers, status", [
    ("GET", "/", None, {"Host": "evil.example"}, 403),
    ("GET", "/login?t=x", None, {}, 404),
    ("GET", "/api/home", None, {"Host": "localhost:{port}"}, 403),
    ("GET", "/api/home", None, {"Host": "evil.example"}, 403),
    ("GET", "/..%2f..%2fpyproject.toml", None, {}, 404),
    ("GET", "/../../pyproject.toml", None, {}, 404),
    ("GET", "/api/nothing", None, {}, 404),
    ("PUT", "/api/home", None, {}, 501),
    ("POST", "/api/ping", {"page": "a"}, {"Origin": "http://evil.example"}, 403),
    ("POST", "/api/ping", {"page": "a"}, {"Origin": None}, 403),
    ("POST", "/api/ping", {"page": "a"}, {"Host": "evil.example"}, 403),
    ("POST", "/api/ping", b"page=a", {"Content_Type": "application/x-www-form-urlencoded"}, 415),
    ("POST", "/api/ping", b'{"page": "' + b"a" * 70_000 + b'"}', {}, 413),
    ("POST", "/api/ping", b"[1]", {}, 400),
    ("POST", "/api/ping", b"{", {}, 400),
    ("POST", "/api/ping", {"page": 3}, {}, 400),
    ("POST", "/api/ping", {"page": "a" * 65}, {}, 400),
    ("POST", "/control/stop", {}, {}, 403),
    ("POST", "/control/login-link", {}, {"X_Erudition_Control": "wrong"}, 403),
])
def test_a_request_that_is_refused(start, method, path, body, headers, status):
    server = start().login()
    headers = {name: value and value.format(port=server.port) for name, value in headers.items()}
    got, text, _ = server.ask(method, path, body, **headers)
    assert got == status, text
    if path.startswith("/api/") and method != "PUT":
        assert "error" in json.loads(text)
    server.home()


@pytest.mark.parametrize("make", [lambda: ui.Server(ui_world.config(), ui.Limits(), ("true",)),
                                  lambda: ui_world.LocalServer(("127.0.0.1", 0), BaseHTTPRequestHandler)], ids=["the page's", "the tests' own"])
def test_a_server_begins_without_asking_for_its_name(vault, monkeypatch, make):
    """Where nobody answers that, as on GitHub's Macs, Python's own server takes half a minute to begin."""
    def asked(*_: object) -> None:
        raise AssertionError("it asked for a name")

    for name in ("getfqdn", "gethostbyaddr", "getnameinfo"):
        monkeypatch.setattr(socket, name, asked)
    make().server_close()


def test_the_server_listens_on_loopback_only(vault):
    server = ui.Server(ui_world.config(), ui.Limits(), ("true",))
    try:
        assert server.socket.getsockname()[0] == "127.0.0.1"
    finally:
        server.server_close()


def test_a_burst_of_connections_waits_for_its_turn(vault):
    """A browser opens one per script; one that is reset leaves the page on
    "Loading" for good."""
    server = ui.Server(ui_world.config(), ui.Limits(), ("true",))
    waiting = []
    try:
        for _ in range(40):
            waiting.append(socket.create_connection(server.server_address[:2], timeout=5))
            waiting[-1].sendall(f"GET /style.css HTTP/1.0\r\nHost: 127.0.0.1:{server.server_port}\r\n\r\n".encode())
        threading.Thread(target=server.serve_forever, daemon=True).start()
        assert [connection.recv(12) for connection in waiting] == [b"HTTP/1.0 200"] * 40
        server.shutdown()
    finally:
        for connection in waiting:
            connection.close()
        server.server_close()


# --- one server per vault -----------------------------------------------------------


@EITHER_WAY
def test_a_second_start_gives_a_new_link_to_the_running_server(start, vault):
    first = start().login()
    second = start().ready()
    assert second.ends() == 0 and second.port == first.port and second.link != first.link
    assert second.use_link()[0] == 200
    assert state(vault)["pid"] == first.pid
    first.home()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_the_state_file_is_private(start, vault):
    start().ready()
    assert (vault / ".erudition/ui.json").stat().st_mode & 0o777 == 0o600


def test_two_starts_at_once_leave_one_server(start):
    both = [start(), start()]
    threads = [threading.Thread(target=server.ready) for server in both]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert both[0].port == both[1].port != 0
    until = time.monotonic() + 20
    while all(server.process.poll() is None for server in both) and time.monotonic() < until:
        time.sleep(0.05)
    time.sleep(0.5)
    assert sorted(server.process.poll() is None for server in both) == [False, True]


def test_the_second_of_two_starts_waits_for_the_first_to_be_findable(vault, monkeypatch):
    """The first is held between opening its port and writing ui.json, where
    a second start would find nobody."""
    made, real_init, real_write = [], ui.Server.__init__, ui._write_state

    def init(self, *args):
        made.append(self)
        real_init(self, *args)

    def write(*args):
        time.sleep(0.5)
        real_write(*args)

    monkeypatch.setattr(ui.Server, "__init__", init)
    monkeypatch.setattr(ui, "_write_state", write)
    limits = ui.Limits(no_page=1, tick=0.05)
    threads = [threading.Thread(target=ui.serve, args=(ui_world.config(), "personal", True, limits, ("true",))) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert len(made) == 1


@EITHER_WAY
def test_a_killed_server_is_replaced(start, vault):
    dead = start().ready()
    dead.kill()
    assert state(vault)["pid"] == dead.pid
    start().login().home()
    assert state(vault)["pid"] != dead.pid


@pytest.mark.parametrize("by_link", [False, True], ids=["in a terminal", "by a link that is asked for"])
def test_a_start_after_a_kill_takes_as_long_as_one_where_no_server_was(start, vault, monkeypatch, by_link):
    """The best of three each, by turns, so both have the machine as it is.
    Asking the dead server cost 2.5 s and 5 s on Windows, whatever the machine.
    `launch_server` starts the real server here, but in this test's ports."""
    servers: list[Ui] = []
    monkeypatch.setattr(ui.launch, "launch_server", lambda _: servers.append(start("--background")))

    def seconds() -> float:
        begun = time.monotonic()
        if by_link:
            ui.link_for(vault, "personal", None, begun + 60)
        else:
            servers.append(start().ready())
        return time.monotonic() - begun

    anew, after_a_kill = [], []
    for _ in range(3):
        anew.append(seconds())
        servers[-1].kill()
        after_a_kill.append(seconds())
        servers[-1].kill()
        (vault / ".erudition/ui.json").unlink()
    assert min(after_a_kill) < 1.5 * min(anew) + 1, (anew, after_a_kill)


@EITHER_WAY
@pytest.mark.parametrize("theirs", [{"version": "0.1.0"}, {"protocol": None}, {"protocol": 3}])
def test_a_server_of_another_version_is_replaced(start, vault, theirs):
    """0.13.0 wrote no protocol and 0.20.0, the last release, wrote 3, and
    their version string can equal this one's."""
    old = start().login()
    path = vault / ".erudition/ui.json"
    written = {name: value for name, value in {**state(vault), **theirs}.items() if value is not None}
    path.write_text(json.dumps(written), encoding="utf-8")
    new = start().login()
    assert old.ends() == 0
    new.home()
    assert state(vault)["pid"] == new.pid and state(vault)["version"] == erudition.__version__


def beside(vault: Path) -> dict[str, str]:
    """The environment of a machine whose vault is `vault`."""
    return {**os.environ, "ERUDITION_VAULT_PATH": str(vault)}


@EITHER_WAY
def test_a_vault_at_a_new_place_gets_a_server_of_its_own_and_its_tabs_back(start, vault, tmp_path):
    """The person moved it while its page was open and told Erudition where it
    is now. The server of the old place, which can show nothing any more, is
    named in the vault as the one that runs."""
    old, moved = start().login(), tmp_path / "elsewhere"
    ui_world.write(vault, f".erudition/{door.PAIRED}", json.dumps({"desk-pc": "s" * 43}))
    vault.rename(moved)
    new = start(env=beside(moved)).login()
    assert old.ends() == 0 and state(moved)["pid"] == new.pid and new.port == old.port
    new.home()
    new.key = old.key
    new.home()
    assert not vault.exists() and door.paired_with(moved) == {"desk-pc"}


def test_a_vault_that_was_moved_while_no_server_ran_keeps_its_page(start, vault, tmp_path):
    old, moved = start().login(), tmp_path / "elsewhere"
    quits(old, vault)
    vault.rename(moved)
    new = start(env=beside(moved)).login()
    new.key = old.key
    assert new.port == old.port and new.home()


@pytest.mark.parametrize("runs", [True, False], ids=["its server runs", "no server"])
@pytest.mark.parametrize("left", ["", ".obsidian/workspace.json", "01-Projects/Oven.md", None], ids=["an empty folder", "obsidian's", "a note", "a file"])
def test_a_moved_vault_is_no_copy_of_what_stands_at_its_old_place(start, vault, tmp_path, left, runs):
    """A program that was open made a folder there again. The vault was taken for a copy of it: its logins and paired
    machines were removed, and the server of the old place went on with an empty vault."""
    old, moved = start().login(), tmp_path / "elsewhere"
    ui_world.write(vault, f".erudition/{door.PAIRED}", json.dumps({"desk-pc": "s" * 43}))
    if not runs:
        quits(old, vault)
    vault.rename(moved)
    ui_world.write(moved, f".erudition/{door.SWITCH}", json.dumps({**SWITCHED_ON, "on": False}))
    if left is None:
        vault.write_text("", encoding="utf-8")
    else:
        vault.mkdir()
    if left:
        ui_world.write(vault, left, "{}\n")
    new = start(env=beside(moved)).login()
    if runs:
        assert old.ends() == 0
    assert new.port == old.port and state(moved)["pid"] == new.pid
    machines = json.loads(new.ask("POST", "/api/machines/state", {})[1])
    assert len(machines["paired"]) == 1 and door.paired_with(moved) == {"desk-pc"}
    new.key = old.key
    new.home()


@EITHER_WAY
def test_a_copy_of_a_vault_gets_a_server_of_its_own_beside_the_firsts(start, vault, tmp_path):
    """A copy names the server of the vault that it was made from."""
    first, copy = start().login(), tmp_path / "copy"
    shutil.copytree(vault, copy)
    assert ui.stop_running(copy, 5) is None
    second = start(env=beside(copy)).login()
    assert second.port != first.port
    assert (state(vault)["pid"], state(copy)["pid"]) == (first.pid, second.pid)
    first.home()
    second.home()


SWITCHED_ON = {"on": True, "port": tailscale.PORTS[3], "name": "my-laptop.tail0000.ts.net", "entries": [tailscale.PORTS[3]],
               "pairings": [{"name": "desk-pc", "hash": "ab" * 32, "paired": "2026-12-01", "used": "2026-12-04"}]}


@pytest.mark.parametrize("runs", [True, False], ids=["beside the first", "after it"])
def test_a_copy_of_a_vault_begins_without_the_firsts_logins_and_machines(start, vault, tmp_path, runs):
    """The copy has the files, and with them the first vault's keys, its door and those who may come in there: its
    server opened a door of its own for them and took the first one's entry from Tailscale."""
    first, copy = start().login(), tmp_path / "copy"
    ui_world.write(vault, f".erudition/{door.PAIRED}", json.dumps({"garden-pc": "s" * 43}))
    if not runs:
        quits(first, vault)
    shutil.copytree(vault, copy)
    ui_world.write(copy, f".erudition/{door.SWITCH}", json.dumps(SWITCHED_ON))
    assert door.address_of(copy) is None
    second = start(env=beside(copy)).login()
    own, second.key = second.key, first.key
    assert second.ask("GET", "/api/home")[0] == 403
    second.key = own
    machines = json.loads(second.ask("POST", "/api/machines/state", {})[1])
    assert machines["on"] is False and machines["paired"] == []
    assert door.paired_with(copy) == frozenset() and door.paired_with(vault) == {"garden-pc"}
    firsts, seconds = ({entry["hash"] for entry in used_logins(place)} for place in (vault, copy))
    assert firsts and seconds and not firsts & seconds
    quits(second, copy)
    third = start(env=beside(copy)).ready()
    third.key = own
    third.home()


def test_a_copy_whose_start_was_stopped_halfway_is_still_known_for_one(vault, tmp_path, monkeypatch):
    """The file that says whose the others are goes last."""
    copy, unlink, went = tmp_path / "copy", Path.unlink, []
    names = (ui.STATE, ui.LOGINS, door.SWITCH, door.PAIRED, door.ADDRESS)
    for place in (vault, copy):
        for name in names:
            ui_world.write(place, f".erudition/{name}", json.dumps({"vault": str(vault)}))

    def goes(path: Path, missing_ok: bool = False) -> None:
        assert door.is_a_copy(copy), f"stopped after {went}"
        unlink(path, missing_ok=missing_ok)
        went.append(path.name)

    with monkeypatch.context() as patched:
        patched.setattr(Path, "unlink", goes)
        ui._begin_as_a_copy(copy)
    assert sorted(went) == sorted(names) and list((copy / ".erudition").glob("ui*")) == []
    assert all((vault / ".erudition" / name).exists() for name in names)


def test_the_first_page_of_a_copy_waits_for_no_port_of_the_firsts(start, vault, tmp_path):
    """The first server gives its port back never: whoever waits for it here waits until the test is ended."""
    first, copy = start().login(), tmp_path / "copy"
    shutil.copytree(vault, copy)
    second = start(port_wait=100_000, env=beside(copy)).login()
    assert second.port != first.port
    second.home()
    first.home()


def test_a_vault_whose_path_is_spelled_otherwise_has_one_server(start, vault, tmp_path):
    link = tmp_path / "link"
    try:
        link.symlink_to(vault, target_is_directory=True)
    except OSError:
        pytest.skip("this account may not create symlinks")
    first = start().login()
    again = start(env=beside(link)).login()
    assert again.port == first.port and again.ends() == 0
    again.key = first.key
    again.home()


@EITHER_WAY
def test_a_server_whose_vault_was_moved_goes_on_and_ends_without_making_it_anew(start, vault, tmp_path):
    server, moved = start().login(), tmp_path / "elsewhere"
    says, page = state(vault), {"page": "a", "thread": None}
    vault.rename(moved)
    assert server.ask("GET", "/api/home")[0] == 503 and server.ask("POST", "/api/ping", page)[0] == 200
    moved.rename(vault)
    server.home()
    vault.rename(moved)
    ui._ask(says, "stop", 5, {})
    assert server.ends() == 0 and not vault.exists()
    assert (moved / ".erudition/ui.json").exists()


# --- one address --------------------------------------------------------------------------


def kept_port(vault: Path) -> object:
    path = vault / ".erudition/ui-address.json"
    return json.loads(path.read_text(encoding="utf-8"))["port"] if path.exists() else None


def used_logins(vault: Path) -> list[dict]:
    """The kept logins, without the links nobody opened yet."""
    return [entry for entry in json.loads((vault / ".erudition/ui-logins.json").read_text(encoding="utf-8")) if "link" not in entry]


def quits(server: Ui, vault: Path) -> None:
    """Told to stop, as an upgrade tells it, and gone."""
    ui._ask(state(vault), "stop", 5, {})
    assert server.ends() == 0


def test_the_real_range_is_below_every_systems_outgoing_ports():
    assert (ui.PORTS[0], ui.PORTS[-1]) == (21600, 21699)


def test_a_server_that_starts_again_has_the_same_address(start, vault):
    """Stopped, then killed: each time the next one is up within a second of
    the port's closing, and the port has just answered requests."""
    first = start().login()
    first.home()
    assert first.port in range(*OWN_PORTS) and kept_port(vault) == first.port
    quits(first, vault)
    second = start().login()
    assert second.port == first.port
    second.home()
    second.kill()
    third = start().login()
    third.home()
    assert third.port == first.port and kept_port(vault) == first.port


def test_a_port_that_just_closed_is_bound_at_once(vault):
    """The connections it answered are still winding down in the system."""
    server = ui.Server(ui_world.config(), ui.Limits(), ("true",))
    port = server.server_port
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    for _ in range(3):
        with socket.create_connection(("127.0.0.1", port), timeout=5) as asking:
            asking.sendall(f"GET /icon.svg HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode())
            while asking.recv(4096):
                pass
    server.finish()
    closed = time.monotonic()
    again = ui.Server(ui_world.config(), ui.Limits(), ("true",), [port])
    try:
        assert again.server_port == port and time.monotonic() - closed < 1
    finally:
        again.server_close()


@pytest.mark.parametrize("option", [None, "SO_REUSEADDR", "SO_REUSEPORT"])
def test_nobody_else_can_listen_on_its_port(vault, option):
    """A second program that shared the port would be sent the tabs' keys."""
    if option and not hasattr(socket, option):
        pytest.skip(f"no {option} here")
    server = ui.Server(ui_world.config(), ui.Limits(), ("true",))
    second = socket.socket()
    try:
        if option:
            second.setsockopt(socket.SOL_SOCKET, getattr(socket, option), 1)
        with pytest.raises(OSError):
            second.bind(("127.0.0.1", server.server_port))
            second.listen()
    finally:
        second.close()
        server.server_close()


def test_two_vaults_have_two_addresses(tmp_path):
    ports = {next(iter(ui.Address(tmp_path / f"vault-{n}").ports())) for n in range(20)}
    assert len(ports) > 10 and ports <= set(ui.PORTS)
    assert next(iter(ui.Address(tmp_path / "vault-3").ports())) in ports


@pytest.mark.parametrize("kept", ["", "[", "[]", '{"port": "x"}', '{"port": true}', '{"port": 80}', '{"port": 21700}'])
def test_an_address_file_that_names_no_port_of_the_range_is_none(tmp_path, kept):
    ui_world.write(tmp_path, ".erudition/ui-address.json", kept)
    fresh = tmp_path / "other"
    fresh.mkdir()
    ports = list(ui.Address(tmp_path).ports())
    assert sorted(ports) == [0, *ui.PORTS] and ports[-1] == 0


def test_a_kept_port_that_is_taken_gives_the_next_free_one_from_then_on(start, vault):
    """Two programs hold the kept port and the one after it."""
    first, last = OWN_PORTS[0], OWN_PORTS[1] - 1
    (vault / ".erudition").mkdir(exist_ok=True)
    ui_world.write(vault, ".erudition/ui-address.json", json.dumps({"port": last}))
    with Taken(last, first):
        moved = start().login()
        assert moved.port == first + 1 and kept_port(vault) == first + 1
        moved.process.send_signal(signal.SIGTERM)
        moved.ends()
        said = moved.process.stdout.read() if moved.process.stdout else ""
    warned = [line for line in "".join([*moved.said, said]).splitlines() if str(last) in line]
    assert warned == [f"erudition ui: port {last} is taken by another program; the page is at {first + 1} from now on."]
    assert start().login().port == first + 1


@contextlib.contextmanager
def held_for_good(path: Path) -> Iterator[None]:
    """`path` can be read and not replaced: on Windows since another program
    has it open, on macOS since its flag says so."""
    if sys.platform == "win32":
        with path.open("rb"):
            yield
        return
    os.chflags(path, stat.UF_IMMUTABLE)
    try:
        yield
    finally:
        os.chflags(path, 0)


@pytest.mark.skipif(sys.platform == "linux", reason="only root can hold a file against its replacement there")
def test_a_page_whose_file_cant_be_replaced_opens_without_its_vaults_name(start, vault):
    """As 0.26.0 left the file: with the port alone. The next start that can
    write there puts the name in."""
    path, port = vault / ".erudition/ui-address.json", OWN_PORTS[0] + 10
    ui_world.write(vault, ".erudition/ui-address.json", json.dumps({"port": port}))
    with held_for_good(path):
        server = start().login()
        server.home()
        quits(server, vault)
        said = server.process.stdout.read() if server.process.stdout else ""
        assert server.port == port and not [line for line in "".join([*server.said, said]).splitlines() if "⚠️" in line or "address" in line], server.said
        assert json.loads(path.read_text(encoding="utf-8")) == {"port": port}
    quits(start().login(), vault)
    assert json.loads(path.read_text(encoding="utf-8")) == {"port": port, "vault": str(vault)}


@pytest.mark.parametrize(("said", "port"), [
    ({"port": ui.PORTS[5]}, ui.PORTS[6]), ({}, ui.PORTS[5]), ({"port": ui.PORTS[5], "vault": "/another/place"}, ui.PORTS[5])])
def test_an_address_that_cant_be_kept_is_told(tmp_path, monkeypatch, said, port):
    """Its tabs wouldn't find the next server, or the file goes on naming
    another vault. The replacement fails here as Windows has it fail."""
    ui_world.write(tmp_path, ".erudition/ui-address.json", json.dumps(said))
    address = ui.Address(tmp_path)

    def held(source: object, target: object) -> None:
        raise PermissionError(13, "Access is denied", str(target))

    monkeypatch.setattr(os, "replace", held)
    monkeypatch.setattr("erudition.dailynote._REPLACE_RETRY_SECONDS", 0.02)
    with pytest.raises(PermissionError):
        address.keep(port)


@pytest.mark.parametrize("host", ["0.0.0.0", "::"])
def test_a_program_that_listens_on_every_address_holds_the_port_too(start, vault, host):
    """macOS lets a server listen on 127.0.0.1 beside it. The tabs would be
    that program's once the server stopped."""
    port = OWN_PORTS[0] + 10
    ui_world.write(vault, ".erudition/ui-address.json", json.dumps({"port": port}))
    try:
        others = Taken(port, host=host)
    except OSError:
        pytest.skip(f"this machine has no {host}")
    with others:
        server = start().login()
        server.home()
        assert server.port == port + 1 and kept_port(vault) == port + 1
        assert len([line for line in server.said if "taken by another program" in line]) == 1


@pytest.mark.skipif(sys.platform == "win32", reason="no full queue is kept there")
def test_a_program_that_answers_nobody_holds_the_port_too(start, vault):
    """It listens on every address and takes no connection, so its queue is
    full and the question gets no answer at all."""
    port = OWN_PORTS[0] + 10
    ui_world.write(vault, ".erudition/ui-address.json", json.dumps({"port": port}))
    waiting: list[socket.socket] = []
    with Taken(port, host="0.0.0.0", queue=1):
        try:
            for _ in range(300):
                waiting.append(socket.create_connection(("127.0.0.1", port), 0.3))
            pytest.skip("this machine's queue has no end")
        except TimeoutError:
            pass
        server = start().login()
        server.home()
        assert server.port == port + 1 and kept_port(vault) == port + 1
        for connection in waiting:
            connection.close()


def paused(pid: int, is_so: bool) -> None:
    """Stops the process `pid` where it is, or lets it go on."""
    if sys.platform != "win32":
        os.kill(pid, signal.SIGSTOP if is_so else signal.SIGCONT)
        return
    import ctypes

    # platform: Windows has no signal for it; what its Task Manager's "suspend" calls takes a handle with PROCESS_SUSPEND_RESUME.
    kernel32, ntdll = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("ntdll")
    kernel32.OpenProcess.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(kernel32.OpenProcess(0x0800, False, pid))
    assert handle.value, ctypes.get_last_error()
    assert (ntdll.NtSuspendProcess if is_so else ntdll.NtResumeProcess)(handle) == 0
    kernel32.CloseHandle(handle)


@EITHER_WAY
def test_a_start_beside_a_server_that_is_slow_for_a_moment_gets_its_link(start, vault):
    """The machine is busy, or the process was paused: it is still this
    vault's server, and its address and logins stay."""
    old = in_background(start, vault)
    logins = used_logins(vault)
    paused(old.pid, True)
    waking = threading.Timer(1.5, paused, (old.pid, False))
    waking.start()
    try:
        beside = start(probe=0.5, port_wait=15).ready()
    finally:
        waking.join()
    assert beside.port == old.port and beside.ends() == 0
    assert kept_port(vault) == old.port and state(vault)["pid"] == old.pid
    assert logins and used_logins(vault) == logins
    assert old.home() and not any("taken" in line for line in beside.said)


def test_that_nobody_listens_on_a_port_is_known_at_once():
    """The best of five. A start knocks at its port several times, and each
    knock took a quarter of a second on Windows, whatever the machine."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    took = []
    for _ in range(5):
        begun = time.monotonic()
        assert not ui._is_held(port)
        took.append(time.monotonic() - begun)
    assert min(took) < ui._KNOCK_SECONDS / 2, took


@pytest.mark.skipif(sys.platform != "win32", reason="only there a full queue refuses, as a port nobody listens on does")
def test_a_server_that_is_too_busy_to_take_a_connection_is_asked_again(vault):
    """Its queue is full for a second. Taken for dead, it would be joined by another."""
    server = ui.Server(ui_world.config(), ui.Limits(), ("true",))
    path = vault / ".erudition/ui.json"
    ui._write_state(path, server, "personal")
    waiting: list[socket.socket] = []
    try:
        with contextlib.suppress(OSError):
            while len(waiting) < 1000:
                waiting.append(socket.create_connection(server.server_address[:2], timeout=0.3))
        assert 0 < len(waiting) < 1000 and not ui._is_held(server.server_port)
        serving = threading.Timer(1, server.serve_forever, (0.05,))
        serving.start()
        link = ui._running_link(path, ui.Limits(probe=15), "personal")
        assert link is not None and link.startswith(f"http://127.0.0.1:{server.server_port}/")
        server.shutdown()
        serving.join()
    finally:
        for connection in waiting:
            connection.close()
        server.server_close()


@pytest.mark.skipif(sys.platform != "win32", reason="only there a full queue refuses, as a port nobody listens on does")
def test_a_start_beside_a_paused_server_with_a_full_queue_gets_its_link(start, vault):
    """It goes on after five seconds, longer than one question waits: the
    start has the `probe` and the `port_wait` of a user's."""
    old = in_background(start, vault)
    paused(old.pid, True)
    waiting: list[socket.socket] = []
    waking = threading.Timer(5, paused, (old.pid, False))
    try:
        with contextlib.suppress(OSError):
            while len(waiting) < 1000:
                waiting.append(socket.create_connection(("127.0.0.1", old.port), timeout=0.3))
        waking.start()
        assert 0 < len(waiting) < 1000 and not ui._is_held(old.port)
        beside = start().ready()
    finally:
        waking.join()
        for connection in waiting:
            connection.close()
    assert beside.port == old.port and beside.ends() == 0
    assert state(vault)["pid"] == old.pid and kept_port(vault) == old.port
    old.home()


def test_a_start_does_not_wait_for_a_program_that_only_has_the_dead_servers_number(start, vault):
    """Here this test's process has it, and nobody the port."""
    says = {"pid": os.getpid(), "port": OWN_PORTS[0] + 7, "control": "x", "version": erudition.__version__, "protocol": ui.PROTOCOL, "account": "personal"}
    ui_world.write(vault, ".erudition/ui.json", json.dumps(says))
    begun = time.monotonic()
    server = start().login()
    assert time.monotonic() - begun < ui.Limits().port_wait / 2
    assert state(vault)["pid"] == server.pid


@pytest.mark.parametrize("began, may_be_asked, runs", [("another time", True, False), ("its own time", True, True), (None, True, True), ("another time", False, True)])
def test_a_process_that_got_the_dead_servers_number_is_not_the_server(vault, monkeypatch, began, may_be_asked, runs):
    """Windows gives a number away again at once: a new server had the dead
    one's and waited two seconds for itself. A release before 0.25.0 wrote no
    time, and a server that was started with more rights tells this one none:
    there the number is all there is."""
    if not may_be_asked:
        monkeypatch.setattr(updates, "process_began", lambda _: updates.NOT_OURS)
    says = {"pid": os.getpid(), "port": OWN_PORTS[0] + 7, "began": updates.process_began(os.getpid()) if began == "its own time" else began}
    begun = time.monotonic()
    assert ui._reach(says, 1) is None
    assert (time.monotonic() - begun > 1) is (runs and sys.platform == "win32")
    assert ui._leaving(says, ui.Limits())() is runs


def test_a_server_is_asked_over_the_connection_it_took():
    """One that was just killed takes a knock and refuses what comes a moment
    later, which on Windows is tried again for two seconds. Here nobody
    listens any more once a connection is taken."""
    listener = socket.create_server(("127.0.0.1", 0))
    port, asked = listener.getsockname()[1], []

    def answers_once() -> None:
        taken, _ = listener.accept()
        listener.close()
        with taken, taken.makefile("rb") as lines:
            asked.append(lines.readline())
            taken.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 12\r\n\r\n{"ok": true}')
            lines.read()

    threading.Thread(target=answers_once, daemon=True).start()
    begun = time.monotonic()
    assert ui._ask({"pid": None, "port": port, "control": "x"}, "bind", 2, {}) == {"ok": True}
    assert asked == [b"POST /control/bind HTTP/1.1\r\n"] and time.monotonic() - begun < 1


@pytest.mark.parametrize("said", [b"", b"garbage\r\n\r\n", b"HTTP/1.1 200 OK\r\nContent-Length: 90\r\n\r\n{}", b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n[]",
                                  b"HTTP/1.1 403 Forbidden\r\nContent-Length: 2\r\n\r\n{}"])
def test_another_program_at_the_port_is_no_answer(said):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        def answers() -> None:
            taken, _ = listener.accept()
            with taken:
                taken.recv(65536)
                taken.sendall(said)

        threading.Thread(target=answers, daemon=True).start()
        assert ui._ask({"pid": None, "port": listener.getsockname()[1], "control": "x"}, "bind", 2, {}) is None


def _stops_nobody(start, vault: Path) -> None:
    assert ui.stop_running(vault, 0.1) is None


def _ends_the_others_logins(start, vault: Path) -> None:
    file = ui.LoginFile(vault / ".erudition/ui-logins.json")
    file.write({name * 64: ui.KeptLogin(ui.Login(account, "t-1"), time.time() + 60, 21650) for name, account in (("a", "acme"), ("b", "personal"))})
    ui.tell_bound(vault, "personal", "t-1")
    assert [kept.login.account for kept in file.read().values()] == ["personal"]


def _knows_no_open_thread(start, vault: Path) -> None:
    assert ui.thread_is_open(vault, "acme", "t-1") is False


def _begins_a_server(start, vault: Path) -> None:
    server = start().login()
    server.home()
    assert state(vault)["port"] == server.port


@pytest.mark.parametrize("does", [_begins_a_server, _stops_nobody, _ends_the_others_logins, _knows_no_open_thread])
@pytest.mark.parametrize("port", [65536, 70000, -1, 0, True, 10**30])
def test_a_state_file_without_a_port_names_no_server(start, vault, port, does):
    """Written by hand or by another program, for a process that runs."""
    says = {"pid": os.getpid(), "port": port, "control": "x", "version": erudition.__version__, "protocol": ui.PROTOCOL, "account": "personal"}
    path = ui_world.write(vault, ".erudition/ui.json", json.dumps(says))
    assert ui._written_state(path) is None
    does(start, vault)


def test_a_server_that_answers_is_the_vaults_whatever_its_number(start, vault):
    """One that runs in WSL has its number there, and is reached from Windows.
    It names the vault as that is spelled there."""
    running = start().login()
    ended = subprocess.Popen([sys.executable, "-c", ""], stdin=subprocess.DEVNULL)
    ended.wait(20)
    spelled = "/mnt/c/my-vault" if sys.platform == "win32" else "C:\\my-vault"
    (vault / ".erudition/ui.json").write_text(json.dumps({**state(vault), "pid": ended.pid, "vault": spelled}), encoding="utf-8")
    beside = start().ready()
    assert beside.port == running.port and beside.ends() == 0
    running.home()


def test_starts_at_the_same_moment_after_a_kill_leave_one_server(start, vault):
    start().login().kill()
    together = [start() for _ in range(5)]
    for one in together:
        one.ready()
    assert len({one.port for one in together}) == 1
    until = time.monotonic() + 20
    while sum(one.process.poll() is None for one in together) > 1 and time.monotonic() < until:
        time.sleep(0.05)
    left = [one for one in together if one.process.poll() is None]
    assert [one.pid for one in left] == [state(vault)["pid"]]


def test_another_vaults_server_at_the_dead_ones_port_is_not_taken_for_its_own(start, tmp_path, vault, monkeypatch):
    dead = start().login()
    dead.kill()
    mine = dict(os.environ)
    (tmp_path / "other").mkdir()
    other = ui_world.build(tmp_path / "other", monkeypatch)
    ui_world.write(other, ".erudition/ui-address.json", json.dumps({"port": dead.port}))
    neighbour = start().login()
    own = start(env=mine).login()
    assert own.port != neighbour.port
    assert (state(vault)["pid"], state(other)["pid"]) == (own.pid, neighbour.pid)
    own.home()
    neighbour.home()


def test_a_start_that_ends_another_version_waits_for_its_port(start, vault):
    """The old server looks once a second whether it was told to stop, so it
    still holds the port when the new one asks for it."""
    old = start(tick=1).login()
    path = vault / ".erudition/ui.json"
    path.write_text(json.dumps({**state(vault), "version": "0.1.0"}), encoding="utf-8")
    new = start().login()
    assert new.port == old.port and old.ends() == 0 and kept_port(vault) == old.port
    new.home()
    assert not any("taken" in line for line in new.said)


def test_a_port_taken_after_a_crash_is_not_waited_for(start, vault):
    """Nobody is about to give it back: the server that had it is dead."""
    dead = start().login()
    dead.kill()
    with taken_from_the_dead(dead.port):
        begun = time.monotonic()
        server = start().login()
        assert server.port != dead.port and time.monotonic() - begun < ui.Limits().port_wait / 2


def test_with_every_port_taken_any_port_serves_and_none_is_kept(start, vault):
    first = OWN_PORTS[0]
    ui_world.write(vault, ".erudition/ui-address.json", json.dumps({"port": first + 5}))
    with Taken(*range(*OWN_PORTS)):
        server = start().login()
        server.home()
        assert server.port not in range(*OWN_PORTS) and kept_port(vault) == first + 5


# --- stopping --------------------------------------------------------------------------


def test_bye_from_the_last_page_stops_it(start, vault):
    server = start(bye=0.3).login()
    for page in ("a", "b"):
        assert server.ask("POST", "/api/ping", {"page": page})[0] == 200
    server.ask("POST", "/api/bye", {"page": "a"})
    time.sleep(0.8)
    server.home()
    server.ask("POST", "/api/bye", {"page": "b"})
    assert server.ends() == 0 and not (vault / ".erudition/ui.json").exists()


def test_a_reload_keeps_it(start):
    server = start(bye=2).login()
    server.ask("POST", "/api/ping", {"page": "a"})
    server.ask("POST", "/api/bye", {"page": "a"})
    server.ask("POST", "/api/ping", {"page": "b"})
    time.sleep(2.5)
    server.home()


def test_signing_out_ends_the_key_and_a_reload_does_not(start):
    """A reload says goodbye too and keeps its key; signing out ends the key,
    so a copy of it left in the tab opens nothing more."""
    server = start(bye=5).login()
    server.ask("POST", "/api/ping", {"page": "a"})
    server.ask("POST", "/api/bye", {"page": "a"})
    assert server.ask("POST", "/api/ping", {"page": "b"})[0] == 200
    assert server.ask("POST", "/api/bye", {"page": "b", "sign_out": "yes"})[0] == 400
    assert server.ask("POST", "/api/bye", {"page": "b", "sign_out": True})[0] == 200
    status, text, _ = server.ask("POST", "/api/ping", {"page": "c"})
    assert status == 403 and json.loads(text)["reason"] == "login"


def test_signing_out_of_one_tab_leaves_another_tabs_key(start):
    first = start(bye=5).login()
    second = start().login()
    for tab, page in ((first, "a"), (second, "b")):
        assert tab.ask("POST", "/api/ping", {"page": page})[0] == 200
    assert first.ask("POST", "/api/bye", {"page": "a", "sign_out": True})[0] == 200
    assert first.ask("POST", "/api/ping", {"page": "c"})[0] == 403
    assert second.ask("POST", "/api/ping", {"page": "b"})[0] == 200
    second.home()


def in_background(start, vault: Path, **limits: float) -> Ui:
    """A server as a session start leaves one, and a tab logged in on it.
    It prints nothing: `ui.json` says where it is."""
    server = start("--background", **limits)
    until = time.monotonic() + 20
    while not (vault / ".erudition/ui.json").exists():
        assert time.monotonic() < until and server.process.poll() is None
        time.sleep(0.02)
    server.port = state(vault)["port"]
    link = ui._ask(state(vault), "login-link", 5, {"account": "personal"})
    assert link is not None
    server.link = link["link"]
    server.key = json.loads(server.use_link()[1])["key"]
    return server


def is_up(server: Ui, seconds: float) -> bool:
    """Whether it still runs that much later."""
    try:
        server.process.wait(seconds)
    except subprocess.TimeoutExpired:
        return True
    return False


SHORT = {"bye": 0.2, "idle": 0.2, "no_page": 0.2}
"""What ends a server in a terminal, too short to matter to one in the background."""


def test_a_server_in_the_background_outlives_its_last_page(start, vault):
    server = in_background(start, vault, **SHORT)
    server.ask("POST", "/api/ping", {"page": "a"})
    server.ask("POST", "/api/bye", {"page": "a"})
    assert is_up(server, 1), "a closed page ended it"


def test_a_server_in_the_background_ends_when_its_time_from_the_last_use_is_over(start, vault):
    server = in_background(start, vault, unused=2, **SHORT)
    time.sleep(0.5)
    last = time.monotonic()
    server.home()
    assert server.ends() == 0 and time.monotonic() - last >= 2, "its time runs from the last use"
    assert not (vault / ".erudition/ui.json").exists()


def test_a_server_in_the_background_has_eight_hours_from_each_use():
    session = ui.Session(ui.Limits(), background=True)

    def hours_left() -> float:
        return round((session.deadline - time.monotonic()) / 3600, 2)

    assert hours_left() == 8
    for use in (lambda: session.new_token("personal"), lambda: session.seen("a", ui.Login("personal")), lambda: session.closed("a"),
                session.used):
        session.deadline = 0
        use()
        assert hours_left() == 8
    terminal = ui.Session(ui.Limits())
    before = terminal.deadline
    terminal.used()
    assert terminal.deadline == before, "one in a terminal ends as it did"


@pytest.mark.parametrize("use, keeps", [
    (("GET", "/api/home"), True), (("POST", "/api/look", {}), True), (("POST", "/api/ping", {"page": "a"}), True), ("login-link", True),
    (("GET", "/"), False), (("POST", "/api/hello", {"id": "a" * 16, "nonce": "a" * 32}), False), ("thread-open", False), ("bind", False),
    ("nobody", False)])
def test_what_counts_as_a_use_of_a_server_in_the_background(vault, use, keeps):
    """Whether the moment at which it would end is later after it. The server runs in this process, where that can be read."""
    server, path = ui.Server(ui_world.config(), ui.Limits(), ("true",), background=True), vault / ".erudition/ui.json"
    ui._write_state(path, server, "personal")
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    at, running = f"127.0.0.1:{server.server_port}", state(vault)
    page = Client(server.server_port, [("Host", at), ("Origin", f"http://{at}")])
    try:
        token = (ui._ask(running, "login-link", 20, {"account": "personal"}) or {})["link"].split("#login=")[1]
        page.key = json.loads(page.ask("POST", "/api/login", {"token": token})[1])["key"]
        server.session.deadline = soon = time.monotonic() + 600
        if use == "nobody":
            assert page.ask("GET", "/api/home", key="wrong")[0] == 403
        elif isinstance(use, str):
            assert ui._ask(running, use, 20, {"account": "personal", "thread": "t-1"}) is not None
        else:
            assert page.ask(*use)[0] == 200
        assert (server.session.deadline > soon + 7 * 3600) is keeps and (keeps or server.session.deadline == soon)
    finally:
        server.finish()


@EITHER_WAY
@pytest.mark.parametrize("version", [None, "0.1.0"])
def test_a_running_server_of_any_version_is_stopped_and_waited_for(start, vault, version):
    server = in_background(start, vault)
    path = vault / ".erudition/ui.json"
    if version:
        path.write_text(json.dumps(state(vault) | {"version": version, "protocol": 1}), encoding="utf-8")
    # platform: a process that ended counts as running until the one that started it, here this one, has asked for its end.
    threading.Thread(target=server.process.wait).start()
    stopped = ui.stop_running(vault, 10)
    assert not logline._pid_alive(server.pid) and stopped is not None and stopped["account"] == "personal"
    assert server.ends() == 0
    assert ui.stop_running(vault, 10) is None


@EITHER_WAY
def test_a_server_that_crashed_was_not_running(start, vault):
    server = in_background(start, vault)
    server.kill()
    assert state(vault) and ui.stop_running(vault, 10) is None


def test_a_server_that_does_not_end_is_waited_for_only_so_long(start, vault):
    """Its file names this process, which goes on."""
    in_background(start, vault)
    path = vault / ".erudition/ui.json"
    path.write_text(json.dumps(state(vault) | {"pid": os.getpid(), "began": None}), encoding="utf-8")
    begun = time.monotonic()
    assert ui.stop_running(vault, 0.5) is not None
    assert 0.5 <= time.monotonic() - begun < 5


@pytest.mark.parametrize("account, thread, until, port", [
    ("personal", "t-1", 60, 21650), ("acme", "t-2", 60, 21650), ("acme", "t-1", -1, 21650), ("acme", "t-1", 8 * 24 * 3600, 21650),
    ("acme", "t-1", 60, 21651), ("acme", "t-1's link", 60, 21650), (None, None, 0, 0)])
def test_a_session_start_starts_no_server_without_a_live_login_of_its_own(vault, monkeypatch, account, thread, until, port):
    """No server runs. Another account's login in the thread, one in another
    thread, one that ran out or never would have been made, one of an address
    the vault has left, a link nobody used and none at all are no reason to start one."""
    ui_world.write(vault, ".erudition/ui-address.json", json.dumps({"port": 21650}))
    login, is_link = ui.Login(account, (thread or "").removesuffix("'s link")), str(thread).endswith("link")
    kept = {"a" * 64: ui.KeptLogin(login, time.time() + until, port, is_link=is_link)} if account else {}
    ui.LoginFile(vault / ".erudition/ui-logins.json").write(kept)
    started: list[Path] = []
    monkeypatch.setattr(ui.launch, "launch_server", started.append)
    monkeypatch.setattr(ui, "Limits", functools.partial(ui.Limits, link_wait=0.1))
    assert ui.thread_is_open(vault, "acme", "t-1") is False and started == []
    ui.LoginFile(vault / ".erudition/ui-logins.json").write({"a" * 64: ui.KeptLogin(ui.Login("acme", "t-1"), time.time() + 60, 21650)})
    assert ui.thread_is_open(vault, "acme", "t-1") is False and started == [vault], "for a live one it does"


def test_the_running_servers_file_names_the_account_it_runs_for(start, vault):
    start().ready()
    assert state(vault)["account"] == "personal"


def test_with_its_last_page_closed_it_starts_no_process_and_opens_no_transcript(start, tmp_path, monkeypatch):
    """T3 Code is asked twenty times a second while a page asks, and not once
    after the last one closed: a minute at the real pace is a quarter of a
    second here, and this waits three, once the sync that the login asked for
    is done. No thread gets quiet, else T3 Code would be asked nothing more
    for that reason, as on a Mac that took five seconds for the twenty visits. The `t3` stands in for T3 Code's."""
    folder = tmp_path / "pages"
    folder.mkdir()
    vault, watched = page_world.build(folder, monkeypatch), tmp_path / "watched.txt"
    monkeypatch.setenv("UI_WATCHED", str(watched))
    monkeypatch.setenv("UI_WORLD_CLOCK", "1")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join((str(Path(__file__).parent), os.environ.get("PYTHONPATH", ""))))
    server = in_background(start, vault, t3_every=0.05, t3_settles=3600, t3_lists=0.05, t3_lists_far=0.05, split_again=0.2)

    def did() -> list[str]:
        return watched.read_text(encoding="utf-8", errors="replace").splitlines()

    def asked_about_threads() -> int:
        return len(list((folder / "bin/t3-shown").iterdir()))

    def is_all_done() -> bool:
        """What a login begins: the sync, and the count of what each thread's context holds."""
        sync, threads = server.home()["sync"], json.loads(server.ask("POST", "/api/active", {})[1])["threads"]
        return sync is not None and sync["state"] != "syncing" and all(row["groups"] for row in threads)

    for _ in range(20):
        server.ask("POST", "/api/ping", {"page": "a"})
        server.home()
    # platform: Windows' Popen names no program apart from the whole command line
    assert any(re.match(r"subprocess\.Popen .*[\\/]t3(\.cmd)?\b", line) for line in did()), did()[:5]
    assert any(line.startswith("open") for line in did())
    ui_world.until(is_all_done)
    server.ask("POST", "/api/bye", {"page": "a"})
    before = -1
    for _ in range(10):
        time.sleep(1.5)
        if len(did()) == before:
            break
        before = len(did())
    assert is_up(server, 3) and did()[before:] == []
    asked = asked_about_threads()
    server.home()
    ui_world.until(lambda: asked_about_threads() > asked)  # a page that asks again is told of its threads again


def test_a_page_without_a_login_keeps_nothing_running(start):
    server = start(bye=2).login()
    server.ask("POST", "/api/ping", {"page": "a"})
    server.ask("POST", "/api/bye", {"page": "a"})
    for path in ("/", "/app.js"):
        server.ask("GET", path)
    assert server.ask("POST", "/api/ping", {"page": "b"}, X_Erudition_Key=None)[0] == 403
    assert server.ends() == 0


@pytest.mark.parametrize("limits, opens", [({"no_page": 0.5}, False), ({"idle": 0.5}, True)])
def test_no_page_or_a_silent_one_stops_it(start, vault, limits, opens):
    server = start(**limits)
    if opens:
        server.login().ask("POST", "/api/ping", {"page": "a"})
    else:
        server.ready()
    assert server.ends() == 0 and not (vault / ".erudition/ui.json").exists()


def test_a_sleep_restarts_the_wait_for_a_page(monkeypatch):
    """The wall clock jumps while the monotonic one doesn't, as on a laptop
    that slept: no real machine sleeps here."""
    session = ui.Session(ui.Limits(idle=0.4, clock_jump=100, tick=0.05))
    session.seen("a")
    started, real = time.monotonic(), time.time
    monkeypatch.setattr(ui.time, "time", lambda: real() + (1000 if time.monotonic() - started > 0.2 else 0))
    session.wait()
    assert time.monotonic() - started > 0.55


@pytest.mark.skipif(sys.platform == "win32", reason="a test can't send Ctrl-C to one Windows child alone")
def test_ctrl_c_stops_it(start, vault):
    server = start().login()
    server.process.send_signal(signal.SIGINT)
    assert server.ends() == 0 and not (vault / ".erudition/ui.json").exists()


def test_a_ctrl_c_at_any_moment_of_the_wait_stays_a_ctrl_c():
    """One that comes out as another error makes `run` report that and exit 1. The trace stands in for the key press:
    it raises before each bytecode in turn, more moments than Python looks for a signal at. That a press reaches the
    process at all is `test_ctrl_c_stops_it`'s and test_ui_interrupt's to show."""
    def ended(nth: int) -> str:
        session, bytecodes, outer = ui.Session(ui.Limits(tick=0.001, no_page=0)), itertools.count(1), sys.gettrace()

        def press(frame, event, arg):
            frame.f_trace_opcodes = True
            if event == "opcode" and next(bytecodes) == nth:
                raise KeyboardInterrupt
            return press

        sys.settrace(press)
        try:
            session.wait()
        except (KeyboardInterrupt, RuntimeError) as exc:
            return repr(exc)
        finally:
            sys.settrace(outer)
        return ""

    with pace.no_tidying():
        ends = list(itertools.takewhile(bool, map(ended, itertools.count(1))))
    assert len(ends) > 20 and set(ends) == {"KeyboardInterrupt()"}


def test_a_running_request_ends_before_the_server(vault, monkeypatch):
    server = ui.Server(ui_world.config(), ui.Limits(drain=5), ("true",))
    inside, release = threading.Event(), threading.Event()

    def slow(self, sources, view):
        inside.set()
        release.wait(5)
        return {}

    monkeypatch.setattr(ui.Server, "_home", slow)
    monkeypatch.setattr(ui.Doctor, "start_if_old", lambda self: None)
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    key, _ = server.session.log_in(server.session.new_token("personal"))
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    connection.request("GET", "/api/home", headers={"X-Erudition-Key": key})
    assert inside.wait(5)
    ending = threading.Thread(target=server.finish)
    ending.start()
    time.sleep(0.3)
    assert ending.is_alive()
    release.set()
    ending.join(5)
    assert not ending.is_alive() and connection.getresponse().read() == b"{}"
    connection.close()


# --- who may run it, and on what ----------------------------------------------------------


def test_a_folder_the_lock_does_not_hold_is_refused(start, vault, tmp_path, monkeypatch):
    """In a folder whose own erudition.toml names a vault that would call
    this account personal, as a session could write one."""
    other, cwd, config_dir = tmp_path / "other", tmp_path / "cwd", tmp_path / "home/.claude-new"
    cwd.mkdir()
    config_dir.mkdir()
    ui_world.write(other, DEFAULT_MANIFEST_PATH,
                   '[access]\nschema = 2\n\n[accounts.personal]\nconfig_dir = "~/.claude-new"\n')
    write_lock(other, load_manifest(other).access)
    (cwd / "erudition.toml").write_text(f"vault_path = '{other}'\n", encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config_dir))

    server = start(cwd=cwd)
    assert server.ends() == 1
    assert server.process.stdout.read() == "Refused: access not approved for this account: ask the user.\n"
    assert not (vault / ".erudition/ui.json").exists()


@pytest.mark.parametrize("folder, lock", [(".claude-new", True), (".claude-acme", False)])
def test_the_command_refuses_a_folder_no_trusted_lock_names(vault, tmp_path, monkeypatch, folder, lock):
    if not lock:
        ui_world.break_lock(vault)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home" / folder))
    done = subprocess.run([sys.executable, "-m", "erudition", "ui", "--no-open"], capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    assert done.returncode == 1 and done.stdout == "Refused: access not approved for this account: ask the user.\n"


def test_a_config_file_in_the_working_folder_is_not_read(start, vault, tmp_path, monkeypatch):
    ui_world.write(tmp_path / "home", ".config/erudition/erudition.toml", f"vault_path = '{vault}'\n")
    monkeypatch.delenv("ERUDITION_VAULT_PATH")
    other, cwd = tmp_path / "other", tmp_path / "cwd"
    other.mkdir()
    ui_world.write(cwd, "erudition.toml", f"vault_path = '{other}'\n")
    assert start(cwd=cwd).login().home()["activity"]["state"] == "ok"
    assert (vault / ".erudition/ui.json").exists() and not (other / ".erudition").exists()


@pytest.mark.parametrize("vault_path", ["", "/no/such/vault"])
def test_no_vault_is_one_line(start, monkeypatch, vault_path):
    monkeypatch.setenv("ERUDITION_VAULT_PATH", vault_path)
    server = start()
    assert server.ends() == 1
    assert len(server.process.stdout.read().splitlines()) == 1


# --- doctor -----------------------------------------------------------------------------------


def test_a_day_old_result_runs_doctor_once_for_each_account_here(start, vault, tmp_path):
    result_from(vault, hours_ago=25)
    (tmp_path / "home/.claude-acme").mkdir()
    server = start().login()
    assert server.home()["doctor_running"] is True
    server.settled()
    server.home()
    assert server.runs() == [f"--json --vault {vault}", f"--json --vault {vault} --scope acme"]


def test_a_fresh_result_runs_nothing(start):
    server = start().login()
    assert server.home()["doctor_running"] is False and server.runs() == []


@pytest.mark.parametrize("failed, runs", [(True, 1), (False, 0)])
def test_refresh_reruns_doctor_for_a_failed_check(start, vault, failed, runs):
    result_from(vault, hours_ago=1, failed=failed)
    server = start().login()
    status, text, _ = server.ask("POST", "/api/refresh", {})
    assert status == 200 and json.loads(text)["doctor_running"] is bool(runs)
    server.settled()
    assert len(server.runs()) == runs


def test_refresh_leaves_a_result_from_just_now_alone(start, vault):
    result_from(vault, hours_ago=0)
    server = start().login()
    server.ask("POST", "/api/refresh", {})
    server.settled()
    assert server.runs() == []


def test_a_doctor_without_a_result_is_named_and_waits_for_refresh(start, vault, monkeypatch):
    monkeypatch.setenv("STUB_PRINTS", "Traceback")
    (vault / ".erudition/doctor/my-laptop/personal.json").unlink()
    server = start().login()
    server.home()
    document = server.settled()
    server.home()
    assert "gave no result" in document["health"]["message"] and len(server.runs()) == 1
    server.ask("POST", "/api/refresh", {})
    server.settled()
    assert len(server.runs()) == 2


def test_a_run_without_a_result_still_runs_every_other_account(start, vault, tmp_path, monkeypatch):
    monkeypatch.setenv("STUB_PRINTS", "Traceback")
    (vault / ".erudition/doctor/my-laptop/personal.json").unlink()
    (tmp_path / "home/.claude-acme").mkdir()
    server = start().login()
    server.home()
    document = server.settled()
    assert "gave no result" in document["health"]["message"]
    assert server.runs() == [f"--json --vault {vault}", f"--json --vault {vault} --scope acme"]


def test_a_vault_without_a_manifest_never_runs_doctor(start, vault):
    (vault / DEFAULT_MANIFEST_PATH).unlink()
    (vault / ".erudition/doctor/my-laptop/personal.json").unlink()
    server = start().login()
    assert server.home()["health"]["state"] == "off"
    server.ask("POST", "/api/refresh", {})
    assert server.runs() == []


def test_the_real_doctor_clears_a_fixed_check(start, vault):
    """`host` fails until this machine is in the manifest; Refresh then
    reruns the real `erudition doctor`."""
    manifest = vault / DEFAULT_MANIFEST_PATH
    listed = manifest.read_text(encoding="utf-8")
    manifest.write_text(listed.replace("[hosts.my-laptop]\n", ""), encoding="utf-8")
    result_from(vault, hours_ago=30)
    server = start(real_doctor=True, doctor_recheck=0).login()

    def host_fails() -> bool:
        return "Host failed on this machine" in [item["title"] for item in server.settled()["needs_you"]["items"]]

    server.home()
    assert host_fails()
    manifest.write_text(listed, encoding="utf-8")
    time.sleep(1)
    server.ask("POST", "/api/refresh", {})
    assert not host_fails()


@pytest.mark.parametrize("method, path", [("GET", "/api/home"), ("POST", "/api/refresh")])
def test_a_run_that_ends_while_the_document_is_built_keeps_the_page_waiting(vault, monkeypatch, method, path):
    """The document read the cache before the run wrote its result, so it
    can't say the run is over: the page would stop polling on the old result.
    `ended_during` stands in for the doctor thread finishing mid-build, which
    under load happened in CI (windows, 3.15) and in 7 of 180 local runs."""
    server = ui.Server(ui_world.config(), ui.Limits(), ("true",))
    built = home.build

    def ended_during(*args, **kwargs):
        document = built(*args, **kwargs)
        server.doctor.running = False
        return document

    monkeypatch.setattr(home, "build", ended_during)
    monkeypatch.setattr(ui.Doctor, "start_if_old", lambda self: None)
    monkeypatch.setattr(ui.Doctor, "start_if_failed", lambda self, document: None)
    server.doctor.running = True
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    try:
        key, _ = server.session.log_in(server.session.new_token("personal"))
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        headers = {"X-Erudition-Key": key, "Origin": server.origin, "Content-Type": "application/json"}
        connection.request(method, path, "{}" if method == "POST" else None, headers)
        assert json.loads(connection.getresponse().read())["doctor_running"] is True
        connection.close()
    finally:
        server.finish()


# --- what the server did (v21/02) ----------------------------------------------------------------


@pytest.mark.parametrize("account", ["personal", "acme"])
def test_stats_prints_what_the_running_server_did_in_numbers_only(start, vault, monkeypatch, account):
    """The numbers move by what the page asked for, and asking for them
    neither starts a server nor stops one."""
    if account == "acme":
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude-acme"))
    alone = start("--stats")
    assert alone.process.communicate(timeout=20)[0] == "⚠️ No page server answers for this vault.\n" and alone.process.returncode == 1

    def stats() -> dict[str, int]:
        asker = start("--stats")
        said = asker.process.communicate(timeout=20)[0]
        assert asker.process.returncode == 0, said
        return json.loads(said)

    page = start(split_after=3600).login()
    page.settled() if account == "personal" else page.home()
    before = stats()
    assert list(before) == ["vault files read", "vault walks", "documents built", "documents sent", "bytes sent", "questions", "pings"]
    assert all(type(number) is int for number in before.values()) and before["questions"] == 0
    status, text, _ = page.ask("GET", "/api/home?poll=1")
    page.ask("POST", "/api/changes", {"page": "tab-1", "have": {"home": ""}})
    page.ask("POST", "/api/changes", {"page": "tab-1", "have": {"home": ""}})
    page.ask("POST", "/api/ping", {"page": "tab-1"})
    now = stats()
    told = {name: now[name] - before[name] for name in now}
    assert (status, told["questions"], told["pings"], told["documents sent"]) == (200, 2, 1, 1)
    assert told["documents built"] <= 1, "one, where the machine is so slow that a moment Home counts to has come"
    assert told["bytes sent"] >= len(text.encode()) and told["vault files read"] == 0 and told["vault walks"] <= 3
    assert page.process.poll() is None


# --- the door (v22/01) -----------------------------------------------------------------------
#
# `open_door` is the server of my-laptop in this process, with its switch on, and desk-pc paired
# with it. Tailscale is `ui_world`'s stand-in, and `ways_in` writes the headers that the real one
# was seen to write; that it still does is the ticket's check 14.


@functools.cache
def _own_doors() -> tuple[socket.socket, range]:
    return claimed([range(first, first + 25) for first in range(29_000, 30_400, 25)], range(30_400, 30_500))


class Client:
    """Whoever sends requests to one port of this machine, with `headers` as
    they stand, each as often as it is there."""

    def __init__(self, port: int, headers: list[tuple[str, str]], key: str | None = None):
        self.port, self.headers, self.key = port, headers, key

    def connect(self) -> http.client.HTTPConnection:
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)

    def ask(self, method: str, path: str, body: object = None, *more: tuple[str, str], key: str | None = None) -> tuple[int, str]:
        connection = self.connect()
        data = json.dumps({} if body is None else body).encode() if method == "POST" else b""
        try:
            connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            sent = [*self.headers, *more, *([("X-Erudition-Key", key or self.key or "")] if key or self.key else [])]
            for name, value in sent:
                if name != "Origin" or method == "POST":
                    connection.putheader(name, value)
            if method == "POST":
                connection.putheader("Content-Type", "application/json")
                connection.putheader("Content-Length", str(len(data)))
            connection.endheaders(data)
            answer = connection.getresponse()
            return answer.status, answer.read().decode(errors="replace")
        finally:
            connection.close()

    def told(self, path: str, body: object = None, *more: tuple[str, str], key: str | None = None) -> dict:
        status, text = self.ask("POST", path, body, *more, key=key)
        assert status == 200, text
        return json.loads(text)


class OpenDoor:
    def __init__(self, tmp: Path, account: str = "personal", **limits: float):
        self.tailnet, self.tmp = ui_world.Tailnet(tmp), tmp
        self.laptop, self.desk = self.tailnet.machine("my-laptop"), self.tailnet.machine("desk-pc")
        self.server = self.starts(account, **limits)
        self.visitor = self.visits("desk-pc")

    def way(self, machine: ui_world.Tailscale) -> door.Way:
        return door.Way(tailscale.Tailscale(machine.command, answers_in=ui_world.PATIENT), ui_world.dialer(self.tailnet.folder, self.tailnet.port),
                        lambda: ssl.create_default_context(cafile=self.tailnet.trusted), within=ui_world.PATIENT)

    def starts(self, account: str = "personal", **limits: float) -> ui.Server:
        server = ui.Server(ui_world.config(), ui.Limits(**limits), ("true",), range(*OWN_PORTS), started_as=account, way=self.way(self.laptop))
        threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        return server

    def restarts(self, account: str = "personal", **limits: float) -> None:
        self.server.finish()
        self.server = self.starts(account, **limits)

    def visits(self, name: str) -> door.Visitor:
        vault = self.tmp / name
        vault.mkdir(exist_ok=True)
        return door.Visitor(vault, self.way(self.tailnet.machine(name)), name)

    @property
    def door(self) -> int:
        return self.server.entrance.port or self.server.host.book.now().port or 0

    @property
    def address(self) -> str:
        return f"https://my-laptop.{ui_world.TAILNET}:{self.door}"

    def pairs(self, visitor: door.Visitor) -> None:
        assert visitor.pair("my-laptop", self.address, self.server.host.new_code()) == door.Answer()

    def link(self, account: str = "personal", visitor: door.Visitor | None = None, page: str = "", vault: str = "my-notes") -> str:
        answer = (visitor or self.visitor).open("my-laptop", self.address, account, page or f"http://127.0.0.1:{OWN_PORTS[0]}/", vault)
        assert answer.link, answer
        return answer.link.partition("#login=")[2]

    @property
    def ways_in(self) -> dict[str, list[tuple[str, str]]]:
        """The headers of a request of the page itself, and of one that came
        by way of Tailscale."""
        here, there = f"127.0.0.1:{self.server.server_port}", self.address.removeprefix("https://")
        return {"page": [("Host", here), ("Origin", f"http://{here}")],
                "door": [("Host", there), ("Origin", f"https://{there}"), ("Tailscale-User-Login", ui_world.OWNER), ("Tailscale-User-Name", "Someone")]}

    def tab(self, account: str = "personal", **asked) -> Client:
        """A tab of another machine, logged in at the door."""
        tab = Client(self.door, self.ways_in["door"])
        tab.key = tab.told("/api/login", {"token": self.link(account, **asked)})["key"]
        return tab

    def tab_here(self, account: str = "personal", thread: str | None = None) -> Client:
        tab = Client(self.server.server_port, self.ways_in["page"])
        tab.key = tab.told("/api/login", {"token": self.server.session.new_token(account, thread)})["key"]
        return tab

    def closes(self) -> None:
        self.server.finish()
        self.tailnet.closes()


@pytest.fixture
def released(monkeypatch):
    monkeypatch.setattr(door, "RELEASED", True)
    monkeypatch.setattr(tailscale, "PORTS", _own_doors()[1])
    monkeypatch.setattr(ui, "PORTS", range(*OWN_PORTS))


@pytest.fixture
def open_door(vault, tmp_path, released):
    opened = OpenDoor(tmp_path)
    opened.server.host.turn_on()
    opened.pairs(opened.visitor)
    yield opened
    opened.closes()


OUTSIDE = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Erudition</title><body><p>This page is open to its owner only, '
           "from another machine of theirs that is paired with this one.</p></body></html>")


def routes_in_the_code() -> set[str]:
    """Every path that `ui.py` answers, by reading it: each text of the module
    that is one, but for the three lists, and the table that it imports."""
    tree = ast.parse(Path(ui.__file__).read_text(encoding="utf-8"))
    lists = {"AT_BOTH", "ONLY_HERE", "ONLY_AT_THE_DOOR"}
    tree.body = [node for node in tree.body
                 if not (isinstance(node, ast.Assign) and any(isinstance(to, ast.Name) and to.id in lists for to in node.targets))]
    texts = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    return {text for text in texts if re.fullmatch(r"/(api|control|door)/[a-z/-]*[a-z]", text)} | set(accesspage.ROUTES)


def listed(path: str) -> list[str]:
    """In which of the three lists a path is."""
    is_here = any(path == one or path.startswith(one.rstrip("/") + "/") for one in ui.ONLY_HERE)
    return [name for name, is_in in (("both", path in ui.AT_BOTH), ("here", is_here), ("door", path in ui.ONLY_AT_THE_DOOR)) if is_in]


def test_every_route_is_in_one_of_the_three_lists():
    """A route that is added in none of them fails here, by its name."""
    found = routes_in_the_code()
    assert len(found) > 50 and {"/api/home", "/control/stop", "/door/open", "/api/machines/open", "/api/upgrade"} <= found
    assert {path: listed(path) for path in found if len(listed(path)) != 1} == {}
    assert ui.AT_BOTH | set(ui.ONLY_AT_THE_DOOR) <= found


def test_a_route_in_none_of_the_lists_is_refused_at_the_door(open_door, monkeypatch):
    monkeypatch.setitem(ui._ROUTES, "/api/added", lambda server, body, view: {"added": True})
    assert open_door.tab_here().told("/api/added") == {"added": True}
    status, text = open_door.tab().ask("POST", "/api/added")
    assert (status, json.loads(text)) == (403, {"error": "Do this at my-laptop.", "reason": "elsewhere"})


def test_what_is_done_at_the_machine_itself_is_refused_at_the_door(open_door):
    """For the owner's own login, with everything else right."""
    tab, asked = open_door.tab(), {path for path in routes_in_the_code() if listed(path) == ["here"]}
    assert {"/api/machines/open", "/api/machines/switch", "/api/upgrade", "/api/access/apply", "/control/login-link"} <= asked
    for path in [*asked, "/api/access", "/api/access/", "/api/machines/", "/api/machines/other", "/control/other", "/api/nothing", "/nothing", "/api/home/../access"]:
        for more in ((), (("X-Erudition-Control", open_door.server.session.control),)):
            status, text = tab.ask("POST", path, {}, *more)
            assert status == 403 and "Do this at my-laptop." in text, path
            assert not path.startswith("/api/") or json.loads(text)["reason"] == "elsewhere", path
        assert tab.ask("GET", path)[0] == 403, path


def test_an_install_is_shown_at_the_door_and_begun_at_the_machine_alone(open_door, vault, tmp_path, monkeypatch):
    """As its steps are what another machine's page can say while it waits."""
    machine = update_world.Machine(tmp_path, vault)
    monkeypatch.setattr(sys, "prefix", str(machine.prefix))
    machine.pins(update_world.NEXT)
    machine.clicked(update_world.NEXT)
    for account in ("personal", "acme"):
        there, here = open_door.tab(account), open_door.tab_here(account)
        status, text = there.ask("GET", "/api/install")
        assert (status, json.loads(text)["state"], json.loads(text)["to"]) == (200, "installing", update_world.NEXT)
        assert here.ask("GET", "/api/install") == (status, text)
        status, text = there.ask("POST", "/api/upgrade", {"to": update_world.NEXT})
        assert (status, json.loads(text)["reason"]) == (403, "elsewhere")
        for tab in (there, here):
            for method, path in (("GET", "/api/install"), ("POST", "/api/upgrade")):
                status, text = tab.ask(method, path, key="nobody's")
                assert status == 403 and update_world.NEXT not in text


def test_a_sync_that_pushes_access_files_is_asked_at_the_machine_itself(open_door):
    tab, asked = open_door.tab(), []
    open_door.server.syncer.ask = lambda *args, **kwargs: asked.append(args)
    status, text = tab.ask("POST", "/api/sync", {"push_access": "a" * 40})
    assert (status, json.loads(text)["reason"]) == (403, "elsewhere") and asked == []
    assert tab.ask("POST", "/api/sync", {})[0] == tab.ask("POST", "/api/sync", {"push_access": None})[0] == 200
    assert asked == [(None,), (None,)]


def test_another_machines_requests_are_answered_at_the_door_alone(open_door):
    page = open_door.tab_here()
    for path in ui.ONLY_AT_THE_DOOR:
        assert page.ask("POST", path, {"nonce": "0" * 32})[0] == 404
        assert page.ask("POST", path, {"nonce": "0" * 32}, key="none")[0] == 403


def test_only_the_right_request_for_its_port_gets_past_the_front(open_door):
    """Each set of headers at each port, at every kind of route: who is let
    in is told by the port it came in at, and not by what it says."""
    page, there = open_door.ways_in["page"], open_door.ways_in["door"]
    keys = {"page": open_door.tab_here().key, "door": open_door.tab().key}
    nobodys = [one for one in there if one[0] != "Tailscale-User-Login"]
    login, another = ("Tailscale-User-Login", ui_world.OWNER), ("Tailscale-User-Login", "someone.else@example.com")
    sets = {
        "the page's": page, "the door's": there, "the page's Host, by way of Tailscale": [*page, login], "the door's Host, without Tailscale": there[:2],
        "both Hosts": [there[0], *page], "both Hosts, by way of Tailscale": [page[0], *there], "nobody's": nobodys, "someone else's": [*nobodys, another],
        "two of them": [*there, login], "two, one of someone else": [*there, another], "from the internet": [*there, ("Tailscale-Funnel-Request", "?1")],
        "the page's Origin": [there[0], page[1], login]}
    asked = [("GET", path) for path in ("/", "/app.js", "/api/home?poll=1", "/api/image", "/nothing")]
    asked += [("POST", path) for path in ("/api/look", "/api/hello", "/api/access", "/api/machines/state", "/door/open", "/control/stats", "/nothing")]
    got_in = set()
    for at, port in (("page", open_door.server.server_port), ("door", open_door.door)):
        for name, headers in sets.items():
            for method, path in asked:
                status, text = Client(port, headers, keys[at]).ask(method, path)
                is_refused = text == OUTSIDE if at == "door" else status == 403 and ("Wrong host." in text or "Wrong origin." in text)
                assert status == 403 or not is_refused
                if not is_refused and not (method == "GET" and name == "the page's Origin"):
                    got_in.add((at, name))
    assert got_in == {("page", "the page's"), ("door", "the door's")}


@pytest.mark.parametrize("request_line", [b"PUT / HTTP/1.1", b"OPTIONS /api/home HTTP/1.1", b"NONSENSE", b"GET / HTTP/9", b"POST /api/login HTTP/1.1",
                                          b"GET //[ HTTP/1.1"])
def test_an_odd_request_at_the_door_gets_the_same_answer(open_door, request_line):
    with socket.create_connection(("127.0.0.1", open_door.door), timeout=10) as connection:
        connection.sendall(request_line + b"\r\n\r\n")
        said = b"".join(iter(lambda: connection.recv(4096), b"")).decode()
    assert said.endswith(OUTSIDE) and "501" not in said and "Unsupported" not in said


def test_the_page_opens_at_the_door_with_the_rights_of_the_account_there(open_door):
    tab = open_door.tab()
    assert "<title>Erudition</title>" in tab.ask("GET", "/")[1] and tab.ask("GET", "/app.js")[0] == 200
    seen = {}
    for account in ("personal", "acme"):
        there, here = (json.loads(client.ask("GET", "/api/home?poll=1")[1]) for client in (open_door.tab(account), open_door.tab_here(account)))
        assert there["rail"]["account"]["name"] == account and "tail0000" not in json.dumps(there)
        seen[account] = [one["name"] for one in there["projects"]["projects"]]
        assert seen[account] == [one["name"] for one in here["projects"]["projects"]]
    assert seen["personal"] != seen["acme"]


def test_a_page_is_told_it_is_elsewhere_by_the_login_and_the_look_alone(open_door):
    """Two visitors and the machine's own page, for one account at once."""
    second = open_door.visits("attic")
    open_door.pairs(second)
    page = f"http://127.0.0.1:{OWN_PORTS[1] - 1}/"
    there = {name: Client(open_door.door, open_door.ways_in["door"]) for name in ("desk-pc", "attic")}
    said = {"desk-pc": there["desk-pc"].told("/api/login", {"token": open_door.link()}),
            "attic": there["attic"].told("/api/login", {"token": open_door.link(visitor=second, page=page, vault="attic-notes")})}
    expected = {"desk-pc": {"host": "my-laptop", "visitor": "desk-pc", "page": f"http://127.0.0.1:{OWN_PORTS[0]}/", "vault": "my-notes"},
                "attic": {"host": "my-laptop", "visitor": "attic", "page": page, "vault": "attic-notes"}}
    here = open_door.tab_here()
    for name, client in there.items():
        client.key = said[name]["key"]
    for _ in range(2):
        for name, client in there.items():
            assert said[name]["elsewhere"] == client.told("/api/look")["elsewhere"] == expected[name]
        assert here.told("/api/look")["elsewhere"] is None
    documents = [client.ask("GET", "/api/home?poll=1")[1] for client in (*there.values(), here)]
    assert all("attic-notes" not in document and page not in document and "elsewhere" not in document for document in documents)


# --- a change that is asked again ---------------------------------------------------


ONE, TWO = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"


def by_id(id: str) -> tuple[str, str]:
    return "X-Erudition-Change", id


class Counted:
    """Stands in for the route `path`, which changes something: how often it
    was done, and what it answers each time."""

    def __init__(self, monkeypatch, answer=lambda times: {"done": times}, path="/api/capture"):
        self.times, self.answer, self.path = 0, answer, path
        self.at_work, self.goes_on = threading.Semaphore(0), threading.Event()
        self.goes_on.set()
        monkeypatch.setitem(ui._ROUTES, self.path, self)

    def __call__(self, server: ui.Server, body: dict, view: object) -> dict:
        self.times += 1
        self.at_work.release()
        assert self.goes_on.wait(20)
        return self.answer(self.times)


@pytest.fixture
def inbox(open_door, monkeypatch):
    return Counted(monkeypatch)


def is_unanswered(said: tuple[int, str], reason: str = "unanswered") -> bool:
    """What the page takes for no answer: nobody here knows what came of it,
    or nobody knows yet (`working`), and then the page asks on."""
    return said[0] == 503 and json.loads(said[1])["reason"] == reason


@pytest.mark.parametrize("where", ["page", "door"])
def test_a_change_asked_again_is_answered_again_and_done_once(open_door, inbox, where):
    """By a tab of this machine and by one of another: with its key, and with
    what it says as it closes."""
    tab, way = open_door.tab_here() if where == "page" else open_door.tab(), open_door.ways_in[where]
    hash = door.hash_of(tab.key)
    farewell = ("X-Erudition-Leaving", f"{hash[:door.ID_DIGITS]} {door.proof(hash, 'leaving', dict(way)['Origin'])}")
    said = [tab.ask("POST", inbox.path, {"text": "seeds"}, by_id(ONE)) for _ in range(2)]
    said.append(Client(tab.port, way).ask("POST", inbox.path, {"text": "seeds"}, by_id(ONE), farewell))
    assert said == [(200, '{"done": 1}')] * 3 and inbox.times == 1
    assert tab.told(inbox.path, {"text": "seeds"}, by_id(TWO)) == {"done": 2}
    assert tab.told(inbox.path, {"text": "seeds"}) == {"done": 3}


def test_a_change_asked_again_while_it_is_at_work_waits_for_its_answer(open_door, inbox):
    tab, said = open_door.tab_here(), []
    inbox.goes_on.clear()
    askers = [threading.Thread(target=lambda: said.append(tab.told(inbox.path, {}, by_id(ONE)))) for _ in range(3)]
    for asker in askers:
        asker.start()
    assert inbox.at_work.acquire(timeout=20)
    assert not inbox.at_work.acquire(timeout=0.5) and said == []
    inbox.goes_on.set()
    for asker in askers:
        asker.join(20)
    assert said == [{"done": 1}] * 3


def test_a_change_that_stays_at_work_is_said_to_be_so(open_door, inbox):
    open_door.server.limits = dataclasses.replace(open_door.server.limits, answer_wait=0.2)
    tab = open_door.tab_here()
    inbox.goes_on.clear()
    first = threading.Thread(target=lambda: tab.told(inbox.path, {}, by_id(ONE)))
    first.start()
    assert inbox.at_work.acquire(timeout=20)
    assert [is_unanswered(tab.ask("POST", inbox.path, {}, by_id(ONE)), "working") for _ in range(2)] == [True, True]
    inbox.goes_on.set()
    first.join(20)
    assert tab.told(inbox.path, {}, by_id(ONE)) == {"done": 1}


def test_a_change_at_work_is_known_however_many_are_asked_for_meanwhile(open_door, inbox, monkeypatch):
    open_door.server.limits = dataclasses.replace(open_door.server.limits, answer_wait=0.2)
    tab, others = open_door.tab_here(), Counted(monkeypatch, path="/api/seen")
    inbox.goes_on.clear()
    first = threading.Thread(target=lambda: tab.told(inbox.path, {}, by_id(ONE)))
    first.start()
    assert inbox.at_work.acquire(timeout=20)
    for at in range(ui.ANSWERS_KEPT + 1):
        tab.told(others.path, {}, by_id(str(uuid.UUID(int=at))))
    assert is_unanswered(tab.ask("POST", inbox.path, {}, by_id(ONE)), "working")
    inbox.goes_on.set()
    first.join(20)
    assert inbox.times == 1


def test_an_answer_that_nobody_heard_is_given_when_it_is_asked_for_again(open_door, inbox):
    """The tab hung up while the server was at it, as when its net went away."""
    tab = open_door.tab_here()
    inbox.goes_on.clear()
    hung_up = tab.connect()
    hung_up.request("POST", inbox.path, b"{}", {**dict(tab.headers), "X-Erudition-Key": tab.key, "Content-Type": "application/json", **dict([by_id(ONE)])})
    assert inbox.at_work.acquire(timeout=20)
    hung_up.sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0))
    hung_up.close()
    inbox.goes_on.set()
    assert tab.told(inbox.path, {}, by_id(ONE)) == {"done": 1} and inbox.times == 1


def test_an_id_stands_for_one_change_only(open_door, inbox):
    tab = open_door.tab_here()
    tab.told(inbox.path, {"text": "seeds"}, by_id(ONE))
    for path, body in ((inbox.path, {"text": "soil"}), ("/api/drafts", {"text": "seeds"})):
        assert tab.ask("POST", path, body, by_id(ONE))[0] == 409
    assert tab.ask("POST", inbox.path, {}, by_id("one"))[0] == 400
    assert inbox.times == 1


def test_an_answer_is_given_again_to_the_login_that_asked_alone(open_door, inbox):
    own, other = open_door.tab_here(), open_door.tab_here()
    assert own.told(inbox.path, {}, by_id(ONE)) == {"done": 1}
    assert other.told(inbox.path, {}, by_id(ONE)) == {"done": 2}
    assert own.told(inbox.path, {}, by_id(ONE)) == {"done": 1}
    assert Client(own.port, own.headers).ask("POST", inbox.path, {}, by_id(ONE))[0] == 403


def test_a_login_that_ended_takes_its_answers_along(open_door, inbox):
    tab, session = open_door.tab_here(), open_door.server.session
    hash = door.hash_of(tab.key)
    assert tab.told(inbox.path, {}, by_id(ONE)) == {"done": 1}
    kept = weakref.ref(session.change(hash, ONE, "", None)[0])
    gc.collect()
    assert kept() is not None
    tab.told("/api/bye", {"page": "a", "sign_out": True})
    gc.collect()
    assert kept() is None
    assert tab.ask("POST", inbox.path, {}, by_id(ONE))[0] == 403 and inbox.times == 1
    with pytest.raises(ui.Refused):
        session.change(hash, ONE, "", None)


def test_the_last_fifty_changes_of_a_login_are_kept(open_door, inbox):
    tab, ids = open_door.tab_here(), [str(uuid.UUID(int=at)) for at in range(51)]
    for at, id in enumerate(ids[:50]):
        assert tab.told(inbox.path, {}, by_id(id)) == {"done": at + 1}
    assert tab.told(inbox.path, {}, by_id(ids[0])) == {"done": 1}
    tab.told(inbox.path, {}, by_id(ids[50]))
    assert tab.told(inbox.path, {}, by_id(ids[1])) == {"done": 2}
    assert tab.told(inbox.path, {}, by_id(ids[0])) == {"done": 52}


def test_a_change_whose_answer_was_too_large_to_keep_is_not_done_again(open_door, monkeypatch):
    inbox, tab = Counted(monkeypatch, lambda times: {"done": times, "text": "x" * (ui.ANSWERS_BYTES // 3)}), open_door.tab_here()
    ids = [str(uuid.UUID(int=at)) for at in range(4)]
    for id in ids:
        tab.told(inbox.path, {}, by_id(id))
    assert is_unanswered(tab.ask("POST", inbox.path, {}, by_id(ids[0])))
    assert tab.told(inbox.path, {}, by_id(ids[3]))["done"] == 4 and inbox.times == 4


def test_a_change_that_raised_is_answered_the_same_again(open_door, monkeypatch):
    def fails(times: int) -> dict:
        raise RuntimeError(f"broke {times}")

    inbox, tab = Counted(monkeypatch, fails), open_door.tab_here()
    said = [tab.ask("POST", inbox.path, {}, by_id(ONE)) for _ in range(2)]
    assert said == [(500, '{"error": "RuntimeError: broke 1"}')] * 2 and inbox.times == 1


def test_a_change_that_ended_without_an_answer_is_not_done_again(open_door, monkeypatch):
    """As one that asked another machine, which hung up."""
    def hangs_up(times: int) -> dict:
        raise ConnectionResetError

    inbox, tab = Counted(monkeypatch, hangs_up), open_door.tab_here()
    with pytest.raises((http.client.HTTPException, OSError)):
        tab.ask("POST", inbox.path, {}, by_id(ONE))
    assert is_unanswered(tab.ask("POST", inbox.path, {}, by_id(ONE))) and inbox.times == 1


def test_an_answer_from_before_the_accounts_access_changed_is_not_given_again(open_door, inbox, vault):
    """`ui_world` leaves a change of the manifest that nobody approved yet."""
    tab = open_door.tab_here("acme")
    assert tab.told(inbox.path, {}, by_id(ONE)) == {"done": 1}
    write_lock(vault, load_manifest(vault).access)
    assert is_unanswered(tab.ask("POST", inbox.path, {}, by_id(ONE))) and inbox.times == 1
