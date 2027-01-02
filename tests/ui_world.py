"""A temp vault with one of everything the home screen shows (v13/04 to 07):
a failed check here and on another machine, machines that went quiet, an
access change waiting, a blocked project, drafts, and a Log with manual,
session, git, account-tagged and odd lines. Every time in it is fixed:
`NOW` is the moment the page is opened."""

from __future__ import annotations

import base64
import contextlib
import datetime as dt
import hashlib
import http.client
import inspect
import json
import os
import shutil
import socket
import socketserver
import ssl
import sys
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from erudition import doctor, lint, vaultscan
from erudition.access import LOCK_PATH, write_lock
from erudition.config import EruditionConfig, load_config
from erudition.manifest import DEFAULT_MANIFEST_PATH, load_manifest

NOW = dt.datetime(2026, 3, 10, 9, 0, tzinfo=dt.timezone(dt.timedelta(hours=1)))
HOST = "my-laptop"

MANIFEST = """\
erudition_version = "0.13.0"

[notes]
interface = "System/note-interface.toml"

[git_sync]
enabled = true

[hosts.my-laptop]
[hosts.desk-pc]
[hosts.old-pc]
[hosts.attic]

[access]
schema = 2

[accounts.acme]
config_dir = "~/.claude-acme"
grants = [{ zone = "professional/acme", allow = ["read", "write", "log"] }]

[zones."professional/acme"]
notes = ["01-Projects/Bakery"]
remotes = ["github.com/acme/shop-site"]
"""
RECIPES = '\n[zones."shared/recipes"]\nnotes = ["01-Projects/Garden"]\n'

INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}-{dd}.md"

[log]
sources = ["manual", "session", "auto:*"]
"""

LOG = {
    "2026-03-10": """\
- [[Garden]] Checked the frost dates → Last frost around 20 April (manual) ^g1
- [[Bakery]] Fixed the order form → Live, two orders resent (session, acme) ^s1
- [[Bakery]] 22 commits → latest: tidy the form (auto:git) ^git-1
- [[Bakery]] Fixed the form rejecting long names (manual)
""",
    "2026-03-08": "- [[Garden]] 1 commit → latest: add the seed list (auto:git) ^git-2\n",
    "2026-03-05": "- [[Garden]] Moved the seed list → Old list archived → kept a copy (manual) ^g2\n- a line by hand\n",
    "2026-02-20": "- [[Garden]] Too old for the page (manual) ^old\n",
}
DRAFTS = {
    "2026-03-10": "- [[Garden]] Labelled the photos → 41 photos (auto:session) ^d2\n",
    "2026-03-05": "- [[Bakery]] Planned the holiday menu (auto:session, acme) ^d1\n",
}


def write(vault: Path, rel: str, text: str) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def daily(vault: Path, day: str, log: str, drafts: str = "") -> Path:
    waiting = f"\n## Log (pending)\n{drafts}" if drafts else ""
    return write(vault, f"Daily/{day}.md", f"---\ntype: daily\n---\n\n# {day}\n\n## Log\n{log}{waiting}")


def project(status: str, blocked: str, objectives: str) -> str:
    return f"---\ntype: project\nstatus: {status}\nblocked: {blocked}\n---\n\n## Objectives\n{objectives}\n## Links\n"


def check(id: str, status: str, detail: str, fix: str | None = None) -> dict:
    return {"id": id, "status": status, "subject": None, "detail": detail, "fix": fix}


def doctor_result(vault: Path, checks: list[dict], hours_ago: float = 2, account: str = "personal", by: str = "0.13.0") -> None:
    """A cached doctor result of this machine, as a run of the version `by` leaves it."""
    stamp = (NOW - dt.timedelta(hours=hours_ago)).astimezone(dt.timezone.utc).strftime(doctor.CACHE_TIME)
    doctor.write_cache(vault, account, {
        "schema": 1, "erudition": by, "generated_at": stamp, "host": HOST, "scope": None,
        "vault": str(vault), "checks": checks, "failed": any(c["status"] == "fail" for c in checks)})


def machine(vault: Path, host: str, checked_at: str, failed: list[str], warned: list[str], **others: list[str]) -> None:
    """`others`: another account's failed checks there, from the same moment."""
    accounts = {"personal": {"checked_at": checked_at, "failed": failed, "warned": warned}}
    accounts |= {name: {"checked_at": checked_at, "failed": found, "warned": []} for name, found in others.items()}
    write(vault, f"System/health/{host}.json", json.dumps({
        "schema": 1, "host": host, "erudition": "0.12.0", "accounts": accounts}))


def build(tmp: Path, monkeypatch) -> Path:
    """The vault, with this process on `my-laptop` as the personal account."""
    home, vault = tmp / "home", tmp / "my-vault"
    home.mkdir()
    for name in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE", "ERUDITION_CONFIG", "CLAUDE_PROJECT_DIR"):
        monkeypatch.delenv(name, raising=False)
    for name, value in (("HOME", home), ("USERPROFILE", home), ("ERUDITION_VAULT_PATH", vault), ("ERUDITION_HOST", HOST)):
        monkeypatch.setenv(name, str(value))

    write(vault, "System/note-interface.toml", INTERFACE)
    manifest = write(vault, "System/machines.toml", MANIFEST)
    write_lock(vault, load_manifest(vault).access)
    grant = '{ zone = "professional/acme", allow = ["read", "write", "log"] }'
    manifest.write_text(MANIFEST.replace(grant, f'{grant}, {{ zone = "shared/recipes", allow = ["read"] }}') + RECIPES,
                        encoding="utf-8")

    write(vault, "01-Projects/Bakery/Bakery.md", project(
        "paused", "Waiting for the price list", "- [x] Order form ✅ 2026-03-10\n- [ ] Holiday menu page\n"))
    write(vault, "01-Projects/Garden/Garden.md", project(
        "building", "", "### Now\n- [ ] Check the two beds\n- [ ] Order seeds\n### Later\n- [ ] Compost\n- [ ] Fence\n"))
    for day, log in LOG.items():
        daily(vault, day, log, DRAFTS.get(day, ""))

    doctor_result(vault, [check("skills", "fail", "not linked: recipes", "erudition bootstrap"),
                          check("commands", "fail", "git not found", "install it: brew install git"),
                          check("version", "warn", "0.12.0 installed, the vault expects 0.13.0"),
                          check("host", "ok", "listed")])
    machine(vault, "desk-pc", "2026-03-09T20:00:00Z", ["settings"], ["version"])
    machine(vault, "old-pc", "2026-03-01T07:00:00Z", ["settings"], [])
    lint.write_state(vault, [], {})
    stamp = (NOW - dt.timedelta(hours=5)).timestamp()
    os.utime(vault / ".erudition" / "lint.json", (stamp, stamp))
    return vault


def with_acme(vault: Path) -> None:
    """Change the vault so the work account has results of its own."""
    doctor_result(vault, [check("settings", "fail", "~/.claude-acme/settings.json is stale", "erudition bootstrap --scope acme"),
                          check("version", "warn", "0.12.0 installed")], hours_ago=3, account="acme")
    machine(vault, "desk-pc", "2026-03-09T20:00:00Z", ["settings"], ["version"], acme=["skills"])
    lint.write_state(vault, [], {}, "lint-acme")
    stamp = (NOW - dt.timedelta(hours=1)).timestamp()
    os.utime(vault / ".erudition" / "lint-acme.json", (stamp, stamp))


def quiet(vault: Path) -> None:
    """Change the vault so nothing needs its owner and nothing happened."""
    for note in (vault / "Daily").glob("*.md"):
        note.unlink()
    write(vault, "01-Projects/Bakery/Bakery.md", project("building", "", "- [ ] Holiday menu page\n"))
    write_lock(vault, load_manifest(vault).access)
    doctor_result(vault, [check("host", "ok", "listed")])
    for host in ("desk-pc", "old-pc", "attic"):
        machine(vault, host, "2026-03-10T07:00:00Z", [], [])


def break_lock(vault: Path) -> None:
    (vault / LOCK_PATH).write_text("<<<<<<< ours\n", encoding="utf-8")


def drop_interface(vault: Path) -> None:
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8").replace('interface = "System/note-interface.toml"\n', ""),
                        encoding="utf-8")


def shift_clock() -> None:
    """Make `datetime.now()` start at NOW and run on from there, so a child
    process that serves this vault finds its notes recent."""
    real = dt.datetime
    late = real.now(dt.timezone.utc) - NOW

    class Shifted(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz) - late

    dt.datetime = Shifted


def config() -> EruditionConfig:
    return load_config(in_cwd=False)


def let_the_clock_tick() -> None:
    """Until the stamp of all that is written by now tells it from what is
    written later. A document that is built on a younger one is built again
    at the next look, so a test that expects a kept one waits here first."""
    written = time.time_ns()
    while time.time_ns() < written + 2 * vaultscan._FINE_TICK:
        time.sleep(0.01)


def link(path: Path, target: Path) -> None:
    """`path` leads to `target`: a junction for a folder on Windows, where
    only some accounts may make a link."""
    if sys.platform != "win32":
        path.symlink_to(target, target_is_directory=target.is_dir())
    elif target.is_dir():
        import _winapi

        _winapi.CreateJunction(str(target), str(path))  # type: ignore[attr-defined]
    else:
        pytest.skip("a link to a file needs a right the CI account hasn't got")


def link_in_a_circle(one: Path, two: Path) -> None:
    """Each leads to the other, and so nowhere."""
    if sys.platform != "win32":
        one.symlink_to(two)
        two.symlink_to(one)
        return
    import _winapi

    two.mkdir()
    link(one, two)
    two.rmdir()
    _winapi.CreateJunction(str(one), str(two))  # type: ignore[attr-defined]


def is_link(path: Path) -> bool:
    """Whether something like what `link` makes lies there, wherever it leads."""
    return path.is_symlink() or (sys.platform == "win32" and bool(os.lstat(path).st_reparse_tag))


# --- two machines of one tailnet (v22/01) ------------------------------------------------

TAILNET = "tail0000.ts.net"
OWNER = "someone@example.com"


PATIENT = 60
"""Seconds that a busy machine may take for what a test isn't about."""


def once_free(do: "Callable[[], Any]", within: float = 5) -> "Any":
    """Windows opens no file in the moment in which another process puts a new
    one in its place, and replaces none that is being read."""
    last = time.monotonic() + within
    while True:
        try:
            return do()
        except PermissionError:
            if time.monotonic() > last:
                raise
        time.sleep(0.01)


def used_logins(vault: Path) -> list[dict]:
    """The logins that the page keeps, without the links nobody used yet. A running server replaces that file at any time."""
    path = vault / ".erudition/ui-logins.json"
    kept = json.loads(once_free(lambda: path.read_text(encoding="utf-8") if path.exists() else "[]"))
    return [entry for entry in kept if "link" not in entry]


STAND_IN = '''\
"""Stands in for `tailscale`: this machine's part of a made-up tailnet is the
JSON file it is given, which each change of an entry writes. It answers as
1.106 does, writes down what it was asked, and plays the states its file names
in `plays`: `silent` and `denied` for a change, `mute` for any question."""
import json, os, sys, time

path, asked = sys.argv[1], sys.argv[2:]
with open(path + ".calls", "a", encoding="utf-8") as log:
    log.write(json.dumps(asked) + "\\n")


ONCE_FREE


def held_in(at):
    with open(at, encoding="utf-8") as file:
        return json.load(file)


me = once_free(lambda: held_in(path))
plays, name = me["plays"], me["name"]


def ends(code, said):
    print(said, file=sys.stderr)
    sys.exit(code)


def answers(document):
    print(json.dumps(document))
    sys.exit(0)


if "mute" in plays:
    time.sleep(60)
if "no daemon" in plays:
    ends(1, "failed to connect to local Tailscale service; is Tailscale running?")
if asked == ["status", "--json"]:
    folder, others = os.path.dirname(path), {}
    for other in sorted(os.listdir(folder)):
        if other.endswith(".json") and os.path.join(folder, other) != path:
            peer = once_free(lambda: held_in(os.path.join(folder, other)))
            others[f"nodekey:{peer['name']}"] = {"HostName": peer["name"], "DNSName": peer["name"] + ".", "UserID": 7, "Online": peer["online"]}
    answers({"Version": "1.106.4", "BackendState": me["backend"], "MagicDNSSuffix": name.partition(".")[2],
             "Self": {"HostName": name, "DNSName": name + ".", "UserID": 7, "Online": True, **({"Tags": ["tag:x"]} if "tagged" in plays else {})},
             "CertDomains": me["certs"], "Peer": others, "User": {"7": {"ID": 7, "LoginName": me["login"]}}})
if me["backend"] != "Running":
    ends(1, "Tailscale is stopped.")
if asked == ["serve", "status", "--json"]:
    answers(me["serve"])
if asked[0] != "serve" or not any(word.startswith("--https=") for word in asked):
    ends(2, "the stand-in knows no such command")
if "silent" in plays:
    time.sleep(60)
if "denied" in plays:
    ends(1, "sending serve config: Access denied: serve config denied\\n\\nUse 'sudo tailscale serve' to not require root.")
port = next(word for word in asked if word.startswith("--https=")).partition("=")[2]
serve, at = me["serve"], f"{name}:{port}"
if asked[-1] == "off":
    if at not in serve.get("Web", {}):
        ends(1, "error: failed to remove web serve: handler does not exist")
    del serve["Web"][at], serve["TCP"][port]
else:
    serve.setdefault("TCP", {})[port] = {"HTTPS": True}
    serve.setdefault("Web", {}).setdefault(at, {"Handlers": {}})["Handlers"]["/"] = {"Proxy": asked[-1]}
me["serve"] = {part: held for part, held in serve.items() if held}
with open(f"{path}.{os.getpid()}", "w", encoding="utf-8") as file:
    json.dump(me, file)
once_free(lambda: os.replace(f"{path}.{os.getpid()}", path))
if "after" in plays:
    time.sleep(60)
print("Available within your tailnet:")
'''


class Tailscale:
    """One machine's stand-in for `tailscale`, in `folder` with those of its
    tailnet: what it was asked, and what the machine is and does."""

    def __init__(self, folder: Path, machine: str, login: str = OWNER):
        folder.mkdir(parents=True, exist_ok=True)
        self.machine, self.path, self.script = machine, folder / f"{machine}.json", folder / "tailscale.py"
        self.script.write_text(STAND_IN.replace("ONCE_FREE\n", inspect.getsource(once_free)), encoding="utf-8")
        name = f"{machine}.{TAILNET}"
        self._write({"name": name, "login": login, "backend": "Running", "certs": [name], "online": True, "serve": {}, "plays": []})

    @property
    def command(self) -> tuple[str, ...]:
        return sys.executable, "-I", str(self.script), str(self.path)

    @property
    def is_now(self) -> dict:
        return _held_in(self.path)

    def _write(self, me: dict) -> None:
        temp = self.path.with_suffix(".new")
        temp.write_text(json.dumps(me), encoding="utf-8")
        once_free(lambda: os.replace(temp, self.path))

    def becomes(self, **changed: object) -> None:
        self._write({**self.is_now, **changed})

    def plays(self, *parts: str) -> None:
        self.becomes(plays=list(parts))

    def entry(self, port: int, to: str, host: str = "", **more: object) -> None:
        """An entry that somebody made in `tailscale serve`, beside those there."""
        serve = self.is_now["serve"]
        serve.setdefault("TCP", {})[str(port)] = {"HTTPS": True}
        serve.setdefault("Web", {})[f"{host or self.is_now['name']}:{port}"] = {"Handlers": {"/": {"Proxy": to}, **more}}
        self.becomes(serve=serve)

    @property
    def entries(self) -> dict[str, dict]:
        """Where each entry leads, by its machine's name and port."""
        return {at: {path: to.get("Proxy") for path, to in web["Handlers"].items()} for at, web in self.is_now["serve"].get("Web", {}).items()}

    @property
    def asked(self) -> list[list[str]]:
        calls = Path(f"{self.path}.calls")
        return [json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()] if calls.exists() else []

    @property
    def changes(self) -> list[list[str]]:
        return [words for words in self.asked if words[0] == "serve" and words[1] != "status"]


def until(fact: Callable[[], object], within: float = 20) -> None:
    """Wait for what another thread or process does."""
    last = time.monotonic() + within
    while not fact():
        assert time.monotonic() < last, "it didn't happen"
        time.sleep(0.02)


class Tailnet:
    """The network between made-up machines. Each has a stand-in for its
    `tailscale`, and one relay plays every machine's `tailscale serve`: it
    speaks TLS with a certificate for the machine that is asked for by name,
    passes a request to where the machine's entry leads, takes out whatever
    `Tailscale-*` and `X-Forwarded-*` the caller wrote, writes its own, and
    leaves `Host` as it is (specs/v22/evidence/connection.md). `login` is
    whoever asks.

    A program of ours reaches it by `dialer(folder, port)`; a browser that is
    started with `browser_args`."""

    def __init__(self, folder: Path):
        self.folder, self.login = folder / "tailnet", OWNER
        self.machines: dict[str, Tailscale] = {}
        self.passed: list[tuple[str, str, str]] = []
        """Each request that reached a machine: its name, the path and the body."""
        self._made_by = _Certificates(folder / "certificates")
        self.trusted = self._made_by.root
        self._server = _Relay(self)
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, args=(0.05,), name="tailnet", daemon=True).start()

    def machine(self, name: str) -> Tailscale:
        """The stand-in of a machine, new or known."""
        if name not in self.machines:
            self.machines[name] = Tailscale(self.folder, name)
        return self.machines[name]

    @property
    def browser_args(self) -> list[str]:
        """What a Chromium is started with that opens pages in this tailnet.
        It trusts the made-up authority: with `ignore_https_errors` instead,
        each request meets a certificate error and is begun anew, and a
        request that is begun 32 times ends in ERR_TOO_MANY_RETRIES."""
        return [f"--host-resolver-rules=MAP *.{TAILNET}:* 127.0.0.1:{self.port}", f"--ignore-certificate-errors-spki-list={self._made_by.fingerprint}"]

    def closes(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def dialer(folder: Path, port: int) -> Callable[[str, int, float], socket.socket]:
    """How a program connects to a machine of the `Tailnet` whose relay is at
    `port`: `folder` holds the stand-ins, which say what is there."""
    def dial(name: str, at: int, within: float) -> socket.socket:
        said = next((me for me in _all_of(folder) if me["name"] == name), None)
        if said is None:
            raise socket.gaierror(8, "nodename nor servname provided, or not known")
        is_open = said["backend"] == "Running" and f"{name}:{at}" in said["serve"].get("Web", {})
        if not said["online"] or not is_open and "drops" in said["plays"]:
            time.sleep(within)
            raise TimeoutError("timed out")
        if not is_open:
            raise ConnectionRefusedError(61, "Connection refused")
        return socket.create_connection(("127.0.0.1", port), within)

    return dial


def _held_in(path: Path) -> dict:
    return json.loads(once_free(lambda: path.read_text(encoding="utf-8")))


def _all_of(folder: Path) -> list[dict]:
    return [_held_in(path) for path in folder.glob("*.json")]


class _Certificates:
    """A made-up authority, new for each `Tailnet`, and its certificates."""

    def __init__(self, folder: Path):
        from cryptography.hazmat.primitives.asymmetric import ec

        folder.mkdir(parents=True, exist_ok=True)
        self.folder, self.root = folder, folder / "root.pem"
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.root.write_bytes(self._signed("made-up root", self.key, True))
        self.contexts: dict[str, ssl.SSLContext] = {}
        self._making = threading.Lock()

    @property
    def fingerprint(self) -> str:
        """The authority's key, as Chromium names one."""
        from cryptography.hazmat.primitives import serialization

        key = self.key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        return base64.b64encode(hashlib.sha256(key).digest()).decode()

    def _signed(self, name: str, key: Any, is_root: bool) -> bytes:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization

        def named(text: str) -> x509.Name:
            return x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, text)])

        now = dt.datetime.now(dt.timezone.utc)
        made = (x509.CertificateBuilder().subject_name(named(name[:60])).issuer_name(named("made-up root")).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=400)).not_valid_after(now + dt.timedelta(days=400))
                .add_extension(x509.BasicConstraints(is_root, None), critical=True)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self.key.public_key()), critical=False))
        if is_root:
            made = made.add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
        else:
            made = made.add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
        return made.sign(self.key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)

    def of(self, name: str) -> ssl.SSLContext:
        """What a server that is `name` shows, the authority's certificate
        behind its own."""
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        with self._making:
            if name not in self.contexts:
                key, path = ec.generate_private_key(ec.SECP256R1()), self.folder / f"{name}.pem"
                path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
                                 + self._signed(name, key, False) + self.root.read_bytes())
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.load_cert_chain(path)
                self.contexts[name] = context
            return self.contexts[name]


class LocalServer(ThreadingHTTPServer):
    """A made-up server at 127.0.0.1. Python's own asks the network for the
    name of that address as it begins, and on GitHub's Macs, where nobody
    answers, the first of a process waits 35 s for that."""

    daemon_threads = True

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class _Relay(LocalServer):
    request_queue_size = 128

    def __init__(self, tailnet: Tailnet):
        super().__init__(("127.0.0.1", 0), _Relayed)
        self.tailnet, self.certificates = tailnet, tailnet._made_by
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(self.certificates.folder / f"{self._shows('nobody')}.pem")
        self.context.sni_callback = self._asked_for

    def _shows(self, name: str) -> str:
        self.certificates.of(name)
        return name

    def _asked_for(self, connection: ssl.SSLObject, name: str | None, _: ssl.SSLContext) -> None:
        connection.context = self.certificates.of(str(name))
        connection.asked_for = name  # type: ignore[attr-defined]

    def finish_request(self, request: Any, client_address: Any) -> None:
        with contextlib.suppress(OSError):
            request.settimeout(30)
            with self.context.wrap_socket(request, server_side=True) as secured:
                _Relayed(secured, client_address, self)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Whoever hung up is no error of the relay."""


class _Relayed(BaseHTTPRequestHandler):
    server: _Relay
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def do_GET(self) -> None:
        self._pass_on()

    do_POST = do_PUT = do_HEAD = do_OPTIONS = do_GET

    def _pass_on(self) -> None:
        tailnet, name = self.server.tailnet, getattr(self.connection, "asked_for", None)
        me = next((me for me in _all_of(tailnet.folder) if me["name"] == name), None)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        entries = {at: web["Handlers"] for at, web in me["serve"].get("Web", {}).items() if at.startswith(f"{name}:") and at != f"{name}:443"} if me else {}
        handlers = entries.get(self.headers.get("Host") or "") or next(iter(entries.values()), {})
        to = max((path for path in handlers if self.path.startswith(path)), key=len, default=None)
        self.close_connection = True
        if to is None:
            return self._answers(404, [], b"")
        tailnet.passed.append((str(name), self.path, body.decode(errors="replace")))
        theirs = [(key, value) for key, value in self.headers.items() if not key.lower().startswith(("tailscale-", "x-forwarded-"))]
        own = [("Tailscale-User-Login", tailnet.login), ("Tailscale-User-Name", "Someone"), ("X-Forwarded-For", "100.64.0.9"), ("X-Forwarded-Proto", "https"),
               ("X-Forwarded-Host", self.headers.get("Host") or "")]
        back = http.client.HTTPConnection("127.0.0.1", urlsplit(handlers[to]["Proxy"]).port, timeout=30)
        try:
            back.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
            for key, value in [*theirs, *(own if tailnet.login else [])]:
                back.putheader(key, value)
            back.endheaders(body)
            answer = back.getresponse()
            self._answers(answer.status, answer.getheaders(), answer.read())
        except OSError:
            self._answers(502, [], b"")
        finally:
            back.close()

    def _answers(self, status: int, headers: list[tuple[str, str]], body: bytes) -> None:
        self.send_response_only(status)
        for key, value in headers:
            if key.lower() not in ("content-length", "connection", "transfer-encoding"):
                self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def with_page(vault: Path, host: str, page: str | None) -> None:
    """That machine's file, as it says that its page is open at `page`."""
    path = vault / f"System/health/{host}.json"
    said = json.loads(path.read_text(encoding="utf-8"))
    said.pop("page", None)
    path.write_text(json.dumps({**said, **({"page": page} if page else {})}), encoding="utf-8")


def paired(vault: Path, *machines: str) -> None:
    """This machine can open those machines' pages."""
    write(vault, ".erudition/ui-paired.json", json.dumps({machine: "s" * 43 for machine in machines}))


SERVES = """\
import json, os, sys
if "UI_WORLD_CLOCK" in os.environ:
    import ui_world
    ui_world.shift_clock()
from erudition import ui
import ui_world
sys.exit(ui.run(sys.argv[1:], ui.Limits(), (sys.executable, "-c", "print('{}')"), ui_world.its_way()))
"""
"""A server of one of the `Machines`, for a check that starts its own."""


class Machines:
    """Two machines of one owner, and the made-up tailnet between them. The
    vault that a test has built is `my-laptop`'s; `desk-pc` has a copy of it
    and of the home folder. `environment` is what a server's process is
    started with there; its code gets the way to the other machine from
    `its_way`. No git carries files between the two: `sync` stands for that.
    `within`: how many seconds one waits for the other, by itself the page's
    own."""

    def __init__(self, tmp: Path, vault: Path, pages: range, doors: range, released: bool = True):
        self.tailnet, self.pages, self.doors, self.released, self.within = Tailnet(tmp), pages, doors, released, 5
        self.vaults, self.homes = {HOST: vault}, {HOST: Path(os.environ["HOME"])}
        away = tmp / "desk"
        left_out = shutil.ignore_patterns("ui*", ".git")
        self.vaults["desk-pc"] = Path(shutil.copytree(vault, away / "desk-vault", ignore=left_out, symlinks=True))
        self.homes["desk-pc"] = Path(shutil.copytree(self.homes[HOST], away / "home", symlinks=True))
        for name in self.vaults:
            self.tailnet.machine(name)

    def environment(self, name: str, account_folder: str | None = None) -> dict[str, str]:
        """For a process on that machine, as the personal account or as the
        one with that folder in its home."""
        home, me = str(self.homes[name]), self.tailnet.machine(name)
        way = {"command": me.command, "folder": str(self.tailnet.folder), "relay": self.tailnet.port, "trusted": str(self.tailnet.trusted),
               "doors": [self.doors.start, self.doors.stop], "released": self.released, "within": self.within}
        others = {key: value for key, value in os.environ.items() if key != "CLAUDE_CONFIG_DIR"}
        return {**others, "HOME": home, "USERPROFILE": home, "ERUDITION_VAULT_PATH": str(self.vaults[name]), "ERUDITION_HOST": name,
                "UI_TAILNET": json.dumps(way), "UI_PORTS": json.dumps([self.pages.start, self.pages.stop]),
                "PYTHONPATH": os.pathsep.join((str(Path(__file__).parent), os.environ.get("PYTHONPATH", ""))),
                **({"CLAUDE_CONFIG_DIR": str(self.homes[name] / account_folder)} if account_folder else {})}

    def sync(self) -> None:
        """What each machine says of itself reaches the other."""
        for name, vault in self.vaults.items():
            said = vault / f"System/health/{name}.json"
            for other in self.vaults.values():
                if other != vault and said.exists():
                    write(other, f"System/health/{name}.json", said.read_text(encoding="utf-8"))

    def closes(self) -> None:
        self.tailnet.closes()


def its_way() -> Any:
    """For a server's process on one of the `Machines`; None for any other.
    It turns on what a release would hold."""
    from erudition import door, tailscale, ui

    said = os.environ.get("UI_TAILNET")
    ui.PORTS = range(*json.loads(os.environ["UI_PORTS"]))
    if said is None:
        return None
    way = json.loads(said)
    tailscale.PORTS, door.RELEASED = range(*way["doors"]), way["released"]
    return door.Way(tailscale.Tailscale(tuple(way["command"]), answers_in=way["within"]), dialer(Path(way["folder"]), way["relay"]),
                    lambda: ssl.create_default_context(cafile=way["trusted"]), within=way["within"])
