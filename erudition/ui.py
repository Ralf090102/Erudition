"""`erudition ui`: the home screen, served to this machine's browser.

A local HTTP server on 127.0.0.1 that shows `home.build`'s document and
stops by itself once no page is open. Only the personal account runs it. A
one-time link logs one tab in: the tab trades the link's token for a key and
sends it with every request. Another tab of the same browser has no key.
`.erudition/ui.json` lets a second `erudition ui` find the running server
and ask it for a new link.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hmac
import html
import json
import os
import secrets
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import erudition
from erudition import access, cli, doctor, home, logline, pending
from erudition.config import EruditionConfig, load_config
from erudition.dailynote import WORKDIR, ensure_workdir, read_json
from erudition.git_utils import commit_write
from erudition.interface import load_interface
from erudition.manifest import host_key, load_manifest

LOOPBACK = "127.0.0.1"
STATE = "ui.json"
PROTOCOL = 2
"""How a second `erudition ui` and the running server talk. A server whose
`ui.json` says otherwise is replaced, whatever its version."""
CONTROL_HEADER = "X-Erudition-Control"
KEY_HEADER = "X-Erudition-Key"
STATIC = {
    "index.html": "text/html; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "style.css": "text/css; charset=utf-8",
    "icon.svg": "image/svg+xml",
}
"""Every file the page may load, with its type. They are read at start, so
no path from a URL ever reaches the file system."""

_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
}
_PAGE = '<!doctype html><html lang="en"><meta charset="utf-8"><title>Erudition</title><body><p>{text}</p></body></html>'
_LOGGED_OUT = "This tab isn't logged in. Run `erudition ui` again."
_OPENED = "Erudition is open in your browser."


@dataclass(frozen=True)
class Limits:
    """Seconds, but for the body size. The tests pass short ones."""

    login: float = 60
    bye: float = 10
    idle: float = 600
    no_page: float = 120
    clock_jump: float = 120
    drain: float = 15
    tick: float = 0.5
    probe: float = 2
    doctor_fresh: float = 24 * 3600
    doctor_recheck: float = 60
    doctor_timeout: float = 120
    body: int = 64 * 1024


DOCTOR = (sys.executable, "-P", "-m", "erudition", "doctor")


def static_files() -> dict[str, bytes]:
    folder = resources.files("erudition") / "ui_static"
    return {name: (folder / name).read_bytes() for name in STATIC}


class Doctor:
    """Runs doctor beside the server, one run at a time, for the personal
    account and each approved account set up on this machine."""

    def __init__(self, config: EruditionConfig, limits: Limits, command: tuple[str, ...]):
        self.config, self.limits, self.command = config, limits, command
        self.lock = threading.Lock()
        self.running = False
        self.problem: str | None = None
        self.last_start: float | None = None

    def start_if_old(self) -> None:
        """Run when the personal result is missing or over a day old. A run
        that left no result isn't tried again until `start_if_failed`."""
        if self.last_start is not None and time.monotonic() - self.last_start < self.limits.doctor_fresh:
            return
        cached = doctor.read_cached(self.config.vault_path, host_key(), access.PERSONAL)
        if not isinstance(cached, dict) or _age(cached["generated_at"]) > self.limits.doctor_fresh:
            self._start()

    def start_if_failed(self, document: dict[str, Any]) -> None:
        """Run when the page shows a failed check of this machine that isn't
        from just now, or the last run gave no result."""
        shown = [item["checked_at"] for item in document["needs_you"].get("items", [])
                 if item["kind"] == "check" and item["host"] == document["host"]]
        if self.problem or any(_age(checked_at) > self.limits.doctor_recheck for checked_at in shown):
            self._start()

    def _start(self) -> None:
        if not (self.config.vault_path / self.config.manifest_path).is_file():
            return
        with self.lock:
            if self.running:
                return
            self.running, self.last_start = True, time.monotonic()
        threading.Thread(target=self._run_all, name="doctor", daemon=True).start()

    def _run_all(self) -> None:
        try:
            self.problem = self._run() or next(filter(None, map(self._run, self._accounts_here())), None)
        finally:
            self.running = False

    def _accounts_here(self) -> list[str]:
        lock = access.load_lock(self.config.vault_path)
        if not isinstance(lock, access.AccessTable):
            return []
        folders = {name: access.account_config_dir(lock, name, host_key()) for name in lock.accounts}
        return [name for name, folder in folders.items() if name != access.PERSONAL and folder and folder.is_dir()]

    def _run(self, account: str | None = None) -> str | None:
        """One run; why it gave no result, else None. Exit 1 with a result
        means a check failed, which is an answer."""
        argv = [*self.command, "--json", "--vault", str(self.config.vault_path), *(["--scope", account] if account else [])]
        try:
            done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=self.limits.doctor_timeout)
            if done.returncode in (0, 1) and isinstance(json.loads(done.stdout), dict):
                return None
            why = (done.stderr.strip().splitlines() or [f"exit {done.returncode}"])[-1]
        except subprocess.TimeoutExpired:
            why = f"no answer in {self.limits.doctor_timeout:.0f} s"
        except (OSError, ValueError) as exc:
            why = str(exc)
        return f"erudition doctor gave no result ({why})"


def _age(stamp: str) -> float:
    then = dt.datetime.strptime(stamp, doctor.CACHE_TIME).replace(tzinfo=dt.timezone.utc)
    return (dt.datetime.now(dt.timezone.utc) - then).total_seconds()


@dataclass
class Session:
    """Who may use the server, which pages are open, and when to stop."""

    limits: Limits
    control: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    tokens: dict[str, float] = field(default_factory=dict)
    keys: set[str] = field(default_factory=set)
    pages: set[str] = field(default_factory=set)
    lock: threading.Lock = field(default_factory=threading.Lock)
    stopped: threading.Event = field(default_factory=threading.Event)
    deadline: float = 0

    def __post_init__(self) -> None:
        self.deadline = time.monotonic() + self.limits.no_page

    def new_token(self) -> str:
        """A login token, and time for the browser to use it."""
        token, now = secrets.token_urlsafe(32), time.monotonic()
        with self.lock:
            self.tokens = {known: until for known, until in self.tokens.items() if until > now}
            self.tokens[token] = now + self.limits.login
            self.deadline = max(self.deadline, now + self.limits.no_page)
        return token

    def log_in(self, token: str) -> str | None:
        """A new key for a token that is still good, which it uses up."""
        with self.lock:
            if self.tokens.pop(token, 0) <= time.monotonic():
                return None
            key = secrets.token_urlsafe(32)
            self.keys.add(key)
            return key

    def knows(self, key: str | None) -> bool:
        with self.lock:
            return any([_same(key, known) for known in self.keys])

    def seen(self, page: str | None = None) -> None:
        """A logged-in page asked for something, so one is open."""
        with self.lock:
            if page:
                self.pages.add(page)
            self.deadline = time.monotonic() + self.limits.idle

    def closed(self, page: str) -> None:
        with self.lock:
            self.pages.discard(page)
            if not self.pages:
                self.deadline = time.monotonic() + self.limits.bye

    def wait(self) -> None:
        """Until told to stop or no page is left. A jump of the wall clock
        means the machine slept, so the pages had no chance to ask."""
        wall = time.time()
        while not self.stopped.wait(self.limits.tick):
            now = time.time()
            with self.lock:
                if now - wall > self.limits.clock_jump:
                    self.deadline = time.monotonic() + self.limits.idle
                if time.monotonic() > self.deadline:
                    return
            wall = now


class Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False

    def __init__(self, config: EruditionConfig, limits: Limits, doctor_command: tuple[str, ...]):
        self.config, self.limits = config, limits
        self.session = Session(limits)
        self.doctor = Doctor(config, limits, doctor_command)
        self.seen = home.SeenStore(config.vault_path)
        self.static = static_files()
        self.busy = 0
        self.idle = threading.Condition()
        super().__init__((LOOPBACK, 0), Handler)

    def server_bind(self) -> None:
        # platform: HTTPServer.server_bind asks DNS for this machine's name, which takes seconds on some networks.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = LOOPBACK, self.server_address[1]

    @property
    def origin(self) -> str:
        return f"http://{LOOPBACK}:{self.server_port}"

    def login_link(self) -> str:
        """The token sits in the fragment, which a browser never sends."""
        return f"{self.origin}/#login={self.session.new_token()}"

    def document(self) -> dict[str, Any]:
        return home.build(self.config, dt.datetime.now().astimezone(), self.seen)

    def with_doctor(self, document: dict[str, Any]) -> dict[str, Any]:
        document["doctor_running"] = self.doctor.running
        if self.doctor.problem and document["health"]["state"] == "ok":
            document["health"]["message"] = self.doctor.problem
        return document

    def resolve_drafts(self, body: dict[str, Any]) -> dict[str, Any]:
        """Approve, edit or discard drafts as the MCP tool does, and say
        what became of each id."""
        request = _DraftRequest.read(body)
        vault, ids = self.config.vault_path, [*request.approve, *request.discard]
        interface = load_interface(vault, load_manifest(vault, self.config.manifest_path))
        if interface is None:
            raise Refused(400, "The vault declares no note interface.")
        today = dt.datetime.now().date()
        try:
            report = pending.resolve_pending(vault, interface, request.approve, request.discard, request.edits,
                                             home.DRAFT_DAYS, today, expected=request.expected)
        except TimeoutError:
            failed = dict.fromkeys(ids, "another program is writing to the vault; try again")
            return _draft_answer(pending.ResolveReport(failed=failed), [])
        if report.unknown:
            _, unread = pending.list_pending(vault, interface, home.DRAFT_DAYS, today)
            if unread:
                report.failed |= dict.fromkeys(report.unknown, unread[0].removeprefix("⚠️ "))
                report.unknown = []
        warnings = [commit_write(vault, rel, "review") for rel in report.paths] if self.config.auto_commit else []
        return _draft_answer(report, [report.unrecorded, *warnings])

    def process_request(self, request: Any, client_address: Any) -> None:
        with self.idle:
            self.busy += 1
        super().process_request(request, client_address)

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self.idle:
                self.busy -= 1
                self.idle.notify_all()

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A browser that hung up mid-answer is no error to report."""

    def finish(self) -> None:
        """Take no new request and let the running ones end. A second Ctrl-C
        stops the waiting."""
        self.shutdown()
        self.server_close()
        with contextlib.suppress(KeyboardInterrupt), self.idle:
            self.idle.wait_for(lambda: self.busy == 0, self.limits.drain)


class Refused(Exception):
    """A request answered with `status`, one sentence, and for the page a
    `reason` it can act on."""

    def __init__(self, status: int, why: str, reason: str | None = None):
        super().__init__(why)
        self.status, self.reason = status, reason


@dataclass(frozen=True)
class _DraftRequest:
    approve: list[str]
    discard: list[str]
    edits: dict[str, str]
    expected: dict[str, str]

    @classmethod
    def read(cls, body: dict[str, Any]) -> _DraftRequest:
        """The checked request. `resolve_pending` takes "all", approves the
        old text for an empty edit, and moves a draft to the project an edit
        starts with: the page means none of these, so they are refused."""
        approve, discard = body.get("approve", []), body.get("discard", [])
        edits, expected = body.get("edits", {}), body.get("expected", {})
        if not all(isinstance(ids, list) and all(isinstance(id, str) for id in ids) for ids in (approve, discard)):
            raise Refused(400, "approve and discard are lists of ids.")
        if not all(isinstance(texts, dict) and all(isinstance(text, str) for text in texts.values())
                   for texts in (edits, expected)):
            raise Refused(400, "edits and expected map ids to texts.")
        approve = list(dict.fromkeys([*approve, *edits]))
        ids = [*approve, *discard]
        if not ids or "all" in ids or len(set(ids)) != len(ids):
            raise Refused(400, "Name each draft once.")
        if any(id not in expected for id in ids):
            raise Refused(400, "expected lacks a draft's line.")
        for edit in edits.values():
            if edit.lstrip().startswith("[["):
                raise Refused(400, "An edit can't change the project.")
            if not logline.neutralise(edit.partition("→")[0]):
                raise Refused(400, "Say what happened.")
        return cls(approve, discard, edits, expected)


def _draft_answer(report: pending.ResolveReport, warnings: list[str | None]) -> dict[str, Any]:
    return {"approved": report.approved, "discarded": report.discarded, "changed": report.changed, "gone": report.unknown,
            "failed": [{"id": id, "reason": reason} for id, reason in report.failed.items()],
            "warnings": [warning for warning in warnings if warning]}


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 30
    server_version, sys_version = "Erudition", ""

    def log_message(self, format: str, *args: Any) -> None:
        """Nothing: a logged request line would hold the login token."""

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self._html(code, html.escape(message or "Bad request."))

    def do_GET(self) -> None:
        self._answer(self._get)

    def do_POST(self) -> None:
        """The body is read before anything is refused: closing a connection
        with unread bytes resets it, and the answer is lost."""
        try:
            self.body: bytes | Refused = self._read_body()
        except Refused as exc:
            self.body = exc
        except (ConnectionError, TimeoutError):
            return
        self._answer(self._post)

    def _answer(self, respond: Any) -> None:
        path = urlsplit(self.path).path
        try:
            if self.headers.get("Host") != f"{LOOPBACK}:{self.server.server_port}":
                raise Refused(403, "Wrong host.")
            respond(path)
        except Refused as exc:
            if path.startswith(("/api/", "/control/")):
                self._json({"error": str(exc), **({"reason": exc.reason} if exc.reason else {})}, exc.status)
            else:
                self._html(exc.status, html.escape(str(exc)))
        except (ConnectionError, TimeoutError):
            return
        except Exception as exc:  # noqa: BLE001
            self._json({"error": f"{exc.__class__.__name__}: {exc}"}, 500)

    def _get(self, path: str) -> None:
        name = "index.html" if path == "/" else path.removeprefix("/")
        if name in self.server.static:
            return self._send(200, STATIC[name], self.server.static[name])
        if path.startswith("/api/"):
            self._require_key()
        if path != "/api/home":
            raise Refused(404, "Nothing here.")
        self.server.session.seen()
        document = self.server.document()
        self.server.doctor.start_if_old()
        return self._json(self.server.with_doctor(document))

    def _login(self, body: dict[str, Any]) -> None:
        token = body.get("token")
        key = self.server.session.log_in(token) if isinstance(token, str) else None
        if key is None:
            raise Refused(403, _LOGGED_OUT, "login")
        self._json({"key": key})

    def _post(self, path: str) -> None:
        if self.headers.get("Origin") != self.server.origin:
            raise Refused(403, "Wrong origin.")
        if (self.headers.get("Content-Type") or "").partition(";")[0].strip().lower() != "application/json":
            raise Refused(415, "Only JSON.")
        session = self.server.session
        if path.startswith("/control/"):
            if not _same(self.headers.get(CONTROL_HEADER), session.control):
                raise Refused(403, "Wrong control secret.")
            if path == "/control/login-link":
                return self._json({"link": self.server.login_link()})
            if path == "/control/stop":
                self._json({"stopping": True})
                session.stopped.set()
                return None
            raise Refused(404, "Nothing here.")
        if path == "/api/login":
            return self._login(self._document())
        self._require_key()
        body = self._document()
        if path == "/api/refresh":
            session.seen()
            document = self.server.document()
            self.server.doctor.start_if_failed(document)
            return self._json(self.server.with_doctor(document))
        if path == "/api/drafts":
            return self._json(self.server.resolve_drafts(body))
        if path not in ("/api/ping", "/api/bye"):
            raise Refused(404, "Nothing here.")
        page = body.get("page")
        if not isinstance(page, str) or not 0 < len(page) <= 64:
            raise Refused(400, "page is missing.")
        (session.seen if path == "/api/ping" else session.closed)(page)
        return self._json({"ok": True})

    def _read_body(self) -> bytes:
        length = self.headers.get("Content-Length") or ""
        if not length.isascii() or not length.isdigit():
            raise Refused(411, "Content-Length is missing.")
        if int(length) > self.server.limits.body:
            self.rfile.read(min(int(length), 16 * self.server.limits.body))
            raise Refused(413, "Too large.")
        return self.rfile.read(int(length))

    def _document(self) -> dict[str, Any]:
        """The body as a JSON object."""
        if isinstance(self.body, Refused):
            raise self.body
        try:
            document = json.loads(self.body)
        except (ValueError, RecursionError):
            document = None
        if not isinstance(document, dict):
            raise Refused(400, "Not a JSON object.")
        return document

    def _require_key(self) -> None:
        if not self.server.session.knows(self.headers.get(KEY_HEADER)):
            raise Refused(403, _LOGGED_OUT, "login")

    def _json(self, document: dict[str, Any], status: int = 200) -> None:
        self._send(status, "application/json; charset=utf-8", json.dumps(document, ensure_ascii=False).encode())

    def _html(self, status: int, text: str) -> None:
        self._send(status, STATIC["index.html"], _PAGE.format(text=text).encode())

    def _send(self, status: int, kind: str, body: bytes) -> None:
        self.send_response(status)
        for name, value in {**_HEADERS, "Content-Type": kind, "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)


def _same(given: str | None, secret: str) -> bool:
    return hmac.compare_digest((given or "").encode(), secret.encode())


def _ask(state: dict[str, Any], path: str, timeout: float) -> dict[str, Any] | None:
    """A control request to the server `state` describes; None without a
    usable answer."""
    origin = f"http://{LOOPBACK}:{state['port']}"
    request = urllib.request.Request(f"{origin}/control/{path}", b"{}", {
        "Origin": origin, "Content-Type": "application/json", CONTROL_HEADER: state["control"]})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=timeout) as response:
            answer = json.loads(response.read())
    except (OSError, ValueError):
        return None
    return answer if isinstance(answer, dict) else None


def _running_link(path: Path, limits: Limits) -> str | None:
    """A login link from the server already running for this vault; None when
    this process should serve instead. One of another version or protocol is
    told to stop."""
    state = read_json(path)
    if not isinstance(state.get("port"), int) or not isinstance(state.get("control"), str):
        return None
    if (state.get("version"), state.get("protocol")) != (erudition.__version__, PROTOCOL):
        _ask(state, "stop", limits.probe)
        return None
    link = (_ask(state, "login-link", limits.probe) or {}).get("link")
    return link if isinstance(link, str) and link.startswith(f"http://{LOOPBACK}:{state['port']}/#login=") else None


def _write_state(path: Path, server: Server) -> None:
    """Readable by this OS user only, from its first byte."""
    state = {"pid": os.getpid(), "port": server.server_port, "control": server.session.control,
             "version": erudition.__version__, "protocol": PROTOCOL}
    temp = path.with_name(f".ui-{os.getpid()}.tmp")
    temp.unlink(missing_ok=True)
    try:
        with os.fdopen(os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as f:
            json.dump(state, f)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _remove_state(path: Path, lock: Path, control: str) -> None:
    """Remove this server's `ui.json`, never a successor's."""
    with contextlib.suppress(OSError), logline.file_lock(lock):
        if read_json(path).get("control") == control:
            path.unlink()


def _show(link: str, no_open: bool, opened: str) -> None:
    if not no_open and webbrowser.open(link):
        print(opened, flush=True)
    else:
        print(f"Open this link in your browser (it works once, for a minute):\n{link}", flush=True)


def serve(config: EruditionConfig, no_open: bool, limits: Limits, doctor_command: tuple[str, ...]) -> int:
    folder = ensure_workdir(config.vault_path / WORKDIR)
    path, lock = folder / STATE, folder / "ui.lock"
    with logline.file_lock(lock):
        link = _running_link(path, limits)
        if link is None:
            server = Server(config, limits, doctor_command)
            threading.Thread(target=server.serve_forever, args=(0.1,), name="http", daemon=True).start()
            _write_state(path, server)
    if link is not None:
        _show(link, no_open, _OPENED)
        return 0
    try:
        _show(server.login_link(), no_open, f"{_OPENED} Ctrl-C stops it.")
        server.session.wait()
    except KeyboardInterrupt:
        print("Stopped.", flush=True)
    finally:
        server.finish()
        _remove_state(path, lock, server.session.control)
    return 0


def run(argv: list[str], limits: Limits | None = None, doctor_command: tuple[str, ...] = DOCTOR) -> int:
    parser = argparse.ArgumentParser(prog="erudition ui", description="Open the home screen in your browser.")
    parser.add_argument("--no-open", action="store_true", help="print the login link instead of opening the browser")
    args = parser.parse_args(argv)
    try:
        config = load_config(in_cwd=False)
        account = access.current_account(config.vault_path)
        if account.kind != "personal":
            print(cli.refusal("erudition ui", account.id))
            return 1
        return serve(config, args.no_open, limits or Limits(), doctor_command)
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"⚠️ {exc}")
        return 1
