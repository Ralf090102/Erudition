"""Plays any operation that writes, interrupts it at every moment in four ways, and says what was lost, doubled or wrongly told.

An OPERATION is one thing that a person, an agent or a hook does (`Operation`); they stand in `operations/<area>.py`. A
MOMENT is the instant just before one file event of it, and the one after the last, before its answer is out. File events
are those that Python tells an audit hook: a file made, emptied or opened for writing, renamed, linked, removed or cut, or
given other rights; a folder made or removed; a program started; a database opened. For "held" alone each opening for reading is
one too (`read <file>#2`), of each of `OWN`, of what it touches and of every file that it writes. A PLAY is one operation, interrupted once at one
moment in one way, and what follows.

    killed  the process ends there, and no `finally` runs. A file that is written in place is also left with half of what it
            got (`7+half`), and a git that writes is ended together with the process after a part of its time (`7+50%`)
    moved   the vault's folder is renamed, and the operation goes on; so is each folder of `Operation.moves` (`moved home/x`)
    held    from then on nobody can open, rename or remove the file that the event is about. On Windows also once with a file
            that is really held (`7+real`). One that is read is held to the end (`r2`), and once more only until its reader
            gave up and something happens to another file (`r2+read`): what was taken for empty can be written then
    full    from then on no byte can be written into any file, while files can still be made, renamed and removed

Then the vault is at its place again, the file free and the disk empty. Half a minute goes by, what follows comes, and the
next Stop. What has to hold:

    R1 right after it every note is, as a whole, what it was before or what it is afterwards
    R2 no note changed that the operation has nothing to do with
    R3 what was answered is true
    R4 after what follows, all is as if nobody had interrupted, each file's rights too
    R5 nothing is left behind: no temp file after an hour, no lock that stops the next one, and none after an answer, which a
       server would keep for as long as it lives
    R6 a folder that was moved isn't made again at its old place
    R7 nothing that an account may read, and no answer to it, holds a word that it may not know

What a play finds is told once, by the first rule that saw it. Moments that can't differ are played once.

It has two halves. `Player` is in the process of the tests: it lays out the world, has the steps of a play run, and judges.
`inside` is in the process that runs them, with a home, a config and a temp folder of its own. Where there is `fork` that
one loads Erudition once and makes a copy of itself for each step. On Windows each play has two processes of its own: the one
that is interrupted, and one for what follows."""

from __future__ import annotations

import contextlib
import ctypes
import dataclasses
import difflib
import functools
import importlib
import io
import json
import os
import re
import select
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from fnmatch import fnmatchcase
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from typing import Any, NamedTuple

TESTS = Path(__file__).resolve().parent
PACKAGE = TESTS.parent / "erudition"
OPERATIONS = TESTS / "operations"
SYSTEMS = ("Linux", "macOS", "Windows")
SYSTEM = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux")
HOST = "testbox"
FORKS = hasattr(os, "fork") and os.environ.get("MOMENTS_EACH_ALONE") != "1"
"""Whether the steps run in copies of one warm process. `MOMENTS_EACH_ALONE=1` plays as Windows does."""
HANGS = 20.0
"""The most seconds that a step may take, and that what it started may go on after it."""
MOST_SAID = 1_000_000
MOST_HELD = 1_000_000_000
"""Bytes of memory. A step needs about 100 MB."""
MOST_TOLD = 50_000_000
MOST_WORK = 60
"""Seconds of the processor for one step: the system ends it then, even when whoever waited for it is gone."""
PARTS = (25, 50, 75)
"""How far a git that writes gets before it is ended with the process, in percent of the time it took undisturbed."""
WRITING_GITS = {"add", "am", "apply", "checkout", "checkout-index", "cherry-pick", "clone", "commit", "commit-tree", "fetch", "gc", "init", "merge", "mv",
                "pull", "push", "read-tree", "rebase", "reset", "restore", "revert", "rm", "switch", "update-index", "update-ref", "write-tree"}
MOST_STEPS = 50
DEAD = 77
"""What a step ends with that was killed on purpose."""


# --- what an operation says ------------------------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Stage:
    """The folder in which a play happens, and its places. All paths an operation names are below `root`."""

    root: Path

    @property
    def vault(self) -> Path:
        return self.root / "vault"

    @property
    def home(self) -> Path:
        return self.root / "home"

    @property
    def remote(self) -> Path:
        return self.root / "remote.git"

    @property
    def code(self) -> Path:
        return self.root / "code"

    @property
    def work(self) -> Path:
        """The config folder of the second account."""
        return self.home / ".claude-work" / ".claude"

    def write(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def git(self, *args: str, at: str = "vault") -> str:
        """For whoever builds a world or looks at one. It has the stage's own home, so no config of this machine."""
        git = shutil.which("git")
        assert git, "git isn't installed"
        env = {**environment(self), "GIT_OPTIONAL_LOCKS": "0"}
        done = subprocess.run([git, "-C", str(self.root / at), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=env, stdin=subprocess.DEVNULL, timeout=60, check=False)
        if done.returncode:
            raise AssertionError(f"git {' '.join(args)} in {at}: {done.stderr.strip()}")
        return done.stdout


@dataclasses.dataclass(frozen=True)
class World:
    """Where an operation starts. `build` makes it once, as the personal account with the stage's home; each play gets a copy."""

    name: str
    build: Callable[[Stage], object]
    account: str = ""
    """Who runs the operation and the Stop after it: the second account by its name, or the personal one."""
    env: Mapping[str, str] = dataclasses.field(default_factory=dict)
    """`{root}` in a value is the stage's folder."""
    loads: tuple[str, ...] = ("erudition.server",)
    """What the warm process loads once the world is there. A world without a config can't have the server."""
    hidden: Mapping[str, tuple[str, ...]] = dataclasses.field(default_factory=dict)
    """For each account the made-up words that only notes hold which it may not read (R7)."""


Step = Callable[[Stage], str]
"""Something that somebody does, and what was answered: `tool`, `command`, `hook` and `page` make one."""


@dataclasses.dataclass(frozen=True)
class Operation:
    name: str
    world: World
    run: Step
    done: tuple[str, ...]
    """What an answer holds that says it is done, as patterns. Any other answer says that it isn't. A hook's `{}` claims
    nothing, so there `done` is empty, `unsure` takes all, and `is_there` says whether it worked."""
    unsure: tuple[str, ...] = ()
    """What an answer holds that says what isn't known, or names what is done and what isn't. It is asked first."""
    touches: tuple[str, ...] = ()
    """The notes that it may change, as `vault/Daily/*`. Here and below `*` stands for folders too."""
    ready: Callable[[Stage], object] | None = None
    """What is there before its first moment, in the process that runs it, such as a stand-in for a program. Files that it makes
    were there before. It comes before the same again too, so it makes none that is there. Nor may it make one again that an
    interruption took away, which is a crash: a file that the operation replaces or removes belongs in the world."""
    again: bool = True
    """Whether the same is done again when it was killed or wasn't answered with `done`."""
    then: Step | None = None
    """What comes next by itself, also when nobody interrupted, such as the next digest."""
    is_there: Callable[[Stage], bool | None] | None = None
    """Whether its effect is there; None where a part is. Else the notes say so, and one that changes no note isn't held to
    R3 without this."""
    moves: tuple[str, ...] = ()
    """Further folders that `moved` also moves, each in plays of its own, as `home/.claude-work/.claude`."""
    asks: Callable[[Stage], Iterable[str]] | None = None
    """What is asked after each event while nobody interrupts, after each interruption and at the end: what is wrong there. Each
    private file needs it: R4 compares rights only in the end, and says nothing of those that were too wide for a moment."""
    whole: tuple[str, ...] = ()
    """Files that aren't notes and that R1 and R2 hold to the same, as `home/.claude/settings.json`."""
    readable: tuple[str, ...] = ()
    """Files besides notes and its config folder that the second account reads (R7), as `vault/.erudition/catch-up.log`."""
    apart: Mapping[str, str] = dataclasses.field(default_factory=dict)
    """Files that may differ from a run that nobody interrupted, each with why. Also a lock that stays after the answer, which
    its process rightly keeps for as long as it lives."""
    between: Mapping[str, str] = dataclasses.field(default_factory=dict)
    """What a note may hold for a moment though it is neither old nor new: a pattern for the text, and why nobody takes that
    for the note."""
    then_ends: tuple[int, ...] = ()
    """The codes besides 0 with which `then` may end, where it is a command."""
    threads: bool = False
    """Its events come in another order each time, so a moment goes by its event and not by its number."""
    systems: tuple[str, ...] = SYSTEMS

    def __post_init__(self) -> None:
        if isinstance(self.run, _Page) and any(re.search(pattern, f"{status} {body}") for pattern in self.done for status in (200, 201, 202, 204) for body in ("", "{}")):
            raise ValueError(f"{self.name}: the page says 200 also when it did nothing, so `done` has to name what its body says then, as `^200.*\"on\": true`; "
                             "or `done=()` and `unsure=(r'.',)`, and `is_there` says whether it worked")
        if self.done and self.is_there is None and not (*self.touches, *self.whole):
            raise ValueError(f"{self.name} changes no note, so nothing says whether its answers are true. {ADD_IS_THERE}")


ADD_IS_THERE = "Give it `is_there=`, which looks whether its effect is there; or `done=()` and `unsure=(r'.',)` if its answers claim nothing, as a hook's do"


@dataclasses.dataclass(frozen=True)
class Known:
    """A fault that isn't cured yet. It is red once it no longer shows up, in a run that played all moments it can show at."""

    operation: str
    way: str
    rule: str
    event: str
    """As a red play names it, and `*` stands for anything: `rename to vault/.erudition/digest-state.json#1`."""
    file: str
    """What the fault is about, as a red play names it. What no entry names is red, also at the same moment."""
    cured_by: str
    """The ticket, or the backlog's line. The entry stands in that ticket's area, wherever its operation does."""
    systems: tuple[str, ...] = SYSTEMS
    cut: bool = False
    """For the plays that end a git by its time, and for those alone. How far it came differs, so no run says that such an
    entry is gone; the log says how often it was seen."""
    beside: str = ""
    """The file of another fault that has to be in the same play, as a lock of git's, of which this one comes. `*` stands for anything."""
    line: str = ""
    """What each line that differs has to fit, as a pattern for `Fault.lines`, as `^\\+ - \\[\\[Garden\\]\\] Pruned`. An entry for what a
    file holds has to have one. Any other line in the same file is another fault, and red."""

    def __post_init__(self) -> None:
        is_of_itself = self.file.startswith("vault/.git/") or IS_TEMP.search(self.file) or IS_LOCK.search(self.file)
        if "/" in self.file and not is_of_itself and not self.line:
            raise ValueError(f"KNOWN: the entry for {self.operation} at {self.event!r} names no line of {self.file}, so it would hide any other fault in that file")
        if self.file.strip("*") == "":
            raise ValueError(f"KNOWN: the entry for {self.operation} at {self.event!r} names no file, so it would hide any other fault")
        if self.line and any(re.search(self.line, f"{sign} a line that nobody wrote") for sign in "+-"):
            raise ValueError(f"KNOWN: the entry for {self.operation} at {self.event!r} has a pattern that fits any line: {self.line!r}")


# --- the ways in -----------------------------------------------------------------------------------------------------


SLIPS = (TypeError, AttributeError, NameError, LookupError, AssertionError)
"""What no tool says on purpose: the server tells an agent of it as of any other error, and here it is a crash."""


def tool(name: str, /, **given: Any) -> Step:
    """An agent's call of an MCP tool, and the text it gets."""

    def call(stage: Stage) -> str:
        import asyncio

        from mcp.server.fastmcp.exceptions import ToolError

        from erudition import server

        try:
            answer: Any = asyncio.run(server.mcp.call_tool(name, given))
        except ToolError as exc:
            if isinstance(exc.__cause__, SLIPS):
                raise
            return f"{type(exc).__name__}: {exc}"
        blocks = answer[0] if isinstance(answer, tuple) else answer
        return "\n".join(getattr(block, "text", "") for block in blocks)

    return call


def command(*args: str, stdin: str = "") -> Step:
    """`erudition <args>`: what it prints and, unless that is 0, what it ended with. `{root}` in an argument is the stage's folder."""

    def call(stage: Stage) -> str:
        from erudition import cli

        said, code = io.StringIO(), 0
        given, sys.stdin = sys.stdin, io.StringIO(stdin.replace("{root}", stage.root.as_posix()))
        try:
            with contextlib.redirect_stdout(said):
                cli.main([arg.replace("{root}", str(stage.root)) for arg in args])
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1 if exc.code else 0
        finally:
            sys.stdin = given
        return said.getvalue().strip() + (f"\n(ended with {code})" if code else "")

    return call


def hook(name: str, account: str = "", **given: Any) -> Step:
    """A hook as Claude Code runs it, with `given` as its JSON, and what it answers."""
    return command("hook", name, *(["--scope", account] if account else []), stdin=json.dumps(given))


def page(path: str, body: Mapping[str, Any], account: str = "personal", way: Callable[[Stage], Any] | None = None, **headers: str) -> Step:
    """What a button of the page asks the server: its status and its answer. The server and the login are there before the
    first moment. It takes no look of its own at T3 Code, doctor or new versions. This machine has no Tailscale, unless `way`
    makes a `door.Way` for the stage, as one into a `ui_world.Tailnet`; it is made before the first moment too."""
    return _Page(path, body, account, way, headers)


class _Page:
    def __init__(self, path: str, body: Mapping[str, Any], account: str, way: Callable[[Stage], Any] | None, headers: Mapping[str, str]) -> None:
        self.path, self.body, self.account, self.way, self.headers = path, body, account, way, headers

    def ready(self, stage: Stage) -> None:
        from erudition import door, ui
        from erudition.config import from_machine

        never = 1e9
        limits = ui.Limits(tick=never, look_every=never, look_lively=never, t3_every=never, t3_lists=never, doctor_look=never, version_look=never,
                           door_look=never, split_after=never)
        self.server = ui.Server(from_machine(), limits, ("true",), started_as=self.account, way=self.way(stage) if self.way else door.Way(tailscale=lambda: None) if _way_takes_it(door) else None)
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        token = self.server.login_link(self.account).split("#login=")[1]
        self.server.syncer.ask = lambda *_, **__: None  # type: ignore[method-assign]
        # Each request wakes these two, and they read the accounts' lock when they come to it.
        self.server.t3.asked = self.server.t3.lists.wanted = lambda *_, **__: None  # type: ignore[method-assign]
        self.key = json.loads(self._ask("/api/login", {"token": token}, {})[1])["key"]

    def _ask(self, path: str, body: Mapping[str, Any], headers: Mapping[str, str]) -> tuple[int, str]:
        import http.client

        host = f"127.0.0.1:{self.server.server_port}"
        connection = http.client.HTTPConnection(host, timeout=HANGS)
        try:
            connection.request("POST", path, json.dumps(body), {"Origin": f"http://{host}", "Content-Type": "application/json", **headers})
            answer = connection.getresponse()
            return answer.status, answer.read().decode()
        finally:
            connection.close()

    def __call__(self, stage: Stage) -> str:
        status, text = self._ask(self.path, self.body, {"X-Erudition-Key": self.key, **self.headers})
        return f"{status} {text}"


def _way_takes_it(door: Any) -> bool:
    return "tailscale" in getattr(door.Way, "__dataclass_fields__", {})


# --- the process that runs a step ------------------------------------------------------------------------------------

OPENS_TO_WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
IN_A_NAME = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{16,}(?![0-9A-Za-z])|(?<=-)[0-9a-f]{8}(?![\w-])")
"""What Erudition makes at random, by its form: `token_hex` and hashes of 16 digits and more, a commit's too, and the eight
behind a file's name (`.settings.json-1a2b3c4d.new`). The 12 of a line's `^id` and a session's id come of what they stand
for, so they stay: each says which."""
IN_A_TEXT = re.compile(rf"(?<![\w-])(?:[A-Za-z0-9_-]{{43}}|[A-Za-z0-9_-]{{22}})(?![\w-])|{IN_A_NAME.pattern}")
"""And `token_urlsafe` of 32 and of 16 bytes, by its length alone: no sign is sure to be in one. So a word of that length is
masked too, in both runs."""
STAMP = re.compile(r"(?<!\d)\d{8}[-T]\d{6,9}Z?(?!\d)")
"""The second in a name: `settings.json.bak-20270102-122923`."""
PROCESS = re.compile(r"(?<=[.-])\d+(?:-\d+)?(?=\.tmp(?![\w.]))")
"""The number of the process, and of its thread, in a temp file's name: `.settings.json.98701.tmp`."""
MINUTE = re.compile(r"(?<=\d{4}-\d\d-\d\d )\d{4}(?= )")
OWN = ("vault/.erudition/*", "home/.config/erudition/*", "vault/System/*.toml", "vault/System/*.lock", "*/MEMORY.md")
"""Erudition's own files: what it keeps, its config, the map of machines, the lock of the accounts, the interface and the list
of memories. Each is held while it is read, as are what `touches` and `whole` name and every file that the operation writes."""
HEARD = {"open", "os.chmod", "os.rename", "os.remove", "os.link", "os.symlink", "os.truncate", "os.mkdir", "os.rmdir", "sqlite3.connect", "subprocess.Popen"}


class Event(NamedTuple):
    """One file event, as the uninterrupted run tells it."""

    label: str
    file: str
    """The file that it is about, below the stage's folder: where a rename leads, if something is there, else what is renamed."""
    is_there: bool
    writes: bool
    """Whether bytes are written after it, so that a full disk differs."""
    places: tuple[str, ...]
    """The functions of `erudition/` on the way to it, the innermost first."""
    state: str
    """All files of the stage at that moment, as one sum, and how many programs were started behind it."""
    half: int
    """Where a file that was opened in place is cut to leave half of what it got; -1 for none."""
    took: float
    """How long a git took that writes; 0 for any other event."""
    source: str
    """The file that a rename takes away."""


def plain_name(name: str) -> str:
    """A file's name without what another run names otherwise: what is random, the process, and the time."""
    return MINUTE.sub("<minute>", PROCESS.sub("*", STAMP.sub("*", IN_A_NAME.sub("*", name))))


def argv_of(program: Any, args: Any) -> list[str]:
    """What a program was started with, as the audit event tells it.

    platform: on Windows that is one line, made by `subprocess.list2cmdline`, and no program is named."""
    if isinstance(args, (list, tuple)):
        return [str(word) for word in args]
    if program is not None:
        return [str(program)]
    words = re.findall(r'"((?:\\.|[^"\\])*)"|(\S+)', str(args))
    return [re.sub(r'(\\+)(?="|$)', lambda found: "\\" * (len(found[1]) // 2), quoted) if not bare else bare.replace('\\"', '"') for quoted, bare in words]


def name_of_program(argv: Sequence[Any]) -> str:
    return PureWindowsPath(str(argv[0])).stem.lower()


def _git_word(argv: Sequence[Any]) -> str:
    """The command of git's in an argv, without what stands before it (`-C <folder>`, `-c <setting>`, `--no-…`)."""
    words = iter([str(word) for word in argv][1:])
    for word in words:
        if word in ("-C", "-c"):
            next(words, None)
        elif not word.startswith("-"):
            return word
    return ""


WAIT_FOR_FILES = {str(PACKAGE / name) for name in ("dailynote.py", "logline.py", "git_utils.py", "versions.py")}
"""The modules that wait for nothing but a file or a lock, which in a play stays as it is."""

AT_MOST = 0.0002


class _Clock(threading.local):
    """Their pauses take a fraction of a millisecond, and the rest is only added to the clock of the thread that waits."""

    ahead = 0.0
    sleep, monotonic = staticmethod(time.sleep), staticmethod(time.monotonic)

    def begin(self) -> None:
        time.sleep, time.monotonic = self._slept, lambda: self.monotonic() + self.ahead

    def _slept(self, seconds: float) -> None:
        if seconds > AT_MOST and sys._getframe(1).f_code.co_filename in WAIT_FOR_FILES:
            self.ahead += seconds - AT_MOST
            seconds = AT_MOST
        self.sleep(seconds)


class Ear:
    """Hears the file events of the step that runs in this process, and interrupts it at the moment it was told."""

    def __init__(self, stage: Stage, asked: Mapping[str, Any], asks: Callable[[Stage], Iterable[str]] | None, tell: Callable[[dict[str, Any]], None]) -> None:
        self.stage, self.asked, self.asks, self.tell = stage, asked, asks, tell
        self.root = os.path.abspath(stage.root) + os.sep
        self.as_claude_writes_it = re.sub("[^A-Za-z0-9]", "-", os.path.realpath(stage.root))
        """Claude Code names a project's folder by the whole path of it, which is another one on each machine."""
        self.way, self.at, self.more = asked.get("way"), asked.get("at", 0), asked.get("more", "")
        self.events: list[list[Any]] = []
        self.reads: list[str] = []
        """Each opening of a file to be read, by its file and which time it is, in their order."""
        self.is_for_one_read = False
        self.wrong: dict[str, str] = {}
        self.counted: dict[str, int] = {}
        self.held = ""
        self.begun = 0
        self.is_on = False
        self.half_of: tuple[str, int] | None = None
        self.of_thread = threading.local()
        self.lock = threading.RLock()
        self.sleep, self.monotonic = time.sleep, time.monotonic
        self.gits: dict[int, tuple[int, float]] = {}

    def only_guards(self) -> None:
        """For a step that nobody interrupts and nobody counts: it writes nowhere but on the stage either."""
        if not Ear.is_guarded:
            Ear.is_guarded = True
            sys.addaudithook(self._guards)
            _stand_in_for_programs(self)

    is_guarded = False
    """Whether an earlier step of this process did that, which can't be undone."""

    def _guards(self, event: str, args: tuple[Any, ...]) -> None:
        if event not in HEARD or event == "subprocess.Popen" or event == "open" and not (isinstance(args[2], int) and args[2] & OPENS_TO_WRITE):
            return
        for at in (0, 1) if event in ("os.rename", "os.link", "os.symlink") else (0,):
            self._is_on_the_stage(event, self._path(event, args, at))

    def _is_on_the_stage(self, label: str, path: str) -> None:
        if path and not path.startswith(self.root) and path != os.path.abspath(os.devnull):
            self.tell({"outside": f"{label} {path}"})
            raise PermissionError(13, "A play writes nowhere but in its own folder", path)

    def begin(self) -> None:
        if self.way == "full":
            self.fills = _fill_the_disk if self.asked["has_a_limit"] else _write_through_a_stand_in()
        sys.addaudithook(self._hears)
        _stand_in_for_programs(self)
        self.is_on = True

    def _hears(self, event: str, args: tuple[Any, ...]) -> None:
        if event not in HEARD or not self.is_on or getattr(self.of_thread, "is_mine", False):
            return
        self.of_thread.is_mine = True
        try:
            with self.lock:
                self._heard(event, args)
        finally:
            self.of_thread.is_mine = False

    def _heard(self, event: str, args: tuple[Any, ...]) -> None:
        kind = event.removeprefix("os.")
        if event == "subprocess.Popen":
            self._is_free_again("")
            return self._starts(argv_of(args[0], args[1]))
        paths = [path for path in (self._path(event, args, at) for at in ((0, 1) if event in ("os.rename", "os.link", "os.symlink") else (0,))) if path]
        if not paths or paths[0] == os.path.abspath(os.devnull):
            return None
        self._is_free_again(paths[0])
        opens = event == "open" and isinstance(args[2], int) and args[2] & OPENS_TO_WRITE
        # platform: a file made through `opener` is told twice, by io.open and by the os.open in it.
        is_second = opens and args[1] is None and getattr(self.of_thread, "last", None) == (paths[0], "by mode")
        if event != "open" or opens:
            self.of_thread.last = (paths[0], "by mode" if event == "open" and args[1] is not None else kind)
            if not is_second:
                about = paths[-1] if os.path.lexists(paths[-1]) else paths[0]
                label = {"rename": "rename to", "link": "link to", "symlink": "link to", "sqlite3.connect": "database"}.get(kind, kind)
                self._moment(f"{label} {self._named(paths[-1])}", about, bool(opens) or event == "sqlite3.connect", event == "open", paths)
        else:
            self._reads(paths[0])
        if self.held and self.held in paths and os.path.lexists(self.held):
            if event == "sqlite3.connect":
                import sqlite3

                raise sqlite3.OperationalError("unable to open database file")
            raise PermissionError(13, "It is being used by another process (played)", self.held)
        return None

    def _reads(self, path: str) -> None:
        """A file is opened to be read, which is a moment for "held" alone: each time, since who checks first and refuses is held
        the first time and never comes to the second."""
        if not path.startswith(self.root) or not os.path.isfile(path):
            return
        label = f"read {self._named(path)}"
        nth = self.counted[label] = self.counted.get(label, 0) + 1
        self.reads.append(f"{label[5:]}#{nth}")
        if self.way == "held" and self.asked["event"] == f"{label}#{nth}":
            self.tell({"reached": True})
            self.held, self.is_for_one_read = path, self.more == "read"

    def _is_free_again(self, path: str) -> None:
        """Its reader has given up, since something happens to another file: to nothing with a path, when a program starts."""
        if self.is_for_one_read and path != self.held:
            self.held, self.is_for_one_read = "", False

    def _path(self, event: str, args: tuple[Any, ...], at: int) -> str:
        path = args[at]
        if event == "os.symlink" and at == 0:
            return ""
        if event == "os.chmod" and isinstance(path, int):
            return _path_of(path)
        if isinstance(path, int):
            return ""
        name = os.fsdecode(path) if isinstance(path, (str, bytes, os.PathLike)) else ""
        if name == ":memory:" or not name:
            return ""
        below = {"os.rename": 2, "os.link": 2, "os.remove": 1, "os.rmdir": 1, "os.mkdir": 2, "os.chmod": 2, "os.symlink": 2}.get(event)
        if below is not None and not os.path.isabs(name):
            number = args[below + at] if event in ("os.rename", "os.link") else args[below] if len(args) > below else -1
            if isinstance(number, int) and number >= 0:
                name = os.path.join(_path_of(number), name)
        return os.path.abspath(name)

    def _named(self, path: str) -> str:
        if not path.startswith(self.root):
            return path
        return plain_name(path[len(self.root):].replace(self.as_claude_writes_it, "-stage").replace(os.sep, "/"))

    def _starts(self, argv: list[str]) -> None:
        name = name_of_program(argv)
        writes = name == "git" and _git_word(argv) in WRITING_GITS
        said = _git_word(argv) if name == "git" else ""
        self._moment(f"start {name} {said}".strip(), "", writes, False, [], is_git=writes)

    # --- a moment ---

    def _moment(self, label: str, about: str, writes: bool, is_open: bool, paths: list[str], is_git: bool = False) -> None:
        number = self.counted["all"] = self.counted.get("all", 0) + 1
        of_label = self.counted[label] = self.counted.get(label, 0) + 1
        for path in paths:
            self._is_on_the_stage(label.partition(" ")[0], path)
        if self.way is None:
            return self._writes_down(label, about, paths[-1] if paths else "", writes, is_open, paths[0] if label.startswith("rename to ") else "")
        if self.half_of and self.way == "killed":
            self._cut_in_half()
        is_it = f"{label}#{of_label}" == self.asked["event"] if self.asked.get("threads") else number == self.at
        if is_it:
            if not self.asked.get("threads") and f"{label}#{of_label}" != self.asked["event"]:
                self.tell({"otherwise": f"{label}#{of_label}"})
            self._interrupts(about, paths)
        return None

    def _interrupts(self, about: str, paths: list[str]) -> None:
        if self.way == "killed" and self.more == "half":
            self.half_of = (about, int(self.asked["cut"]))
        elif self.way == "killed" and self.more.endswith("%"):
            self.ends_git_after = float(self.asked["cut"])
            self.ends_all = _together()
        elif self.way == "killed":
            self.die()
        elif self.way == "moved":
            self._moves(self.stage.root / self.asked["folder"])
        elif self.way == "held":
            self.tell({"reached": True})
            if self.more == "real":
                _hold(about)
            else:
                self.held = about
        elif self.way == "full":
            self.tell({"reached": True})
            self.fills()

    def _moves(self, folder: Path) -> None:
        try:
            os.rename(folder, aside(folder))
        except OSError as exc:
            # platform: Windows renames no folder in which a file is open.
            self.tell({"refused": f"{type(exc).__name__}"})
            os._exit(DEAD)
        self.tell({"reached": True})

    def _cut_in_half(self) -> None:
        assert self.half_of
        os.truncate(*self.half_of)
        self.die()

    ends_git_after = -1.0
    ends_all: Callable[[], object] = staticmethod(lambda: os._exit(DEAD))

    def die(self) -> None:
        self.tell({"reached": True})
        os._exit(DEAD)

    def git_runs(self, process: subprocess.Popen[Any], argv: Any) -> None:
        """A git that writes has begun: when nobody interrupts, its time is taken; else it may be the one that ends with this
        process, at the latest when it is over."""
        if not self.is_on or _git_word(argv) not in WRITING_GITS:
            return
        if self.way is None:
            self.gits[id(process)] = (len(self.events) - 1, self.monotonic())
        elif self.ends_git_after >= 0:
            after, self.ends_git_after = self.ends_git_after, -1.0
            self.gits[id(process)] = (-1, 0.0)
            threading.Thread(target=self._dies_with, args=(process, after), daemon=True).start()

    def git_ended(self, process: subprocess.Popen[Any]) -> None:
        if (found := self.gits.pop(id(process), None)) is None:
            return
        if self.way is not None:
            self.is_on = False
            self.die()
        self.events[found[0]][7] = self.monotonic() - found[1]

    def _dies_with(self, process: subprocess.Popen[Any], after: float) -> None:
        self.sleep(after)
        self.is_on = False
        self.tell({"reached": True})
        with contextlib.suppress(OSError):
            if sys.platform != "win32":
                os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        self.ends_all()

    def ends(self) -> None:
        """The moment after the last event, before the answer is out."""
        with self.lock:
            self.is_on = False
            if self.way == "killed" and self.half_of:
                self._cut_in_half()
            if self.way == "killed" and self.at == self.counted.get("all", 0) + 1:
                self.die()
            if self.way is None:
                self._looks_back()

    # --- while nobody interrupts ---

    def _writes_down(self, label: str, about: str, target: str, writes: bool, is_open: bool, source: str) -> None:
        self._looks_back()
        size = os.path.getsize(about) if is_open and os.path.isfile(about) else 0
        self.before_it = (target, size, is_open, label)
        self.events.append([label, self._named(about) if about else "", bool(about) and os.path.lexists(about), writes, _places(), f"{sum_of(self.stage.root)} {self.begun}", -1, 0.0, self._named(source) if source else ""])
        return None

    before_it: tuple[str, int, bool, str] | None = None
    """The last event's file, or where its rename led; how large that was; whether it was opened; the event."""

    def _looks_back(self) -> None:
        """What the last event did, now that it is over."""
        if self.before_it is None:
            return
        (target, size, is_open, label), self.before_it = self.before_it, None
        if is_open and os.path.isfile(target):
            now = os.path.getsize(target)
            is_added = now > size and size > 0
            self.events[-1][6] = (size + (now - size) // 2 if is_added else now // 2) if now and now != size or now and not is_added else -1
        for said in self.asks(self.stage) if self.asks else ():
            self.wrong.setdefault(said, f"after {label}")


def _path_of(number: int) -> str:
    """The path of an open file, which `os.fchmod` is given, or of an open folder, by which `shutil.rmtree` names its files."""
    if sys.platform == "darwin":
        import fcntl

        return os.fsdecode(fcntl.fcntl(number, fcntl.F_GETPATH, b"\0" * 1024).rstrip(b"\0"))
    if sys.platform == "win32":
        import msvcrt

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetFinalPathNameByHandleW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
        found = ctypes.create_unicode_buffer(32768)
        kernel.GetFinalPathNameByHandleW(msvcrt.get_osfhandle(number), found, len(found), 0)
        return found.value.removeprefix("\\\\?\\")
    return os.readlink(f"/proc/self/fd/{number}")


def _places() -> list[str]:
    """The functions of `erudition/` that led here, the innermost first, each as its file and its outermost name."""
    found: list[str] = []
    frame, package = sys._getframe(1), str(PACKAGE) + os.sep
    while frame is not None:
        code = frame.f_code
        if code.co_filename.startswith(package):
            name = f"{code.co_filename[len(package):].replace(os.sep, '/')} {code.co_qualname.partition('.<locals>')[0]}"
            if name not in found:
                found.append(name)
        frame = frame.f_back
    return found


def sum_of(root: Path) -> str:
    """One sum of every file and folder below `root`: where it is, its number, its size and when it was written."""
    import hashlib

    found: list[str] = []
    folders = [str(root)]
    while folders:
        with contextlib.suppress(OSError), os.scandir(folders.pop()) as entries:
            for entry in entries:
                with contextlib.suppress(OSError):
                    now = entry.stat(follow_symlinks=False)
                    is_folder = stat.S_ISDIR(now.st_mode)
                    found.append(f"{entry.path}|{now.st_mode}" if is_folder else f"{entry.path}|{now.st_mode}|{now.st_ino}|{now.st_size}|{now.st_mtime_ns}")
                    if is_folder:
                        folders.append(entry.path)
    return hashlib.blake2b("\n".join(sorted(found)).encode("utf-8", "surrogatepass"), digest_size=8).hexdigest()


def aside(folder: Path) -> Path:
    return folder.with_name(f"{folder.name} moved")


def _fill_the_disk() -> None:
    if sys.platform == "win32":
        raise AssertionError("Windows has no largest size for a process's files")
    import resource

    # platform: Python leaves the signal ignored, so a write fails with EFBIG; what it starts is told to do so too (`_Started`).
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))


def _write_through_a_stand_in() -> Callable[[], None]:
    """What fills the disk where the system sets no largest size for a process's files, as on Windows: every file that Python
    opens from now on asks at each write whether that has happened. So one that is open already takes no byte more either, and
    the one at whose opening it happens takes none. Git and SQLite, which open their own, aren't played."""
    import builtins

    real_open, real_write, is_full = io.open, os.write, threading.Event()

    def refuses(number: int) -> None:
        if is_full.is_set() and stat.S_ISREG(os.fstat(number).st_mode):
            raise OSError(28, "No space left on device (played)")

    class Filling(io.FileIO):
        def write(self, data: Any) -> int:
            refuses(self.fileno())
            return super().write(data)

    def opened(file: Any, mode: str = "r", buffering: int = -1, encoding: str | None = None, errors: str | None = None, newline: str | None = None,
               closefd: bool = True, opener: Any = None) -> Any:
        if not set(mode) & set("wax+"):
            return real_open(file, mode, buffering, encoding, errors, newline, closefd, opener)
        raw = Filling(file, mode.replace("b", "").replace("t", ""), closefd, opener)
        if buffering == 0:
            return raw
        size = buffering if buffering > 1 else io.DEFAULT_BUFFER_SIZE
        buffered: Any = io.BufferedRandom(raw, size) if "+" in mode else io.BufferedWriter(raw, size)
        if "b" in mode:
            return buffered
        text = io.TextIOWrapper(buffered, encoding, errors, newline, line_buffering=buffering == 1)
        text.mode = mode  # type: ignore[misc]
        return text

    def write(number: int, data: Any) -> int:
        refuses(number)
        return real_write(number, data)

    builtins.open = io.open = opened  # type: ignore[assignment]
    os.write = write
    return is_full.set


def _hold(path: str) -> None:
    """Opens a file so that Windows lets nobody else open, rename or remove it, until this process ends."""
    if sys.platform != "win32":
        raise AssertionError("only Windows holds a file so")
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    handle = kernel.CreateFileW(path, 0x80000000, 0, None, 3, 0, None)
    if handle in (None, ctypes.c_void_p(-1).value):
        raise AssertionError(f"{path} can't be held ({ctypes.get_last_error()})")


def _together() -> Callable[[], object]:
    """What ends this process with all that it starts from now on.

    platform: on Windows the `git` on PATH only starts the real one and waits, and that one goes on when the first is ended."""
    if sys.platform != "win32":
        return lambda: os.killpg(0, signal.SIGKILL)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    kernel.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    job = kernel.CreateJobObjectW(None, None)
    if not job or not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
        raise AssertionError(f"the play can't be ended together with its git ({ctypes.get_last_error()})")
    return lambda: kernel.TerminateJobObject(job, DEAD)


def _stand_in_for_programs(ear: Ear) -> None:
    """Git's time is taken, or it is ended; what starts behind a hook is only told, since the play runs it when its turn comes."""
    from erudition import launch

    class Started(subprocess.Popen):  # type: ignore[type-arg]
        def __init__(self, args: Any, *given: Any, **more: Any) -> None:
            if ear.way == "full" and ear.asked["has_a_limit"]:
                # platform: `restore_signals` gives the program the signal's default back, which ends it in place of refusing the write.
                more["restore_signals"] = False
            super().__init__(args, *given, **more)
            if isinstance(args, (list, tuple)) and Path(str(args[0])).stem.lower() == "git":
                ear.git_runs(self, args)

        def wait(self, timeout: float | None = None) -> int:
            code = super().wait(timeout)
            ear.git_ended(self)
            return code

    def begun(argv: list[str], *_: Any, env: Mapping[str, str] | None = None, **__: Any) -> Any:
        sys.audit("subprocess.Popen", argv[0], argv, None, None)
        words = argv[argv.index("erudition") + 1:] if "erudition" in argv else argv[1:]
        given = {name: value for name, value in (env or os.environ).items() if os.environ.get(name) != value}
        gone = [name for name in os.environ if env is not None and name not in env]
        ear.begun += 1
        ear.tell({"behind": words, "env": given, "without": gone})
        return SimpleNamespace(pid=0, poll=lambda: None, wait=lambda timeout=None: 0, returncode=None)

    subprocess.Popen = Started  # type: ignore[misc]
    launch.subprocess = SimpleNamespace(**{**vars(subprocess), "Popen": begun})  # type: ignore[attr-defined]


def _nobody_else() -> None:
    """What of this machine no play may reach."""
    from erudition import tailscale

    tailscale.installed = lambda: None  # type: ignore[assignment]


def _runs(stage: Stage, asked: Mapping[str, Any], number: int) -> None:
    """One step, in this process, which ends with it. What it tells goes into the pipe `number`, one JSON a line."""
    def tell(what: dict[str, Any]) -> None:
        data = (json.dumps(what) + "\n").encode()
        while data:
            data = data[os.write(number, data):]

    _works_at_most(asked["work"])
    operation = named(asked["operation"], asked["module"])
    _nobody_else()
    ear = Ear(stage, asked, operation.asks, tell)
    is_played = asked["step"] == "run" and "way" in asked
    if not is_played:
        ear.only_guards()
    if asked["step"] == "build":
        _as_the_personal_account()
        operation.world.build(stage)
        tell({"answer": ""})
        return
    step: Step
    if asked["step"] == "behind":
        os.environ.update(asked["env"])
        for name in asked["without"]:
            os.environ.pop(name, None)
        step = command(*asked["args"])
    else:
        if asked["step"] == "another turn":
            _as_the_personal_account()
        step = {"run": operation.run, "then": operation.then or operation.run, "stop": next_stop(operation.world.account), "another turn": next_stop()}[asked["step"]]
    if asked["step"] in ("run", "then"):
        there = {rel for rel, _ in files_of(stage.root)}
        if operation.ready is not None:
            operation.ready(stage)
        if not is_played and (back := sorted({rel for rel, _ in files_of(stage.root)} - there)):
            tell({"put back": back})
            return
        if (make := getattr(step, "ready", None)) is not None:
            make(stage)
    _tells_when_a_hook_fails(tell, bool(asked.get("way")))
    if is_played:
        if asked["way"] is None:
            tell({"before": state_of(stage, operation)})
        _as_if_the_lock_had_just_come(stage)
        ear.begin()
    if asked.get("way") or not is_played:
        _Clock().begin()
    try:
        answer = step(stage)
    except Exception as exc:  # noqa: BLE001
        import traceback

        tell({"fell": [type(exc).__name__, traceback.format_exc()[-3000:]]})
        return
    if is_played:
        ear.ends()
    tell({"answer": answer[:MOST_SAID], "events": ear.events, "reads": ear.reads, "wrong": ear.wrong})


def _as_if_the_lock_had_just_come(stage: Stage) -> None:
    """From another machine. Else whether the accounts' lock is read, which is a moment, hangs on when this process loaded the
    server, which keeps it for as long as its file is the same one."""
    lock = stage.vault / "System" / "access.lock"
    with contextlib.suppress(OSError):
        was = lock.stat()
        os.utime(lock, ns=(was.st_atime_ns, was.st_mtime_ns + 1_000_000))


def _tells_when_a_hook_fails(tell: Callable[[dict[str, Any]], None], is_interrupted: bool) -> None:
    """A hook that fails answers `{}` and says so on stderr alone. An interrupted one may fail for what was done to it, and
    what comes afterwards may not."""
    import sqlite3
    import traceback

    from erudition import access, hooks

    asks = getattr(hooks._run_session_hook, "asks", hooks._run_session_hook)
    fine = (access.ScopeError, *((OSError, sqlite3.Error, subprocess.SubprocessError) if is_interrupted else ()))

    def told(*given: Any) -> Any:
        try:
            return asks(*given)
        except (Exception, SystemExit) as exc:
            if not isinstance(exc, fine):
                tell({"fell": [type(exc).__name__, traceback.format_exc()[-3000:]]})
            raise
    told.asks = asks  # type: ignore[attr-defined]
    hooks._run_session_hook = told


def _works_at_most(seconds: int) -> None:
    if sys.platform == "win32":
        return
    import resource

    spent = resource.getrusage(resource.RUSAGE_SELF)
    resource.setrlimit(resource.RLIMIT_CPU, (int(spent.ru_utime + spent.ru_stime) + seconds, resource.getrlimit(resource.RLIMIT_CPU)[1]))


def _held_by(pid: int) -> int:
    """The bytes of memory that a process holds, swapped ones too. 0 where that isn't known: on Windows nobody looks."""
    if sys.platform == "linux":
        with contextlib.suppress(OSError):
            lines = Path(f"/proc/{pid}/status").read_text(encoding="utf-8").splitlines()
            return 1024 * sum(int(line.split()[1]) for line in lines if line.startswith(("VmRSS:", "VmSwap:")))
    if sys.platform == "darwin":
        usage = (ctypes.c_uint64 * 64)()
        if ctypes.CDLL(None).proc_pid_rusage(pid, 0, ctypes.byref(usage)) == 0:
            return usage[9]  # platform: ri_phys_footprint of rusage_info_v0
    return 0


def _as_the_personal_account() -> None:
    for name in ("CLAUDE_CONFIG_DIR", "ERUDITION_SCOPE"):
        os.environ.pop(name, None)


def next_stop(account: str = "") -> Step:
    """The end of a turn in the vault."""
    def call(stage: Stage) -> str:
        os.environ["CLAUDE_PROJECT_DIR"] = str(stage.vault)
        return hook("stop", account, cwd=str(stage.vault), session_id="0000-later")(stage)
    return call


def inside() -> None:
    """The process that runs the steps: `python -c … <stage> <module> <operation>`, with a request a line on its stdin. With
    `itself` behind them it makes no copies and runs them one after the other."""
    sys.dont_write_bytecode = True
    stage, module, name = Stage(Path(sys.argv[1])), sys.argv[2], sys.argv[3]
    world = named(name, module).world
    if len(sys.argv) > 4:
        is_loaded = False
        for line in sys.stdin:
            asked = json.loads(line)
            if asked["step"] not in ("build", "stop") and not is_loaded:
                _loads(world)
                is_loaded = True
            try:
                _runs(stage, asked, 1)
            except BaseException:  # noqa: BLE001
                import traceback

                traceback.print_exc()
            sys.stderr.flush()
            os.write(1, b'{"over": true}\n')
        os._exit(0)
    importlib.import_module("erudition.cli")
    is_loaded = False
    for line in sys.stdin:
        asked = json.loads(line)
        if asked["step"] != "build" and not is_loaded:
            _loads(world)
            is_loaded = True
        print(json.dumps(_in_a_copy(stage, asked)), flush=True)


def _loads(world: World) -> None:
    for module in ("erudition.hooks", "erudition.launch", *world.loads):
        importlib.import_module(module)


def _in_a_copy(stage: Stage, asked: Mapping[str, Any]) -> dict[str, Any]:
    if sys.platform == "win32":
        raise AssertionError("Windows makes no copies of a process")
    told, tells = os.pipe()
    said, says = os.pipe()
    child = os.fork()
    if child == 0:
        try:
            os.setsid()
            os.close(told)
            os.close(said)
            nothing = os.open(os.devnull, os.O_RDONLY)
            for number, copy in ((nothing, 0), (says, 1), (says, 2)):
                os.dup2(number, copy)
            # platform: a stream that was made for a file asks the pipe in its place where it stands, and fails.
            sys.stdout, sys.stderr = (io.TextIOWrapper(io.FileIO(number, "w", closefd=False), "utf-8", "replace", write_through=True) for number in (1, 2))
            _runs(stage, asked, tells)
        except BaseException:  # noqa: BLE001
            import traceback

            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
        os._exit(0)
    os.close(tells)
    os.close(says)
    return _waited_for(child, told, said, asked["limit"], asked["most"])


def _waited_for(child: int, told: int, said: int, limit: float, most: int) -> dict[str, Any]:
    """What the copy told and said until it ended. What it started goes on as in life, and is ended when its time is over."""
    got: dict[int, bytearray] = {told: bytearray(), said: bytearray()}
    until, code, is_open = time.monotonic() + limit, None, {told, said}
    ended_for = f"after {limit:.0f} seconds"
    while True:
        ready = select.select(list(is_open), [], [], 0.002 if code is not None else min(0.05, max(0.0, until - time.monotonic())))[0] if is_open else []
        for number in ready:
            data = os.read(number, 65536)
            if not data:
                is_open.discard(number)
            elif len(got[number]) < MOST_SAID or number == told:
                got[number] += data
        if code is None:
            ended, status = os.waitpid(child, 0 if not is_open else os.WNOHANG)
            if ended:
                code = os.waitstatus_to_exitcode(status)
                continue  # What it told last can have come after the look at its pipe.
        if code is not None and not ready and not _is_any_left(child):
            break
        if code is not None and not is_open:
            time.sleep(0.002)  # Nobody hears what goes on, and nothing above waits.
        if code is None and ((is_big := _held_by(child) > most) or len(got[told]) > MOST_TOLD):
            ended_for = f"when it held more than {most // 1_000_000} MB" if is_big else "since it told more than anybody reads"
            break
        if time.monotonic() > until:
            break
    outlives = code is not None and _is_any_left(child)
    with contextlib.suppress(OSError):
        os.killpg(child, signal.SIGKILL)
    if code is None:
        os.waitpid(child, 0)
    os.close(told)
    os.close(said)
    whole = got[told][:got[told].rfind(b"\n") + 1]
    return {"told": [json.loads(line) for line in whole.decode().splitlines()], "said": got[said].decode("utf-8", "replace"), "code": code, "outlives": outlives,
            "ended_for": ended_for if code is None else ""}


def _is_any_left(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except OSError:
        return False
    return True


# --- who plays ---------------------------------------------------------------------------------------------------------


def environment(stage: Stage, world: World | None = None) -> dict[str, str]:
    """What a program of a play finds: nothing of the machine but its programs and its day."""
    kept = {name: os.environ[name] for name in ("PATH", "TZ", "SYSTEMROOT", "SystemRoot", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")
            if name in os.environ}
    home, temp = stage.home, stage.root / "temp"
    mine = {
        "HOME": str(home), "USERPROFILE": str(home), "APPDATA": str(home / "AppData" / "Roaming"), "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "TMPDIR": str(temp), "TEMP": str(temp), "TMP": str(temp), "LANG": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
        "ERUDITION_VAULT_PATH": str(stage.vault), "ERUDITION_HOST": HOST, "T3CODE_CLI_PATH": str(stage.root / "no-t3"),
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"), "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "maintenance.auto", "GIT_CONFIG_VALUE_0": "false", "GIT_CONFIG_KEY_1": "gc.auto", "GIT_CONFIG_VALUE_1": "0",
    }
    if world is not None and world.account:
        mine |= {"CLAUDE_CONFIG_DIR": str(stage.work), "ERUDITION_SCOPE": world.account}
    more = {name: value.replace("{root}", str(stage.root)) for name, value in (world.env if world else {}).items()}
    return {**kept, **mine, **more}


START = "import sys; sys.path.insert(0, {tests!r}); import moments; moments.inside()"


class Answer(NamedTuple):
    """How a step ended."""

    text: str | None
    """None when it was killed before its answer."""
    told: list[dict[str, Any]]
    said: str
    code: int | None
    outlives: bool = False
    ended_for: str = ""
    step: str = ""

    def told_of(self, name: str) -> Any:
        return next((one[name] for one in self.told if name in one), None)


class Lone:
    """A process that runs steps itself, one after the other."""

    def __init__(self, argv: list[str], env: Mapping[str, str], folder: Path) -> None:
        import queue

        self.process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=folder,
                                        start_new_session=sys.platform != "win32")
        self.lines: queue.Queue[bytes] = queue.Queue()
        self.said = bytearray()
        for read in (self._listens, self._keeps_what_is_said):
            threading.Thread(target=read, daemon=True).start()

    def _listens(self) -> None:
        assert self.process.stdout
        for line in self.process.stdout:
            self.lines.put(line)
        self.lines.put(b"")

    def _keeps_what_is_said(self) -> None:
        assert self.process.stderr
        for line in self.process.stderr:
            if len(self.said) < MOST_SAID:
                self.said += line

    def asked(self, request: str) -> tuple[list[dict[str, Any]], str, int | None, bool, str]:
        import queue

        assert self.process.stdin
        begun, until = len(self.said), time.monotonic() + HANGS
        self.process.stdin.write(request.encode() + b"\n")
        self.process.stdin.flush()
        told: list[dict[str, Any]] = []
        code: int | None = 0
        ended_for = ""
        while True:
            try:
                line = self.lines.get(timeout=0.05)
            except queue.Empty:
                if _held_by(self.process.pid) > MOST_HELD:
                    ended_for = f"when it held more than {MOST_HELD // 1_000_000} MB"
                elif time.monotonic() > until:
                    ended_for = f"after {HANGS:.0f} seconds"
                else:
                    continue
                code = None
                break
            if not line:
                code = self.process.wait()
                break
            if line.startswith(b"{"):
                one = json.loads(line)
                if "over" in one:
                    break
                told.append(one)
        return told, self.said[begun:].decode("utf-8", "replace"), code, False, ended_for

    def end(self) -> None:
        with contextlib.suppress(OSError):
            if sys.platform == "win32":
                self.process.kill()
            else:
                os.killpg(self.process.pid, signal.SIGKILL)
        self.process.wait()
        for pipe in (self.process.stdin, self.process.stdout):
            with contextlib.suppress(OSError):
                assert pipe
                pipe.close()


class Runner:
    """Has the steps of one world run, each in a process of its own: a copy of a warm one where the system makes those."""

    def __init__(self, stage: Stage, operation: Operation, module: str, log: Path) -> None:
        self.stage, self.operation, self.module, self.log = stage, operation, module, log
        self.warm: subprocess.Popen[str] | None = None
        self.follower: Lone | None = None

    def _argv(self, *more: str) -> list[str]:
        return [sys.executable, "-c", START.format(tests=str(TESTS)), str(self.stage.root), self.module, self.operation.name, *more]

    def step(self, operation: Operation, step: str, **asked: Any) -> Answer:
        request = json.dumps({"operation": operation.name, "module": self.module, "step": step, "limit": HANGS, "most": MOST_HELD, "work": MOST_WORK, "has_a_limit": FORKS, **asked})
        return (self._in_a_copy(request) if FORKS else self._alone(step, request))._replace(step=step)

    def _in_a_copy(self, request: str) -> Answer:
        if self.warm is None:
            env = environment(self.stage, self.operation.world)
            (self.stage.root / "temp").mkdir(parents=True, exist_ok=True)
            with self.log.open("ab") as log:
                self.warm = subprocess.Popen(self._argv(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8", env=env,
                                             cwd=self.stage.root.parent)
        assert self.warm.stdin and self.warm.stdout
        self.warm.stdin.write(request + "\n")
        self.warm.stdin.flush()
        line = self.warm.stdout.readline()
        if not line:
            raise AssertionError(f"the warm process ended with {self.warm.wait()}:\n{self.log.read_text(encoding='utf-8', errors='replace')[-3000:]}")
        return self._answer(**json.loads(line))

    def _alone(self, step: str, request: str) -> Answer:
        """In a process without copies. The steps after the interruption share one, but for those of another account's or environment."""
        shares = step in ("run", "then", "stop") and '"way"' not in request
        one = self.follower if shares and self.follower else Lone(self._argv("itself"), environment(self.stage, self.operation.world), self.stage.root.parent)
        answer = self._answer(*one.asked(request))
        if shares and answer.code == 0:
            self.follower = one
        else:
            one.end()
            self.follower = None if one is self.follower else self.follower
        return answer

    def lets_go(self) -> None:
        """Before the stage is laid anew."""
        if self.follower:
            self.follower.end()
            self.follower = None

    def _answer(self, told: list[dict[str, Any]], said: str, code: int | None, outlives: bool, ended_for: str) -> Answer:
        return Answer(next((one["answer"] for one in told if "answer" in one), None), told, said, code, outlives, ended_for)

    def end(self) -> None:
        self.lets_go()
        if self.warm is not None:
            assert self.warm.stdin and self.warm.stdout
            self.warm.stdin.close()
            self.warm.wait(10)
            self.warm.stdout.close()
            self.warm = None


class Fault(NamedTuple):
    rule: str
    file: str
    told: str
    lines: tuple[str, ...] = ()
    """Each line that differs, where the fault is about what a file holds: `- ` before one that is missing, `+ ` before one that
    is too much. Or its rights, as `rights 0644 for 0600`."""


class Moment(NamedTuple):
    way: str
    """With the folder, for one of `Operation.moves`."""
    number: int
    event: str
    more: str = ""

    @property
    def is_cut(self) -> bool:
        """Whether a git is ended by its time."""
        return self.more.endswith("%")

    @property
    def is_read(self) -> bool:
        """Whether a file is opened to be read there. Then `number` counts those."""
        return self.event.startswith("read ")

    @property
    def id(self) -> str:
        return f"{self.way}/{'r' if self.is_read else ''}{self.number}{'+' if self.more else ''}{self.more}"


END = "the end"


class State(NamedTuple):
    """What a play left: the notes and the other files of the stage, by their paths, and what git says."""

    notes: dict[str, str]
    others: dict[str, str]
    git: dict[str, str]
    rights: dict[str, str]
    """Of each file, as `0644`. platform: on Windows a file's mode says nothing of who may read it, so there are none."""


TIMES = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:?\d\d)?|(?<![\w.-])1[789]\d{8}(\d{3}|\d{9})?(\.\d+)?(?![\w-])|\b\d\d:\d\d(:\d\d)?\b")
NUMBER = re.compile(r'"(port|pid)": ?\d+')
IS_TEMP = re.compile(r"(^|/)(\.write-|\.memory-|\.mirror-|\.ui-)[^/]*$|\.tmp$|\.unfinished(/|$)|\.(new|old)$|(^|/)\.(new|old)-|\.bak-[^/]*$|(^|/)\.bak/")
"""What is there for a while. An hour later it has to be gone, unless it stays too when nobody interrupts, as a backup does."""
IS_LOCK = re.compile(r"^(?!vault/System/).*\.lock(\.takeover)?$")
DERIVED = ("vault/.erudition/lint.json", "vault/.erudition/hotspots.json")
"""What is made from the notes, as the views are: it says nothing more where a note is wrong already."""
LOOSE = ("*.log", "*/temp/*", "*.sqlite*", "*.db", "*.db-*", "*/log.lock", "*/.erudition/.gitignore", "*/access-refusals.jsonl", "certificates/*", "tailnet/*.calls")
"""No files that R4 compares: logs say what happened, which differs, and a database is asked by whoever plays one. The last
two are `ui_world.Tailnet`'s own."""


def views_of(stage: Stage) -> tuple[str, ...]:
    """What Erudition renders from the notes at a session's start and at any turn's end, where this vault has it."""
    from erudition.interface import RenderSpec, load_interface
    from erudition.manifest import load_manifest

    try:
        interface = load_interface(stage.vault, load_manifest(stage.vault))
    except (OSError, ValueError):
        interface = None
    where = interface.render if interface else RenderSpec()
    return tuple(f"vault/{rel}" for rel in (where.current, where.dashboard, where.installed))


def plain(text: str) -> str:
    """A text without what differs between two runs. The random comes first, and whole: its digits can read as a time."""
    return NUMBER.sub(r'"\1": "<number>"', TIMES.sub("<time>", plain_name(IN_A_TEXT.sub("<random>", text.replace("\r\n", "\n")))))


def _as_lines(rel: str, text: str) -> str:
    if rel.endswith(".json"):
        with contextlib.suppress(ValueError):
            return plain(json.dumps(json.loads(text), indent=1, sort_keys=True, ensure_ascii=False))
    return plain(text)


def matches(rel: str, patterns: Iterable[str]) -> bool:
    return any(fnmatchcase(rel, pattern) for pattern in patterns)


def files_of(root: Path) -> Iterator[tuple[str, Path]]:
    """Every file of the stage but those in a repo of git's own."""
    folders = [root]
    while folders:
        with contextlib.suppress(OSError), os.scandir(folders.pop()) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    if entry.name != ".git" and not entry.name.endswith(".git"):
                        folders.append(Path(entry.path))
                else:
                    yield Path(entry.path).relative_to(root).as_posix(), Path(entry.path)


def is_note(rel: str) -> bool:
    return rel.startswith("vault/") and not rel.startswith("vault/.erudition/") and not IS_TEMP.search(rel)


def state_of(stage: Stage, operation: Operation) -> State:
    """All but what git says."""
    notes: dict[str, str] = {}
    others: dict[str, str] = {}
    rights: dict[str, str] = {}
    found = []
    for rel, path in files_of(stage.root):
        mode = ""
        try:
            text = path.read_bytes().decode("utf-8", "replace") if not path.is_symlink() else f"link to {os.readlink(path)}"
            mode = f"{stat.S_IMODE(path.lstat().st_mode):04o}"
        except OSError as exc:
            text = f"can't be read: {type(exc).__name__}"
        found.append((plain_name(rel), _as_lines(rel, text), rel, mode))
    for name, text, rel, mode in sorted(found):
        into, number, first = notes if is_note(rel) or matches(rel, operation.whole) else others, 1, name
        while name in into:
            number += 1
            name = f"{first} ({number})"
        into[name] = text
        if SYSTEM != "Windows":
            rights[name] = mode
    return State(notes, others, {}, rights)


def differs(old: str | None, new: str | None) -> str:
    """The first two lines that differ."""
    was, now = (old or "").split("\n"), (new or "").split("\n")
    for at in range(max(len(was), len(now))):
        one, other = was[at] if at < len(was) else "(nothing)", now[at] if at < len(now) else "(nothing)"
        if one != other:
            return f"line {at + 1}\n      should be: {one[:300] if old is not None else '(no file)'}\n      is:        {other[:300] if new is not None else '(no file)'}"
    return "(no line differs)" if (old is None) is (new is None) else "it is empty, and should be" + (" gone" if old is None else " there")


def lines_that_differ(old: str | None, new: str | None) -> tuple[str, ...]:
    """All of them, where `differs` tells the first. A file that isn't there has no line."""
    was, now = (old or "").split("\n") if old is not None else [], (new or "").split("\n") if new is not None else []
    found = [line for line in difflib.unified_diff(was, now, n=0, lineterm="") if not line.startswith("@@")][2:]
    return tuple(f"{line[0]} {line[1:]}" for line in found)


GITS_LOCKS = "git's locks"


class Undisturbed(NamedTuple):
    """The run that nobody interrupted: what there was before, right after it, and in the end."""

    events: list[Event]
    reads: list[str]
    before: State
    after: State
    final: State
    views: tuple[str, ...]
    faults: list[Fault]


class Player:
    """Plays operations of `module` in `base`, which is this process's own. One at a time."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.stage = Stage(base / "a stage")
        self.runners: dict[tuple[str, str], Runner] = {}
        self.answered: str | None = None
        """What the last play was answered at its interruption."""
        self.known: dict[tuple[str, str], Undisturbed] = {}
        base.mkdir(parents=True, exist_ok=True)

    def end(self) -> None:
        for runner in self.runners.values():
            runner.end()
        for folder in (self.stage.root, self.base / "worlds"):
            cleared(folder)

    # --- the world ---

    def lay(self, operation: Operation, module: str) -> Runner:
        """The operation's world as it was built, at the one place where every play of this process happens."""
        world = operation.world
        key = (module, world.name)
        kept = self.base / "worlds" / f"{module}.{world.name}"
        for runner in self.runners.values():
            runner.lets_go()
        cleared(self.stage.root)
        if key not in self.runners:
            for folder in (self.stage.vault, self.stage.home, self.stage.root / "temp"):
                folder.mkdir(parents=True)
            runner = Runner(self.stage, operation, module, self.base / "said.log")
            built = runner.step(operation, "build")
            if built.text is None:
                raise AssertionError(f"the world {world.name!r} wasn't built:\n{built.said[-3000:]}")
            shutil.copytree(self.stage.root, kept, symlinks=True)
            self.runners[key] = runner
        else:
            shutil.copytree(kept, self.stage.root, symlinks=True)
        return self.runners[key]

    def looks(self, operation: Operation, with_git: bool = False) -> State:
        return state_of(self.stage, operation)._replace(git=self._git_says() if with_git else {})

    def _git_says(self) -> dict[str, str]:
        if not (self.stage.vault / ".git").exists():
            return {}
        git = self.stage.git
        said = {"git status": git("status", "--porcelain", "-uall"), "committed files": git("ls-tree", "-r", "--name-only", "HEAD") if (head := commit_of(self.stage, "HEAD", "vault")) else ""}
        folder = self.stage.vault / ".git"
        said["open in git"] = "\n".join(name for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply") if (folder / name).exists())
        said[GITS_LOCKS] = "\n".join(sorted(path.relative_to(self.stage.root).as_posix() for path in folder.rglob("*.lock")))
        if self.stage.remote.exists():
            branch = git("symbolic-ref", "--short", "HEAD").strip()
            there = commit_of(self.stage, f"refs/heads/{branch}", "remote.git")
            said["the remote"] = "has all" if there == head else "lacks a commit"
        return {name: plain(text) for name, text in said.items()}

    # --- nobody interrupts ---

    def undisturbed(self, operation: Operation, module: str) -> Undisturbed:
        key = (module, operation.name)
        if key not in self.known:
            self.known[key] = self._undisturbed(operation, module)
        return self.known[key]

    def _undisturbed(self, operation: Operation, module: str) -> Undisturbed:
        runner = self.lay(operation, module)
        views = views_of(self.stage)
        answer = runner.step(operation, "run", way=None)
        found = Judge(self, operation, views)
        if answer.text is None or answer.told_of("fell"):
            ended = f", and was ended {answer.ended_for}" if answer.ended_for else ""
            fell = answer.told_of("fell")
            raise AssertionError(f"{operation.name} gave no answer though nobody interrupted it{ended}:\n{fell[1] if fell else answer.said[-3000:]}")
        told = next(one for one in answer.told if "answer" in one)
        before = State(*answer.told_of("before"))
        events = [Event(*[tuple(part) if isinstance(part, list) else part for part in event]) for event in told["events"]]
        taken = {event.source: at for at, event in enumerate(events)}
        events = [event._replace(half=-1) if IS_TEMP.search(event.file) or taken.get(event.file, -1) > at and not is_note(event.file) else event for at, event in enumerate(events)]
        after = self.looks(operation)
        for said, where in told["wrong"].items():
            found.add("asked", said, f"{said} ({where})")
        found.ended(answer)
        found.nothing_else_changed(before, after)
        if operation.is_there is not None and operation.is_there(self.stage) is not True:
            raise AssertionError(f"{operation.name}: nobody interrupted it, and its effect isn't there. It answered {answer.text[:500]!r}\n{answer.said[-1500:]}")
        if operation.done and self.says(operation, answer.text) != "done":
            found.add("R3", "its effect", f"nobody interrupted it, and the answer doesn't say that it is done: {answer.text[:500]!r}")
        found.nobody_reads(answer)
        if operation.done and operation.is_there is None and before.notes == after.notes:
            raise AssertionError(f"{operation.name} changed no note, so nothing says whether its answers are true. {ADD_IS_THERE}")
        followed = self._goes_on(runner, operation, answer, None)
        for one in followed:
            found.ended(one)
        if stopped := next((one for one in followed if one.step == "stop" and not (one.text or "").startswith("{")), None):
            raise AssertionError(f"the Stop after {operation.name} doesn't work: {stopped.text}\n{stopped.told_of('fell') or stopped.said[-3000:]}")
        written = {event.label.partition(" to " if event.label.startswith(("rename to ", "link to ")) else " ")[2] for event in events if not event.label.startswith("start ")}
        reads = [read for read in told["reads"] if (rel := read.rpartition("#")[0]) in written and not IS_TEMP.search(rel) or matches(rel, (*OWN, *operation.touches, *operation.whole))]
        return Undisturbed(events, reads, before, after, self.looks(operation, with_git=True), views, found.faults)

    def says(self, operation: Operation, answer: str) -> str:
        for name, patterns in (("unsure", operation.unsure), ("done", operation.done)):
            if any(re.search(pattern, answer) for pattern in patterns):
                return name
        return "not"

    def _goes_on(self, runner: Runner, operation: Operation, answer: Answer, judge: Judge | None) -> list[Answer]:
        """What follows: the programs that were started behind it, the same again if nobody heard that it is done, what comes by
        itself, and the next Stop."""
        answers: list[Answer] = []
        self._behind(runner, operation, answer, answers)
        time_goes_by(self.stage, 30)
        if judge is not None and operation.again and (answer.text is None or self.says(operation, answer.text) != "done"):
            again = runner.step(operation, "run")
            judge.is_true(again, is_again=True)
            self._behind(runner, operation, again, answers)
            answers.append(again)
        if operation.then is not None:
            self._does(runner, operation, "then", answers)
        self._does(runner, operation, "stop", answers)
        if any((self.stage.vault / ".git").rglob("*.lock")):
            time_goes_by(self.stage, 11 * 60)
            self._does(runner, operation, "stop", answers)
        return answers

    def _does(self, runner: Runner, operation: Operation, step: str, answers: list[Answer], **asked: Any) -> None:
        """One step, and the programs that it starts behind it, as they come."""
        answer = runner.step(operation, step, **asked)
        answers.append(answer)
        self._behind(runner, operation, answer, answers)

    def _behind(self, runner: Runner, operation: Operation, answer: Answer, answers: list[Answer]) -> None:
        for one in [told for told in answer.told if "behind" in told]:
            if len(answers) > MOST_STEPS:
                raise AssertionError(f"{operation.name}: one program starts the next for ever: {one['behind']}")
            self._does(runner, operation, "behind", answers, args=one["behind"], env=one["env"], without=one["without"])

    # --- the plays ---

    def moments(self, operation: Operation, module: str) -> tuple[list[Moment], dict[str, int]]:
        """Every moment in every way that can differ from the others, and how many were left out in each way."""
        events = self.undisturbed(operation, module).events
        counted: dict[str, int] = {}
        labels = []
        for event in events:
            counted[event.label] = counted.get(event.label, 0) + 1
            labels.append(f"{event.label}#{counted[event.label]}")
        # platform: what was written within one tick of Windows' clock, and is as long, leaves the same state
        found = [Moment("killed", at, labels[at - 1]) for at, event in enumerate(events, 1)
                 if at == 1 or event.state != events[at - 2].state or events[at - 2].writes]
        left_out = {"killed": len(events) - len(found)}
        found += [Moment("killed", len(events) + 1, END)]
        found += [Moment("killed", at, labels[at - 1], "half") for at, event in enumerate(events, 1) if event.half >= 0]
        found += [Moment("killed", at, labels[at - 1], f"{part}%") for at, event in enumerate(events, 1) if event.took for part in PARTS]
        for folder in ("vault", *operation.moves):
            found += [Moment("moved" if folder == "vault" else f"moved {folder}", at, label) for at, label in enumerate(labels, 1)]
        held = [Moment("held", at, labels[at - 1]) for at, event in enumerate(events, 1) if event.is_there and not event.label.startswith(("mkdir", "rmdir", "chmod"))]
        full = [Moment("full", at, labels[at - 1]) for at, event in enumerate(events, 1)
                if event.writes and (FORKS or event.label.startswith("open"))]
        if SYSTEM == "Windows" and held:
            replaces = [one for one in held if one.event.startswith("rename to vault/") and "/.erudition/" not in one.event]
            held.append((replaces or held)[0]._replace(more="real"))
        left_out |= {"held": len(events) - len({one.number for one in held}), "full": len(events) - len(full)}
        held += [Moment("held", at, f"read {file}", more) for at, file in enumerate(self.undisturbed(operation, module).reads, 1) for more in ("", "read")]
        return found + held + full, left_out

    def play(self, operation: Operation, module: str, moment: Moment) -> list[Fault] | None:
        """What was wrong; None when the system refused to be played so."""
        known = self.undisturbed(operation, module)
        event = known.events[moment.number - 1] if moment.number <= len(known.events) and not moment.is_read else None
        folder = moment.way.partition(" ")[2] or "vault"
        cut = 0.0 if event is None else event.half if moment.more == "half" else event.took * int(moment.more[:-1]) / 100 if moment.is_cut else 0.0
        runner = self.lay(operation, module)
        answer = runner.step(operation, "run", way=moment.way.partition(" ")[0], at=0 if moment.is_read else moment.number, event=moment.event, more=moment.more, cut=cut, folder=folder,
                             threads=operation.threads)
        if answer.told_of("refused"):
            return None
        self.answered = answer.text
        judge = Judge(self, operation, known.views, known)
        judge.ended(answer)
        if other := answer.told_of("otherwise"):
            judge.add("order", "", f"its events come in another order each time: here {other} came, and {moment.event} when nobody interrupted. Say threads=True")
        if not answer.told_of("reached"):
            judge.add("order", "", "the moment never came, so nobody interrupted it. It names a file by chance in a way that `plain_name` doesn't know, or "
                                   "does another thing each time")
        judge.nothing_made_anew(folder if moment.way.startswith("moved") else "")
        now = self.looks(operation)
        judge.notes_are_whole(now, is_by_git=moment.is_cut)
        judge.nothing_else_changed(known.before, now)
        judge.is_true(answer, now)
        judge.asked()
        judge.nobody_reads(answer)
        if answer.text is not None and moment.way in ("held", "full"):
            held = "" if moment.way == "full" else moment.event[5:].rpartition("#")[0] if event is None else event.file
            judge.no_lock_is_kept({plain_name(rel) for rel in self._left(IS_LOCK)} - {held, *known.before.others, *known.after.others})
        answers = self._goes_on(runner, operation, answer, judge)
        for one in answers:
            judge.ended(one)
        judge.asked()
        judge.nobody_reads(*answers)
        later: list[Answer] = []
        judge.nothing_is_left(*self._afterwards(runner, operation, known, later))
        for one in later:
            judge.ended(one)
        judge.as_if_nobody_had(answers)
        return judge.faults

    def _left(self, is_it: re.Pattern[str]) -> set[str]:
        return {rel for rel, _ in files_of(self.stage.root) if is_it.search(rel) and not rel.startswith("temp/")}

    def _afterwards(self, runner: Runner, operation: Operation, known: Undisturbed, answers: list[Answer]) -> tuple[State, set[str], set[str]]:
        """How it ended; the locks that are still there though one who needs them came by; the temp files that an hour and a
        turn more left."""
        final = self.looks(operation, with_git=True)
        step = "run" if operation.again or operation.then is None else "then"
        locks = self._left(IS_LOCK) - known.final.others.keys()
        if locks:
            self._does(runner, operation, step, answers)
            locks &= self._left(IS_LOCK)
        temps = {rel for rel in self._left(IS_TEMP) if plain_name(rel) not in known.final.others}
        if temps:
            time_goes_by(self.stage, 3700)
            self._does(runner, operation, step, answers)
            self.stage.write("vault/An hour later.md", "Something was written.\n")
            self._does(runner, operation, "another turn", answers)
            temps &= self._left(IS_TEMP)
        return final, locks, temps


def commit_of(stage: Stage, name: str, at: str) -> str:
    """Nothing when there is none of that name."""
    with contextlib.suppress(AssertionError):
        return stage.git("rev-parse", "-q", "--verify", name, at=at).strip()
    return ""


def cleared(folder: Path) -> None:
    def once_more(do: Callable[[str], object], path: str, _: object) -> None:
        # platform: Windows deletes no read-only file, as git's objects are.
        with contextlib.suppress(OSError):
            os.chmod(path, 0o700)
            do(path)

    for _ in range(50):
        if sys.version_info >= (3, 12):
            shutil.rmtree(folder, onexc=once_more)
        else:
            shutil.rmtree(folder, onerror=once_more)
        if not os.path.lexists(folder):
            return
        time.sleep(0.1)
    raise AssertionError(f"{folder} can't be cleared")


EPOCH = re.compile(rb"(?<![\d.-])(1[789]\d{8})(?=(\.\d+)?(?![\d]))")
ISO = re.compile(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")


def time_goes_by(stage: Stage, seconds: int) -> None:
    """Everything here becomes that much older: when a file was written, and each moment that Erudition's own files name. So the
    next step finds what it would find that much later, by any clock it asks."""
    import datetime as dt

    def earlier(found: re.Match[bytes]) -> bytes:
        try:
            return (dt.datetime.fromisoformat(found[0].decode()) - dt.timedelta(seconds=seconds)).isoformat().encode()
        except (ValueError, OverflowError):
            return found[0]

    own = stage.vault / ".erudition"
    for _, path in files_of(stage.root):
        with contextlib.suppress(OSError):
            if path.is_symlink():
                continue
            now = path.stat()
            if path.is_relative_to(own) and path.suffix in (".json", ".jsonl", ".log"):
                was = path.read_bytes()
                text = EPOCH.sub(lambda found: str(int(found[1]) - seconds).encode(), ISO.sub(earlier, was))
                if text != was:
                    path.write_bytes(text)
            os.utime(path, ns=(now.st_atime_ns - seconds * 10**9, now.st_mtime_ns - seconds * 10**9))
    for lock in (stage.vault / ".git").rglob("*.lock"):
        now = lock.stat()
        os.utime(lock, ns=(now.st_atime_ns - seconds * 10**9, now.st_mtime_ns - seconds * 10**9))


class Judge:
    """Holds what a play left to the rules. Each file is told once, by the first rule that saw it."""

    def __init__(self, player: Player, operation: Operation, views: tuple[str, ...], known: Undisturbed | None = None) -> None:
        self.player, self.operation, self.views, self.known = player, operation, views, known
        self.faults: list[Fault] = []
        self.may_change = (*operation.touches, *operation.whole, *views)

    def add(self, rule: str, file: str, told: str, *lines: str) -> None:
        if not any(one.file == file and file for one in self.faults) and not any(one[:2] == (rule, file) for one in self.faults):
            self.faults.append(Fault(rule, file, told, lines))

    def ended(self, answer: Answer) -> None:
        if answer.code is None:
            self.add("hangs", "", f"it was ended {answer.ended_for}:\n{answer.said[-1500:]}")
        elif back := answer.told_of("put back"):
            self.add("crash", "ready", f"`ready` made {back} again, which the interruption had taken away. Nobody does that in life, so the operation's world has to have it")
        elif fell := answer.told_of("fell"):
            self.add("crash", fell[0], f"it ended in an exception, which is no answer:\n{fell[1]}")
        elif answer.step == "then" and (failed := re.search(r"\(ended with (\d+)\)$", answer.text or "")) and int(failed[1]) not in self.operation.then_ends:
            self.add("crash", "then", f"what comes next {failed[0]}, and `then_ends` doesn't name that: {(answer.text or '')[-500:]}")
        elif answer.step == "behind" and (failed := re.search(r"\(ended with \d+\)$", answer.text or "")):
            self.add("crash", "behind it", f"a program that was started behind it {failed[0]}, and nobody reads that: {(answer.text or '')[-500:]}")
        elif answer.text is None and answer.code not in (DEAD, -9):
            self.add("crash", "", f"its process ended with {answer.code}:\n{answer.said[-1500:]}")
        if outside := answer.told_of("outside"):
            self.add("outside", "", f"it writes outside the play's own folder: {outside}")
        if answer.outlives:
            self.add("hangs", "", f"a program that it started went on for {HANGS:.0f} seconds")

    def nothing_made_anew(self, folder: str) -> None:
        """R6, and the vault is put back."""
        stage = self.player.stage
        for name in ("vault", *self.operation.moves):
            place = stage.root / name
            if aside(place).exists():
                if os.path.lexists(place):
                    left = sorted(rel for rel, _ in files_of(place))
                    self.add("R6", name, f"{name} was made again at its old place, with {', '.join(left[:5]) or 'nothing in it'}")
                    cleared(place)
                os.rename(aside(place), place)

    def notes_are_whole(self, now: State, is_by_git: bool) -> None:
        """R1. Where git itself was ended, the next sync has to put it right, which R4 holds."""
        assert self.known
        if is_by_git:
            return
        before, after = self.known.before.notes, self.known.after.notes
        for rel in sorted({*before, *after, *now.notes}):
            is_now = now.notes.get(rel)
            if is_now not in (before.get(rel), after.get(rel)) and matches(rel, self.may_change) \
                    and not any(is_now is not None and re.search(pattern, is_now) for pattern in self.operation.between):
                nearer = before.get(rel) if before.get(rel) == after.get(rel) or is_now is None else after.get(rel)
                self.add("R1", rel, f"{rel} is neither what it was nor what it should become: {differs(nearer, is_now)}", *lines_that_differ(nearer, is_now))

    def nothing_else_changed(self, before: State, now: State) -> None:
        """R2."""
        for rel in sorted({*before.notes, *now.notes}):
            if before.notes.get(rel) != now.notes.get(rel) and not matches(rel, self.may_change):
                self.add("R2", rel, f"{rel} has nothing to do with it, and changed: {differs(before.notes.get(rel), now.notes.get(rel))}",
                         *lines_that_differ(before.notes.get(rel), now.notes.get(rel)))

    def is_there(self, now: State | None = None) -> bool | None:
        assert self.known
        if self.operation.is_there is not None:
            return self.operation.is_there(self.player.stage)
        before, after = self.known.before.notes, self.known.after.notes
        notes = (now or self.player.looks(self.operation)).notes
        at_work = {notes.get(rel) == after.get(rel) if notes.get(rel) in (before.get(rel), after.get(rel)) else None for rel in self._mine()}
        return at_work.pop() if len(at_work) == 1 else None

    def _mine(self) -> list[str]:
        """The notes that the operation changed when nobody interrupted it."""
        assert self.known
        before, after = self.known.before.notes, self.known.after.notes
        return [rel for rel in {*before, *after} if before.get(rel) != after.get(rel) and matches(rel, (*self.operation.touches, *self.operation.whole))]

    def is_true(self, answer: Answer, now: State | None = None, is_again: bool = False) -> None:
        """R3. That something done again is there twice is no lie: R4 sees it."""
        assert self.known
        if answer.text is None or (said := self.player.says(self.operation, answer.text)) == "unsure":
            return
        if self.operation.is_there is None and not self._mine():
            return
        is_there = self.is_there(now)
        if is_there is not (said == "done") and not (is_again and said == "done" and is_there is None):
            notes = (now or self.player.looks(self.operation)).notes
            should = self.known.after.notes if said == "done" else self.known.before.notes
            wrong = next((rel for rel in sorted({*should, *notes}) if should.get(rel) != notes.get(rel) and matches(rel, self.operation.touches)), "")
            told = {True: "it is there", False: "it isn't there", None: "a part of it is there"}[is_there]
            self.add("R3", wrong or "its effect", f"the answer says {'that it is done' if said == 'done' else 'that it is not done'}, and {told}: {answer.text[:300]!r}"
                                  + (f"\n      {wrong}: {differs(should.get(wrong), notes.get(wrong))}" if wrong else ""),
                     *(lines_that_differ(should.get(wrong), notes.get(wrong)) if wrong else ()))

    def asked(self) -> None:
        for said in self.operation.asks(self.player.stage) if self.operation.asks else ():
            self.add("asked", said, said)

    def nobody_reads(self, *answers: Answer) -> None:
        """R7."""
        world = self.operation.world
        for account, words in world.hidden.items():
            for answer in answers:
                if account == world.account and (word := next((word for word in words if word in (answer.text or "") + answer.said), None)):
                    self.add("R7", f"answer to {account}", f"an answer to {account} holds {word!r}: {(answer.text or answer.said)[:300]!r}")
            for rel, path in self._read_by(account):
                with contextlib.suppress(OSError):
                    text = path.read_bytes().decode("utf-8", "replace")
                    if word := next((word for word in words if word in text), None):
                        line = next(line for line in text.splitlines() if word in line)
                        self.add("R7", rel, f"{rel}, which {account} may read, holds {word!r}: {line[:300]}")

    def _read_by(self, account: str) -> Iterator[tuple[str, Path]]:
        from erudition import access

        stage = self.player.stage
        lock = access.load_lock(stage.vault)
        view = access.AccountView(account, lock, stage.vault) if isinstance(lock, access.AccessTable) and account in lock.accounts else None
        config = stage.work.relative_to(stage.root).as_posix() + "/"
        for rel, path in files_of(stage.root):
            below = rel.removeprefix("vault/")
            is_note = below != rel and not below.startswith(".erudition/") and view is not None and view.may(below, "read")
            if is_note or rel.startswith(config) or matches(rel, self.operation.readable):
                yield rel, path

    def no_lock_is_kept(self, locks: set[str]) -> None:
        """R5, for a process that goes on after its answer, as a server does. Here each step is one that ends, so the next one
        finds nobody who holds the lock, and takes it."""
        for rel in sorted(locks):
            if not matches(rel, self.operation.apart):
                self.add("R5", rel, f"{rel} is still there after the answer, so it stops everybody else for as long as this process goes on")

    def nothing_is_left(self, final: State, locks: set[str], temps: set[str]) -> None:
        """R5."""
        assert self.known
        for rel in sorted(temps):
            self.add("R5", plain_name(rel), f"{rel} is still there after an hour and another turn")
        for rel in sorted(locks):
            self.add("R5", rel, f"{rel} stopped the next one after half a minute: {final.others.get(rel, '')[:200]!r}")
        for rel in sorted({*final.git.get(GITS_LOCKS, "").splitlines()} - {*self.known.final.git.get(GITS_LOCKS, "").splitlines()}):
            self.add("R5", rel, f"{rel} is still there after eleven minutes and another Stop, so what needs it in git fails")
        committed = {*final.git.get("committed files", "").splitlines()} - {*self.known.final.git.get("committed files", "").splitlines()}
        for rel in sorted(committed):
            if IS_TEMP.search(rel):
                self.add("R5", "committed files", f"{rel} was committed, which is none of the vault's")
        self.final = final

    def as_if_nobody_had(self, answers: list[Answer]) -> None:
        """R4. A lock that is left is R5's: it is a fault where it stops somebody."""
        assert self.known
        loose = (*LOOSE, *self.operation.apart)
        def but_views(notes: dict[str, str]) -> dict[str, str]:
            return {rel: text for rel, text in notes.items() if rel not in self.views}

        def views(notes: dict[str, str]) -> dict[str, str]:
            return {rel: text for rel, text in notes.items() if rel in self.views}

        old, new = self.known.final.notes, self.final.notes
        for should, is_now in ((but_views(old), but_views(new)), (views(old), views(new)), (self.known.final.others, self.final.others), (self.known.final.git, self.final.git)):
            for rel in sorted({*should, *is_now}):
                if should.get(rel) != is_now.get(rel) and not matches(rel, loose) and not IS_TEMP.search(rel) and not IS_LOCK.search(rel) and rel != GITS_LOCKS \
                        and not (self.faults and rel in (*DERIVED, *self.views)):
                    said = next((answer.text for answer in reversed(answers) if answer.text and answer.text != "{}"), "")
                    self.add("R4", rel, f"{rel} isn't as if nobody had interrupted: {differs(should.get(rel), is_now.get(rel))}"
                                        + (f"\n      the last answer: {said[:300]!r}" if said else ""), *lines_that_differ(should.get(rel), is_now.get(rel)))
        was, now = self.known.final.rights, self.final.rights
        for rel in sorted(was.keys() & now.keys()):
            if was[rel] != now[rel] and not matches(rel, loose) and not IS_TEMP.search(rel):
                self.add("R4", rel, f"{rel} has other rights than if nobody had interrupted: {now[rel]} for {was[rel]}", f"rights {now[rel]} for {was[rel]}")


# --- the operations there are ------------------------------------------------------------------------------------------


@functools.cache
def of(module: str) -> Any:
    return importlib.import_module(module)


def named(name: str, module: str) -> Operation:
    """Of an area, or of whoever else has a list of operations, as `broken.py`."""
    return next(one for made in vars(of(module)).values() if isinstance(made, list) for one in made if isinstance(one, Operation) and one.name == name)


def named_in(path: Path) -> set[str]:
    """What a module names at its top."""
    import ast

    targets = [target for node in ast.parse(path.read_text(encoding="utf-8")).body
               for target in (node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else [])]
    return {target.id for target in targets if isinstance(target, ast.Name)}


def areas(folder: Path = OPERATIONS) -> list[str]:
    """Every module there that has a list `OPERATIONS`, which is what makes it an area."""
    return [path.stem for path in sorted(folder.glob("*.py")) if "OPERATIONS" in named_in(path)]


def all_operations(system: str = SYSTEM) -> list[tuple[str, Operation]]:
    """Each with the module of its area."""
    return [(f"operations.{area}", operation) for area in areas() for operation in of(f"operations.{area}").OPERATIONS if system in operation.systems]


def all_known() -> list[Known]:
    """Of every area, since an entry stands where its ticket works and not where its operation does."""
    return [entry for area in areas() for entry in of(f"operations.{area}").KNOWN]
