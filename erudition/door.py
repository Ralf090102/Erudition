"""The page's door for the owner's other machines, but for the HTTP: the switch,
the pairings and the codes of the **host**, whose page is opened, and how the
**visitor**, where the person sits, asks it (v22 D7 to D14, D20).

The page's server has a second listener, the door, that Tailscale's `serve`
leads to. `ui.py` listens there, says which questions it answers and keeps the
logins; what it needs to know for that is here. `tailscale.py` is asked for
everything Tailscale does.

`.erudition/ui-machines.json` is the host's file: the switch, the door's port,
and the other machines that are paired, each by the hash of its secret.
`.erudition/ui-paired.json` is the visitor's: the secrets themselves.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import socket
import ssl
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

from erudition import access, dailynote, tailscale
from erudition.dailynote import WORKDIR, read_text
from erudition.manifest import host_key
from erudition.tailscale import Me, Tailscale, Unavailable

RELEASED = True
"""Whether the switch can be turned on at all. False shuts every way in,
whatever the files say: what a release needs that has to close them at once."""

SWITCH = "ui-machines.json"
PAIRED = "ui-paired.json"
ADDRESS = "ui-address.json"
"""The port that the vault's page keeps, and the vault that it is the page of."""
ID_DIGITS = 16
"""How much of its key's hash a login or a pairing is named by."""
UNUSED_DAYS = 30
NAME_CHARS = 64
CODE_SIGNS, CODE_LENGTH = "ABCDEFGHJKMNPQRSTUVWXYZ23456789", 8
CODE_SECONDS, CODE_TRIES = 600, 5
_NONCE, _SECRET = re.compile(r"[0-9a-f]{32}"), re.compile(r"[A-Za-z0-9_-]{43}")
_PAGE = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/")

BROKEN = "The file that holds the switch and the paired machines can't be read, so this machine's page is closed to other machines. Turn it on again and pair them anew."
NOT_RELEASED = "This version can't open its page to your other machines."
NO_CERTIFICATE = ("Your tailnet has no HTTPS names, which the page needs. In Tailscale's admin console, under DNS, turn on MagicDNS and "
                  "HTTPS Certificates, then try again.")
NONE_FREE = f"None of the ports {tailscale.PORTS[0]} to {tailscale.PORTS[-1]} is free on this machine, so its page stays closed to other machines."
ENTRY_STAYS = ("This machine's page is closed to other machines. Tailscale didn't take back its entry for it ({why}): the entry is still there, "
               "leads nowhere now, and is removed at the next start.")
UNSAVED = "This machine's page is closed to other machines, but that can't be saved ({why}). It is tried again every minute."
NOT_THERE = "Tailscale took the entry for the page, but it isn't there. Try again."
BETWEEN = ("Tailscale's entry for this machine's page leads somewhere else, or somewhere else too, so the page is opened to no other machine. "
           "`tailscale serve status` shows it.")
OFF = "This machine's page isn't open to your other machines. Turn that on first."
TURNED_OFF = "It was turned off again meanwhile."
HELD = "Another program holds the file with the switch, so this machine's page is closed to other machines. Try again."


def hash_of(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def proof(hash: str, word: str, origin: str) -> str:
    """What only a holder of the key, or of its `hash`, can say to `word` at `origin`."""
    return hmac.new(bytes.fromhex(hash), f"{word} {origin}".encode(), hashlib.sha256).hexdigest()


def code_proof(code: str, nonce: str, origin: Origin) -> str:
    """What only a holder of the code can say to `nonce` at `origin`. Eight
    signs could be tried out against a plain proof, so each try is made slow."""
    stretched = hashlib.scrypt(code.encode(), salt=f"{nonce} {origin}".encode(), n=2**15, r=8, p=1, maxmem=2**26, dklen=32)
    return proof(stretched.hex(), nonce, str(origin))


def same(given: str | None, secret: str) -> bool:
    return hmac.compare_digest((given or "").encode(errors="replace"), secret.encode())


def write_private(path: Path, text: str) -> None:
    """Replace `path` with a file that only this OS user can read, from its first byte."""
    temp = path.with_name(f".{path.stem}-{os.getpid()}.tmp")
    temp.unlink(missing_ok=True)
    try:
        with os.fdopen(os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as f:
            f.write(text)
        dailynote._retrying(lambda: os.replace(temp, path), temp)
    finally:
        temp.unlink(missing_ok=True)


def is_a_name(value: object) -> bool:
    """What is said of a machine or a folder by another machine: one line that can be shown."""
    return isinstance(value, str) and 0 < len(value) <= NAME_CHARS and value.isprintable() and value.strip() == value


_ORIGIN = re.compile(r"https://((?:[a-z0-9-]{1,63})\.((?:[a-z0-9-]{1,63})\.ts\.net)):([0-9]{5})")


@dataclass(frozen=True)
class Origin:
    """The address of a door: `https://<name>:<port>`, of a machine that a
    tailnet names, at a port that a door can have."""

    name: str
    tailnet: str
    port: int

    @classmethod
    def of(cls, text: object) -> Origin | None:
        """None for any text that isn't exactly one."""
        found = _ORIGIN.fullmatch(text) if isinstance(text, str) else None
        return cls(found[1], found[2], int(found[3])) if found and int(found[3]) in tailscale.PORTS else None

    @property
    def netloc(self) -> str:
        return f"{self.name}:{self.port}"

    def __str__(self) -> str:
        return f"https://{self.netloc}"


@dataclass(frozen=True)
class Pairing:
    """A machine that may open this one's page. Its secret is 256 random bits
    that it alone holds: the `hash` proves this machine to it and opens nothing."""

    name: str
    hash: str
    paired: dt.date
    used: dt.date

    @property
    def id(self) -> str:
        return self.hash[:ID_DIGITS]

    def lives(self, today: dt.date) -> bool:
        """One whose last use lies ahead by more than midnight explains is from
        before the clock was set back."""
        return -1 <= (today - self.used).days < UNUSED_DAYS


@dataclass(frozen=True)
class Visit:
    """What the visitor said when it opened the page: by which `pairing` it
    came, its name, its own page's address and its vault's folder."""

    pairing: str
    visitor: str
    page: str
    vault: str


@dataclass
class Code:
    """What a person types at the other machine, once. `made` is the wall
    clock's: a code from before the clock was set back is over."""

    text: str
    made: float
    proofs: int = 0
    tries: int = 0
    ended: str = ""
    by: str | None = None

    def left(self, now: float) -> float:
        return CODE_SECONDS - (now - self.made) if not self.ended and now >= self.made else 0


@dataclass(frozen=True)
class Switch:
    """What the host's file says: whether the door is open to other machines,
    at which `port` and under which `name` of this machine; each port that an
    entry of ours in Tailscale leads from, or may; and the `pairings`. With a
    `problem`, a sentence, the file couldn't be read, and it is off."""

    on: bool = False
    port: int | None = None
    name: str = ""
    entries: tuple[int, ...] = ()
    pairings: tuple[Pairing, ...] = ()
    problem: str | None = None

    @property
    def origin(self) -> Origin | None:
        """The door's address; None while it is off."""
        return Origin.of(f"https://{self.name}:{self.port}") if self.on else None

    def with_pairing(self, pairing: Pairing) -> Switch:
        """A machine that is paired anew is there once."""
        return replace(self, pairings=(*(one for one in self.pairings if one.name != pairing.name), pairing))

    def text(self) -> str:
        pairings = [{"name": one.name, "hash": one.hash, "paired": one.paired.isoformat(), "used": one.used.isoformat()} for one in self.pairings]
        return json.dumps({"on": self.on, "port": self.port, "name": self.name, "entries": self.entries, "pairings": pairings}, indent=1) + "\n"

    @classmethod
    def read(cls, text: str) -> Switch:
        """Raises ValueError, KeyError, TypeError or RecursionError for a text
        that isn't whole."""
        said = json.loads(text)
        on, port, name, entries, pairings = (said[key] for key in ("on", "port", "name", "entries", "pairings"))
        if type(on) is not bool or not isinstance(name, str) or not (port is None or _is_a_port(port)):
            raise ValueError("not a switch")
        if not isinstance(entries, list) or not all(map(_is_a_port, entries)) or not isinstance(pairings, list):
            raise ValueError("not a switch")
        found = cls(on, port, name, tuple(entries), tuple(map(_pairing, pairings)))
        if on and found.origin is None:
            raise ValueError("on without an address")
        return found


def _is_a_port(value: object) -> bool:
    return type(value) is int and value in tailscale.PORTS


def _pairing(said: dict[str, Any]) -> Pairing:
    if not is_a_name(said["name"]) or not re.fullmatch(r"[0-9a-f]{64}", said["hash"]):
        raise ValueError("not a pairing")
    return Pairing(said["name"], said["hash"], dt.date.fromisoformat(said["paired"]), dt.date.fromisoformat(said["used"]))


class Held(OSError):
    """Another program holds the switch's file: nobody can tell what it says."""


class Book:
    """The host's file. It counts as it is on the disk now: a server that
    another program took it from under is closed, never open by what it still
    remembers."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._kept: tuple[tuple[int, ...], Switch] | None = None
        self._is_ours = True

    def now(self) -> Switch:
        try:
            return self.known()
        except Held:
            return Switch(problem=HELD)

    def known(self) -> Switch:
        """As `now`, for who changes something by it: raises `Held` in place
        of a switch that is off."""
        with self._lock:
            try:
                return self._read()
            except OSError:
                raise Held from None

    def change(self, how: Callable[[Switch], Switch]) -> Switch:
        """What `how` makes of the switch, written. Raises OSError when the
        file is held or can't be written, and whatever `how` raises: then
        nothing is changed."""
        with self._lock:
            if not self._is_ours:
                raise OSError("this server is stopping")
            before = self._read()
            after = replace(how(before), problem=None)
            if after != before:
                dailynote.ensure_workdir(self.path.parent)
                write_private(self.path, after.text())
                self._kept = None
            return after

    def forget(self) -> None:
        """Remove a file that can't be written: what it says must not open the
        door at the next start."""
        with self._lock:
            if self._is_ours:
                self.path.unlink(missing_ok=True)

    def hand_over(self) -> None:
        """The next server may already run with the file: nothing more is written."""
        with self._lock:
            self._is_ours = False

    def _read(self) -> Switch:
        """The caller holds the lock."""
        try:
            at = self.path.stat()
        except FileNotFoundError:
            return Switch()
        stamp = at.st_mtime_ns, at.st_size, at.st_ino, at.st_ctime_ns
        if self._kept is None or self._kept[0] != stamp:
            self._kept = stamp, self._parsed()
        return self._kept[1]

    def _parsed(self) -> Switch:
        try:
            return Switch.read(read_text(self.path))
        except FileNotFoundError:
            return Switch()
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return Switch(problem=BROKEN)


def in_turn(vault: Path, kept: int | None, ports: Sequence[int], leaving: Callable[[], bool] = lambda: False) -> Iterator[int]:
    """The ports to try, in order: the kept one, or the one the vault's path
    gives; that one again while the server that has it is `leaving`; and the
    rest, round the range."""
    named = hashlib.sha256(os.path.realpath(vault).encode(errors="surrogatepass")).digest()
    first = kept or ports[int.from_bytes(named) % len(ports)]
    yield first
    may_be_free_soon = leaving()
    while may_be_free_soon:
        may_be_free_soon = leaving()
        time.sleep(0.05)
        yield first
    at = ports.index(first)
    yield from (*ports[at + 1:], *ports[:at])


def is_anothers(said: Mapping[str, Any], vault: Path) -> bool:
    """Whether a file of the page names another vault that is still there, so
    that `vault` is a copy of that one. The other has a page, whose file names
    it too: anything else stands where `vault` itself was before it was
    moved, and so does what can't be looked into. A path of a system that
    isn't this one (Windows and WSL) says nothing here."""
    named = said.get("vault")
    if not isinstance(named, str) or not Path(named).is_absolute() or access.same_folder(Path(named), vault):
        return False
    address = Path(named) / WORKDIR / ADDRESS
    if not os.path.exists(address):
        return False
    try:
        itself = dailynote.json_to_change(address).get("vault")
    except dailynote.Held:
        return True
    except OSError:
        return False
    return isinstance(itself, str) and access.same_folder(Path(itself), Path(named))


def is_a_copy(vault: Path) -> bool:
    """Whether the page's files here are those of the vault that this one was
    copied from: no server has run for this one yet. Its own file is waited
    for, since the first start writes this vault's name into it."""
    try:
        said = dailynote.json_to_change(vault / WORKDIR / ADDRESS)
    except dailynote.Held:
        return False
    return is_anothers(said, vault)


def address_of(vault: Path) -> str | None:
    """Where the vault's page on this machine is open to its owner's others,
    None while it isn't."""
    origin = Book(vault / WORKDIR / SWITCH).now().origin if RELEASED else None
    return str(origin) if origin and not is_a_copy(vault) else None


class Cannot(Exception):
    """What a person asked of the door can't be done; the text says why, to
    the personal account."""


class Entrance(Protocol):
    """The door's listener. `port` is None while it is closed."""

    @property
    def port(self) -> int | None: ...

    def open(self, port: int) -> None:
        """Listen at `port` and nowhere else. Raises OSError when another
        program holds it."""

    def close(self) -> None: ...


class Headers(Protocol):
    """A request's, each as often as it is there."""

    def get_all(self, name: str) -> list[Any] | None: ...


@dataclass(frozen=True)
class Limits:
    """Seconds. `look`: how often at most Tailscale is asked who this machine
    is and whether the door's entry stands."""

    look: float = 60


class Host:
    """This machine, whose page others may open. `cannot_tell` says why they
    wouldn't hear of its address, if so; `tell` has them hear of it, or that
    there is none any more, and may raise OSError.

    The listener, the file and Tailscale's entry are changed by one thread at
    a time, but for `turn_off`, which closes the door before it waits for its
    turn. Nobody gets in by an open listener alone: the file has to say that
    the switch is on, and at that port."""

    def __init__(self, vault: Path, asked: Tailscale, entrance: Entrance, cannot_tell: Callable[[], str | None], tell: Callable[[], None],
                 limits: Limits | None = None, clock: Callable[[], float] = time.time, pages: Sequence[int] = range(21600, 21700)):
        """`pages`: the ports at which a visitor's own page can be."""
        self.name, self.pages = host_key(), pages
        self.vault, self.tailscale, self.entrance, self.cannot_tell, self.tell = vault, asked, entrance, cannot_tell, tell
        self.limits, self.clock = limits or Limits(), clock
        self.book = Book(vault / WORKDIR / SWITCH)
        self.trouble: str | None = None
        self.is_settled = False
        """Whether the last look found everything as the switch says."""
        self._changing, self._telling, self._starting, self._opening = threading.Lock(), threading.Lock(), threading.Lock(), threading.Lock()
        self._looking, self._looked_at = threading.Lock(), float("-inf")
        self._me: Me | None = None
        self._code: Code | None = None
        self._coding = threading.Lock()
        self._uses: dict[str, dt.date] = {}
        self._times_off = 0
        self._off_is_unsaved = self._is_told = False
        self._keeper: threading.Thread | None = None
        self._due, self._stopping = threading.Event(), threading.Event()

    @property
    def is_on(self) -> bool:
        return self._is_on(self.book.now())

    def _is_on(self, switch: Switch) -> bool:
        return RELEASED and not self._off_is_unsaved and switch.on

    def begin(self, leaving: Callable[[], bool] = lambda: False) -> None:
        """At a server's start: open the door again when the file says on, at
        its port, for which it waits while the server before this one is
        `leaving`. Tailscale is asked beside the start, never before it."""
        switch = self.book.now()
        if not RELEASED or switch == Switch():
            return
        for port in in_turn(self.vault, switch.port, tailscale.PORTS, leaving) if switch.on else ():
            if self._listens(port):
                break
        self._keep()

    def finish(self) -> None:
        """The server ends, and the next one opens the door."""
        with self._opening:
            self._stopping.set()
            self.entrance.close()
        self._due.set()
        self.book.hand_over()

    def turn_on(self) -> None:
        """Raises `Cannot`, and leaves nothing half on."""
        if not RELEASED:
            raise Cannot(NOT_RELEASED)
        began = self._times_off
        with self._changing:
            if why := self.cannot_tell():
                raise Cannot(why)
            was_on = True
            try:
                was_on = self._is_on(self.book.known())
                port, me = self._lead()

                def on(switch: Switch) -> Switch:
                    if self._times_off != began:
                        raise Cannot(TURNED_OFF)
                    return replace(switch, on=True, port=port, name=me.name)

                self.book.change(on)
                self._off_is_unsaved = False
                self._tell()
                self._sweep()
                self.trouble, self.is_settled = None, True
            except (Unavailable, OSError, Cannot) as exc:
                self.is_settled = False
                if not was_on:
                    self._undo(isinstance(exc, Unavailable) and exc.is_silent)
                raise Cannot(_words(exc)) from None
            finally:
                self._keep()

    def _undo(self, is_silent: bool) -> None:
        """What a try that failed has made so far, and has told. An entry that
        Tailscale is `is_silent` about is the keeper's to look for."""
        self.entrance.close()
        with contextlib.suppress(OSError, Unavailable):
            self.book.change(lambda switch: replace(switch, on=False))
            with contextlib.suppress(OSError):
                self._tell()
            if not is_silent:
                self._sweep()

    def turn_off(self) -> str | None:
        """Closed at once, whatever else is going on; a sentence when more is
        left to do than that."""
        self._times_off += 1
        self.entrance.close()
        with self._coding:
            self._code = None
        said = self._save_off()
        with contextlib.suppress(OSError):
            self._tell()
        with self._changing:
            if self.is_on:
                return said
            self.entrance.close()
            try:
                self._sweep()
            except Unavailable as exc:
                said = said or ENTRY_STAYS.format(why=_words(exc))
            except OSError as exc:
                said = said or (HELD if isinstance(exc, Held) else UNSAVED.format(why=_words(exc)))
            self.trouble, self.is_settled = said, said is None and self._is_told
            self._keep()
        return said

    def _save_off(self) -> str | None:
        """A file that can't be replaced is removed. When it can't be either,
        this server stays closed and says so."""
        try:
            self.book.change(lambda switch: replace(switch, on=False))
        except OSError as exc:
            try:
                self.book.forget()
            except OSError:
                self._off_is_unsaved = True
                return UNSAVED.format(why=_words(exc))
        self._off_is_unsaved = False
        return None

    def _tell(self) -> None:
        """One at a time, so that what is told last is what is so."""
        with self._telling:
            self._is_told = False
            self.tell()
            self._is_told = True

    def _keep(self) -> None:
        """Have a thread look every now and then, as long as there is something
        to keep, and at once when something is left to do."""
        with self._starting:
            if not self.is_settled:
                self._due.set()
            if self._keeper is None and not self._stopping.is_set():
                self._keeper = threading.Thread(target=self._run, name="door", daemon=True)
                self._keeper.start()

    def _run(self) -> None:
        while True:
            self._due.wait(self.limits.look)
            self._due.clear()
            self.settle()
            with self._starting:
                if self._stopping.is_set() or self.is_settled and self._is_off():
                    self._keeper = None
                    return

    def _is_off(self) -> bool:
        switch = self.book.now()
        return not self._is_on(switch) and switch.problem != HELD

    def settle(self) -> None:
        """Bring the listener, Tailscale's entries and what the other machines
        hear to what the switch says; `trouble` says what stands against it.
        Tailscale may come up after the server, another program may have taken
        the port or its entry, and the machine may have a new name."""
        with self._changing:
            if self._stopping.is_set():
                return
            self.is_settled = False
            try:
                if self._off_is_unsaved:
                    if said := self._save_off():
                        self.trouble = said
                        return
                    self._tell()
                was = self.book.known()
                if self._is_on(was):
                    port, me = self._lead()
                    self.book.change(lambda switch: replace(switch, port=port, name=me.name) if switch.on else switch)
                if not self._is_told or self.book.known().origin != was.origin:
                    self._tell()
                self._sweep()
                self.trouble, self.is_settled = None, True
            except (Unavailable, OSError) as exc:
                self.trouble = _words(exc)

    def lets_in(self, port: int, posts: bool, headers: Headers) -> Origin | None:
        """The door's address, when a request that came in at `port` is from
        the owner, through Tailscale and at that address; else None. Only the
        port says that it came from another machine: every header is what the
        caller wrote, but for those that Tailscale takes out."""
        if not self.is_on or self.book.now().port != port:
            return None
        for me in self._who():
            origin = Origin.of(f"https://{me.name}:{port}")
            if origin and _is_right(origin, me.owner, posts, headers):
                return origin
        return None

    def _who(self) -> Iterator[Me]:
        """This machine as it was last known, and then as it is, asked at most
        once in `look` seconds. A request that comes while the first look is
        under way waits for it."""
        known = self._me
        if known is not None:
            yield known
        with self._looking:
            if self._me is known and time.monotonic() - self._looked_at >= self.limits.look:
                with contextlib.suppress(Unavailable):
                    self._ask_who()
            found = self._me
        if found is not None and found is not known:
            yield found

    def _ask_who(self) -> Me:
        """The caller holds `_looking`."""
        self._looked_at = time.monotonic()
        self._me = self.tailscale.me()
        return self._me

    def _today(self) -> dt.date:
        """The day it is here, where the person reads it. After a flight west
        a pairing can have been used tomorrow, which `Pairing.lives` allows."""
        return dt.datetime.fromtimestamp(self.clock()).date()

    def pairings(self) -> list[Pairing]:
        """The machines that are paired and used, also while it is off."""
        return self._living(self.book.now())

    def _living(self, switch: Switch) -> list[Pairing]:
        today = self._today()
        return [one for one in switch.pairings if one.lives(today)]

    def state(self) -> dict[str, Any]:
        """For the person at this machine: the switch as the file has it,
        what stands against it, and who is paired."""
        switch = self.book.now()
        origin = switch.origin if self._is_on(switch) else None
        paired = [{"id": one.id, "name": one.name, "since": one.paired.isoformat(), "used": one.used.isoformat(),
                   "ends": (one.used + dt.timedelta(days=UNUSED_DAYS)).isoformat()} for one in self._living(switch)]
        return {"on": origin is not None, "address": str(origin) if origin else None, "trouble": switch.problem or self.trouble, "code": self.code, "paired": paired}

    def lives(self, id: str) -> bool:
        """Whether a login that came by this pairing may go on."""
        return self.is_on and any(one.id == id for one in self.pairings())

    def remove(self, id: str) -> None:
        self.book.change(lambda switch: replace(switch, pairings=tuple(one for one in switch.pairings if one.id != id)))

    def used(self, id: str) -> None:
        """Written once a day; a day that can't be written isn't tried again,
        and the next one is."""
        today = self._today()
        if self._uses.get(id) == today or any(one.id == id and one.used == today for one in self.book.now().pairings):
            return
        self._uses[id] = today
        with contextlib.suppress(OSError):
            self.book.change(lambda switch: replace(switch, pairings=tuple(replace(one, used=today) if one.id == id else one for one in switch.pairings)))

    def new_code(self) -> str:
        """For one machine, once, in place of the code before. Raises `Cannot`."""
        if not self.is_on:
            raise Cannot(OFF)
        code = Code("".join(secrets.choice(CODE_SIGNS) for _ in range(CODE_LENGTH)), self.clock())
        with self._coding:
            self._code = code
        return code.text

    @property
    def code(self) -> dict[str, Any] | None:
        """What became of the last code, never its text: `open`, `used` `by`
        a machine, `late` or ended by `tries`; how many seconds it has `left`."""
        with self._coding:
            code = self._code
            if code is None:
                return None
            over = self._over(code)
            return {"state": over or "open", "by": code.by, "left": 0 if over else code.left(self.clock())}

    def _over(self, code: Code) -> str:
        """Why a code is good no longer, "" for one that is. The caller holds `_coding`."""
        if not code.ended and code.left(self.clock()) <= 0:
            code.ended = "late"
        return code.ended

    def _is_led_here(self) -> bool:
        """Whether Tailscale's entry at the door's port is ours and nothing
        else is there. A program that was put between the two would see
        whatever is said from now on."""
        switch = self.book.now()
        try:
            is_ours = switch.port is not None and self.tailscale.entry(switch.port, self._me.name if self._me else switch.name) == "ours"
        except Unavailable as exc:
            self.trouble = str(exc)
            return False
        if not is_ours:
            self.trouble = BETWEEN
        return is_ours

    def asked_to_pair(self, body: Mapping[str, Any], origin: Origin) -> dict[str, Any]:
        """What another machine asks: first for the proof that this is the
        machine whose code its person typed, over a `nonce` and the address
        `origin` it came to; then, with the code, to be paired by a `secret`
        of its own. A refusal is a `reason`."""
        if not self._is_led_here():
            return {"reason": "between"}
        if "nonce" in body:
            return self._prove_the_code(body["nonce"], origin)
        name, secret = body.get("name"), body.get("secret")
        if not is_a_name(name) or not _is(_SECRET, secret) or name == self.name:
            return {"reason": "other"}
        with self._coding:
            code = self._code
            if code is None or self._over(code):
                return {"reason": code.ended if code else "none"}
            given = body.get("code")
            if not isinstance(given, str) or not same(given, code.text):
                code.tries += 1
                code.ended = "tries" if code.tries >= CODE_TRIES else ""
                return {"reason": "wrong"}
            today = self._today()
            self.book.change(lambda switch: switch.with_pairing(Pairing(str(name), hash_of(str(secret)), today, today)))
            code.ended, code.by = "used", str(name)
        return {"paired": True}

    def _prove_the_code(self, nonce: object, origin: Origin) -> dict[str, Any]:
        """The fifth that is asked for ends the code instead."""
        if not _is(_NONCE, nonce):
            return {"reason": "other"}
        with self._coding:
            code = self._code
            if code is None or self._over(code):
                return {"reason": code.ended if code else "none"}
            code.proofs += 1
            if code.proofs >= CODE_TRIES:
                code.ended = "tries"
                return {"reason": code.ended}
        return {"proof": code_proof(code.text, str(nonce), origin)}

    def asked_to_open(self, body: Mapping[str, Any], origin: Origin, token: Callable[[str, Visit], str | None]) -> dict[str, Any]:
        """What a paired machine asks: first, by its pairing's `id`, for the
        proof that this is the machine it was paired with; then, with its
        secret, for a login of one of its accounts. `token` makes one, or None
        for an account that has no access here."""
        if not self._is_led_here():
            return {"reason": "between"}
        if "nonce" in body:
            if not _is(_NONCE, body["nonce"]):
                return {"reason": "other"}
            known = next((one for one in self.pairings() if one.id == body.get("id")), None)
            return {"proof": proof(known.hash, body["nonce"], str(origin))} if known else {"reason": "unpaired"}
        secret = body.get("secret")
        hash = hash_of(secret) if isinstance(secret, str) else ""
        known = next((one for one in self.pairings() if same(one.hash, hash)), None)
        if known is None:
            return {"reason": "unpaired"}
        account, visitor, page, vault = (body.get(name) for name in ("account", "visitor", "page", "vault"))
        if not isinstance(account, str) or not is_a_name(visitor) or not self._is_a_page(page) or not _is_a_folder(vault):
            return {"reason": "other"}
        given = token(account, Visit(known.id, str(visitor), str(page), str(vault)))
        if given is None:
            return {"reason": "account"}
        self.used(known.id)
        return {"token": given}

    def _is_a_page(self, value: object) -> bool:
        found = _PAGE.fullmatch(value) if isinstance(value, str) else None
        return found is not None and int(found[1]) in self.pages

    def _listens(self, port: int) -> bool:
        """Raises OSError once the server ends: nothing opens after that."""
        with self._opening:
            if self._stopping.is_set():
                raise OSError("this server is stopping")
            if self.entrance.port == port:
                return True
            try:
                self.entrance.open(port)
            except OSError:
                return False
            return True

    def _lead(self) -> tuple[int, Me]:
        """Have an entry of ours lead to the listener, at the port it has or
        at the next where no other program and nobody else's entry stands. One
        that would be ours but isn't in the file is of another vault's door."""
        with self._looking:
            me = self._ask_who()
        if not me.has_certificate or Origin.of(f"https://{me.name}:{tailscale.PORTS[0]}") is None:
            raise Unavailable(NO_CERTIFICATE)
        for port in in_turn(self.vault, self.entrance.port or self.book.known().port, tailscale.PORTS):
            if not self._listens(port):
                continue
            stands, is_known = self.tailscale.entry(port, me.name), port in self.book.known().entries
            if stands == "another's" or stands != "none" and not is_known:
                continue
            if stands != "ours":
                self._record(port, True)
                self.tailscale.add(port)
                if self.tailscale.entry(port, me.name) != "ours":
                    raise Unavailable(NOT_THERE)
            return port, me
        self.entrance.close()
        raise Unavailable(NONE_FREE)

    def _sweep(self) -> None:
        """Remove every entry of ours that leads to no open door."""
        switch = self.book.known()
        for port in switch.entries:
            if switch.on and port == switch.port:
                continue
            if self._stopping.is_set():
                return
            if self._is_ours(port, switch.name):
                try:
                    self.tailscale.remove(port)
                except Unavailable as exc:
                    if exc.is_silent or self._is_ours(port, switch.name):
                        raise
            self._record(port, False)

    def _record(self, port: int, is_there: bool) -> None:
        """Before an entry is made and once it is gone, so that none is
        forgotten whenever the server ends."""
        self.book.change(lambda switch: replace(switch, entries=(*(one for one in switch.entries if one != port), *([port] if is_there else []))))

    def _is_ours(self, port: int, name: str) -> bool:
        return self.tailscale.entry(port, name) in ("ours", "former")


def _is(form: re.Pattern[str], value: object) -> bool:
    return isinstance(value, str) and form.fullmatch(value) is not None


def _is_a_folder(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 255 and value.isprintable() and not set(value) & set("/\\")


def _is_right(origin: Origin, owner: str, posts: bool, headers: Headers) -> bool:
    """Each header is there once: of two, another program may read the other."""
    return (headers.get_all("Host") == [origin.netloc] and headers.get_all("Origin") in ([str(origin)], *([] if posts else [None]))
            and headers.get_all("Tailscale-User-Login") == [owner] and headers.get_all("Tailscale-Funnel-Request") is None)


def _words(exc: Exception) -> str:
    """What a person reads. An error of the system names its kind alone: its
    text can hold a path."""
    if isinstance(exc, Held):
        return HELD
    return f"{exc.strerror or type(exc).__name__}" if isinstance(exc, OSError) else str(exc)


def system_trust() -> ssl.SSLContext:
    """The certificates this machine trusts. `ssl.create_default_context`
    would also take what `SSL_CERT_FILE` and `SSL_CERT_DIR` name, and write
    each connection's keys to where `SSLKEYLOGFILE` says."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if sys.platform == "win32":
        for store in ("CA", "ROOT"):
            for certificate, encoding, purposes in ssl.enum_certificates(store):
                if encoding == "x509_asn" and purposes and (purposes is True or ssl.Purpose.SERVER_AUTH.oid in purposes):
                    with contextlib.suppress(ssl.SSLError):
                        context.load_verify_locations(cadata=certificate)
        return context
    paths = ssl.get_default_verify_paths()
    file = next((path for path in (paths.openssl_cafile, *_TRUSTED) if path and os.path.isfile(path)), None)
    folder = paths.openssl_capath if paths.openssl_capath and os.path.isdir(paths.openssl_capath) else None
    if file or folder:
        context.load_verify_locations(file, folder)
    return context


# platform: where macOS, Debian and Fedora keep the system's certificates, for a Python that was built to look elsewhere.
_TRUSTED = ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt")


def _dial(name: str, port: int, within: float) -> socket.socket:
    return socket.create_connection((name, port), within)


@dataclass(frozen=True)
class Way:
    """How this machine reaches another, and what tells it about itself.
    Whoever starts a server may pass another; no variable and no file can."""

    tailscale: Tailscale = field(default_factory=Tailscale)
    dial: Callable[[str, int, float], socket.socket] = _dial
    trust: Callable[[], ssl.SSLContext] = system_trust
    within: float = 5


@dataclass(frozen=True)
class Answer:
    """What came of asking another machine: nothing against it, or the
    `reason`, with the system's words as `detail` for the personal account."""

    reason: str | None = None
    link: str | None = None
    detail: str | None = None


class _Stopped(Exception):
    def __init__(self, reason: str, detail: str | None = None):
        super().__init__(reason)
        self.answer = Answer(reason, detail=detail)


_NO_ADDRESS = "The address in that machine's file isn't one of a page in this machine's tailnet."
_NOT_IT = "What answers there isn't the machine that this one is paired with."
_ODD = "The answer isn't one of Erudition's."
_ELSEWHERE = "On that machine, Tailscale's entry for the page leads somewhere else, or somewhere else too."
_ENDS_OF_A_CODE = ("none", "used", "late", "tries", "wrong")
_KEEPS_NOT = "The pairing can't be kept on this machine ({why})."
_HELD = "The file with this machine's pairings can't be read ({why}). Try again."
_HELD_SECONDS = 1.0
_ANSWER_BYTES = 64 * 1024


def _secrets_in(path: Path) -> dict[str, str]:
    """The secret of each machine that this one is paired with, by its name.
    A file that isn't whole is no pairing; one that another program holds
    raises OSError, so that nobody takes it for an empty one."""
    try:
        said = json.loads(read_text(path, _HELD_SECONDS))
    except (FileNotFoundError, ValueError, RecursionError):
        return {}
    return {machine: secret for machine, secret in said.items() if _is(_SECRET, secret)} if isinstance(said, dict) else {}


def paired_with(vault: Path) -> frozenset[str]:
    """The machines whose page can be opened from this one. Raises OSError
    when that can't be read now."""
    return frozenset(_secrets_in(vault / WORKDIR / PAIRED)) if RELEASED else frozenset()


class Visitor:
    """This machine, whose person opens another's page. It connects to no
    address but that of a door in its own tailnet, and says nothing but a
    nonce to a machine that hasn't proven itself."""

    def __init__(self, vault: Path, way: Way, name: str):
        self.path, self.way, self.name = vault / WORKDIR / PAIRED, way, name
        self._writing = threading.Lock()

    def pair(self, machine: str, address: object, code: str) -> Answer:
        """Pairs this machine with `machine`, whose door is at `address`, by
        the `code` that is shown there."""
        code = re.sub(r"[\s-]", "", code).upper()
        if len(code) != CODE_LENGTH or set(code) - set(CODE_SIGNS):
            return Answer("wrong")
        try:
            _secrets_in(self.path)
        except OSError as exc:
            return Answer("other", detail=_HELD.format(why=_words(exc)))
        secret = secrets.token_urlsafe(32)

        def asks(call: _Call) -> None:
            nonce = secrets.token_hex(16)
            given = call.ask("/door/pair", {"nonce": nonce}, _ENDS_OF_A_CODE)
            if not same(given.get("proof"), code_proof(code, nonce, call.origin)):
                raise _Stopped("wrong")
            if call.ask("/door/pair", {"code": code, "name": self.name, "secret": secret}, _ENDS_OF_A_CODE) != {"paired": True}:
                raise _Stopped("other", _ODD)

        answer = self._asks(address, asks)
        if answer.reason is None:
            try:
                self._keep(machine, secret)
            except OSError as exc:
                return Answer("other", detail=_KEEPS_NOT.format(why=_words(exc)))
        return answer

    def open(self, machine: str, address: object, account: str, page: str, vault: str) -> Answer:
        """A link to `machine`'s page for `account`, good once and for a
        minute. `page` and `vault` are this machine's own."""
        try:
            secret = _secrets_in(self.path).get(machine)
        except OSError as exc:
            return Answer("other", detail=_HELD.format(why=_words(exc)))
        if secret is None:
            return Answer("unpaired")
        hash, given = hash_of(secret), []

        def asks(call: _Call) -> None:
            nonce = secrets.token_hex(16)
            proven = call.ask("/door/open", {"id": hash[:ID_DIGITS], "nonce": nonce}, ("unpaired",))
            if not same(proven.get("proof"), proof(hash, nonce, str(call.origin))):
                raise _Stopped("other", _NOT_IT)
            token = call.ask("/door/open", {"secret": secret, "account": account, "visitor": self.name, "page": page, "vault": vault}, ("unpaired", "account")).get("token")
            if not _is(_SECRET, token):
                raise _Stopped("other", _ODD)
            given.append(f"{call.origin}/#login={token}")

        answer = self._asks(address, asks)
        if answer.reason == "unpaired":
            with contextlib.suppress(OSError):
                self._keep(machine, None, secret)
        return replace(answer, link=given[0]) if answer.reason is None else answer

    def _keep(self, machine: str, secret: str | None, before: str | None = None) -> None:
        """The machine's secret from now on; None ends the pairing by the
        secret `before`, if it still is that."""
        with self._writing:
            kept = _secrets_in(self.path)
            if secret is not None:
                kept[machine] = secret
            elif kept.get(machine) == before:
                del kept[machine]
            dailynote.ensure_workdir(self.path.parent)
            write_private(self.path, json.dumps(kept, indent=1) + "\n")

    def _asks(self, address: object, asks: Callable[[_Call], None]) -> Answer:
        """What comes of `asks` in `within` seconds, however slowly the other
        side answers."""
        until = time.monotonic() + self.way.within
        try:
            me = self.way.tailscale.me(self.way.within)
        except Unavailable as exc:
            return Answer("here", detail=str(exc))
        origin = Origin.of(address)
        if origin is None or origin.tailnet != me.tailnet or origin.name == me.name:
            return Answer("other", detail=_NO_ADDRESS)
        call, ended = _Call(origin, self.way, until), []

        def work() -> None:
            try:
                asks(call)
                ended.append(Answer())
            except _Stopped as exc:
                ended.append(exc.answer)
            except Exception as exc:  # noqa: BLE001
                ended.append(call.reason_of(exc, me.online.get(origin.name) is True))

        asking = threading.Thread(target=work, name="other machine", daemon=True)
        asking.start()
        asking.join(max(until - time.monotonic(), 0))
        if not ended:
            call.ends()
        return ended[0] if ended else call.reason_of(TimeoutError(), me.online.get(origin.name) is True)


class _Call:
    """Requests to one door, each over a connection of its own, until
    `until`. After that nothing more is sent."""

    def __init__(self, origin: Origin, way: Way, until: float):
        self.origin, self.way, self.until = origin, way, until
        self.is_connected = self.is_over = False
        self._socket: socket.socket | None = None

    def ends(self) -> None:
        self.is_over = True
        if self._socket is not None:
            with contextlib.suppress(OSError):
                self._socket.close()

    def _left(self) -> float:
        left = self.until - time.monotonic()
        if left <= 0 or self.is_over:
            raise TimeoutError
        return left

    def ask(self, path: str, body: dict[str, Any], reasons: Sequence[str]) -> dict[str, Any]:
        """The answer; `_Stopped` for one that gives one of the `reasons` that
        can be meant here, or none that is known."""
        said = self._answer(path, json.dumps(body).encode())
        reason = said.get("reason")
        if reason is None:
            return said
        raise _Stopped(reason) if reason in reasons else _Stopped("other", _ELSEWHERE if reason == "between" else _ODD)

    def _answer(self, path: str, body: bytes) -> dict[str, Any]:
        self.is_connected = False
        self._socket = self.way.dial(self.origin.name, self.origin.port, self._left())
        self.is_connected = True
        self._socket.settimeout(self._left())
        self._socket = self.way.trust().wrap_socket(self._socket, server_hostname=self.origin.name)
        self._socket.settimeout(self._left())
        connection = http.client.HTTPConnection(self.origin.name, self.origin.port)
        connection.sock = self._socket
        try:
            connection.request("POST", path, body, {"Host": self.origin.netloc, "Origin": str(self.origin), "Content-Type": "application/json", "Connection": "close"})
            answer = connection.getresponse()
            if answer.status in (502, 503, 504):
                raise _Stopped("stopped")
            if answer.status != 200:
                raise _Stopped("other", f"It answered with status {answer.status}.")
            said = json.loads(answer.read(_ANSWER_BYTES))
        except (ValueError, RecursionError):
            said = None
        finally:
            connection.close()
        if not isinstance(said, dict):
            raise _Stopped("other", _ODD)
        return said

    def reason_of(self, exc: Exception, is_online: bool) -> Answer:
        """Why nobody answered. Before there is a connection: no such name, or
        nothing that listens. Windows drops the call where others refuse it,
        so a machine that is online and silent has nothing listening either."""
        if self.is_connected:
            why = f"no answer in {self.way.within:g} seconds" if isinstance(exc, TimeoutError) else type(exc).__name__ if not isinstance(exc, ssl.SSLError) else (
                getattr(exc, "verify_message", None) or exc.reason or "TLS")
            return Answer("other", detail=f"The connection to it failed ({why}).")
        if isinstance(exc, socket.gaierror):
            return Answer("away")
        if isinstance(exc, ConnectionRefusedError):
            return Answer("off")
        return Answer("off" if isinstance(exc, TimeoutError) and is_online else "away" if isinstance(exc, OSError) else "other")
