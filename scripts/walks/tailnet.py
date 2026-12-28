"""The other machines of a walk, and the made-up tailnet between them and the
machine that is walked (`ui_world.Tailnet`). The tailnet lives in the walk's own
process, beside every world that is set anew; the server gets the way into it
from its environment (`walked.py`), and finds no other Tailscale.

`desk-pc` is paired with the machine that is walked, in both directions, and
nothing runs there. `old-pc` plays a door that a code opens (`Codes`), which
gives the person no page. `attic` says nothing of a page."""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import secrets
import ssl
import tempfile
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from walks import world
from walks.world import DESK, HERE, OLD, ui_world

from erudition import door  # noqa: E402

TAKES_TIME = {"slow", "mute", "silent", "after"}
"""How Tailscale can be so that its answers need the walk's time: slow with each,
or without one to any question, to a change, or to one that it made. It can
also refuse a change ("denied"), or not run ("no daemon")."""
WITHIN = 10.0
"""Real seconds that the walk waits for an answer of its own server."""


def _to_who_answers(passes_on: Callable[[Any], None]) -> Callable[[Any], None]:
    """The browser hears nothing from a machine that sleeps, or at a port that
    nobody opens, as another machine's server hears nothing."""
    def do(asked: Any) -> None:
        name, at = getattr(asked.connection, "asked_for", None), asked.headers.get("Host")
        there = next((one for one in asked.server.tailnet.machines.values() if one.is_now["name"] == name), None)
        if there and there.is_now["online"] and there.is_now["backend"] == "Running" and at in there.is_now["serve"].get("Web", {}):
            return passes_on(asked)
        asked.close_connection = True
        asked.connection.close()
    return do


if ui_world._Relayed._pass_on.__name__ == "_pass_on":
    ui_world._Relayed._pass_on = _to_who_answers(ui_world._Relayed._pass_on)


@dataclass(frozen=True)
class Tried:
    """A code that was typed at another machine to pair it with this one, or
    that a program tried at this one's door, and what came of it."""

    code: str
    machine: str
    asks_first: bool
    """Whether a proof was asked for before the code was sent, as Erudition does."""
    said: str
    """Why it didn't pair them, "" when it did."""
    hash: str
    """Of the secret that the machine made up, by which this one knows it from then on."""
    at: float
    """The walk's date in seconds as it was typed."""


class Net:
    """The tailnet of one ground. `now` is the walk's date in seconds."""

    def __init__(self, root: Path, now: Callable[[], float]):
        self.root, self.now = root, now
        self.doors = world.doors_of(root)
        self.tailnet = ui_world.Tailnet(Path(tempfile.mkdtemp(prefix="net-", dir=root)))
        self.here, self.desk, self.old = (self.tailnet.machine(name) for name in (HERE, DESK, OLD))
        self.codes = Codes(self)
        self.told: dict[str, str] = {}
        """What nobody may read who isn't told it, and what to call it instead:
        each code, and each secret that one machine opens another's page by."""
        self.tried: list[Tried] = []
        """The codes that were typed at another machine, right or wrong, until the judge has heard of them."""

    def anew(self) -> None:
        """Each machine as it was at first."""
        comes, goes = json.loads((self.root / world.SECRETS).read_text(encoding="utf-8"))
        self.told = {comes: "a secret", goes: "a secret"}
        self.tried = []
        for name, machine in self.tailnet.machines.items():
            machine.becomes(backend="Running", online=True, serve={}, plays=[])
            Path(f"{machine.path}.calls").unlink(missing_ok=True)
            if name != HERE:
                machine.entry(world.door_of(self.doors, name), f"http://127.0.0.1:{self.codes.port if name == OLD else 9}")
        self.codes.anew()
        self.tailnet.passed.clear()

    def named(self, text: str) -> str:
        """The text without any code or secret in it."""
        for one, name in self.told.items():
            text = re.sub(spelled(one), f"‹{name}›", text)
        return text

    def plays(self, *parts: str) -> None:
        self.here.plays(*parts)

    @property
    def takes_time(self) -> bool:
        """Whether an answer of Tailscale or of another machine can need some of the walk's time."""
        return not TAKES_TIME.isdisjoint(self.here.is_now["plays"]) or not self.desk.is_now["online"]

    def environment(self, machine: str) -> str:
        """What the server of this machine has to know of it."""
        return json.dumps({"command": self.tailnet.machine(machine).command, "folder": str(self.tailnet.folder), "relay": self.tailnet.port,
                           "trusted": str(self.tailnet.trusted), "doors": [self.doors.start, self.doors.stop]})

    def ask(self, address: str, path: str = "/", body: dict[str, Any] | None = None) -> tuple[int, Any]:
        """What another machine of the tailnet is answered at `address`; 0 for
        a door that nobody opens."""
        to = urlsplit(address)
        try:
            reached = ui_world.dialer(self.tailnet.folder, self.tailnet.port)(str(to.hostname), int(to.port or 0), 0.1)
        except OSError:
            return 0, None
        reached.settimeout(WITHIN)
        there = http.client.HTTPConnection(to.netloc)
        there.sock = ssl.create_default_context(cafile=self.tailnet.trusted).wrap_socket(reached, server_hostname=to.hostname)
        try:
            there.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {
                "Host": to.netloc, "Origin": address, "Content-Type": "application/json", "Connection": "close"})
            answer = there.getresponse()
            said = answer.read()
            return answer.status, json.loads(said) if "json" in (answer.getheader("Content-Type") or "") else said
        finally:
            there.close()

    def shows(self, address: str) -> int:
        """The status of the page there, 0 when nobody opens."""
        return self.ask(address)[0]

    def link_to(self, machine: str, account: str, page: str) -> str:
        """A link to the page of `machine`, as this one is given it when a
        person presses its name; `page` is this one's own."""
        secret, address = json.loads((self.root / "w/my-vault" / world.PAIRED).read_text(encoding="utf-8"))[machine], world.address_of(self.doors, machine)
        _, said = self.ask(address, "/door/open", {"secret": secret, "account": account, "visitor": HERE, "page": page, "vault": "my-vault"})
        return f"{address}/#login={said['token']}"

    def types_the_code(self, machine: str, address: str, code: str, asks_first: bool = True) -> None:
        """A person types `code` at `machine`, to pair it with the one whose
        door is at `address`, or a program tries it there, which asks for no
        proof first."""
        self.told[secret := secrets.token_urlsafe(32)] = "a secret"
        at, said = self.now(), self._sends_the_code(machine, address, code, secret, asks_first)
        self.tried.append(Tried(code, machine, asks_first, said, hashlib.sha256(secret.encode()).hexdigest(), at))

    def _sends_the_code(self, machine: str, address: str, code: str, secret: str, asks_first: bool) -> str:
        """The reason why it pairs nobody, "" when it does. The code is sent
        also where the door's proof says that it is another one."""
        if not asks_first:
            return self._pairs(machine, address, code, secret)
        origin, nonce = _origin(address), secrets.token_hex(16)
        status, said = self.ask(address, "/door/pair", {"nonce": nonce})
        if status != 200 or "reason" in said:
            return str(said["reason"]) if status == 200 else "closed"
        is_its = secrets.compare_digest(said["proof"], door.code_proof(code, nonce, origin))
        why = self._pairs(machine, address, code, secret)
        return why if is_its or not why else "wrong"

    def _pairs(self, machine: str, address: str, code: str, secret: str) -> str:
        status, said = self.ask(address, "/door/pair", {"code": code, "name": machine, "secret": secret})
        return "" if said == {"paired": True} else "closed" if not said else str(said.get("reason", status))

    def closes(self) -> None:
        self.codes.closes()
        self.tailnet.closes()


def _origin(address: str) -> door.Origin:
    to = urlsplit(address)
    return door.Origin(str(to.hostname), str(to.hostname).partition(".")[2], int(to.port or 0))


def spelled(told: str) -> str:
    """A pattern for a code as a page can draw it, in parts or sign by sign;
    a secret is written in one way."""
    return r"(?:\s|<[^>]*>)*".join(told) if len(told) == door.CODE_LENGTH else re.escape(told)


class Codes:
    """The door of `old-pc`, played: it pairs whoever types its code, once,
    within ten minutes and five tries, and has no access there for whoever
    comes by a pairing. No code is there until a person shows one."""

    def __init__(self, net: Net):
        self.net, self.lock = net, threading.Lock()
        self.code: door.Code | None = None
        self.paired: dict[str, str] = {}
        """The hash of the secret of each machine that typed the code."""
        self.said: list[tuple[str, str]] = []
        """What this door said to each that asked to be paired, and the code
        that was good for it then: a reason, "proof" for the proof that comes
        first, or "" once it paired them."""

        class Asked(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass

            def do_POST(asked) -> None:  # noqa: N805
                body = json.loads(asked.rfile.read(int(asked.headers.get("Content-Length") or 0)))
                said = {"/door/pair": self.answers, "/door/open": self.opens}.get(asked.path, lambda body: None)(body)
                asked.send_response(200 if said else 502)
                asked.send_header("Content-Type", "application/json")
                asked.end_headers()
                asked.wfile.write(json.dumps(said or {}).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Asked)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, args=(0.05,), name="old-pc", daemon=True).start()

    def anew(self) -> None:
        self.code = None
        self.said = []
        self.paired.clear()

    def shows(self) -> str:
        """A person has the machine show a new code."""
        text = "".join(secrets.choice(door.CODE_SIGNS) for _ in range(door.CODE_LENGTH))
        self.code = door.Code(text, self.net.now())
        self.net.told[text] = "the code of another machine"
        return text

    def typed(self, how: str) -> str:
        """What a person types who reads the code there. A walk can't name it,
        as each world has another one."""
        text = self.code.text if self.code else door.CODE_SIGNS[:door.CODE_LENGTH]
        match how:
            case "the code":
                return text
            case "the code in small letters":
                return text.lower()
            case "the code in two parts":
                return f" {text[:4]}-{text[4:]}"
            case "another code":
                return text[1:] + text[0] if len(set(text)) > 1 else door.CODE_SIGNS[-door.CODE_LENGTH:]
        return how

    def opens(self, body: dict[str, Any]) -> dict[str, Any]:
        """Who is paired is told that their account has no access."""
        with self.lock:
            if "nonce" in body:
                known = next((hash for hash in self.paired.values() if hash.startswith(body["id"])), None)
                return {"proof": door.proof(known, body["nonce"], world.address_of(self.net.doors, OLD))} if known else {"reason": "unpaired"}
            return {"reason": "account" if door.hash_of(body["secret"]) in self.paired.values() else "unpaired"}

    def answers(self, body: dict[str, Any]) -> dict[str, Any]:
        said = self._answers(body)
        self.said.append((said.get("reason", "proof" if "proof" in said else ""), self.code.text if self.code else ""))
        return said

    def _answers(self, body: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            code = self.code
            if code is not None and not code.ended and code.left(self.net.now()) <= 0:
                code.ended = "late"
            if code is None or code.ended:
                return {"reason": code.ended if code else "none"}
            if "nonce" in body:
                code.proofs += 1
                if code.proofs >= door.CODE_TRIES:
                    code.ended = "tries"
                    return {"reason": code.ended}
                return {"proof": door.code_proof(code.text, body["nonce"], _origin(world.address_of(self.net.doors, OLD)))}
            if body["code"] != code.text:
                return {"reason": "wrong"}
            code.ended, code.by = "used", body["name"]
            self.paired[body["name"]] = door.hash_of(body["secret"])
            return {"paired": True}

    def closes(self) -> None:
        with suppress(OSError):
            self.server.shutdown()
            self.server.server_close()
