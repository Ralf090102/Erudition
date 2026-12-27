"""The other machines of a walk, and the made-up tailnet between them and the
machine that is walked (`ui_world.Tailnet`). The tailnet lives in the walk's own
process, beside every world that is set anew; the server gets the way into it
from its environment (`walked.py`), and finds no other Tailscale.

`desk-pc` is paired with the machine that is walked, in both directions, and
nothing runs there. `old-pc` runs a page that can be paired by a code (`Codes`).
`attic` says nothing of a page."""

from __future__ import annotations

import http.client
import json
import secrets
import ssl
import threading
from collections.abc import Callable
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from walks import world
from walks.world import DESK, HERE, OLD, name_of, ui_world

from erudition import door  # noqa: E402

PLAYS = ("slow", "mute", "silent", "after", "denied", "no daemon")
"""How Tailscale can be: slow with each answer; without one to any question, to
a change, or to one that it made; and it can refuse a change, or not run."""
WITHIN = 10.0
"""Real seconds that the walk waits for an answer of its own server."""


class Net:
    """The tailnet of one ground. `now` is the walk's date in seconds."""

    def __init__(self, root: Path, now: Callable[[], float]):
        self.root, self.now = root, now
        self.doors = world.doors_of(root)
        self.tailnet = ui_world.Tailnet(root / "net")
        self.here, self.desk, self.old = (self.tailnet.machine(name) for name in (HERE, DESK, OLD))
        self.codes = Codes(self)

    def anew(self) -> None:
        """Each machine as it was at first."""
        for name, machine in self.tailnet.machines.items():
            machine.becomes(backend="Running", online=True, serve={}, plays=[])
            Path(f"{machine.path}.calls").unlink(missing_ok=True)
            if name != HERE:
                machine.entry(world.door_of(self.doors, name), f"http://127.0.0.1:{self.codes.port if name == OLD else 9}")
        self.codes.anew()
        self.tailnet.passed.clear()

    def plays(self, *parts: str) -> None:
        self.here.plays(*parts)

    @property
    def takes_time(self) -> bool:
        """Whether an answer of Tailscale or of another machine can need some of the walk's time."""
        return not {"slow", "mute", "silent", "after"}.isdisjoint(self.here.is_now["plays"]) or not self.desk.is_now["online"]

    @property
    def environment(self) -> str:
        """What the server of the machine that is walked has to know of it."""
        return json.dumps({"command": self.here.command, "folder": str(self.tailnet.folder), "relay": self.tailnet.port,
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

    def types_the_code(self, machine: str, address: str, code: str) -> str:
        """A person types `code` at `machine`, to pair it with the one whose
        door is at `address`. The reason why it isn't, "" once it is."""
        origin, nonce = _origin(address), secrets.token_hex(16)
        status, said = self.ask(address, "/door/pair", {"nonce": nonce})
        if status != 200 or "reason" in said:
            return str(said["reason"]) if status == 200 else "closed"
        if not secrets.compare_digest(said["proof"], door.code_proof(code, nonce, origin)):
            return "wrong"
        status, said = self.ask(address, "/door/pair", {"code": code, "name": machine, "secret": secrets.token_urlsafe(32)})
        return "" if said == {"paired": True} else str(said.get("reason", status))

    def closes(self) -> None:
        self.codes.closes()
        self.tailnet.closes()


def _origin(address: str) -> door.Origin:
    to = urlsplit(address)
    return door.Origin(str(to.hostname), str(to.hostname).partition(".")[2], int(to.port or 0))


class Codes:
    """The door of `old-pc`, played: it pairs whoever types its code, once,
    within ten minutes and five tries, and opens no page. No code is there
    until a person shows one."""

    def __init__(self, net: Net):
        self.net, self.lock = net, threading.Lock()
        self.code: door.Code | None = None
        self.paired: dict[str, str] = {}
        """The hash of the secret of each machine that typed the code."""

        class Asked(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass

            def do_POST(asked) -> None:  # noqa: N805
                body = json.loads(asked.rfile.read(int(asked.headers.get("Content-Length") or 0)))
                said = self.answers(body) if asked.path == "/door/pair" else None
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
        self.paired.clear()

    def shows(self) -> str:
        """A person has the machine show a new code."""
        text = "".join(secrets.choice(door.CODE_SIGNS) for _ in range(door.CODE_LENGTH))
        self.code = door.Code(text, self.net.now())
        return text

    def answers(self, body: dict[str, Any]) -> dict[str, Any]:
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


__all__ = ["DESK", "HERE", "OLD", "PLAYS", "Codes", "Net", "name_of"]
