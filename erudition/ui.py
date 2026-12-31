"""`erudition ui`: the home screen, served to this machine's browser.

A local HTTP server on 127.0.0.1 that shows `home.build`'s document. One in
a terminal stops by itself once no page is open, one in the background eight
hours after its last use. The personal account and every approved account may
run it, and share one server per vault, at one address the vault keeps
(`.erudition/ui-address.json`). A login belongs to the account that asked for
it, and its page holds what the approved lock lets that account see at each
request. A one-time link logs one tab in: the tab trades the link's token for
a key and sends it with every request. Another tab of the same browser has no
key. `.erudition/ui-logins.json` keeps the keys' hashes for seven days, so a
tab outlives the server, and a server proves with them that it is the vault's
before a tab sends its key (`/api/hello`). `.erudition/ui.json` lets a second
`erudition ui` find the running server and ask it for a new link.

A link can belong to a T3 Code thread (erudition/threadpage.py): the hook of
a session start asks for one, starting a server without a window when none
runs, and the tab that uses it shows that thread. Every answer about the
vault is built from the viewer's `AccountView` at that moment.

The server has a second listener, the door, for the owner's other machines
(erudition/door.py, v22). A request is another machine's when it came in
there, whatever it says of itself: `DoorHandler` lets in only the owner by way
of Tailscale, and answers only what `AT_BOTH` and `ONLY_AT_THE_DOOR` name.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import datetime as dt
import errno
import functools
import hashlib
import hmac
import html
import http.client
import itertools
import json
import os
import queue
import re
import secrets
import socketserver
import socket
import struct
import subprocess
import sys
import threading
import time
import webbrowser
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import erudition
from erudition import access, access_plan, accesspage, capture, changes, dailynote, doctor, door, health, home, inputsread, launch, lint, loadtree
from erudition import logline, memories, memoryuse, objectives, pending, pins, programs, project, projectnote, reader, refusals, roadmap, sessions, shellfiles
from erudition import syncing, themes
from erudition import threadgroups, threadpage, updates
from erudition.access import AccountView
from erudition.config import EruditionConfig, from_machine
from erudition.dailynote import WORKDIR, Held, Place, VaultGone, ensure_workdir, json_to_change, read_json, write_atomic
from erudition.door import ID_DIGITS, hash_of, proof, same, write_private
from erudition.git_utils import commit_write
from erudition.manifest import ManifestError, host_key
from erudition.vault import Vault
from erudition.vaultscan import Scan, Stamp

LOOPBACK = "127.0.0.1"
STATE = "ui.json"
LOCK = "ui.lock"
LOGINS = "ui-logins.json"
PORTS = range(21600, 21700)
"""Where a vault's page has its port: below every system's range for
outgoing connections, so no browser or program is given one by chance."""
PROTOCOL = 4
"""How a second `erudition ui` and the running server talk. A server whose
`ui.json` says otherwise is replaced, whatever its version."""
_VERSION_META = b'<meta name="version" content="%s">'
CONTROL_HEADER = "X-Erudition-Control"
KEY_HEADER = "X-Erudition-Key"
LEAVING_HEADER = "X-Erudition-Leaving"
STANDING_HEADER = "X-Erudition-Standing"
"""The word that a quiet page's `/api/ping` carries in place of the key. It is
made at a right proof and good for that route alone, and the answer carries
the server's proof. The ping looks at no file of the vault: what follows from
where a note lies comes with the page's next question, a quarter of a minute
later at most, and for a peek or a search's hits when they are asked for again."""
FOLLOWS_HEADER = "X-Erudition-Follows"
CHANGE_HEADER = "X-Erudition-Change"
_CHANGE_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
ANSWERS_KEPT = 50
"""How many changes of one login are known by their ids."""
ANSWERS_BYTES = 4 * 1024 * 1024
"""How much the kept answers of all logins hold together."""
STATIC_TYPES = {
    "html": "text/html; charset=utf-8",
    "js": "text/javascript; charset=utf-8",
    "css": "text/css; charset=utf-8",
    "svg": "image/svg+xml",
    "woff2": "font/woff2",
    "txt": "text/plain; charset=utf-8",
}
"""The kinds of file the page may load, by extension, with their types."""

_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'",
}
_IMAGE_POLICY = {"Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'"}
_PAGE = '<!doctype html><html lang="en"><meta charset="utf-8"><title>Erudition</title><body><p>{text}</p></body></html>'
_LOGGED_OUT = "This tab isn't logged in. Run `erudition ui` again."
_BUSY = "another program is writing to the vault; try again"
_VAULT_BUSY = "Another program is writing to the vault. Try again."
_VAULT_GONE = "The vault isn't at its place: it was moved or renamed, or its disk isn't connected. Put it back and try again."
_UNREAD = "a note can't be read or written now"
_NO_ACCESS = "This account no longer has access."
_OPENED = "Erudition is open in your browser."
_STEP_FAILED = "Saved, but a step after it failed."
_ACCOUNT_WARNINGS = {"done": _STEP_FAILED, "refused": "Nothing was changed: this isn't possible here.",
                     "busy": "Nothing was changed: the file is in use. Try again."}
_OTHER_ACCOUNTS_THREAD = "Another account works in this thread now."
_WHOSE_THREAD = "The list of accounts can't be read, so whose thread this is can't be told. Try again."
_NOTE_TYPES = ("project", "area")
_SEARCH_INDEX = "search.db"
"""`search_index`'s file, which knows what links to a note."""
_ID_CHARS = 128
_THREAD_CHARS = 1024
_NOT_LET_IN = "This page is open to its owner only, from another machine of theirs that is paired with this one."
_FROM_A_THREAD = "Another machine's page isn't opened from a thread's tab. Open Erudition with `erudition ui` first."
_NOT_FROM_HERE = "Only the personal account changes this, in a page of its own server."
_NO_MACHINE = "There's no such machine."
_NOT_KNOWN = "What came of this isn't known. It may be done already."
_AT_WORK = "This is still at work."
_TIME_CHARS = 64
T3_ASKS_AT_ONCE = 4
T3_TRIES = 3
"""How often T3 Code is asked about what a transcript shows and its word
doesn't, before that is left to the round."""
_NEWS, _ROUND = range(2)
"""What an ask is for, the first in line first."""
TOPICS_A_QUESTION = 8
TAG_HEADER = "X-Erudition-Tag"
# platform: on Windows a refused connection to 127.0.0.1 is tried again for about 2 s before it fails, unless the socket is told not to (_take_the_first_refusal); an accepted one takes no time on any system.
_KNOCK_SECONDS = 0.25


@dataclass(frozen=True)
class Limits:
    """Seconds, but for the body size. The tests pass short ones."""

    login: float = 60
    thread_login: float = 900
    kept_login: float = 7 * 24 * 3600
    page_silent: float = 150
    sync_join: float = 1
    link_wait: float = 20
    port_wait: float = 20
    bind_wait: float = 3
    memories_kept: float = 10
    look_every: float = 1
    look_lively: float = 0.3
    lively: float = 3
    bye: float = 10
    idle: float = 600
    no_page: float = 120
    unused: float = 8 * 3600
    clock_jump: float = 120
    drain: float = 15
    tick: float = 0.5
    probe: float = 2
    doctor_fresh: float = 24 * 3600
    doctor_recheck: float = 60
    doctor_look: float = 60
    doctor_timeout: float = 120
    version_look: float = 60
    t3_every: float = 15
    t3_stale: float = 30
    t3_written: float = 26 * 3600
    t3_quiet: float = 3600
    t3_settles: float = 5
    t3_again: float = 2
    t3_hold: float = 0.8
    t3_lists: float = 60
    t3_lists_far: float = 600
    t3_lists_written: float = 14 * 24 * 3600
    t3_groups: float = 600
    split_after: float = 0
    split_again: float = 600
    access_plan: float = 600
    door_look: float = 60
    answer_wait: float = 8
    body: int = 64 * 1024


DOCTOR = (sys.executable, "-P", "-m", "erudition", "doctor")


def static_files(folder: Path | None = None) -> dict[str, tuple[str, bytes]]:
    """Every file under `ui_static/` of a kind in `STATIC_TYPES`, by its path
    from the folder, with its type. They are read at start, so no path from a
    URL ever reaches the file system; a hidden file, and a link that leads out
    of the folder, are left out."""
    root = (folder or Path(str(resources.files("erudition") / "ui_static"))).resolve()
    found: dict[str, tuple[str, bytes]] = {}
    for at, folders, names in os.walk(root):
        folders[:] = [name for name in folders if not name.startswith(".")]
        for name in names:
            path = Path(at) / name
            kind = STATIC_TYPES.get(path.suffix.removeprefix("."))
            if kind and not name.startswith(".") and path.resolve().is_relative_to(root):
                found[path.relative_to(root).as_posix()] = (kind, path.read_bytes())
    if "index.html" not in found:
        raise FileNotFoundError(root / "index.html")
    return found


class Doctor:
    """Runs doctor beside the server, one run at a time, for the personal
    account and each approved account set up on this machine. Only a personal
    page starts it; the shell that started the server may be another
    account's, so the runs don't inherit which account that is. None begins
    while an install goes on: that has the new version's doctor look at this
    machine, and what this server's finds is of a version that is about to go."""

    def __init__(self, config: EruditionConfig, limits: Limits, command: tuple[str, ...]):
        self.config, self.limits, self.command = config, limits, command
        self.lock = threading.Lock()
        self.running = False
        self.problem: str | None = None
        self.last_start: float | None = None
        self.found_at_start: str | None = None
        self.looked = float("-inf")

    def look(self) -> None:
        """`start_if_old`, for a page that asks every second: at most once in
        `doctor_look` seconds."""
        with self.lock:
            if time.monotonic() - self.looked < self.limits.doctor_look:
                return
            self.looked = time.monotonic()
        self.start_if_old()

    def start_if_old(self) -> None:
        """Run when the personal result is missing or over a day old. A run
        that left no result isn't tried again until `start_if_failed`."""
        made = self._result_from()
        if made is not None and _age(made) <= self.limits.doctor_fresh:
            return
        left_none = self.last_start is not None and made == self.found_at_start
        if self.last_start is None or not left_none or time.monotonic() - self.last_start >= self.limits.doctor_fresh:
            self._start()

    def _result_from(self) -> str | None:
        cached = doctor.read_cached(self.config.vault_path, host_key(), access.PERSONAL)
        return cached["generated_at"] if isinstance(cached, dict) else None

    def start_if_failed(self, document: dict[str, Any]) -> None:
        """Run when the page shows a failed check of this machine that isn't
        from just now, or the last run gave no result."""
        shown = [item["checked_at"] for item in document["needs_you"].get("items", [])
                 if item["kind"] == "check" and item["host"] == document["host"]]
        if self.problem or any(_age(checked_at) > self.limits.doctor_recheck for checked_at in shown):
            self._start()

    def _start(self) -> None:
        if not (self.config.vault_path / self.config.manifest_path).is_file() or updates.at_work(self.config.vault_path):
            return
        with self.lock:
            if self.running:
                return
            self.running, self.last_start, self.found_at_start = True, time.monotonic(), self._result_from()
        threading.Thread(target=self._run_all, name="doctor", daemon=True).start()

    def _run_all(self) -> None:
        try:
            problems = [self._run(account) for account in (None, *self._accounts_here()) if not updates.at_work(self.config.vault_path)]
            self.problem = next(filter(None, problems), None)
        finally:
            self.running = False

    def _accounts_here(self) -> list[str]:
        lock = access.load_lock(self.config.vault_path)
        if not isinstance(lock, access.AccessTable):
            return []
        folders = {name: access.account_config_dir(lock, name, host_key()) for name in lock.accounts}
        return [name for name, folder in folders.items() if name != access.PERSONAL and folder and folder.is_dir()]

    def _run(self, account: str | None) -> str | None:
        """One run; why it gave no result, else None. Exit 1 with a result
        means a check failed, which is an answer."""
        argv = [*self.command, "--json", "--vault", str(self.config.vault_path), *(["--scope", account] if account else [])]
        try:
            done = subprocess.run(argv, env=_personal_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=self.limits.doctor_timeout)
            if done.returncode in (0, 1) and isinstance(json.loads(done.stdout), dict):
                return None
            why = (done.stderr.strip().splitlines() or [f"exit {done.returncode}"])[-1]
        except subprocess.TimeoutExpired:
            why = f"no answer in {self.limits.doctor_timeout:.0f} s"
        except (OSError, ValueError) as exc:
            why = str(exc)
        return f"erudition doctor gave no result ({why})"


@dataclass(frozen=True)
class _Shows:
    """What a transcript shows that T3 Code knows too: the ids of the open
    questions, and the record that ended the last turn, None while one runs."""

    asking: frozenset[str]
    ended: str | None

    def is_news(self, said: threadpage.T3Said | None) -> bool:
        """`said`, T3 Code's word, is from before this, or there is none."""
        if said is None:
            return bool(self.asking or self.ended)
        if self.asking:
            return said.pending == 0 or any(id not in " ".join(said.questions) for id in self.asking)
        return bool(said.questions) or self.ended is not None and threadpage.busy(said)


@dataclass
class _Followed:
    """A listed thread, as its transcript was last seen: `tries` asks at once
    about what it `shows`, the last one at `asked`."""

    account: str
    written: tuple[int, int, int]
    shows: _Shows
    asked: float = float("-inf")
    tries: int = 0
    answered: threading.Event = field(default_factory=threading.Event)


_TAIL = 64 * 1024
# platform: Claude Code writes `stop_reason` on an answer's last record, None or `tool_use` while the turn goes on, and a `system` record once the turn's Stop hooks ran.
_GOES_ON = (None, "tool_use", "pause_turn")
_TURN_OVER = ("stop_hook_summary", "turn_duration")
_INTERRUPTED = "[Request interrupted by user"


def _end_of_turn(transcript: Path) -> str | None:
    """Which record ended the last turn, by its id or its time. None while a
    turn runs, or when the end of the file doesn't tell."""
    try:
        with transcript.open("rb") as file:
            begin = max(file.seek(0, os.SEEK_END) - _TAIL, 0)
            file.seek(begin)
            lines = file.read().split(b"\n")[1 if begin else 0:]
    except OSError:
        return None
    for line in reversed(lines):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or record.get("isSidechain"):
            continue
        kind, message = record.get("type"), record.get("message")
        is_over = kind == "system" and record.get("subtype") in _TURN_OVER
        if kind in ("user", "assistant"):
            message = message if isinstance(message, dict) else {}
            is_over = message.get("stop_reason") not in _GOES_ON if kind == "assistant" else _is_interruption(message.get("content"))
        if is_over:
            return str(record.get("uuid") or record.get("timestamp"))
        if kind in ("user", "assistant"):
            return None
    return None


def _is_interruption(content: object) -> bool:
    texts = [block.get("text") for block in content if isinstance(block, dict)] if isinstance(content, list) else [content]
    return any(isinstance(text, str) and text.startswith(_INTERRUPTED) for text in texts)


class T3Watch:
    """T3 Code's word on this machine's bound threads, asked beside the
    server, never while a request waits: every `t3_every` seconds while a
    page asks for anything, and at once when the kept word is older than
    that. Threads whose transcript was written in the last `t3_written`
    seconds are asked about, and those whose last word was that they work or
    wait, which write nothing while they wait on a question.
    `T3_ASKS_AT_ONCE` asks run at a time, the threads of accounts whose pages
    asked lately first, then what was written last.

    An ask starts a program for a second of processor time, so a thread that
    is quiet is left alone: T3 Code said that it is done, and its transcript
    is as it was at that ask. Its next turn writes there. An ask less than
    `t3_settles` seconds after that write makes no thread quiet, as T3 Code
    may not have heard of the turn yet. A quiet one is asked about again after
    `t3_quiet` seconds. A word older than `t3_stale` seconds counts as none,
    but for a thread that a round found quiet since.

    Beside that round a listed thread is asked about at once when its
    transcript shows what the kept word doesn't know of: a question opened or
    answered, or a turn ended. T3 Code can learn of it a moment later than the
    transcript, so it is asked `T3_TRIES` times, `t3_again` seconds apart.
    Such an ask goes ahead of the round's, since the page waits for it and the
    first round of a server is a day of threads long. A thread that round has
    in line and T3 Code said nothing of yet keeps its place there, unless a
    question is open.

    Each word on a thread also says its group, which `groups` keeps with what
    the `lists` of the projects say (`T3Lists`)."""

    def __init__(self, threads: threadpage.Threads, limits: Limits,
                 ask: Callable[[str], threadpage.T3Said | None] = threadpage.t3_thread):
        self.threads, self.limits, self.ask = threads, limits, ask
        self.kept: dict[str, threadpage.T3Said] = {}
        self.groups = threadgroups.Groups(limits.t3_groups)
        self.lists = T3Lists(self)
        self.viewers: dict[str, float] = {}
        self.wake, self.stopped = threading.Event(), threading.Event()
        self.lock = threading.Lock()
        self.worker: threading.Thread | None = None
        self.asking: dict[str, threading.Event] = {}
        """What says that the answer is there, of each thread in line or being
        asked about, and of a round of the lists (`LISTS`)."""
        self.in_round: set[str] = set()
        """Those of them that only a round has in line."""
        self.queue: queue.PriorityQueue[tuple[int, int, str]] = queue.PriorityQueue()
        self.places = itertools.count()
        self.askers: list[threading.Thread] = []
        self.asked_at = 0.0
        self.refreshed_at = float("-inf")
        self.followed: dict[str, _Followed] = {}
        self.rounds: dict[str, tuple[Stamp | None, float]] = {}
        self.quiet: tuple[float, frozenset[str]] = float("-inf"), frozenset()

    def said(self, thread: str) -> threadpage.T3Said | None:
        found, (looked, quiet), now = self.kept.get(thread), self.quiet, time.monotonic()
        holds = found and now - (looked if thread in quiet else found.at) <= self.limits.t3_stale
        return found if holds else None

    def asked(self, account: str = access.PERSONAL) -> None:
        """A page of `account` asked for something: keep the word fresh while
        pages ask."""
        with self.lock:
            self.asked_at = self.viewers[account] = time.monotonic()
            if self.worker is None:
                self.worker = threading.Thread(target=self._run, name="t3 watch", daemon=True)
                self.worker.start()
        if time.monotonic() - self.refreshed_at > self.limits.t3_every:
            self.wake.set()

    def is_wanted(self) -> bool:
        """Whether a page is open that asked for something lately."""
        return not self.stopped.is_set() and time.monotonic() - self.asked_at < self.limits.page_silent

    def lately(self) -> set[str]:
        """The accounts whose pages asked for something lately."""
        now = time.monotonic()
        with self.lock:
            return {account for account, at in self.viewers.items() if at >= now - self.limits.page_silent}

    def follow(self, bound: threadpage.Bound, stamp: Stamp, read: Callable[[], sessions.Record | None]) -> None:
        """A listed thread's transcript was found as `stamp` says. It is
        `read` when it was written since it was followed last."""
        written, before = (stamp.mtime, stamp.size, stamp.changed), self.followed.get(bound.thread)
        if before is not None and before.written == written:
            return
        record = read()
        shows = _Shows(frozenset(record.asking if record else ()), _end_of_turn(bound.transcript))
        with self.lock:
            if before is not None and before.shows == shows:
                before.written = written
            else:
                self.followed[bound.thread] = _Followed(bound.account, written, shows, before.asked if before else float("-inf"))

    def ask_at_once(self, account: str | None) -> list[tuple[str, threading.Event]]:
        """Ask about the followed threads of `account` (None: of each) whose
        transcript shows news. Gives every such ask that is under way, with
        what says that its answer is there."""
        now, under_way = time.monotonic(), []
        with self.lock:
            for thread, one in self.followed.items():
                if account not in (None, one.account):
                    continue
                can_ask = thread not in self.asking or thread in self.in_round and (one.shows.asking or thread in self.kept)
                if can_ask and one.tries < T3_TRIES and now - one.asked >= self.limits.t3_again and one.shows.is_news(self.said(thread)):
                    one.asked, one.answered = now, self._line_up(thread, _NEWS)
                    one.tries += 1
                if thread in self.asking and one.tries:
                    under_way.append((thread, one.answered))
        if under_way:
            self._start_askers()
        return under_way

    def rest(self) -> None:
        """The last page closed: ask nothing until one asks for something."""
        with self.lock:
            self.asked_at = float("-inf")
            self.lists.viewers.clear()

    def stop(self) -> None:
        self.stopped.set()
        self.wake.set()
        self.lists.wake.set()

    def _run(self) -> None:
        """A refresh that fails is said on stderr and the watch goes on; the
        rounds after it that fail too say nothing until one works. The line
        names the error's type alone: its text can quote another account's
        path, and whoever reads this server's output isn't known.

        A round answers every wish from before it began, so those are let go
        of first. `stop` sets `stopped` before it wakes this one."""
        failing = False
        while True:
            self.wake.clear()
            if self.stopped.is_set():
                return
            if self.is_wanted():
                try:
                    self.refresh()
                    failing = False
                except Exception as exc:  # noqa: BLE001
                    if not failing:
                        print(f"erudition ui: asking T3 Code about threads failed ({type(exc).__name__}); "
                              "asking again each round.", file=sys.stderr, flush=True)
                    failing = True
            self.wake.wait(self.limits.t3_every)

    def refresh(self) -> None:
        """Ask about every thread to watch, waiting at most `t3_every`
        seconds for the answers; one still being asked about since an
        earlier refresh isn't asked again. An answer that comes later is
        kept when it comes."""
        self.refreshed_at = time.monotonic()
        waits = []
        for bound, written in self._to_ask():
            with self.lock:
                if bound.thread in self.asking:
                    continue
                is_settled = written is not None and abs(time.time() - written.mtime / 1e9) >= self.limits.t3_settles
                self.rounds[bound.thread] = written if is_settled else None, time.monotonic()
                waits.append(self._line_up(bound.thread, _ROUND))
        self._start_askers()
        until = time.monotonic() + self.limits.t3_every
        for answered in waits:
            if not answered.wait(max(until - time.monotonic(), 0)):
                return

    def _to_ask(self) -> list[tuple[threadpage.Bound, Stamp | None]]:
        """Whom this round asks about, each with its transcript as it is now."""
        now, viewers = time.monotonic(), self.lately()
        with self.lock:
            busy = {thread for thread, found in self.kept.items() if threadpage.busy(found)}
            done = self.kept.keys() - busy
        watched = [(bound, changes.stamp(bound.transcript)) for bound in self.threads.to_watch(self.limits.t3_written, busy)]
        asked = {bound.thread: self.rounds[bound.thread][1] for bound, written in watched
                 if bound.thread in done and written is not None and self.rounds.get(bound.thread, (None, 0))[0] == written}
        self.quiet = now, frozenset(asked)
        due = [(bound, written) for bound, written in watched if now - asked.get(bound.thread, float("-inf")) >= self.limits.t3_quiet]
        return sorted(due, key=lambda one: (one[0].account not in viewers, -(one[1].mtime if one[1] else 0)))

    def _line_up(self, thread: str, rank: int) -> threading.Event:
        """Have `thread` asked about, with the lock held. One that a round
        has in line moves ahead with its news."""
        if rank == _ROUND:
            self.in_round.add(thread)
        else:
            self.in_round.discard(thread)
        self.queue.put((rank, next(self.places), thread))
        return self.asking.setdefault(thread, threading.Event())

    def _next(self) -> str:
        """The thread to ask about now. The place that one with news left in
        the round's line is passed over."""
        while True:
            rank, _, thread = self.queue.get()
            with self.lock:
                if rank == _NEWS or thread in self.in_round:
                    self.in_round.discard(thread)
                    return thread

    def _start_askers(self) -> None:
        with self.lock:
            self.askers = [asker for asker in self.askers if asker.is_alive()]
            while len(self.askers) < T3_ASKS_AT_ONCE:
                self.askers.append(threading.Thread(target=self._ask_on, name="t3 ask", daemon=True))
                self.askers[-1].start()

    def _ask_on(self) -> None:
        while True:
            thread, began = self._next(), time.monotonic()
            try:
                found = None if self.stopped.is_set() else self.ask(thread)
                if found is not None and found.grouping is not None:
                    self.groups.hear(thread, found.grouping, began)
                with self.lock:
                    if found is None:
                        self.kept.pop(thread, None)
                    else:
                        self.kept[thread] = found
            finally:
                with self.lock:
                    self.asking.pop(thread).set()


MOST_SELDOM = 10
"""How many times as seldom as others a list is asked for that T3 Code never gives."""
LISTS = "the lists"
"""What `T3Watch.asking` holds while lists are asked for; no thread's id has a
space in it."""


class T3Lists:
    """T3 Code's lists of the projects whose threads are bound here: they say
    which quiet threads of a group are open, and that one left its group long
    before `T3Watch` asks about it again. One costs about a second of processor
    time. They are asked for beside the server, one at a time, while a page is
    looked at: such a page asks for something each second, a hidden one only
    pings. Each `t3_lists` seconds for a project with a thread on Home or in a
    group that is shown there, each `t3_lists_far` seconds for any other that a
    session wrote in for the last `t3_lists_written`.

    A list is asked for by the project's id once T3 Code said it, before that
    by the folder a session began in, if it is still there: one list names the
    project of all its threads. One that T3 Code doesn't give while it gives
    others is asked for half as often each time, `MOST_SELDOM` times as seldom
    at most: nothing else makes it silent. A failure is said as `T3Watch` says one.

    A new wish for the lists needs a pace of its own, for what one costs."""

    def __init__(self, watch: T3Watch, ask: Callable[[str], dict[str, threadgroups.Word] | None] = threadpage.t3_list):
        self.watch, self.ask = watch, ask
        self.wake = threading.Event()
        self.worker: threading.Thread | None = None
        self.next_at = float("-inf")
        self.viewers: dict[str, float] = {}
        """The accounts with a page that is looked at, and when it asked last."""
        self.asked: dict[str, tuple[float, int]] = {}
        """When each list was asked for last, by its project's id or a folder,
        and how often in a row it wasn't given while T3 Code gave others."""
        self.folders: dict[Path, str] = {}
        self.projects: dict[str, str] = {}
        """The id of the project that a folder was found to be in."""

    def wanted(self, account: str = access.PERSONAL) -> None:
        """A page of `account` asked for more than a ping does."""
        with self.watch.lock:
            self.viewers[account] = now = time.monotonic()
            if self.worker is None:
                self.worker = threading.Thread(target=self._run, name="t3 lists", daemon=True)
                self.worker.start()
        if now >= self.next_at:
            self.wake.set()

    def lately(self) -> set[str]:
        """The accounts whose page is looked at."""
        now = time.monotonic()
        with self.watch.lock:
            return {account for account, at in self.viewers.items() if now - at <= self.watch.limits.t3_every}

    def is_wanted(self) -> bool:
        return not self.watch.stopped.is_set() and bool(self.lately())

    def _run(self) -> None:
        failing = False
        while not self.watch.stopped.is_set():
            if self.is_wanted():
                try:
                    self.refresh()
                    failing = False
                except Exception as exc:  # noqa: BLE001
                    self.next_at = time.monotonic() + self.watch.limits.t3_every
                    if not failing:
                        print(f"erudition ui: asking T3 Code for its lists failed ({type(exc).__name__}); "
                              "asking again each round.", file=sys.stderr, flush=True)
                    failing = True
            self.wake.wait(max(self.next_at - time.monotonic(), 0) if self.is_wanted() else self.watch.limits.t3_every)
            self.wake.clear()

    def refresh(self) -> None:
        """Ask for every list that is due, those near Home first, and find when
        the next one is. `T3Watch.asking` holds it from before `next_at` moves
        until the last answer is kept."""
        with self.watch.lock:
            answered = self.watch.asking[LISTS] = threading.Event()
        try:
            self._ask_for_all_that_are_due()
        finally:
            with self.watch.lock:
                self.watch.asking.pop(LISTS, None)
            answered.set()

    def _ask_for_all_that_are_due(self) -> None:
        """The threads are looked at again after `t3_every` seconds, however
        long T3 Code takes to answer."""
        limits = self.watch.limits
        self.next_at = look_again = time.monotonic() + limits.t3_every
        threads = self.watch.threads.near_home_or_written_in(limits.t3_lists_written, self.lately())
        while True:
            due, now = self._due_at(threads), time.monotonic()
            late = [place for place, (_, at) in due.items() if at <= now]
            if not late or now >= look_again or not self.is_wanted():
                self.next_at = min([look_again, *(at for _, at in due.values())])
                return
            self._ask_for(min(late, key=lambda place: (not due[place][0], due[place][1])))

    def _due_at(self, threads: list[tuple[threadpage.Bound, bool]]) -> dict[str, tuple[bool, float]]:
        """Each list to ask for, whether a thread of it is near Home, and when
        it is due."""
        limits, places = self.watch.limits, dict[str, bool]()
        for bound, is_near in threads:
            if place := self._place_of(bound):
                places[place] = places.get(place, False) or is_near
        due = {}
        for place, is_near in places.items():
            asked, failed = self.asked.get(place, (float("-inf"), 0))
            due[place] = is_near, asked + (limits.t3_lists if is_near else limits.t3_lists_far) * min(2 ** min(failed, MOST_SELDOM), MOST_SELDOM)
        return due

    def _place_of(self, bound: threadpage.Bound) -> str | None:
        """What names the thread's project to T3 Code, None when nothing does."""
        if project := self.watch.groups.project_of(bound.thread):
            return project
        folder = self.folders.get(bound.transcript) or memories._first_cwd(bound.transcript)
        if folder:
            self.folders[bound.transcript] = folder
        return self.projects.get(folder) or (folder if shellfiles.is_whole(folder) and os.path.isdir(folder) else None)

    def _ask_for(self, place: str) -> None:
        began = time.monotonic()
        was_silent = self.watch.groups.asked(began, place)
        words = self.ask(place)
        if words is None:
            self.asked[place] = began, self.asked.get(place, (began, 0))[1] + (not was_silent)
            return
        project = next((word.project for word in words.values() if word.project), None)
        if project and project != place:
            self.projects[place] = project
        for name in {place, project or place}:
            self.asked[name] = began, 0
        self.watch.groups.hear_list(project or place, words, began)


class SplitWarmer:
    """What fills each listed thread's context, asked of its program beside
    the server, one thread at a time, so Home's bars are coloured before the
    thread is opened (D6). A thread is asked once it has been listed without
    groups for `split_after` seconds, and again no sooner than `split_again`
    seconds later. A failure is said on stderr by its type
    alone, as `T3Watch` says one."""

    def __init__(self, split: Callable[[str, AccountView | None], dict[str, Any] | None], limits: Limits):
        self.split, self.limits = split, limits
        self.asked: dict[str, float] = {}
        self.listed: dict[str, float] = {}
        self.lock = threading.Lock()
        self.queue: queue.SimpleQueue[tuple[str, AccountView | None]] = queue.SimpleQueue()
        self.worker: threading.Thread | None = None
        self.stopped = threading.Event()

    def want(self, rows: list[dict[str, Any]], view: AccountView | None) -> None:
        """Ask about each of `rows` whose groups aren't known."""
        now = time.monotonic()
        with self.lock:
            if self.stopped.is_set():
                return
            for row in rows:
                if row["groups"] is not None:
                    self.listed.pop(row["thread"], None)
                    continue
                listed = self.listed.setdefault(row["thread"], now)
                if now - listed >= self.limits.split_after and \
                        now - self.asked.get(row["thread"], float("-inf")) >= self.limits.split_again:
                    self.asked[row["thread"]] = now
                    self.queue.put((row["thread"], view))
            if self.worker is None and not self.queue.empty():
                self.worker = threading.Thread(target=self._run, name="split", daemon=True)
                self.worker.start()

    def stop(self) -> None:
        self.stopped.set()
        self.queue.put(("", None))

    def _run(self) -> None:
        while True:
            thread, view = self.queue.get()
            if self.stopped.is_set():
                return
            try:
                self.split(thread, view)
            except Exception as exc:  # noqa: BLE001
                print(f"erudition ui: asking what fills a thread failed ({type(exc).__name__}); "
                      "asking again later.", file=sys.stderr, flush=True)


class Syncer:
    """Syncs the vault beside the server, one run at a time. What is asked
    for within `sync_join` seconds, or while a run is going on, is one run. One
    that another program's sync kept waiting for too long is asked for again.
    None runs while the vault isn't at its place: how it ended would be written there."""

    def __init__(self, config: EruditionConfig, limits: Limits, place: Place):
        self.config, self.limits, self.place = config, limits, place
        self.lock = threading.Lock()
        self.at_once = threading.Event()
        self.asked = False
        self.approved: str | None = None
        self.worker: threading.Thread | None = None

    def ask(self, push_access: str | None = None, at_once: bool = False) -> None:
        """`push_access`: the version of held access files the user saw."""
        with self.lock:
            self.asked, self.approved = True, push_access or self.approved
            if at_once:
                self.at_once.set()
            if self.worker is None:
                self.worker = threading.Thread(target=self._run, name="sync", daemon=True)
                self.worker.start()

    def _run(self) -> None:
        while True:
            self.at_once.wait(self.limits.sync_join)
            with self.lock:
                self.asked, approved, self.approved = False, self.approved, None
                self.at_once.clear()
            result = None if self.place.is_left() else syncing.sync(self.config, push_access=approved)
            with self.lock:
                if result is not None and result.lines == [syncing.BUSY]:
                    self.asked, self.approved = True, self.approved or approved
                if not self.asked:
                    self.worker = None
                    return

    def document(self, view: AccountView | None) -> dict[str, Any] | None:
        """How the last sync ended, or that one runs; None when none did or
        the vault isn't synced. An account learns that much and no more. One
        that ends or starts while this reads is said to run: the result read
        may be of the one before it, and the page asks again."""
        ran_before = self.worker is not None
        last = syncing.last(self.config.vault_path)
        running = ran_before or self.worker is not None
        if view is None:
            document = dataclasses.asdict(last) if last else {"at": None, "lines": [], "files": [], "version": ""}
            return {**document, "state": "syncing"} if running else document if last else None
        if running:
            return {"state": "syncing", "at": last.at if last else None}
        if last is None or last.state == "off":
            return None
        return {"state": "synced" if last.state == "synced" else "failed", "at": last.at}

    def finish(self, within: float) -> None:
        """Let a change that was just made still go out."""
        worker = self.worker
        self.at_once.set()
        if worker is not None:
            worker.join(within)


def _personal_env() -> dict[str, str]:
    """This environment without the account and settings of the shell the
    server runs in. The machine's name stays: it isn't an account's."""
    return {name: value for name, value in os.environ.items()
            if name == "ERUDITION_HOST" or not name.startswith(("CLAUDE_CONFIG_DIR", "ERUDITION_"))}


def _age(stamp: str) -> float:
    then = dt.datetime.strptime(stamp, doctor.CACHE_TIME).replace(tzinfo=dt.timezone.utc)
    return (dt.datetime.now(dt.timezone.utc) - then).total_seconds()


class Address:
    """The port a vault's page keeps, in `ui-address.json`, so that a tab
    finds the server that comes back, and beside it the vault's folder."""

    def __init__(self, vault: Path):
        self.vault, self.path = vault, vault / WORKDIR / door.ADDRESS
        try:
            said, self.is_known = json_to_change(self.path), True
        except Held:
            said, self.is_known = {}, False
        port, self.named = said.get("port"), said.get("vault")
        self.kept = port if type(port) is int and port in PORTS else None

    def ports(self, leaving: Callable[[], bool] = lambda: False) -> Iterator[int]:
        """`door.in_turn`, and at last 0, whichever is free."""
        yield from door.in_turn(self.vault, self.kept, PORTS, leaving)
        yield 0

    def keep(self, port: int) -> None:
        """Keep the port the server got, unless none of the range was free or
        another one may be kept, in a file that couldn't be read. When only
        the vault's name is missing and the file is held, the next start
        writes it: the tabs find this server without it."""
        before, here = self.kept, os.path.abspath(self.vault)
        if port in PORTS:
            self.kept = port
        if not self.is_known or (self.kept, here) == (before, self.named):
            return
        try:
            write_atomic(self.vault, self.path, json.dumps({"port": self.kept, "vault": here}) + "\n")
        except PermissionError:
            if self.kept != before or self.named is not None:
                raise
            return
        self.named = here
        if before and self.kept != before:
            print(f"erudition ui: port {before} is taken by another program; the page is at {self.kept} from now on.",
                  file=sys.stderr, flush=True)


def _begin_as_a_copy(vault: Path) -> None:
    """Remove what a copy has of the page of the vault that it was made from:
    its server, the keys to it, and the machines that may open it or that it
    may open. The file that says whose they are goes last, so that whoever
    was stopped halfway begins again. The caller holds the start's lock. A new
    file with logins, secrets or addresses joins the list."""
    for name in (STATE, LOGINS, door.SWITCH, door.PAIRED, door.ADDRESS):
        (vault / WORKDIR / name).unlink(missing_ok=True)


def _take_the_first_refusal(knocking: socket.socket) -> None:
    """Has a connect of `knocking` fail at the first refusal. A Windows that
    can't be told so goes on trying."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        # platform: SIO_TCP_INITIAL_RTO with TCP_INITIAL_RTO_PARAMETERS: the usual time for an answer, and no second try. Python's own `ioctl` doesn't know it.
        said, written = struct.pack("HBx", 0xFFFF, 0xFE), wintypes.DWORD()
        ioctl = ctypes.WinDLL("ws2_32").WSAIoctl
        ioctl.argtypes = [ctypes.c_size_t, wintypes.DWORD, ctypes.c_char_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                          ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p, ctypes.c_void_p]
        ioctl(knocking.fileno(), 0x98000011, said, len(said), None, 0, ctypes.byref(written), None, None)


def _knock(port: int, within: float = _KNOCK_SECONDS) -> socket.socket:
    """A connection to `port`, or OSError when nobody takes it."""
    knocking = socket.socket()
    try:
        _take_the_first_refusal(knocking)
        knocking.settimeout(within)
        knocking.connect((LOOPBACK, port))
        return knocking
    except BaseException:
        knocking.close()
        raise


def _is_held(port: int) -> bool:
    """Whether a program takes the connections to `port`: for whoever only
    knocks there. On Windows a plain connection to a port that nobody listens
    on takes 2 s to fail, and a second one after the knock can hang on a
    server that just ended."""
    try:
        _knock(port).close()
        return True
    except TimeoutError:
        # platform: a listener whose queue is full gives no answer; on Windows it refuses, and no answer is a port nobody listens on, where the first refusal couldn't be taken
        return sys.platform != "win32"
    except OSError:
        return False


def _is_kept(port: int) -> bool:
    """Whether a program has `port` for itself though it refuses connections.
    The trial takes the port for a moment, in which a server that is just
    starting would find it taken."""
    if sys.platform == "win32":
        with socket.socket() as trial:
            # platform: a listener whose queue is full refuses on Windows as a port nobody listens on does; only the bind tells them apart.
            trial.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                trial.bind((LOOPBACK, port))
            except OSError:
                return True
    return False


def _leaving(state: dict[str, Any], limits: Limits) -> Callable[[], bool]:
    """Whether the server that `ui.json` named may still give its port back:
    its process runs, and `port_wait` seconds aren't over."""
    until = time.monotonic() + limits.port_wait
    return lambda: time.monotonic() < until and _runs(state)


def _runs(state: dict[str, Any]) -> bool:
    """Whether the process of the server that `ui.json` named runs on this
    machine. One that only has its number began at another time; a release
    before 0.25.0 wrote none, and one that may not be opened may be it. One in
    WSL has its number there, and is reached from Windows all the same."""
    pid, began = state.get("pid"), state.get("began")
    return type(pid) is int and 0 < pid < 2**31 and logline._pid_alive(pid) and (
        began is None or updates.process_began(pid) in (began, None, updates.NOT_OURS))


def _reach(state: dict[str, Any], within: float) -> socket.socket | None:
    """A connection to the server that `ui.json` named, None when it takes
    none `within` seconds. One that was killed is known at once by its process."""
    until = time.monotonic() + within
    while True:
        try:
            return _knock(state["port"], _KNOCK_SECONDS if sys.platform == "win32" else within)
        except OSError:
            # platform: Windows refuses a connection also when a listener's queue is full, so there a server that runs is knocked at again.
            if sys.platform != "win32" or not _runs(state) or time.monotonic() > until:
                return None
        time.sleep(0.05)


@dataclass(frozen=True)
class Login:
    """Whose a link or a key is, and the thread it was made for."""

    account: str
    thread: str | None = None


@dataclass(frozen=True)
class KeptLogin:
    """What a key opens and until when, in the wall clock's seconds, at the
    `port` it was given at; or, as `is_link`, what a link gives a key for that
    nobody used yet. `restored`: an earlier server gave it, or the link it is
    from. One with a `visit` was given at the door, to another machine."""

    login: Login
    until: float
    port: int
    restored: bool = False
    is_link: bool = False
    visit: door.Visit | None = None

    def lives(self, now: float, port: int, limits: Limits) -> bool:
        """Whether the key opens something `now` at `port`. No tab can use it
        at another port, but a program that had the old one may hold it. One
        that would outlast a login made now is from before the clock was set
        back."""
        return self.port == port and now < self.until <= now + (limits.thread_login if self.is_link else limits.kept_login)


class LoginFile:
    """`ui-logins.json`: every login by its key's hash, and every link nobody
    used yet by its token's, so that they outlive the server that made them.
    Each is 256 random bits, so its hash opens nothing; only the key itself
    does, and that is in its tab alone."""

    def __init__(self, path: Path):
        self.path = path

    def read(self) -> dict[str, KeptLogin]:
        """None, and one line on stderr, when the file can't be read."""
        try:
            entries = json.loads(dailynote.read_text(self.path))
            if not isinstance(entries, list):
                raise ValueError("not a list")
            return dict(map(self._entry, entries))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
            print(f"erudition ui: the logins kept in {self.path.name} can't be read ({type(exc).__name__}); every tab logs in again.",
                  file=sys.stderr, flush=True)
            return {}

    @staticmethod
    def _entry(entry: dict[str, Any]) -> tuple[str, KeptLogin]:
        hash, account, thread, until, port = (entry[name] for name in ("hash", "account", "thread", "until", "port"))
        if not isinstance(hash, str) or not re.fullmatch(r"[0-9a-f]{64}", hash) or not isinstance(account, str) or not account \
                or not isinstance(thread, str | None) or type(until) not in (int, float) or type(port) is not int:
            raise ValueError("not a login")
        said = entry.get("visit")
        visit = None if said is None else door.Visit(*(said[name] for name in ("pairing", "visitor", "page", "vault")))
        if visit and not all(isinstance(value, str) for value in dataclasses.astuple(visit)):
            raise ValueError("not a visit")
        return hash, KeptLogin(Login(account, thread), until, port, restored=True, is_link=entry.get("link") is True, visit=visit)

    def write(self, logins: dict[str, KeptLogin]) -> None:
        """A file that can't be replaced is removed: a login that just ended
        must not come back with the next server, and tabs can log in again."""
        text = json.dumps([{"hash": hash, "account": kept.login.account, "thread": kept.login.thread, "until": kept.until, "port": kept.port,
                            **({"link": True} if kept.is_link else {}),
                            **({"visit": dataclasses.asdict(kept.visit)} if kept.visit else {})} for hash, kept in logins.items()])
        try:
            write_private(self.path, text)
        except OSError as exc:
            print(f"erudition ui: the logins can't be kept ({type(exc).__name__}); a restart ends them.", file=sys.stderr, flush=True)
            with contextlib.suppress(OSError):
                self.path.unlink(missing_ok=True)


@dataclass(frozen=True)
class Page:
    """An open page that last said so at `seen`; `is_elsewhere` on another machine."""

    login: Login
    seen: float
    is_elsewhere: bool = False


_Sent = tuple[int, str, bytes, dict[str, str] | None]
"""An answer as `Handler._send` takes it."""


@dataclass(eq=False)
class Change:
    """Something that a page asked for by an id, with what the asker could see
    then. `sent` is what it was answered: None while it is at work, and for
    good where it got no answer or that isn't kept any more."""

    what: str
    view: AccountView | None
    is_over: threading.Event = field(default_factory=threading.Event)
    sent: _Sent | None = None


class Answers:
    """The last changes of each login, by the ids its page gave them, so that
    one whose answer was lost is done once however often it is asked for. They
    are in memory only, where an id is known longer than a large answer."""

    def __init__(self) -> None:
        self._changes: dict[tuple[str, str], Change] = {}
        self._lock = threading.Lock()

    def change(self, login: str, id: str, what: str, view: AccountView | None) -> tuple[Change, bool]:
        """The change with this id, and whether it is asked for the first time."""
        with self._lock:
            known = self._changes.get((login, id))
            if known:
                return known, False
            new = self._changes[login, id] = Change(what, view)
            own = [key for key in self._changes if key[0] == login]
            for key in own[:-ANSWERS_KEPT]:
                if self._changes[key].is_over.is_set():
                    del self._changes[key]
            return new, True

    def over(self, change: Change, sent: _Sent | None) -> None:
        """The newest answers are kept, as far as there is room for them."""
        with self._lock:
            change.sent = sent
            room = ANSWERS_BYTES
            for kept in reversed(self._changes.values()):
                room -= len(kept.sent[2]) if kept.sent else 0
                if room < 0:
                    kept.sent = None
        change.is_over.set()

    def keep(self, logins: Collection[str]) -> None:
        """Those of every other login go."""
        with self._lock:
            self._changes = {key: change for key, change in self._changes.items() if key[0] in logins}


@dataclass
class Session:
    """Who may use the server at `port`, which pages are open, and when to
    stop. With a `file`, the logins and links are kept there too. A server in the
    `background` ends `unused` seconds after its last use, whatever page
    closed; one that was started in a terminal ends soon after its last page,
    and gives it back. None ends while it `stays`.

    The door's logins and links are kept beside the page's, each good at the
    port it was given at and no other, and for as long as it `may_visit`. What
    is asked `at` no port in particular is asked at the page's."""

    limits: Limits
    file: LoginFile | None = None
    background: bool = False
    port: int = 0
    clock: Callable[[], float] = lambda: time.time()
    control: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    links: dict[str, KeptLogin] = field(default_factory=dict)
    logins: dict[str, KeptLogin] = field(default_factory=dict)
    pages: dict[str, Page] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)
    stopped: threading.Event = field(default_factory=threading.Event)
    handed_over: bool = False
    deadline: float = 0
    may_visit: Callable[[KeptLogin], bool] = lambda kept: False
    stays: Callable[[], bool] = lambda: False
    answers: Answers = field(default_factory=Answers)

    def __post_init__(self) -> None:
        self.deadline = self._time_left(self.limits.no_page)

    def _time_left(self, in_a_terminal: float) -> float:
        return time.monotonic() + (self.limits.unused if self.background else in_a_terminal)

    def used(self) -> None:
        """Someone logged in asked for something."""
        if self.background:
            self.deadline = self._time_left(0)

    def outlives_its_pages(self) -> None:
        """Another machine's page was opened from one of these, and Back has
        to find this server: it stays as one in the background does."""
        with self.lock:
            self.background = True
            self.deadline = self._time_left(0)

    def new_token(self, account: str, thread: str | None = None, visit: door.Visit | None = None, at: int | None = None) -> str:
        """A login token for `account`, and time for the browser to use it.
        The agent of a thread may get to its link later."""
        token = secrets.token_urlsafe(32)
        until = self.clock() + (self.limits.thread_login if thread else self.limits.login)
        with self.lock:
            self._must_be_ours()
            self.links[hash_of(token)] = KeptLogin(Login(account, thread), until, self.port if at is None else at, is_link=True, visit=visit)
            self._write()
            self.deadline = max(self.deadline, self._time_left(self.limits.no_page))
        return token

    def log_in(self, token: str, at: int | None = None) -> tuple[str, Login] | None:
        """A new key for a token that is still good, which it uses up. At
        another port than its own a token is unknown, and stands."""
        with self.lock:
            self._must_be_ours()
            link = self.links.get(hash_of(token))
            if link is None or not self._is_at(link, at):
                return None
            del self.links[hash_of(token)]
            if not self._lives(link):
                return None
            key = secrets.token_urlsafe(32)
            self.logins[hash_of(key)] = KeptLogin(link.login, self.clock() + self.limits.kept_login, link.port, link.restored, visit=link.visit)
            self._write()
            return key, link.login

    def restore(self, is_over: Callable[[Login], bool]) -> None:
        """Take over the living logins and links an earlier server left, but
        for those `is_over` says ended while none ran."""
        if self.file is None:
            return
        found = self.file.read()
        with self.lock:
            living = {hash: kept for hash, kept in found.items() if self._lives(kept) and not is_over(kept.login)}
            self.logins = {hash: kept for hash, kept in living.items() if not kept.is_link}
            self.links = {hash: kept for hash, kept in living.items() if kept.is_link}
            if len(living) != len(found):
                self._write()

    def _write(self) -> None:
        if self.file is not None and not self.handed_over:
            self.file.write(self.logins | self.links)

    def hand_over(self) -> None:
        """This server ends, and the next one may already run with the logins
        in the file: from here on none is given, none ended, nothing written."""
        with self.lock:
            self.handed_over = True

    def _must_be_ours(self) -> None:
        """The caller holds the lock."""
        if self.handed_over:
            raise Refused(503, "This server is stopping. Try again.")

    def _keep(self, stays: Callable[[str, KeptLogin], bool]) -> None:
        """End the logins and links that don't stay, here and in the file; the
        caller holds the lock."""
        logins, links = ({hash: kept for hash, kept in held.items() if stays(hash, kept)} for held in (self.logins, self.links))
        if (len(logins), len(links)) != (len(self.logins), len(self.links)):
            self.logins, self.links = logins, links
            self.answers.keep(logins)
            self._write()

    def change(self, login: str, id: str, what: str, view: AccountView | None) -> tuple[Change, bool]:
        """`Answers.change`, for a login that still lives."""
        with self.lock:
            if login not in self.logins:
                raise Refused(403, _LOGGED_OUT, "login")
            return self.answers.change(login, id, what, view)

    def _lives(self, kept: KeptLogin) -> bool:
        if kept.visit is None:
            return kept.lives(self.clock(), self.port, self.limits)
        return kept.lives(self.clock(), kept.port, self.limits) and self.may_visit(kept)

    def _is_at(self, kept: KeptLogin, at: int | None) -> bool:
        return kept.port == (self.port if at is None else at)

    def end_visits(self) -> None:
        """The door closes for every other machine."""
        with self.lock:
            self._keep(lambda hash, kept: kept.visit is None)

    def _end_old_ones(self) -> None:
        self._keep(lambda hash, kept: self._lives(kept))

    def kept(self, hash: str | None, at: int | None = None) -> KeptLogin | None:
        """None for the hash of a key that no server of this vault gave there, or whose login ended."""
        with self.lock:
            self._end_old_ones()
            found = self.logins.get(hash or "")
            return found if found and self._is_at(found, at) else None

    def login_of(self, key: str | None, at: int | None = None) -> Login | None:
        """What a key was given for."""
        kept = self.kept(hash_of(key or ""), at)
        return kept.login if kept else None

    def _known(self, id: str, at: int | None) -> str | None:
        """The whole hash of the living login that a tab named by its `id`."""
        with self.lock:
            self._end_old_ones()
            return next((hash for hash, kept in self.logins.items() if hash[:ID_DIGITS] == id and self._is_at(kept, at)), None)

    def proof(self, id: str, nonce: str, origin: str, at: int | None = None) -> str | None:
        """What only a server that knows the login can answer to `nonce`, and
        only for the address it is at; None for a login it doesn't know."""
        known = self._known(id, at)
        return proof(known, nonce, origin) if known else None

    def says(self, word: str, said: str, origin: str, at: int | None = None) -> str | None:
        """The hash of the login whose tab says that it is `leaving` or
        `standing`: without its key, which waits for a proof, but by its id and
        a value that it made for that word and this address."""
        id, _, value = said.partition(" ")
        known = self._known(id, at)
        return known if known and same(value, proof(known, word, origin)) else None

    def bound(self, account: str, thread: str) -> None:
        """`account` works in `thread` now: its agent shares that thread's
        browser, so the links, keys and pages other accounts have there end."""
        def stays(login: Login) -> bool:
            return login.thread != thread or login.account == account

        with self.lock:
            self._must_be_ours()
            self._keep(lambda hash, kept: stays(kept.login))
            self.pages = {id: page for id, page in self.pages.items() if stays(page.login)}

    def seen(self, page: str | None = None, login: Login | None = None, is_elsewhere: bool = False) -> None:
        """A logged-in page asked for something, so one is open."""
        with self.lock:
            if page and login:
                self.pages[page] = Page(login, time.monotonic(), is_elsewhere)
            self.deadline = self._time_left(self.limits.idle)

    def sign_out(self, key: str | None) -> None:
        """The key opens nothing more; a reload's goodbye keeps it."""
        self.end(hash_of(key or ""))

    def end(self, ended: str) -> None:
        with self.lock:
            self._must_be_ours()
            self._keep(lambda hash, kept: hash != ended)

    def closed(self, page: str) -> None:
        with self.lock:
            self.pages.pop(page, None)
            if not self.pages:
                self.deadline = self._time_left(self.limits.bye)

    def has_pages(self) -> bool:
        with self.lock:
            return bool(self._open_pages())

    def _open_pages(self) -> list[Page]:
        """A page that crashed never says goodbye, so a silent one doesn't count."""
        since = time.monotonic() - self.limits.page_silent
        return [page for page in self.pages.values() if page.seen > since]

    def is_open(self, login: Login) -> bool:
        """Whether a page is open here for the account in the thread, or its
        login lives: its tab then finds the server by itself."""
        with self.lock:
            self._end_old_ones()
            known = [kept.login for kept in self.logins.values()] + [page.login for page in self._open_pages() if not page.is_elsewhere]
            return login in known

    def _ends(self) -> float:
        """A link given to a thread's agent is good until it runs out."""
        since = time.monotonic() - self.clock()
        return max([self.deadline, *(since + link.until for link in self.links.values() if link.login.thread)])

    def wait(self) -> None:
        """Until told to stop or no page is left, looked at every `tick`. A jump
        of the wall clock means the machine slept, so the pages had no chance
        to ask."""
        wall = time.time()
        # platform: a Ctrl-C that comes while Event.wait lets go of its lock or takes it back leaves it as RuntimeError("release unlocked lock"); time.sleep has no lock, and on Windows a Ctrl-C ends it at once.
        while not self.stopped.is_set():
            time.sleep(self.limits.tick)
            now = time.time()
            with self.lock:
                if now - wall > self.limits.clock_jump:
                    self.deadline = self._time_left(self.limits.idle)
                self._end_old_ones()
                is_unused = time.monotonic() > self._ends()
            if is_unused and not self.stays():
                return
            wall = now


class _Listener(ThreadingHTTPServer):
    """One of the two that the page's server listens with. The requests of
    both count as its own."""

    daemon_threads = True
    block_on_close = False
    # platform: on macOS and Linux a port that just closed can't be bound for a while without SO_REUSEADDR, which there still refuses a second listener at the same address; on Windows that option lets a second program take the port, so there SO_EXCLUSIVEADDRUSE is set instead (server_bind).
    allow_reuse_address = sys.platform != "win32"
    allow_reuse_port = False
    # platform: a browser opens a connection per script at once; macOS resets those beyond the queue, which is 5 by default.
    request_queue_size = 128

    def __init__(self, handler: Callable[[Any, Any, Any], BaseHTTPRequestHandler], page: Server, ports: Iterable[int]):
        """Listens on the first of `ports` that is free."""
        super().__init__((LOOPBACK, 0), handler, bind_and_activate=False)
        self.page = page
        self._listen(ports)

    def _listen(self, ports: Iterable[int]) -> None:
        taken: OSError | None = None
        for port in ports:
            self.server_address = (LOOPBACK, port)
            try:
                # platform: macOS lets a server listen on 127.0.0.1 beside another program's listener on every address, so that a port can be bound doesn't say it is free.
                if port and _is_held(port):
                    raise OSError(errno.EADDRINUSE, "another program answers there")
                self.server_bind()
                self.server_activate()
                return
            except OSError as exc:
                taken = exc
                self.socket.close()
                self.socket = socket.socket(self.address_family, self.socket_type)
        self.socket.close()
        raise taken or OSError("no port to listen on")

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # platform: HTTPServer.server_bind asks DNS for this machine's name, which takes seconds on some networks.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = LOOPBACK, self.server_address[1]

    def process_request(self, request: Any, client_address: Any) -> None:
        with self.page.idle:
            self.page.busy += 1
        super().process_request(request, client_address)

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self.page.idle:
                self.page.busy -= 1
                self.page.idle.notify_all()

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A browser that hung up mid-answer is no error to report."""


class _Entrance:
    """The door's listener, which opens, moves and closes while the page's
    goes on. It answers nobody before the server `serves`."""

    def __init__(self, page: Server):
        self._page = page
        self._listener: _Listener | None = None
        self._is_serving = False
        self._lock = threading.RLock()

    @property
    def port(self) -> int | None:
        listener = self._listener
        return listener.server_port if listener else None

    def open(self, port: int) -> None:
        with self._lock:
            self.close()

            def answer(request: Any, client_address: Any, _: Any) -> BaseHTTPRequestHandler:
                return DoorHandler(request, client_address, self._page, port)

            self._listener = _Listener(answer, self._page, [port])
            if self._is_serving:
                self._serve(self._listener)

    def serves(self) -> None:
        with self._lock:
            if self._listener is not None and not self._is_serving:
                self._serve(self._listener)
            self._is_serving = True

    def _serve(self, listener: _Listener) -> None:
        threading.Thread(target=listener.serve_forever, args=(0.1,), name="door http", daemon=True).start()

    def close(self) -> None:
        with self._lock:
            listener, self._listener = self._listener, None
            if listener is not None:
                if self._is_serving:
                    listener.shutdown()
                listener.server_close()


class Server(_Listener):
    def __init__(self, config: EruditionConfig, limits: Limits, doctor_command: tuple[str, ...], ports: Iterable[int] = (0,),
                 background: bool = False, started_as: str = "", way: door.Way | None = None, leaving: Callable[[], bool] = lambda: False):
        """Listens on the first of `ports` that is free, and at the door when
        its switch is on. `started_as`: the account whose session or terminal
        started it, for good. `way`: how it reaches other machines; a test's
        own, or the real one. `leaving`: whether the server before this one
        may still give the door's port back."""
        self.busy, self.idle = 0, threading.Condition()
        super().__init__(Handler, self, ports)
        self.config, self.limits, self.started_as = config, limits, started_as
        self.place = Place(config.vault_path, config.manifest_path)
        self.locks = access.LockCache(config.vault_path)
        self.session = Session(limits, LoginFile(config.vault_path / WORKDIR / LOGINS), background, self.server_port, may_visit=self._may_visit)
        self.revoked: dict[str, str] = {}
        """The account of each login that ended with it, by the key's hash: a
        tab asks for several things at once, and each is told why."""
        self.offered: set[tuple[str, str]] = set()
        """Each account with the ids of the drafts it had and asked to end: a
        tab that closes asks once more, and that is no refusal."""
        self.doctor = Doctor(config, limits, doctor_command)
        self.newest = updates.DailyLook(config.vault_path, limits.version_look)
        self.syncer = Syncer(config, limits, self.place)
        self.threads = threadpage.Threads(config)
        self.t3 = T3Watch(self.threads, limits)
        self.warmer = SplitWarmer(self.threads.split, limits)
        self.access_desk = accesspage.Desk(config.vault_path, limits.access_plan, self._send_approved)
        self.documents = changes.Documents(config.vault_path, config.manifest_path)
        self.inputs = inputsread.Comparison(config, self.documents)
        self.counted = Counter({"documents sent": 0, "bytes sent": 0, "questions": 0, "pings": 0})
        self.counting = threading.Lock()
        self.remembered: dict[str, tuple[float, list[reader.Extra]]] = {}
        self.tidying = memoryuse.Tidying(config, self.documents)
        self.static = static_files()
        kind, page = self.static["index.html"]
        self.static["index.html"] = kind, page.replace(_VERSION_META % b"", _VERSION_META % html.escape(erudition.__version__).encode())
        way = way or door.Way()
        self.entrance = _Entrance(self)
        self.host = door.Host(config.vault_path, way.tailscale, self.entrance, self._why_unheard, self._tell_machines,
                              door.Limits(look=limits.door_look), lambda: self.session.clock(), PORTS)
        self.visitor = door.Visitor(config.vault_path, way, self.host.name)
        self.session.stays = lambda: self.host.is_on
        self.turns: dict[object, bool] = {}
        self.salt = secrets.token_bytes(16)
        self.rights: dict[str, tuple[access.AccessTable, str]] = {}
        self.host.begin(leaving)
        self.session.restore(self._ended_meanwhile)
        self.entrance.serves()

    def _may_visit(self, kept: KeptLogin) -> bool:
        """Whether a login that was given at the door may go on there."""
        return kept.visit is not None and kept.port == self.entrance.port and self.host.lives(kept.visit.pairing)

    def _why_unheard(self) -> str | None:
        try:
            return health.why_unheard(self.config.vault_path, Vault.of(self.config).manifest, self.config.manifest_path)
        except ManifestError as exc:
            return str(exc)

    def _tell_machines(self) -> None:
        """Whether this machine's page is open, and where, for the others."""
        try:
            is_news = health.publish_page(self.config.vault_path, Vault.of(self.config).manifest, self.config.manifest_path)
        except ManifestError as exc:
            raise OSError(str(exc)) from None
        if is_news:
            self.syncer.ask(at_once=True)

    @property
    def origin(self) -> str:
        return f"http://{LOOPBACK}:{self.server_port}"

    def _ended_meanwhile(self, login: Login) -> bool:
        """A login that ended while no server ran: its account left the lock,
        or another account's session started in its thread."""
        return self._has_left(login.account) or self._is_anothers_thread(login) is True

    def _has_left(self, account: str) -> bool:
        """Whether the lock holds the account no longer. One that can't be
        read doesn't say so."""
        if account == access.PERSONAL:
            return False
        lock = self.locks.get()
        return isinstance(lock, access.AccessTable) and account not in lock.accounts

    def _is_anothers_thread(self, login: Login) -> bool | None:
        """Whether the session that last started in the login's thread is of
        another account, whose agent sees the thread's tab. None when nobody
        can tell, since the lock that names the accounts can't be read."""
        vault = self.config.vault_path
        if login.thread is None:
            return False
        bound = threadpage.lookup(vault, login.thread, lock=self.locks.get())
        if bound is not None:
            return bound.account != login.account
        if not threadpage._file(vault, login.thread, ".json").exists():
            return False
        return True if isinstance(self.locks.get(), access.AccessTable) else None

    def login_of(self, hash: str | None, at: int) -> KeptLogin | None:
        """What the key with that hash opens at the port `at`. It ends when its account
        has left the lock. One an earlier server gave is judged at each
        request: this server heard of no session that started before it."""
        kept = self.session.kept(hash, at)
        if hash and kept and self._has_left(kept.login.account):
            self.revoked[hash] = kept.login.account
            self.session.end(hash)
        if self._has_left(self.revoked.get(hash or "", access.PERSONAL)):
            raise Refused(403, _NO_ACCESS, "access")
        if kept is None or not kept.restored:
            return kept
        taken = self._is_anothers_thread(kept.login)
        if taken is None:
            raise Refused(503, _WHOSE_THREAD)
        if taken:
            self.session.end(hash or "")
            return None
        return kept

    def may_change_access(self, login: Login) -> bool:
        """Whether `login` may see and change who may do what: only the
        owner's own, where the owner started the server, and never beside a
        thread whose agent may be another account's."""
        return self.started_as == login.account == access.PERSONAL and self._is_anothers_thread(login) is False

    def _send_approved(self, written: access_plan.Digests) -> None:
        """Syncs with the access files that an approval has just `written`,
        which the owner saw. What another program made of them since waits for
        a yes of its own. The approval stands whatever becomes of this."""
        version = None
        with contextlib.suppress(OSError, RuntimeError, ValueError, access_plan.AccessCliError):
            change = syncing._access_change(self.config, None)
            access_plan._refuse_unless(self.config.vault_path, written)
            version = change.version if change else None
        self.syncer.ask(version, at_once=True)

    def hello(self, body: dict[str, Any], origin: str, at: int) -> dict[str, Any]:
        """The proof a tab asks for before it sends its key to `origin`."""
        id, nonce = _text(body, "id", _ID_CHARS), _nonce(body)
        if not re.fullmatch(rf"[0-9a-f]{{{ID_DIGITS}}}", id):
            raise Refused(400, f"id is {ID_DIGITS} hex digits.")
        return {"version": erudition.__version__, "proof": self.session.proof(id, nonce, origin, at)}

    def visitors_token(self, account: str, visit: door.Visit) -> str | None:
        """A login of `account` for a tab of another machine, None for an
        account that has no access here."""
        try:
            self.view_of(account)
        except Refused:
            return None
        return self.session.new_token(account, visit=visit, at=self.entrance.port)

    @property
    def turns_to(self) -> bool | None:
        """What the switch is being set to at this moment."""
        return ([None, *self.turns.values()])[-1]

    def machines(self, body: dict[str, Any], login: Login) -> dict[str, Any]:
        """The switch and the paired machines. Who can't change them learns
        whether it is on, and of the machines those its account is used on.
        `turning` is what the switch is being set to at this moment, and
        `is_held` says that nobody can tell now which machines are paired."""
        state, may_change = self.host.state(), self.may_change_access(login)
        if may_change:
            return {"may_change": True, **state, "cannot": self._why_unheard(), "turning": self.turns_to,
                    "is_held": state["trouble"] == door.HELD and not state["paired"]}
        known = self._known_machines(self.view_of(login.account))
        return {"may_change": False, "on": state["on"], "paired": [{"name": one["name"]} for one in state["paired"] if one["name"] in known]}

    def _known_machines(self, view: AccountView | None) -> set[str]:
        """The vault's other machines that the viewer knows of."""
        listed = health.read_all(Vault.of(self.config), self.config.manifest_path, dt.datetime.now(dt.timezone.utc))
        return {machine.host for machine in listed if not machine.this_machine and (view is None or view.account in machine.accounts)}

    def turn_door(self, body: dict[str, Any], login: Login) -> dict[str, Any]:
        """Turn the switch; `why` says what stands against it, or is left to do."""
        on, why = body.get("on"), None
        if not isinstance(on, bool):
            raise Refused(400, "on is true or false.")
        turn = object()
        self.turns[turn] = on
        try:
            if on:
                try:
                    self.host.turn_on()
                except door.Cannot as exc:
                    why = str(exc)
            else:
                why = self.host.turn_off()
                self.session.end_visits()
        finally:
            del self.turns[turn]
        return {**self.machines(body, login), "why": why}

    def new_code(self, body: dict[str, Any], login: Login) -> dict[str, Any]:
        """A code to type at another machine, told this once."""
        try:
            return {"code": self.host.new_code(), "seconds": door.CODE_SECONDS, "why": None}
        except door.Cannot as exc:
            return {"code": None, "seconds": 0, "why": str(exc)}

    def unpair(self, body: dict[str, Any], login: Login) -> dict[str, Any]:
        """Remove a pairing; `why` says why it stays."""
        id, why = _text(body, "id", _ID_CHARS), None
        try:
            self.host.remove(id)
        except PermissionError:
            why = door.HELD
        except OSError as exc:
            why = f"That can't be saved ({exc.strerror or type(exc).__name__}). Try again."
        return {**self.machines(body, login), "why": why}

    def pair(self, body: dict[str, Any], login: Login) -> dict[str, Any]:
        """Pair this machine with the one that shows the code."""
        machine, code = _text(body, "machine", _ID_CHARS), _text(body, "code", _ID_CHARS)
        address = self._address_of(machine, None)
        answer = self.visitor.pair(machine, address, code) if address else door.Answer("off")
        return {"reason": answer.reason, "detail": answer.detail}

    def open_machine(self, body: dict[str, Any], login: Login) -> dict[str, Any]:
        """A link to another machine's page for the same account, or why there
        is none. A thread's tab gets none: the browser is its agent's too, and
        this machine can't end a login on the other (D20)."""
        machine, view = _text(body, "machine", _ID_CHARS), self.view_of(login.account)
        if login.thread is not None:
            raise Refused(403, _FROM_A_THREAD, "thread")
        address = self._address_of(machine, view)
        answer = self.visitor.open(machine, address, login.account, f"{self.origin}/", self.config.vault_path.name) if address else door.Answer("off")
        if answer.link:
            self.session.outlives_its_pages()
        return {"link": answer.link, "reason": answer.reason, "detail": answer.detail if view is None else None}

    def _address_of(self, machine: str, view: AccountView | None) -> str | None:
        """Where that machine says its page is; None when it isn't open. The
        page names a machine and is never told its address."""
        if machine not in self._known_machines(view):
            raise Refused(404, _NO_MACHINE)
        return health.pages(Vault.of(self.config), self.config.manifest_path).get(machine)

    def login_link(self, account: str, thread: str | None = None) -> str:
        """The token sits in the fragment, which a browser never sends."""
        return f"{self.origin}/#login={self.session.new_token(account, thread)}"

    def view_of(self, account: str) -> AccountView | None:
        """What `account` may see now, None for personal. The lock is looked
        at on each request, so a revoked account is out at its next one."""
        if account == access.PERSONAL:
            return None
        lock = self.locks.get()
        if not isinstance(lock, access.AccessTable) or account not in lock.accounts:
            raise Refused(403, _NO_ACCESS, "access")
        return AccountView(account, lock, self.config.vault_path)

    def tags(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """The tag each topic in `have` has now, "" for one with nothing to
        load: what the viewer may not have is answered as what isn't there. An
        account's page hears too when its rights are others than before."""
        have = body.get("have")
        if not isinstance(have, dict) or len(have) > TOPICS_A_QUESTION or not all(isinstance(tag, str) for tag in have.values()):
            raise Refused(400, f"have maps at most {TOPICS_A_QUESTION} topics to their tags.")
        for topic in have:
            self._builder(topic, view)
        self.tally(questions=1)
        self.newest.wanted()
        if view is None:
            self.doctor.look()
        look = self.documents.look(self._look_every())
        tags = {topic: self._tag(topic, view, look) for topic in have}
        again = self._after_t3(view)
        return {"tags": {topic: self._tag(topic, view, again) for topic in have} if again else tags, **self._rights(view)}

    def pinged(self, view: AccountView | None) -> dict[str, Any]:
        """What a tab that nobody uses is told each second, without a look at
        the vault: that its login stands, and by which rights."""
        self.tally(pings=1)
        return {"ok": True, **self._rights(view)}

    def _rights(self, view: AccountView | None) -> dict[str, str]:
        """`rights`, for an account: another text once it may see or do
        something else. It names nothing, nobody can work out from it what it
        was made of, and what changes for other accounts alone leaves it as it
        is."""
        if view is None:
            return {}
        table, told = self.rights.get(view.account, (None, ""))
        if table is not view.table:
            account = view.table.accounts[view.account]
            zones = {grant.zone: view.table.zones.get(grant.zone) for grant in account.grants}
            own = [dataclasses.replace(account, host_config_dirs={}), access.account_config_dir(view.table, view.account, host_key()), zones]
            told = hmac.new(self.salt, repr(own).encode(), "sha256").hexdigest()[:changes.TAG_DIGITS]
            self.rights[view.account] = view.table, told
        return {"rights": told}

    def _after_t3(self, view: AccountView | None) -> changes.Look | None:
        """The world with T3 Code's word on what a transcript just showed; None
        when nothing is asked, or no answer came in `t3_hold` seconds. The page
        loads a document that changed once in 1.5 s: told of the transcript
        first, it would show T3 Code's word that much later."""
        until, told = time.monotonic() + self.limits.t3_hold, None
        for thread, answered in self.t3.ask_at_once(view.account if view else None):
            if answered.wait(max(until - time.monotonic(), 0)):
                told = self.documents.look_again(("t3 code on", thread))
        return told

    def _look_every(self) -> float:
        """How old a look may be that answers a question. While things change
        a card would come too late with one of a second ago."""
        is_lively = time.monotonic() - self.documents.changed_at < self.limits.lively
        return min(self.limits.look_lively, self.limits.look_every) if is_lively else self.limits.look_every

    def _tag(self, topic: str, view: AccountView | None, look: changes.Look) -> str:
        try:
            return self.ask(topic, view, look).tag
        except (reader.NoNote, Refused):
            return ""
        except changes.NotBuilt as exc:
            return failed_tag(exc, view.account if view else access.PERSONAL)

    def ask(self, topic: str, view: AccountView | None, look: changes.Look | None = None, follows: bool = False) -> changes.Document:
        """The viewer's document of `topic`, kept or built now. That there is
        none for the viewer is kept as well, and raised as its builder did.
        One that `follows` from a question's answer is as the question found
        it, or newer: every open page loads what changed at that moment, and
        one look serves them."""
        viewer, table, build = view.account if view else access.PERSONAL, view.table if view else None, self._builder(topic, view)
        document = (self.documents.ask_after(viewer, topic, table, build, self.limits.look_lively) if follows
                    else self.documents.ask(viewer, topic, table, build, look))
        if refused := document.beside.get("refused"):
            raise refused.with_traceback(None)
        if topic in ("home", "active"):
            self.warmer.want(document.beside.get("rows", []), view)
        return document

    def _builder(self, topic: str, view: AccountView | None) -> changes.Builder:
        kind, _, about = topic.partition(":")
        whole = {"home": self._home, "active": self._active, "objectives": self._objectives, "memories": self._memories_listed,
                 "memory-tidy": self._to_tidy, "look": self._look, "install": self._install}.get(topic)
        by_kind: dict[str, Callable[[changes.Sources, AccountView | None, str], dict[str, Any]]] = {
            "thread": self._thread, "project": self._project, "settings": self._thread_settings, "note": self._note}
        of_one = by_kind.get(kind) if about else None
        if whole is None and of_one is None:
            raise Refused(400, f"There's no topic {topic[:64]}.")

        def build(sources: changes.Sources) -> dict[str, Any]:
            seeing = _reading(view, sources)
            try:
                return whole(sources, seeing) if whole else of_one(sources, seeing, about) if of_one else {}
            except (reader.NoNote, Refused) as exc:
                sources.to_load, sources.beside["refused"] = False, exc.with_traceback(None)
                return {}

        return build

    def home_document(self, view: AccountView | None, visit: bool, follows: bool = False) -> changes.Document:
        """The home document. Without a `visit` (the rail's poll) nothing is
        recorded of what it showed; a visit is, also when the document was
        kept, and the document says what is new since."""
        if view is None:
            self.doctor.start_if_old()
        document = self.ask("home", view, follows=follows)
        shown = document.beside.get("log lines")
        if not visit or shown is None:
            return document
        seen = home.SeenStore(self.config.vault_path, view.account if view else access.PERSONAL)
        seen.visit(shown, dt.datetime.now().astimezone())
        with contextlib.suppress(OSError):
            self._memories(view).purge()
        return self.ask("home", view, self.documents.look_again(seen.source))

    def refresh(self, view: AccountView | None) -> changes.Document:
        document = self.home_document(view, visit=True)
        if view is not None:
            return document
        self.doctor.start_if_failed(document.content)
        return self.ask("home", view) if self.doctor.running else document

    def _home(self, sources: changes.Sources, view: AccountView | None) -> dict[str, Any]:
        """The home document, as the last visit left what is new. A doctor
        run that ends during the build may have written a result it missed:
        it was named as running, so the document is old at the next look."""
        vault, viewer = self.config.vault_path, view.account if view else access.PERSONAL
        seen = home.SeenStore(vault, viewer, record=False)
        running, problem = (False, None) if view else sources.value("doctor", lambda: (self.doctor.running, self.doctor.problem))
        document = home.build(self.config, sources.now, seen, view, lambda: self._live(view, sources), sources)
        sources.beside["log lines"] = seen.shown
        document |= {"sync": self._synced(view, sources), "settings": self._settings(view, sources), "doctor_running": running}
        if problem and document["health"]["state"] == "ok":
            document["health"]["message"] = problem
        if view is None:
            sources.file(vault / WORKDIR / threadpage.COUNTS)
            document["counts"] = threadpage.counts(vault, viewer, sources.now.date())
            document["access_here"] = self.started_as == access.PERSONAL
            if document["access_here"]:
                document["access_mark"] = accesspage.mark(vault, self.config.manifest_path, sources)
            if door.RELEASED:
                document["machines_mark"] = self._machines_mark(sources)
        return document

    def _machines_mark(self, sources: changes.Sources) -> str:
        """Another word once the owner's `machines` may say something else. It
        tells nothing but that, since another machine's page has it too."""
        found = sources.stamp(self.host.book.path), sources.value(
            "the machine pages", lambda: (self.host.trouble, self.turns_to, {**(self.host.code or {}), "left": None}))
        return hashlib.blake2b(repr(found).encode(), key=self.salt, digest_size=8).hexdigest()

    def _live(self, view: AccountView | None, sources: changes.Sources) -> home.Live:
        """What the rail and Waiting on you read beside the vault."""
        problems: list[dict[str, str]] = []
        rows = self._rows(view, sources, problems)
        store = home.MarkStore(self.config.vault_path, view.account if view else access.PERSONAL)
        sources.file(store.path)
        return home.Live(rows, self._questions(rows, view, sources), self._memories(view, sources=sources).known(),
                         store.read(), problems, store.decided())

    def _rows(self, view: AccountView | None, sources: changes.Sources,
              problems: list[dict[str, str]] | None = None) -> list[dict[str, Any]]:
        rows = self.threads.active(view, self._settings(view, sources), sources.now, self._word(sources), problems, sources)
        sources.beside["rows"] = rows
        listed = {row["thread"] for row in rows}
        for bound in self.threads._bound(view, sources):
            if bound.thread in listed and (stamp := sources.file(bound.transcript)):
                self.t3.follow(bound, stamp, functools.partial(self.threads._record, bound, sources))
        return rows

    def _questions(self, rows: list[dict[str, Any]], view: AccountView | None, sources: changes.Sources) -> dict[str, str | None]:
        """The open question's text of each of `rows` that waits."""
        return {row["thread"]: self.threads.question(row["thread"], view, self._word(sources)(row["thread"]), sources)
                for row in rows if row["state"] == "waiting"}

    def _word(self, sources: changes.Sources) -> Callable[[str], threadpage.T3Said | None]:
        """T3 Code's kept word on a thread, or that there is none any more,
        without its moment: the same word heard again changes nothing."""
        def undated(thread: str) -> threadpage.T3Said | None:
            said = self.t3.said(thread)
            return said.undated() if said else None

        return lambda thread: sources.value(("t3 code on", thread), lambda: undated(thread))

    def _synced(self, view: AccountView | None, sources: changes.Sources) -> dict[str, Any] | None:
        sources.value("a sync runs", lambda: self.syncer.worker is not None)
        sources.file(syncing._result_path(self.config.vault_path))
        return self.syncer.document(view)

    def _settings(self, view: AccountView | None, sources: changes.Sources) -> dict[str, threadpage.Setting]:
        sources.file(self.config.vault_path / WORKDIR / threadpage.SETTINGS)
        return threadpage.settings(self.config.vault_path, view.account if view else access.PERSONAL)

    def _active(self, sources: changes.Sources, view: AccountView | None) -> dict[str, Any]:
        """The viewer's working, waiting and lately idle threads, from kept
        data and the background refresh's word: it asks nothing."""
        problems: list[dict[str, str]] = []
        rows = self._rows(view, sources, problems)
        return {"threads": rows, "grouped": self._grouped(rows, view, sources, problems), "problems": problems}

    def _grouped(self, rows: list[dict[str, Any]], view: AccountView | None, sources: changes.Sources, problems: list[dict[str, str]],
                 project: str | None = None) -> list[dict[str, Any]]:
        """The groups of the viewer's threads (`Threads.grouped`) by what T3
        Code said last, of which only what it said of those threads is looked
        at. Without its groups Home still has its threads."""
        bounds = self.threads.bound_to(view, sources)
        threads = tuple(bounds)
        known = sources.value(("t3 groups", threads), lambda: self.t3.groups.known(threads, time.monotonic()))
        try:
            return self.threads.grouped(rows, bounds, known, view, problems, sources, project)
        except Exception as exc:  # noqa: BLE001
            problems.append({"part": "groups", "message": self.threads._reason(exc, view)})
            sources.part_failed(exc)
            return []

    def _thread(self, sources: changes.Sources, view: AccountView | None, thread: str) -> dict[str, Any]:
        document = self.threads.document(thread, view, sources.now, self._word(sources)(thread), self._settings(view, sources), sources)
        return {**document, "sync": self._synced(view, sources)}

    def _thread_settings(self, sources: changes.Sources, view: AccountView | None, thread: str) -> dict[str, Any]:
        return self.threads.context_settings(thread, view, sources)

    def _project(self, sources: changes.Sources, view: AccountView | None, path: str, page: int = 0) -> dict[str, Any]:
        rows: list[dict[str, Any]] = []

        def live() -> home.Live:
            rows.extend(self._rows(view, sources))
            return home.Live(rows, self._questions(rows, view, sources))

        try:
            document = project.document(self.config, path, view, sources.now, live, page, sources)
        except project.NotAProject as exc:
            raise Refused(400, str(exc)) from None
        return {**document, "grouped": self._grouped(rows, view, sources, [], document["path"])}

    def _note(self, sources: changes.Sources, view: AccountView | None, path: str) -> dict[str, Any]:
        """The note, where it lies, and the objectives to tick of a project's
        or an area's, None for any other. No project or area ends in `.MD`."""
        vault = self.config.vault_path
        rel, _ = reader._Files(vault, view, sources.scan).locate(path, reader._MARKDOWN)
        sources.file(vault / WORKDIR / _SEARCH_INDEX)
        note = reader.note(vault, rel, view, sources.scan)
        has_objectives = note["path"].endswith(".md") and any(name == "type" and value in _NOTE_TYPES for name, value in note["properties"])
        try:
            listed = objectives.read(vault, note["path"], view, sources.scan) if has_objectives else None
        except OSError as exc:
            raise reader.unreadable(exc) from None
        return {**note, "open": home.note_link(vault, note["path"])["open"], "objectives": listed}

    def _objectives(self, sources: changes.Sources, view: AccountView | None) -> dict[str, Any]:
        return project.all_objectives(self.config, view, sources.now, sources)

    def _memories_listed(self, sources: changes.Sources, view: AccountView | None) -> dict[str, Any]:
        """Every memory, the trash, and what is new since the viewer's mark."""
        problems: list[dict[str, str]] = []
        found, store = self._memories(view, problems, sources), home.MarkStore(self.config.vault_path, view.account if view else access.PERSONAL)
        sources.file(store.path)
        sources.folder(found.trash_dir)
        listing, trash = found.listing(), found.trash()
        for one in trash:
            sources.changes_at(dt.datetime.fromisoformat(one["deleted"]) + memories.KEEP + dt.timedelta(seconds=1))
        live = home.Live(memories=listing, marked=store.read(), decided=store.decided())
        new = home.new_since(self.config, sources.now, view, live, sources)
        return {"memories": listing, "left_out": found.left_out, "trash": trash, "new": new, "problems": problems}

    def _to_tidy(self, sources: changes.Sources, view: AccountView | None) -> dict[str, Any]:
        return self.tidying.answer(view, sources)

    def _look(self, sources: changes.Sources, view: AccountView | None) -> dict[str, Any]:
        sources.folder(self.config.vault_path / themes.FOLDER)
        return self._with_look(self._settings(view, sources), view)

    def _install(self, sources: changes.Sources, view: AccountView | None) -> dict[str, Any]:
        """The last install on this machine (`updates.install`), with the pin
        as Home has it, so that its line and this tell of the same."""
        vault = self.config.vault_path
        sources.file(vault / pins.PATH)
        declared = sources.scan.setup.declared if sources.scan else Vault.of(self.config)
        return updates.install(vault, declared.pin.version, view.account if view else access.PERSONAL, sources)

    def _look_now(self, view: AccountView | None) -> tuple[changes.Sources, AccountView | None]:
        """What an answer nobody keeps is made of, and the viewer with it."""
        sources = changes.Sources(self.documents.look())
        return sources, _reading(view, sources)

    def thread(self, body: dict[str, Any], view: AccountView | None, follows: bool = False) -> changes.Document:
        return self.ask(f"thread:{_text(body, 'thread', _THREAD_CHARS)}", view, follows=follows)

    def active(self, body: dict[str, Any], view: AccountView | None, follows: bool = False) -> changes.Document:
        return self.ask("active", view, follows=follows)

    def split(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        return {"split": self.threads.split(_text(body, "thread", _THREAD_CHARS), view)}

    def routine(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        return self.threads.routine(_text(body, "thread", _THREAD_CHARS), view)

    def unnamed(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        return self.threads.unnamed(_text(body, "thread", _THREAD_CHARS), _text(body, "at", _TIME_CHARS), view)

    def load_tree(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """How the thread's context came to hold what it holds, `tree` null
        for a thread without one."""
        session = self.threads.session(_text(body, "thread", _THREAD_CHARS), view)
        return {"tree": loadtree.document(self.config, session, view) if session else None}

    def context_settings(self, body: dict[str, Any], view: AccountView | None, follows: bool = False) -> changes.Document:
        return self.ask(f"settings:{_text(body, 'thread', _THREAD_CHARS)}", view, follows=follows)

    def change_setting(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        thread = _text(body, "thread", _THREAD_CHARS)
        kind, key, to = (_text(body, name, _ID_CHARS) for name in ("kind", "key", "state"))
        if kind not in ("server", "skill"):
            raise Refused(400, "kind is server or skill.")
        return self.threads.change_setting(thread, kind, key, to, view)

    def undo_setting(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        return self.threads.undo_setting(_text(body, "thread", _THREAD_CHARS), _text(body, "change", _ID_CHARS), view)

    def compact(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        return self.threads.compact(_text(body, "thread", _THREAD_CHARS), _text(body, "instructions", empty=True), view)

    def note(self, body: dict[str, Any], view: AccountView | None, follows: bool = False) -> changes.Document:
        return self.ask(f"note:{_text(body, 'path')}", view, follows=follows)

    def search(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        query, project, archive = body.get("query"), body.get("project"), body.get("archive", False)
        if not isinstance(query, str) or not isinstance(project, str | None) or not isinstance(archive, bool):
            raise Refused(400, "query is a text, project one or null, archive true or false.")
        sources, seeing = self._look_now(view)
        interface = Vault.of(self.config).interface
        return reader.search(self.config.vault_path, seeing, interface, query, project=project or None, archive=archive,
                             extra=self._memories_outside(view), scan=sources.scan)

    def project(self, body: dict[str, Any], view: AccountView | None, follows: bool = False) -> dict[str, Any] | changes.Document:
        """One project note as the project view reads it, with its listed
        threads; `page` is which twenty of its activity."""
        path, page = _text(body, "path"), body.get("page", 0)
        if not isinstance(page, int) or isinstance(page, bool) or page < 0:
            raise Refused(400, "page is a whole number from 0.")
        return self._project(*self._look_now(view), path, page) if page else self.ask(f"project:{path}", view, follows=follows)

    def decisions(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """Every decision of a project, of which its document has the newest."""
        path = _text(body, "path")
        sources, seeing = self._look_now(view)
        try:
            return project.decisions(self.config, path, seeing, sources)
        except project.NotAProject as exc:
            raise Refused(400, str(exc)) from None

    def roadmap(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """What the project's repo plans, `roadmap` null when it has none the
        viewer may see."""
        try:
            return {"roadmap": roadmap.document(self.config, _text(body, "path"), view)}
        except project.NotAProject as exc:
            raise Refused(400, str(exc)) from None

    def declared_inputs(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """What the project's note declares as inputs and how often each was
        read, `inputs` null when it declares none."""
        try:
            return {"inputs": self.inputs.document(_text(body, "path"), view)}
        except project.NotAProject as exc:
            raise Refused(400, str(exc)) from None

    def _memories_outside(self, view: AccountView | None) -> list[reader.Extra]:
        """The viewer's memories that aren't notes of the vault, kept for a
        moment: a search runs at every key."""
        viewer, now = view.account if view else access.PERSONAL, time.monotonic()
        read_at, kept = self.remembered.get(viewer, (0.0, []))
        if not read_at or now - read_at > self.limits.memories_kept:
            found = self._memories(view)
            kept = [(memory["id"], memory["title"], memory["where"], memory["text"])
                    for place in found.places() if place.rel is None
                    for path, data in found._items(place) for memory in [found._described(place, path, data)]]
            self.remembered[viewer] = (now, kept)
        return kept

    def _memories(self, view: AccountView | None, problems: list[dict[str, str]] | None = None,
                  sources: changes.Sources | None = None) -> memories.Memories:
        """The account's memories; with `problems`, each names the project
        its folder's sessions work on, as the account may see it, and the
        first project that can't be found goes to `problems`."""
        sources = sources or changes.Sources()
        lock = sources.lock
        folders = sources.value("config folders", lambda: threadpage.config_dirs(self.config.vault_path, view, lock))
        return memoryuse.Listed(self.config, folders, view,
                                 project_of=(lambda cwd: self._memory_project(cwd, view, problems, sources.scan))
                                 if problems is not None else None, sources=sources)

    def _memory_project(self, cwd: str, view: AccountView | None, problems: list[dict[str, str]],
                        scan: Scan | None = None) -> dict[str, str] | None:
        """None also when the project can't be found, as a thread's row does:
        the memory is still listed, and the failure is said once."""
        try:
            note = projectnote.project_of(self.config, cwd, view, scan)
        except Exception as exc:  # noqa: BLE001
            if not problems:
                problems.append({"part": "project", "message": self.threads._reason(exc, view)})
            return None
        return threadpage._project_row(note, view)

    def objectives(self, body: dict[str, Any], view: AccountView | None, follows: bool = False) -> dict[str, Any] | changes.Document:
        """Read, or with a `request` change, the objectives of a project or
        area note. Any other note is answered as one that isn't there. Without
        a `path` they are those of every project of the viewer."""
        if not body:
            return self.ask("objectives", view, follows=follows)
        path, request = _text(body, "path"), body.get("request")
        if not isinstance(request, dict | None):
            raise Refused(400, "request is an object.")
        if request is not None and view is not None:
            self._log_refusal(view, path)
        rel = access.normalise(path) or ""
        if not self._has_objectives(rel, view):
            raise reader.NoNote
        if request is None:
            sources, seeing = self._look_now(view)
            return objectives.read(self.config.vault_path, rel, seeing, sources.scan)
        return self._changed(objectives.change(self.config, rel, request, view, dt.datetime.now().date()), view)

    def capture(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """Add `text` to the viewer's inbox, once for each `id`."""
        id, text = _text(body, "id", _ID_CHARS), _text(body, "text", empty=True)
        try:
            return self._changed(capture.add(self.config, id, text, view, dt.datetime.now().astimezone()), view)
        except capture.BadText as exc:
            raise Refused(400, str(exc)) from None
        except capture.NoInbox as exc:
            refusals.record(self.config.vault_path, account=view.account if view else access.PERSONAL, action="write",
                            path=exc.path, zone=exc.zone, rule=exc.rule, surface="ui")
            raise Refused(403, "This account has no inbox to add to.") from None

    def _log_refusal(self, view: AccountView, path: str) -> None:
        """A change the account has no right to make, logged as over MCP."""
        decision = view.decision(path, "write")
        if not decision.allowed:
            refusals.record(self.config.vault_path, account=view.account, action="write", path=path, zone=decision.zone,
                            rule=decision.rule, surface="ui")

    def _has_objectives(self, rel: str, view: AccountView | None) -> bool:
        if view is not None and not view.may(rel, "read"):
            return False
        note = self.config.vault_path / rel
        try:
            return note.is_file() and lint.parse_frontmatter(reader._read(note))[0].get("type") in _NOTE_TYPES
        except OSError as exc:
            raise reader.unreadable(exc) from None
        except ValueError:
            return False

    def all_memories(self, body: dict[str, Any], view: AccountView | None, follows: bool = False) -> changes.Document:
        return self.ask("memories", view, follows=follows)

    def seen(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """Mark what is new as seen up to `at`, the newest memory the page
        showed, and `decided`, the newest decision day it showed, if any."""
        try:
            at = dt.datetime.fromisoformat(_text(body, "at", 64))
        except ValueError:
            raise Refused(400, "at is a time with its zone.") from None
        if at.tzinfo is None:
            raise Refused(400, "at is a time with its zone.")
        try:
            decided = dt.date.fromisoformat(_text(body, "decided", 10)) if body.get("decided") is not None else None
        except ValueError:
            raise Refused(400, "decided is a day, as 2026-03-10.") from None
        viewer = view.account if view else access.PERSONAL
        marked = home.MarkStore(self.config.vault_path, viewer).mark(at, dt.datetime.now().astimezone(), decided)
        return {"marked_at": marked.isoformat()}

    def change_memory(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        id, version = _text(body, "id", _ID_CHARS), _text(body, "version", _ID_CHARS)
        return self._memory_changed(view, id, lambda found: found.change(id, version, _text(body, "text", empty=True)))

    def delete_memory(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        id, version = _text(body, "id", _ID_CHARS), _text(body, "version", _ID_CHARS)
        return self._memory_changed(view, id, lambda found: found.delete(id, version))

    def undo_memory(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        undo = _text(body, "undo", _ID_CHARS)
        return self._memory_changed(view, undo, lambda found: found.undo(undo))

    def _memory_changed(self, view: AccountView | None, id: str, change: Callable[[memories.Memories], dict[str, Any]]) -> dict[str, Any]:
        def refused(why: str) -> None:
            if view is not None:
                refusals.record(self.config.vault_path, account=view.account, action="write", path=f"memory {id}"[:64],
                                zone=None, rule=why, surface="ui")

        try:
            answer = change(self._memories(view))
        except memories.NoMemory:
            refused("no such memory for this account")
            raise
        if answer["state"] == "refused":
            refused("not this account's memory, or its text isn't accepted")
        self.remembered.clear()
        return self._changed(answer, view)

    def memories_to_tidy(self, body: dict[str, Any], view: AccountView | None, follows: bool = False) -> changes.Document:
        """The viewer's memories that nearly repeat each other, and those that
        no thread of its opened."""
        if not follows:
            self.tidying.shelves.look_again()
        return self.tidying.put_in_order(view, self.ask("memory-tidy", view, follows=follows))

    def keep_memory(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any] | changes.Document:
        """Keep the memory or group `id` out of what there is to tidy, or no
        longer; `all` with false keeps none any longer."""
        keep = body.get("keep")
        if not isinstance(keep, bool):
            raise Refused(400, "keep is true or false.")
        if body.get("all") is True and not keep:
            return self.tidying.bring_back(view)
        return self.tidying.keep(view, _text(body, "id", _ID_CHARS), keep)

    def _changed(self, answer: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """The answer of a change: one that was made starts a sync, and an
        account reads fixed sentences."""
        if answer["state"] == "done":
            self.syncer.ask()
        if view is None or not answer["warnings"]:
            return answer
        if answer["state"] == "done":
            for warning in answer["warnings"]:
                home.scoped_error(self.config.vault_path, view.account, warning)
        return {**answer, "warnings": [_ACCOUNT_WARNINGS[answer["state"]]] if answer["state"] in _ACCOUNT_WARNINGS else []}

    def sync(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        push_access = body.get("push_access")
        if push_access is not None and view is not None:
            raise Refused(403, "Only the personal account pushes access files.")
        if not isinstance(push_access, str | None):
            raise Refused(400, "push_access is a version.")
        self.syncer.ask(push_access, at_once=True)
        return {"sync": self.syncer.document(view)}

    def upgrade(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """Installs the version `to` that a button named, in a process that
        stops this server and starts the new one, and answers with this
        machine's row as it is then, None when that can't be told."""
        to, vault = _text(body, "to", _ID_CHARS), self.config.vault_path
        pin = Vault.of(self.config).pin.version
        try:
            updates.begin(vault, pin, to, view is None, _personal_env(), lambda: view and self.view_of(view.account))
        except updates.NotOffered as exc:
            raise Refused(400, str(exc)) from None
        except updates.PersonalOnly:
            refusals.record(vault, account=view.account if view else access.PERSONAL, action="upgrade", path="", zone=None,
                            rule=f"back to {to}", surface="ui")
            raise Refused(403, "Only the personal account goes back to an older version.") from None
        try:
            return {"update": updates.row(vault, pin, view is None, changes.Sources())}
        except (OSError, ValueError):
            return {"update": None}

    def save_settings(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """Changes the named settings, and answers with all of them and the
        look they give."""
        unknown = [name for name in body if name not in threadpage.DEFAULTS]
        if unknown:
            raise Refused(400, f"There's no setting {unknown[0][:64]}.")
        wanted = dict(body)
        if not wanted:
            raise Refused(400, f"Name a setting: {', '.join(threadpage.DEFAULTS)}.")
        for name, value in wanted.items():
            if not threadpage.valid_setting(name, value):
                raise Refused(400, f"{name} is {threadpage.SETTING_RULES[name]}.")
        if "theme" in wanted and themes.find(self.config.vault_path, view, wanted["theme"]).id != wanted["theme"]:
            raise Refused(400, "There's no such theme.")
        viewer = view.account if view else access.PERSONAL
        return self._with_look(threadpage.save_settings(self.config.vault_path, viewer, wanted), view)

    def fold_group(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """Remember a group as open or folded. Any id is taken: whether T3
        Code has such a group is nothing an account is told here."""
        group, is_open = body.get("group"), body.get("open")
        if not isinstance(group, str) or not threadgroups.GROUP_ID.fullmatch(group):
            raise Refused(400, "group is the id of a group of T3 Code's.")
        if not isinstance(is_open, bool):
            raise Refused(400, "open is true or false.")
        threadpage.fold_group(self.config.vault_path, view.account if view else access.PERSONAL, group, is_open)
        return {"ok": True}

    def look(self, body: dict[str, Any], view: AccountView | None, follows: bool = False) -> changes.Document:
        """The account's theme in both appearances, the themes it may pick,
        and its settings."""
        return self.ask("look", view, follows=follows)

    def _with_look(self, kept: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """A kept theme the account may no longer use is named as the one it gets."""
        look = themes.look(self.config.vault_path, view, str(kept["theme"]), str(kept["accent"]))
        return {"settings": {**kept, "theme": look["theme"]}, "look": look}

    def count(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        what = body.get("what")
        if what not in threadpage.COUNTED:
            raise Refused(400, f"what is one of {', '.join(threadpage.COUNTED)}.")
        threadpage.count(self.config.vault_path, view.account if view else access.PERSONAL, what, dt.datetime.now().date())
        return {"ok": True}

    def drafts(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        answer = self.resolve_drafts(body, view)
        if answer["approved"] or answer["discarded"]:
            self.syncer.ask()
        return answer

    def resolve_drafts(self, body: dict[str, Any], view: AccountView | None) -> dict[str, Any]:
        """Approve, edit or discard drafts as the MCP tool does, and say
        what became of each id."""
        if view:
            return self._resolve_for(view, _DraftRequest.read(body))
        request = _DraftRequest.read(body)
        vault, ids = self.config.vault_path, [*request.approve, *request.discard]
        interface = Vault.of(self.config).interface
        if interface is None:
            raise Refused(400, "The vault declares no note interface.")
        today = dt.datetime.now().date()
        try:
            report = pending.resolve_pending(vault, interface, request.approve, request.discard, request.edits,
                                             home.DRAFT_DAYS, today, expected=request.expected)
        except TimeoutError:
            failed = dict.fromkeys(ids, _BUSY)
            return _draft_answer(pending.ResolveReport(failed=failed), [])
        report.hold_for_unread()
        warnings = [commit_write(vault, rel, "review") for rel in report.paths] if self.config.auto_commit else []
        return _draft_answer(report, [report.unrecorded, *warnings])

    def _resolve_for(self, view: AccountView, request: _DraftRequest) -> dict[str, Any]:
        """The same for an account that isn't personal. A draft it may not
        touch is answered as one that doesn't exist, and every reason is a
        fixed sentence."""
        vault, today = self.config.vault_path, dt.datetime.now().date()
        interface = Vault.of(self.config).interface
        if interface is None:
            raise Refused(400, "The vault declares no note interface.")

        share = pending.scope_review(vault, interface, view, request.approve, request.discard, request.edits, home.DRAFT_DAYS, today)
        self.offered |= {(view.account, id) for id in (*share.approve, *share.discard, *share.edits)}
        gone = list(dict.fromkeys(item.id for item in share.refused))
        for id in gone:
            if share.is_unsure or (view.account, id) in self.offered:
                continue
            refusals.record(vault, account=view.account, action="log", path=f"id {id}"[:64], zone=None,
                            rule=pending.NOT_LISTED, surface="ui")
        missing = pending.ResolveReport(failed=dict.fromkeys(gone, _UNREAD)) if share.is_unsure else pending.ResolveReport(unknown=gone)
        if not (share.approve or share.discard):
            return _draft_answer(missing, [])
        try:
            report = pending.resolve_pending(vault, interface, share.approve, share.discard, share.edits, home.DRAFT_DAYS,
                                             today, account=view.account, expected=request.expected)
        except TimeoutError:
            report = pending.ResolveReport(failed=dict.fromkeys([*share.approve, *share.discard], _BUSY))
        else:
            report.hold_for_unread()
            for id, why in report.failed.items():
                home.scoped_error(vault, view.account, why)
                report.failed[id] = _UNREAD
        report.unknown += missing.unknown
        report.failed |= missing.failed
        warnings = [commit_write(vault, rel, "review") for rel in report.paths] if self.config.auto_commit else []
        details = [warning for warning in (report.unrecorded, *warnings) if warning]
        for detail in details:
            home.scoped_error(vault, view.account, detail)
        return _draft_answer(report, [_STEP_FAILED] if details else [])

    def tally(self, **more: int) -> None:
        with self.counting:
            self.counted.update({name.replace("_", " "): number for name, number in more.items()})

    def stats(self) -> dict[str, int]:
        """What this server has done since it started, in numbers only."""
        vault = self.documents.vault
        with self.counting:
            return {"vault files read": vault.files_read, "vault walks": vault.walks, "documents built": self.documents.built,
                    **self.counted}

    def finish(self) -> None:
        """Take no new request and let the running ones end. A second Ctrl-C
        stops the waiting."""
        self.session.hand_over()
        self.host.finish()
        self.t3.stop()
        self.warmer.stop()
        self.inputs.stop()
        self.tidying.stop()
        self.shutdown()
        self.server_close()
        with contextlib.suppress(KeyboardInterrupt), self.idle:
            self.idle.wait_for(lambda: self.busy == 0, self.limits.drain)
            self.syncer.finish(self.limits.drain)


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


def failed_tag(failed: changes.NotBuilt, account: str) -> str:
    """The tag of a document that couldn't be built: another for another
    failure, as far as the viewer is told of it."""
    return changes.tag_of(str(failed) if account == access.PERSONAL else home.where_the_error_is(account))


def _reading(view: AccountView | None, sources: changes.Sources) -> AccountView | None:
    """The viewer, who finds the vault's notes in what `sources` has."""
    return view and dataclasses.replace(view, scan=sources.scan)


_Route = Callable[..., dict[str, Any] | changes.Document]
_FOLLOWED = frozenset({"/api/thread", "/api/active", "/api/project", "/api/note", "/api/objectives", "/api/memories", "/api/memory-tidy"})
"""The documents a page follows, beside `/api/look` and those it loads with a
GET: these routes take `follows`."""
_ROUTES: dict[str, _Route] = {
    "/api/thread": Server.thread, "/api/active": Server.active, "/api/split": Server.split,
    "/api/routine": Server.routine, "/api/unnamed": Server.unnamed,
    "/api/load-tree": Server.load_tree, "/api/inputs": Server.declared_inputs,
    "/api/note": Server.note, "/api/project": Server.project, "/api/decisions": Server.decisions, "/api/roadmap": Server.roadmap,
    "/api/search": Server.search, "/api/objectives": Server.objectives, "/api/memories": Server.all_memories,
    "/api/memories/change": Server.change_memory, "/api/memories/delete": Server.delete_memory,
    "/api/memories/undo": Server.undo_memory, "/api/sync": Server.sync, "/api/settings": Server.save_settings,
    "/api/look": Server.look, "/api/seen": Server.seen, "/api/fold-group": Server.fold_group,
    "/api/count": Server.count, "/api/drafts": Server.drafts,
    "/api/context-setting": Server.change_setting, "/api/context-setting/undo": Server.undo_setting,
    "/api/compact": Server.compact, "/api/capture": Server.capture,
    "/api/upgrade": Server.upgrade,
    "/api/memory-tidy": Server.memories_to_tidy, "/api/memory-keep": Server.keep_memory,
}
"""Every question about the vault: the body and the viewer, None for personal."""
_ASKS_FOR_NOTHING = ("/api/ping", "/api/bye")
_LEAVING = ("/api/bye", "/api/capture", "/api/drafts")
"""What a tab still sends as it closes or reloads, without its key."""
_MACHINES: dict[str, Callable[[Server, dict[str, Any], Login], dict[str, Any]]] = {
    "/api/machines/state": Server.machines, "/api/machines/switch": Server.turn_door, "/api/machines/code": Server.new_code,
    "/api/machines/remove": Server.unpair, "/api/machines/pair": Server.pair, "/api/machines/open": Server.open_machine,
}
"""What the page asks its own server about the owner's other machines."""
_MACHINES_FOR_EACH = ("/api/machines/state", "/api/machines/open")
"""Of these, what a login that can't change access may ask too."""

AT_BOTH = frozenset({
    "/api/login", "/api/hello", "/api/home", "/api/refresh", "/api/changes", "/api/ping", "/api/bye",
    "/api/thread", "/api/active", "/api/split", "/api/routine", "/api/unnamed", "/api/load-tree", "/api/inputs",
    "/api/note", "/api/image", "/api/project", "/api/decisions", "/api/roadmap", "/api/search", "/api/objectives",
    "/api/memories", "/api/memories/change", "/api/memories/delete", "/api/memories/undo", "/api/memory-tidy", "/api/memory-keep",
    "/api/sync", "/api/settings", "/api/fold-group", "/api/look", "/api/seen", "/api/count", "/api/drafts", "/api/capture",
    "/api/context-settings", "/api/context-setting", "/api/context-setting/undo", "/api/compact", "/api/install"})
"""What a page asks, wherever it is shown, beside its own files. A new route
goes into one of these three lists (`tests/test_ui_server.py` names one that
is in none), and until it does the door refuses it. A sync that pushes access
files is asked only here."""
ONLY_HERE = ("/control/", accesspage.PREFIX, "/api/machines/", "/api/upgrade")
"""What is done at the machine itself: each of these and all below them."""
ONLY_AT_THE_DOOR = ("/door/pair", "/door/open")
"""What another machine's server asks (erudition/door.py)."""
_MACHINES_ASK: dict[str, Callable[[Server, dict[str, Any], door.Origin], dict[str, Any]]] = {
    "/door/pair": lambda server, body, address: server.host.asked_to_pair(body, address),
    "/door/open": lambda server, body, address: server.host.asked_to_open(body, address, server.visitors_token)}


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
        try:
            self._answer(self._post)
        finally:
            self._is_over(None)

    login: Login | None = None
    """What the request's key was given for, once that is known."""
    hash = ""
    """The hash of that key."""
    change: Change | None = None
    """What this request is the first to ask for by an id, until it is answered."""
    visit: door.Visit | None = None
    """How that login came by the door, if it did."""

    @property
    def port(self) -> int:
        """Where the request came in."""
        return self.server.server_port

    @property
    def origin(self) -> str:
        return self.server.origin

    def _is_let_in(self) -> bool:
        """Only at the page's own address, and never by way of Tailscale,
        which writes who asks: another machine gets in at the door alone."""
        is_from_elsewhere = any(name.lower().startswith("tailscale-") for name in self.headers)
        return self.headers.get_all("Host") == [f"{LOOPBACK}:{self.port}"] and not is_from_elsewhere

    def _answer(self, respond: Any) -> None:
        path = urlsplit(self.path).path
        try:
            if not self._is_let_in():
                raise Refused(403, "Wrong host.")
            respond(path)
        except Refused as exc:
            if path.startswith(("/api/", "/control/", "/door/")):
                self._json({"error": str(exc), **({"reason": exc.reason} if exc.reason else {})}, exc.status)
            else:
                self._html(exc.status, html.escape(str(exc)))
        except (reader.NoNote, objectives.NoNote):
            self._json({"error": str(reader.NoNote())}, 404)
        except memories.NoMemory as exc:
            self._json({"error": str(exc)}, 404)
        except changes.NotBuilt as exc:
            tag = failed_tag(exc, self.login.account if self.login else "")
            busy = isinstance(exc.why, TimeoutError | Held)
            self._json({"error": _VAULT_BUSY if busy else self._unexpected(exc.why)}, 503 if busy else 500, tag)
        except (ConnectionError, TimeoutError):
            return
        except Held:
            self._json({"error": _VAULT_BUSY}, 503)
        except VaultGone:
            self._json({"error": _VAULT_GONE, "reason": "vault"}, 503)
        except Exception as exc:  # noqa: BLE001
            self._json({"error": self._unexpected(exc)}, 500)

    def _unexpected(self, exc: Exception) -> str:
        """The error's own text for the personal page only."""
        account = self.login.account if self.login else None
        if account == access.PERSONAL:
            return f"{exc.__class__.__name__}: {exc}"
        said = home.scoped_error(self.server.config.vault_path, account or "unknown", exc)
        return f"Something went wrong. {said}" if account else "Something went wrong."

    def _get(self, path: str) -> None:
        name = "index.html" if path == "/" else path.removeprefix("/")
        if name in self.server.static:
            return self._send(200, *self.server.static[name])
        view = self._viewer() if path.startswith("/api/") else None
        self._needs_the_vault()
        if path == "/api/image":
            return self._image(view)
        if path == "/api/context-settings":
            asked = {name: values[0] for name, values in parse_qs(urlsplit(self.path).query).items()}
            return self._json(self.server.context_settings(asked, view, self._follows()))
        if path == "/api/install":
            return self._json(self.server.ask("install", view, follows=self._follows()))
        if path != "/api/home":
            raise Refused(404, "Nothing here.")
        self.server.session.seen()
        visit = parse_qs(urlsplit(self.path).query).get("poll") != ["1"]
        return self._json(self.server.home_document(view, visit, self._follows()))

    def _follows(self) -> bool:
        """Whether the page loads this by itself, told that it changed. What
        a person asks for is as it is now."""
        return bool(self.headers.get(FOLLOWS_HEADER))

    def _image(self, view: AccountView | None) -> None:
        path = parse_qs(urlsplit(self.path).query).get("path", [""])[0]
        sources, view = self.server._look_now(view)
        kind, data = reader.image(self.server.config.vault_path, path, view, sources.scan)
        self._send(200, kind, data, _IMAGE_POLICY)

    def _login(self, body: dict[str, Any]) -> None:
        token = body.get("token")
        given = self.server.session.log_in(token, self.port) if isinstance(token, str) else None
        if given is None:
            raise Refused(403, _LOGGED_OUT, "login")
        key, login = given
        self.server.syncer.ask()
        if login.thread and not self.server.place.is_left():
            with contextlib.suppress(OSError):
                threadpage.mark_opened(self.server.config.vault_path, login.thread)
        kept = self.server.session.kept(hash_of(key), self.port)
        self.visit = kept.visit if kept else None
        self._json({"key": key, "thread": login.thread, "elsewhere": self._elsewhere()})

    def _elsewhere(self) -> dict[str, str] | None:
        """For a page that another machine shows: whose page it is, and the
        visitor's name, its own page and its vault's folder. It is said beside
        the documents, which every viewer of an account gets the same."""
        visit = self.visit
        return {"host": self.server.host.name, "visitor": visit.visitor, "page": visit.page, "vault": visit.vault} if visit else None

    def _control(self, path: str, body: dict[str, Any]) -> None:
        session = self.server.session
        if path == "/control/stop":
            self._json({"stopping": True})
            session.stopped.set()
            return None
        if path == "/control/stats":
            return self._json(self.server.stats())
        account, thread = body.get("account"), body.get("thread")
        if not isinstance(account, str) or not account:
            raise Refused(400, "account is missing.")
        if path == "/control/login-link" and thread is None:
            return self._json({"link": self.server.login_link(account), "account": account})
        thread = _text(body, "thread", _THREAD_CHARS)
        if path == "/control/login-link":
            return self._json({"link": self.server.login_link(account, thread), "account": account})
        if path == "/control/bind":
            session.bound(account, thread)
            return self._json({"ok": True})
        if path == "/control/thread-open":
            return self._json({"open": session.is_open(Login(account, thread))})
        raise Refused(404, "Nothing here.")

    def _must_be_a_pages(self) -> None:
        """What another site's page can't send."""
        if self.headers.get_all("Origin") != [self.origin]:
            raise Refused(403, "Wrong origin.")
        if (self.headers.get("Content-Type") or "").partition(";")[0].strip().lower() != "application/json":
            raise Refused(415, "Only JSON.")

    def _post(self, path: str) -> None:
        self._must_be_a_pages()
        session = self.server.session
        if path.startswith("/control/"):
            if not same(self.headers.get(CONTROL_HEADER), session.control):
                raise Refused(403, "Wrong control secret.")
            return self._control(path, self._document())
        if path == "/api/login":
            return self._login(self._document())
        if path == "/api/hello":
            return self._json(self.server.hello(self._document(), self.origin, self.port))
        view = self._viewer(path)
        id = self.headers.get(CHANGE_HEADER)
        return self._asked(path, view) if id is None else self._once(id, path, view)

    def _once(self, id: str, path: str, view: AccountView | None) -> None:
        """Do what a page asks for by an id of its own, or answer it as the
        first time. The login is judged by now, as for any other question. What
        an account was told before its access changed isn't told again. One
        that takes long is said to be at work, before the page gives up."""
        if not _CHANGE_ID.fullmatch(id):
            raise Refused(400, "The id of a change is a UUID.")
        if isinstance(self.body, Refused):
            raise self.body
        what = hashlib.sha256(path.encode() + b"\n" + self.body).hexdigest()
        change, is_first = self.server.session.change(self.hash, id, what, view)
        if change.what != what:
            raise Refused(409, "This id belongs to another change.")
        if is_first:
            self.change = change
            return self._asked(path, view)
        if not change.is_over.wait(self.server.limits.answer_wait):
            raise Refused(503, _AT_WORK, "working")
        sent = change.sent
        if sent is None or change.view != view:
            raise Refused(503, _NOT_KNOWN, "unanswered")
        self._send(*sent)

    def _is_over(self, sent: _Sent | None) -> None:
        if self.change is not None:
            self.server.session.answers.over(self.change, sent)
            self.change = None

    def _needs_the_vault(self) -> None:
        """A vault that was moved would show as an empty one, and what is
        typed would go into a folder at its old place."""
        if self.server.place.is_left():
            raise Refused(503, _VAULT_GONE, "vault")

    def _asked(self, path: str, view: AccountView | None) -> None:
        session = self.server.session
        if path not in _ASKS_FOR_NOTHING:
            self._needs_the_vault()
        if path.startswith(accesspage.PREFIX):
            return self._access(path)
        if path.startswith("/api/machines/"):
            return self._machines(path)
        body = self._document()
        if path == "/api/look":
            look = self.server.look(body, view, self._follows())
            return self._json({**look.content, "elsewhere": self._elsewhere()}, tag=look.tag)
        if path == "/api/refresh":
            session.seen()
            return self._json(self.server.refresh(view))
        if path in _ROUTES:
            try:
                follows = {"follows": True} if path in _FOLLOWED and self._follows() else {}
                return self._json(_ROUTES[path](self.server, body, view, **follows))
            except TimeoutError:
                raise Refused(503, _VAULT_BUSY) from None
        if path not in ("/api/ping", "/api/bye", "/api/changes"):
            raise Refused(404, "Nothing here.")
        page = _text(body, "page", 64)
        thread = None if body.get("thread") is None else _text(body, "thread", _THREAD_CHARS)
        sign_out = body.get("sign_out", False)
        if path == "/api/bye" and not isinstance(sign_out, bool):
            raise Refused(400, "sign_out is true or false.")
        if sign_out and self.headers.get(KEY_HEADER) is None:
            raise Refused(403, "Only the key signs out.")
        if sign_out:
            self._needs_the_vault()
        assert self.login is not None
        if path == "/api/bye":
            session.closed(page)
        else:
            has_key = self.headers.get(KEY_HEADER) is not None
            session.seen(page, Login(self.login.account, thread) if has_key else self.login, self.visit is not None)
        if path == "/api/changes":
            return self._json(self.server.tags(body, view))
        if path == "/api/ping":
            said = self.server.pinged(view)
            if body.get("nonce") is not None:
                said |= {"version": erudition.__version__, "proof": proof(self.hash, _nonce(body), self.origin)}
            return self._json(said)
        if sign_out:
            session.sign_out(self.headers.get(KEY_HEADER))
        if not session.has_pages():
            self.server.t3.rest()
        return self._json({"ok": True})

    def _access(self, path: str) -> None:
        """The one way to `accesspage`. Who may not ask is told the same for
        every path and body, before either is looked at."""
        assert self.login is not None
        if not self.server.may_change_access(self.login):
            raise Refused(403, accesspage.REFUSED)
        body, route = self._document(), accesspage.ROUTES.get(path)
        if route is None:
            raise Refused(404, "Nothing here.")
        try:
            return self._json(route(self.server.access_desk, hash_of(self.headers.get(KEY_HEADER) or ""), body))
        except accesspage.Refusal as exc:
            raise Refused(exc.status, str(exc)) from None
        except TimeoutError:
            raise Refused(503, _VAULT_BUSY) from None

    def _machines(self, path: str) -> None:
        assert self.login is not None
        if not door.RELEASED:
            raise Refused(403, door.NOT_RELEASED, "unreleased")
        if path not in _MACHINES_FOR_EACH and not self.server.may_change_access(self.login):
            raise Refused(403, _NOT_FROM_HERE)
        ask = _MACHINES.get(path)
        if ask is None:
            raise Refused(404, "Nothing here.")
        self._json(ask(self.server, self._document(), self.login))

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

    def _viewer(self, path: str = "") -> AccountView | None:
        """What the request's login may see, None for personal: that of its
        key, or of what a tab may say instead at this `path`."""
        key, session = self.headers.get(KEY_HEADER), self.server.session
        if key is None and path in _LEAVING:
            hash = session.says("leaving", self.headers.get(LEAVING_HEADER) or "", self.origin, self.port)
        elif key is None and path == "/api/ping":
            hash = session.says("standing", self.headers.get(STANDING_HEADER) or "", self.origin, self.port)
        else:
            hash = hash_of(key or "")
        kept = self.server.login_of(hash, self.port)
        if kept is None:
            raise Refused(403, _LOGGED_OUT, "login")
        self.login, self.visit, self.hash = kept.login, kept.visit, hash or ""
        view = self.server.view_of(self.login.account)
        self.server.session.used()
        self.server.t3.asked(self.login.account)
        if urlsplit(self.path).path not in _ASKS_FOR_NOTHING:
            self.server.t3.lists.wanted(self.login.account)
        return view

    def _json(self, document: dict[str, Any] | changes.Document, status: int = 200, tag: str | None = None) -> None:
        """A transcript can hold half a character, which no UTF-8 can."""
        kind = "application/json; charset=utf-8"
        if isinstance(document, changes.Document):
            self.server.tally(documents_sent=1)
            return self._send(status, kind, document.sent(), {TAG_HEADER: document.tag})
        self._send(status, kind, json.dumps(document, ensure_ascii=False).encode(errors="replace"), {TAG_HEADER: tag} if tag else None)

    def _html(self, status: int, text: str) -> None:
        self._send(status, STATIC_TYPES["html"], _PAGE.format(text=text).encode())

    def _send(self, status: int, kind: str, body: bytes, headers: dict[str, str] | None = None) -> None:
        self._is_over((status, kind, body, headers))
        self.send_response(status)
        for name, value in {**_HEADERS, **(headers or {}), "Content-Type": kind, "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)
        self.server.tally(bytes_sent=len(body))


class DoorHandler(Handler):
    """A request that came in at the door, and so from another machine. Who
    isn't its owner, come by way of Tailscale to the door's address, gets one
    answer whatever they ask. What isn't in a list of the door's is done at
    this machine only."""

    def __init__(self, request: Any, client_address: Any, page: Server, port: int):
        self._came_in_at = port
        super().__init__(request, client_address, page)

    @property
    def port(self) -> int:
        return self._came_in_at

    @property
    def origin(self) -> str:
        return str(self.address)

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self._html(403, _NOT_LET_IN)

    def _is_let_in(self) -> bool:
        return True

    def _answer(self, respond: Any) -> None:
        address = self.server.host.lets_in(self.port, self.command == "POST", self.headers)
        if address is None:
            return self._html(403, _NOT_LET_IN)
        self.address = address
        super()._answer(respond)

    def _get(self, path: str) -> None:
        if path != "/" and path.removeprefix("/") not in self.server.static:
            self._must_be_asked_here(path in AT_BOTH)
        super()._get(path)

    def _post(self, path: str) -> None:
        self._must_be_asked_here(path in AT_BOTH or path in ONLY_AT_THE_DOOR)
        if path == "/api/sync":
            self._must_be_asked_here(self._document().get("push_access") is None)
        if path not in ONLY_AT_THE_DOOR:
            return super()._post(path)
        self._must_be_a_pages()
        self._json(_MACHINES_ASK[path](self.server, self._document(), self.address))

    def _must_be_asked_here(self, is_so: bool) -> None:
        if not is_so:
            raise Refused(403, f"Do this at {self.server.host.name}.", "elsewhere")

    def _viewer(self, path: str = "") -> AccountView | None:
        view = super()._viewer(path)
        assert self.visit is not None
        self.server.host.used(self.visit.pairing)
        return view


def _text(body: dict[str, Any], name: str, longest: int = 4096, empty: bool = False) -> str:
    """A text of the request; `empty` lets any through."""
    value = body.get(name)
    if not isinstance(value, str) or not (empty or 0 < len(value) <= longest):
        raise Refused(400, f"{name} is missing.")
    return value


def _nonce(body: dict[str, Any]) -> str:
    """What a tab wants a proof for, which can't be a word that a tab itself
    says (`Session.says`)."""
    nonce = _text(body, "nonce", _ID_CHARS)
    if not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise Refused(400, "nonce is 32 hex digits.")
    return nonce


def _ask(state: dict[str, Any], path: str, timeout: float, body: dict[str, Any]) -> dict[str, Any] | None:
    """A control request to the server `state` describes; None without a
    usable answer. It goes over the connection that was taken: a server that
    is just ending may refuse the next one, and Windows tries that for 2 s."""
    reached = _reach(state, timeout)
    if reached is None:
        return None
    asking = http.client.HTTPConnection(LOOPBACK, state["port"])
    with reached:
        reached.settimeout(timeout)
        asking.sock = reached
        try:
            asking.request("POST", f"/control/{path}", json.dumps(body).encode(), {
                "Origin": f"http://{LOOPBACK}:{state['port']}", "Content-Type": "application/json", CONTROL_HEADER: state["control"], "Connection": "close"})
            response = asking.getresponse()
            answer = json.loads(response.read()) if response.status == 200 else None
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            return None
    return answer if isinstance(answer, dict) else None


def _written_state(path: Path) -> dict[str, Any] | None:
    """What `ui.json` says of a server of any version, which may have ended.
    A file that another program wrote may name a port that there can't be."""
    state = read_json(path)
    port = state.get("port")
    return state if type(port) is int and 0 < port < 2**16 and isinstance(state.get("control"), str) else None


def _own_state(path: Path) -> dict[str, Any] | None:
    """As `_written_state`; None for that of the vault that this one is a copy
    of, whose server goes on."""
    state = _written_state(path)
    return None if state is None or door.is_anothers(state, path.parent.parent) else state


def stop_running(vault: Path, within: float) -> dict[str, Any] | None:
    """Tell the vault's running server to stop, whatever its version, and wait
    at most `within` seconds for its process to end. What its `ui.json` said;
    None when no server answered."""
    state = _own_state(vault / WORKDIR / STATE)
    if state is None or _ask(state, "stop", Limits().probe, {}) is None:
        return None
    until = time.monotonic() + within
    while _runs(state) and time.monotonic() < until:
        time.sleep(0.05)
    return state


def _print_stats(vault: Path, limits: Limits) -> int:
    """What the vault's running server did since it started, as JSON. It
    starts no server and stops none, whatever its version."""
    state = _own_state(vault / WORKDIR / STATE)
    found = _ask(state, "stats", limits.probe, {}) if state else None
    print("⚠️ No page server answers for this vault." if found is None else json.dumps(found))
    return 1 if found is None else 0


def _is_of_a_place_left(state: dict[str, Any], vault: Path) -> bool:
    """Whether the server that `state` is of has its vault no more: it was
    moved, and is `vault` now. One in WSL names it by a path that says nothing
    here."""
    named = state.get("vault")
    return isinstance(named, str) and Path(named).is_absolute() and not access.same_folder(Path(named), vault)


def _running(path: Path, limits: Limits, opened_by: str = "") -> dict[str, Any] | None:
    """What `ui.json` says of a server this version can talk to, which may
    have ended. One of another version or protocol is told to stop, and so is
    one that a work session started when the page is `opened_by` the owner:
    access is changed on the owner's own server only. A vault that was moved
    names the server of its old place, which is told to stop too, and a copy
    the server of the vault that it was made from, which goes on."""
    state = _own_state(path)
    if state is None:
        return None
    is_taken_over = opened_by == access.PERSONAL != state.get("account")
    if _is_of_a_place_left(state, path.parent.parent) or is_taken_over or (state.get("version"), state.get("protocol")) != (erudition.__version__, PROTOCOL):
        if _is_held(state["port"]):
            _ask(state, "stop", limits.probe, {})
        return None
    return state


def _holds_its_port(path: Path, limits: Limits, opened_by: str) -> bool:
    """Whether the server that `ui.json` names, and that may go on, is there,
    though it doesn't answer: a machine that is busy or was paused. Only for
    who holds the start's lock (`_is_kept`)."""
    state = _running(path, limits, opened_by)
    return state is not None and (_is_held(state["port"]) or _runs(state) and _is_kept(state["port"]))


def _running_link(path: Path, limits: Limits, account: str, thread: str | None = None) -> str | None:
    """`account`'s login link from the server already running for this vault;
    None when there is none to ask."""
    state = _running(path, limits, account)
    if state is None:
        return None
    answer = _ask(state, "login-link", limits.probe, {"account": account, "thread": thread}) or {}
    link = answer.get("link")
    return link if answer.get("account") == account and isinstance(link, str) and link.startswith(f"http://{LOOPBACK}:{state['port']}/#login=") else None


def link_for(vault: Path, account: str, thread: str | None, deadline: float, limits: Limits | None = None) -> str:
    """A login link from the running server, or from one it starts. Raises
    TimeoutError when there is none by `deadline` (`time.monotonic`)."""
    path, limits = vault / WORKDIR / STATE, limits or Limits()
    link = _running_link(path, limits, account, thread)
    if link is None:
        launch.launch_server(vault)
    while link is None and time.monotonic() < deadline:
        time.sleep(0.05)
        link = _running_link(path, limits, account, thread)
    if link is None:
        raise TimeoutError("the page's server didn't start in time")
    return link


def tell_bound(vault: Path, account: str, thread: str) -> None:
    """Tell a running server that `account` works in `thread` now. One that
    doesn't answer in a second still reads it when it gets to it. Without an
    answer the logins of others there end in the file, so that no server
    that starts later takes them over."""
    limits = Limits(probe=1)
    path = vault / WORKDIR / STATE

    def is_told(state: dict[str, Any] | None) -> bool:
        return state is not None and _ask(state, "bind", limits.probe, {"account": account, "thread": thread}) is not None

    def stays(kept: KeptLogin) -> bool:
        return kept.login.thread != thread or kept.login.account == account

    before = _running(path, limits)
    file = LoginFile(path.with_name(LOGINS))
    if is_told(before) or all(map(stays, file.read().values())):
        return
    with logline.file_lock(path.with_name(LOCK), limits.bind_wait):
        now = _running(path, limits)
        if now == before or not is_told(now):
            file.write({hash: kept for hash, kept in file.read().items() if stays(kept)})


def thread_is_open(vault: Path, account: str, thread: str) -> bool:
    """Whether the thread's tab needs no new link. When no server answers and
    the account's login there lives at the address the vault keeps, one is
    started: the tab finds it."""
    limits, path = Limits(), vault / WORKDIR / STATE

    def said() -> dict[str, Any] | None:
        state = _running(path, limits)
        return _ask(state, "thread-open", limits.probe, {"account": account, "thread": thread}) if state else None

    answer = said()
    if answer is None:
        kept, port = LoginFile(path.with_name(LOGINS)).read().values(), next(Address(vault).ports())
        if not any(one.login == Login(account, thread) and not one.is_link and one.lives(time.time(), port, limits) for one in kept):
            return False
        launch.launch_server(vault)
        until = time.monotonic() + limits.link_wait
        while answer is None and time.monotonic() < until:
            time.sleep(0.05)
            answer = said()
    return bool(answer and answer.get("open"))


def _write_state(path: Path, server: Server, account: str) -> None:
    write_private(path, json.dumps({"pid": os.getpid(), "began": updates.process_began(os.getpid()), "port": server.server_port,
                                     "control": server.session.control, "version": erudition.__version__, "protocol": PROTOCOL, "account": account,
                                     "vault": os.path.abspath(server.config.vault_path)}))


def _remove_state(path: Path, lock: Path, control: str) -> None:
    """Remove this server's `ui.json`, never a successor's. Where there is
    none nothing is made, also no folder for the lock: the vault may have been
    moved, and another folder may stand there."""
    if not path.exists():
        return
    with contextlib.suppress(OSError), logline.file_lock(lock):
        if read_json(path).get("control") == control:
            path.unlink()


def _open(link: str) -> bool:
    """Open `link` in the person's browser. On Windows a process of its own
    does it, with the environment this one was given and away from its folder:
    a browser that starts now runs on for days and hands its environment to
    each program that is opened from it."""
    if sys.platform != "win32":
        return webbrowser.open(link)
    argv = [sys.executable, "-I", "-c", "import sys, webbrowser; sys.exit(not webbrowser.open(sys.argv[1]))", link]
    try:
        done = subprocess.run(argv, env=programs.environment_given(), cwd=programs.of_windows(), stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def _show(link: str, no_open: bool, opened: str) -> None:
    if not no_open and _open(link):
        print(opened, flush=True)
    else:
        print(f"Open this link in your browser (it works once, for a minute):\n{link}", flush=True)


def serve(
    config: EruditionConfig, account: str, no_open: bool, limits: Limits, doctor_command: tuple[str, ...],
    background: bool = False, way: door.Way | None = None,
) -> int:
    """`background`: started by `link_for`, which asks for the links; this
    process's output goes to a file, so it prints none."""
    folder = ensure_workdir(config.vault_path / WORKDIR)
    path, lock = folder / STATE, folder / LOCK
    with logline.file_lock(lock, limits.port_wait + limits.link_wait):
        if door.is_a_copy(config.vault_path):
            _begin_as_a_copy(config.vault_path)
        may_answer_yet = _leaving(read_json(path), limits)
        link = _running_link(path, limits, account)
        while link is None and _holds_its_port(path, limits, account) and may_answer_yet():
            time.sleep(0.05)
            link = _running_link(path, limits, account)
        if link is None:
            address = Address(config.vault_path)
            server = Server(config, limits, doctor_command, address.ports(may_answer_yet), background, account, way, may_answer_yet)
            address.keep(server.server_port)
            threading.Thread(target=server.serve_forever, args=(0.1,), name="http", daemon=True).start()
            _write_state(path, server, account)
    if link is not None:
        if not background:
            _show(link, no_open, _OPENED)
        return 0
    try:
        if not background:
            _show(server.login_link(account), no_open, f"{_OPENED} Ctrl-C stops it.")
        server.session.wait()
    except KeyboardInterrupt:
        print("Stopped.", flush=True)
    finally:
        server.finish()
        _remove_state(path, lock, server.session.control)
    return 0


def run(argv: list[str], limits: Limits | None = None, doctor_command: tuple[str, ...] = DOCTOR, way: door.Way | None = None) -> int:
    parser = argparse.ArgumentParser(prog="erudition ui", description="Open the home screen in your browser.")
    parser.add_argument("--no-open", action="store_true", help="print the login link instead of opening the browser")
    parser.add_argument("--link", action="store_true",
                        help="print a login link for this T3 Code thread's page and return; starts the server if none runs")
    parser.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--stats", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    account = None
    try:
        config = from_machine()
        account = access.current_account(config.vault_path)
        if account.kind == "foreign":
            print(f"Refused: {access.NOT_APPROVED}.")
            return 1
        limits = limits or Limits()
        if args.stats:
            return _print_stats(config.vault_path, limits)
        if args.link:
            thread = os.environ.get("T3CODE_THREAD_ID") or None
            print(link_for(config.vault_path, account.id, thread, time.monotonic() + limits.link_wait, limits), flush=True)
            return 0
        return serve(config, account.id, args.no_open, limits, doctor_command, args.background, way)
    except (RuntimeError, OSError, ValueError) as exc:
        if account is None or account.kind == "personal":
            print(f"⚠️ {exc}")
        else:
            print(f"⚠️ erudition ui stopped. {home.scoped_error(config.vault_path, account.id, exc)}")
        return 1
