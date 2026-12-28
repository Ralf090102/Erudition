"""This machine's Tailscale: the only module that runs `tailscale`.

It asks who the machine is in its tailnet and what stands at one port of
`tailscale serve`, and adds or removes the entry that leads from that port to
the page's door on the same port (v22 D13, D14). It changes no port outside
`PORTS`, never resets and never uses `funnel`: other programs of the machine
have entries of their own there.

Everything it says to a person is in `Unavailable`. The words may quote what
Tailscale printed, so they are for the personal account.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from erudition import programs, summarise

PORTS = range(21700, 21800)
"""Where a door has its port, beside the pages' (`ui.PORTS`)."""
PLACES = {"darwin": ("/usr/local/bin", "/opt/homebrew/bin"),
          "win32": (os.path.join(os.environ.get("ProgramFiles") or r"C:\Program Files", "Tailscale"),)}.get(sys.platform, ("/usr/bin", "/usr/local/bin"))
"""Where its installers put it, for a server whose PATH is a desktop program's."""

Entry = Literal["none", "ours", "former", "another's"]
"""What stands at a port: nothing, the entry that leads to the door there, one
that did under a name the machine no longer has, or whatever else."""

_NOT_INSTALLED = "Tailscale isn't installed on this machine."
_NOT_RUNNING = "Tailscale isn't running on this machine. Start it and log in, then try again."
_UNREADABLE = "Tailscale's answer can't be read."
_NOBODYS = "This machine belongs to no person in Tailscale (it has a tag), so nobody can be let in as its owner."
_ADMINISTRATOR = "Tailscale lets only an administrator do this on this machine."
_AS_OPERATOR = " Run this in its terminal once, then try again: sudo tailscale set --operator=$USER" if sys.platform.startswith("linux") else ""
_NOT_ENABLED = "Serve isn't enabled in your tailnet. Enable it in Tailscale's admin console, then try again."
# platform: what `tailscale` 1.106 prints when a change needs root, when its daemon isn't there, and when a tailnet has Serve switched off.
_WANTS_ROOT = re.compile(r"access denied|permission denied|administrator|--operator|\bsudo\b|\broot\b", re.IGNORECASE)
_NO_DAEMON = re.compile(r"failed to connect to local tailscale|is tailscale running|tailscale is stopped|\blogged out\b", re.IGNORECASE)
_SERVE_IS_OFF = re.compile(r"serve is not enabled", re.IGNORECASE)


class Unavailable(Exception):
    """Tailscale can't be asked or refused; the text is a person's.
    `is_silent`: it gave no answer in time, so nobody knows what it did."""

    def __init__(self, why: str, is_silent: bool = False):
        super().__init__(why)
        self.is_silent = is_silent


@dataclass(frozen=True)
class Me:
    """This machine in its tailnet: its full name there, the login that owns
    it, whether HTTPS certificates are made for that name, and which other
    machines Tailscale says are `online`, by full name."""

    name: str
    tailnet: str
    owner: str
    has_certificate: bool
    online: Mapping[str, bool]


def installed() -> tuple[str, ...] | None:
    """The command, by its full path."""
    program = programs.find("tailscale") or programs.find("tailscale", os.pathsep.join(PLACES))
    return (program,) if program else None


class Tailscale:
    """`command` stands in for the installed one in a test; nothing in the
    environment or a file does."""

    def __init__(self, command: tuple[str, ...] | None = None, answers_in: float = 5, changes_in: float = 20):
        self._command, self.answers_in, self.changes_in = command, answers_in, changes_in

    def me(self, within: float | None = None) -> Me:
        """Raises `Unavailable` unless Tailscale runs here and is logged in as
        a person."""
        said = self._document(within, "status", "--json")
        if said.get("BackendState") != "Running":
            raise Unavailable(_NOT_RUNNING)
        try:
            own, tailnet = said["Self"], _host(said["MagicDNSSuffix"])
            name = _host(own["DNSName"])
            owner = "" if own.get("Tags") else said["User"][str(own["UserID"])]["LoginName"]
            peers = {_host(peer["DNSName"]): peer.get("Online") is True for peer in (said.get("Peer") or {}).values()}
            certified = {_host(domain) for domain in said.get("CertDomains") or ()}
        except (KeyError, TypeError, AttributeError):
            raise Unavailable(_UNREADABLE) from None
        if not name.endswith(f".{tailnet}") or not isinstance(owner, str):
            raise Unavailable(_UNREADABLE)
        if not owner:
            raise Unavailable(_NOBODYS)
        return Me(name, tailnet, owner, name in certified, peers)

    def entry(self, port: int, name: str, within: float | None = None) -> Entry:
        """What stands at `port` of this machine, whose full name is `name`."""
        try:
            return _entry(self._document(within, "serve", "status", "--json"), port, name)
        except (TypeError, AttributeError, ValueError):
            raise Unavailable(_UNREADABLE) from None

    def add(self, port: int) -> None:
        """Have `port` of this machine's name lead to the door. Whoever calls
        has seen that nobody else's entry stands there."""
        self._change(port, "serve", "--bg", f"--https={port}", target(port))

    def remove(self, port: int) -> None:
        """The opposite; whoever calls has seen that the entry is the door's."""
        self._change(port, "serve", f"--https={port}", "off")

    def _change(self, port: int, *words: str) -> None:
        if port not in PORTS:
            raise ValueError(f"{port} is no port of a door")
        self._run(self.changes_in, *words)

    def _document(self, within: float | None, *words: str) -> dict[str, Any]:
        try:
            said = json.loads(self._run(self.answers_in if within is None else within, *words))
        except (ValueError, RecursionError):
            raise Unavailable(_UNREADABLE) from None
        if not isinstance(said, dict):
            raise Unavailable(_UNREADABLE)
        return said

    def _run(self, within: float, *words: str) -> str:
        command = self._command or installed()
        if command is None:
            raise Unavailable(_NOT_INSTALLED)
        try:
            done = summarise.run([*command, *words], "", within, None, dict(os.environ))
        except FileNotFoundError:
            raise Unavailable(_NOT_INSTALLED) from None
        except subprocess.TimeoutExpired:
            seconds = f"{within:g} second{'' if within == 1 else 's'}"
            raise Unavailable(f"Tailscale didn't answer in {seconds}.", is_silent=True) from None
        except OSError as exc:
            raise Unavailable(f"Tailscale can't be started ({exc.strerror or type(exc).__name__}).") from None
        if done.returncode == 0:
            return str(done.stdout)
        said = f"{done.stderr}\n{done.stdout}".strip()
        for sign, why in ((_NO_DAEMON, _NOT_RUNNING), (_SERVE_IS_OFF, _NOT_ENABLED), (_WANTS_ROOT, _ADMINISTRATOR + _AS_OPERATOR)):
            if sign.search(said):
                raise Unavailable(why)
        raise Unavailable(f"Tailscale refused: {(said.splitlines() or [f'exit {done.returncode}'])[0][:200]}")


def target(port: int) -> str:
    """Where the entry at `port` leads: to the door."""
    return f"http://127.0.0.1:{port}"


def _host(name: str) -> str:
    return name.lower().rstrip(".")


# platform: `tailscale serve status --json` is its ServeConfig: `TCP` by port, `Web` and `AllowFunnel` by "name:port", and the same again below
# platform: `Foreground` (a `serve` that still runs in some terminal, which goes before the others) and `Services`. An entry keeps the name that
# platform: the machine had when it was made, and answers under that name alone.
def _entry(config: Mapping[str, Any], port: int, name: str) -> Entry:
    """An entry is the door's when all that is said of its port says so: one
    program in between, one more path or another protocol makes it another's."""
    handlers: list[object] = []
    webs: dict[str, object] = {}
    is_public = False
    for part in _parts(config):
        handlers += [held for at, held in (part.get("TCP") or {}).items() if int(at) == port]
        for at, held in (part.get("Web") or {}).items():
            host, _, of = at.rpartition(":")
            if int(of) == port:
                if _host(host) in webs:
                    return "another's"
                webs[_host(host)] = held
        is_public = is_public or any(allowed and at.endswith(f":{port}") for at, allowed in (part.get("AllowFunnel") or {}).items())
    ours = {"Handlers": {"/": {"Proxy": target(port)}}}
    if is_public or any(held != ours for held in webs.values()) or any(held != {"HTTPS": True} for held in handlers) or len(handlers) > 1:
        return "another's"
    if not handlers:
        return "none"
    return "ours" if name in webs else "former" if webs else "another's"


def _parts(config: Mapping[str, Any]) -> Iterator[Mapping[str, Any]]:
    yield config
    below: Iterable[Mapping[str, Any]] = [*(config.get("Foreground") or {}).values(), *(config.get("Services") or {}).values()]
    for part in below:
        yield from _parts(part)
