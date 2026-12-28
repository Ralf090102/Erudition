"""The machine stops for a moment here and there, on purpose and so that it can be played again (v23/17).

  pytest -p stalls --stalls=<seed> [tests]

A test that only a fast machine passes needs a pause at one place to fall, where one part waits for another. Load rarely
gives it that one; here each such place gets one now and then:

- `start`: a thread begins late;
- `wait`: whoever waited for another goes on late (`Event`, `Condition`, `Thread.join`, a queue). Of waits that call one
  another only the outermost counts;
- `lock`: whoever takes a lock that Erudition made gets it late;
- `program`: a program begins late itself, inside the time limit of whoever called it. It keeps its process number, and
  the test sees the arguments it gave;
- `slow program`: each start from one line is late by the same time, for the whole test.

A place is a kind, a file and a line. The seed, the test and the place say whether it gets a pause (one in `ONE_IN`), at
which of its passes and how long, so none hangs on how many others came before it. A process has `MOST` seconds of them
for one test, by the clock as it was before a test moved it; a slow program's starts don't count there, and are no longer
late once they took `MOST_SLOW` together.

Besides, no file counts as freshly written: the two ticks of `vaultscan` are 0 in every test.

A test with a mark of `LEFT_OUT` gets nothing of all this. One marked `falls_when_stalled` is counted and not run; to
work on it, take the mark off. A red test says its seed, its pauses and the command that plays it again. Two threads can
still swap places from one run to the next, so it isn't bound to fall each time.

What it doesn't see: a pause inside a program that a test starts, hooks among them. The one exception is the walks' own
server (`scripts/walks/child.py`), which is told the seed and the test, and writes its pauses down (`for_a_process`)."""

from __future__ import annotations

import _thread
import functools
import json
import os
import queue
import random
import shlex
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any, NamedTuple

import pytest

ONE_IN, LAST_PASS, SHORTEST, LONGEST, MOST, MOST_SLOW = 10, 20, 0.05, 1.5, 5.0, 60.0
LEFT_OUT = ("own_clock", "speed", "wheels", "smoke")
KNOWN = "falls_when_stalled"
INSIDE = "STALLS_INSIDE"
"""The variable that tells the walks' server process to make its locks and threads here too."""

_ROOT = Path(__file__).resolve().parent.parent
_SLEEP = time.sleep
_HIDDEN = {"threading.py", "queue.py", "subprocess.py", "dataclasses.py", "<string>"}


class Pause(NamedTuple):
    kind: str
    place: str
    nth: int
    seconds: float

    def __str__(self) -> str:
        when = "each time" if self.kind == "slow program" else f"pass {self.nth}"
        return f"{self.kind} at {self.place}, {when}: {self.seconds:.2f} s"


class _Now:
    """What this process draws from, and what the test at work had."""

    seed = ""
    test: str | None = None
    notes: Path | None = None
    """Where a process of the walks writes its pauses down."""
    ours: tuple[tuple[Path, Path], ...] = tuple((_ROOT / name, _ROOT) for name in ("erudition", "tests", "scripts"))
    """The folders whose lines are places, each with the one that its files are named from."""

    def __init__(self) -> None:
        self.lock, self.inside = _thread.allocate_lock(), threading.local()
        self.begins(None)

    def begins(self, test: str | None) -> None:
        with self.lock:
            self.test, self.left, self.slow_left, self.passes, self.plans = test, MOST, MOST_SLOW, dict[tuple[str, str], int](), dict[tuple[str, str], tuple[int, float] | None]()
            self.had, self.beside = list[Pause](), list[Path]()

    def draw(self, kind: str, place: str) -> float:
        """How long this pass of this place is held up, which is mostly not at all."""
        at = kind, place
        with self.lock:
            if self.test is None:
                return 0.0
            if at not in self.plans:
                chance = random.Random(f"{self.seed}|{self.test}|{kind}|{place}")
                self.plans[at] = (int((LAST_PASS + 1) ** chance.random()), chance.uniform(SHORTEST, LONGEST)) if chance.random() * ONE_IN < 1 else None
            plan = self.plans[at]
            if plan is None:
                return 0.0
            nth = self.passes[at] = self.passes.get(at, 0) + 1
            is_slow = kind == "slow program"
            seconds = plan[1] if is_slow else min(plan[1], self.left)
            if (self.slow_left <= 0 if is_slow else nth != plan[0] or seconds <= 0):
                return 0.0
            self.left -= 0 if is_slow else seconds
            self.slow_left -= seconds if is_slow else 0
            if not is_slow or nth == 1:
                self.had.append(Pause(kind, place, nth, seconds))
                if self.notes:
                    with self.notes.open("a", encoding="utf-8") as file:
                        file.write(json.dumps([self.test, *self.had[-1]]) + "\n")
            return seconds

    def stop(self, kind: str, place: str | None = None) -> None:
        if self.test is not None and (place := place or _place()) and (seconds := self.draw(kind, place)):
            _SLEEP(seconds)


_now = _Now()


@functools.cache
def _named(file: str) -> str | None:
    """A file of Erudition, of its tests or of the project that is tested, as it is told."""
    path = Path(file)
    return next((path.relative_to(top).as_posix() for folder, top in _now.ours if path.is_relative_to(folder)), None)


def _place() -> str | None:
    """The line of ours that this comes from. A thread of the library alone (a server's, for each question) has the first
    line of the library, and one of another package none."""
    frame, library = sys._getframe(1), None
    while frame is not None:
        file = frame.f_code.co_filename
        if file != __file__:
            if name := _named(file):
                return f"{name}:{frame.f_lineno}"
            if "site-packages" in file:
                return None
            if library is None and os.path.basename(file) not in _HIDDEN:
                library = f"{os.path.basename(file)}:{frame.f_lineno}"
        frame = frame.f_back  # type: ignore[assignment]
    return library


# --- the five places ----------------------------------------------------------------------


class _Late:
    """A lock that whoever takes it gets late."""

    def __init__(self, real: Any) -> None:
        self._real = real

    def acquire(self, *given: Any, **more: Any) -> bool:
        if not getattr(_now.inside, "waits", False):
            _now.stop("lock")
        return self._real.acquire(*given, **more)

    def __enter__(self) -> bool:
        return self.acquire()

    def __exit__(self, *_: object) -> None:
        self._real.release()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)


def _made_by_erudition(make: Callable[[], Any]) -> Callable[[], Any]:
    def lock() -> Any:
        return _Late(make()) if str(sys._getframe(1).f_globals.get("__name__")).startswith("erudition.") else make()
    return lock


def _goes_on_late(wait: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(wait)
    def waits(*given: Any, **more: Any) -> Any:
        if getattr(_now.inside, "waits", False):
            return wait(*given, **more)
        _now.inside.waits = True
        try:
            return wait(*given, **more)
        finally:
            _now.inside.waits = False
            _now.stop("wait")
    return waits


def _begins_late(start: Callable[[threading.Thread], None]) -> Callable[[threading.Thread], None]:
    @functools.wraps(start)
    def starts(self: threading.Thread) -> None:
        run, place = self.run, _place() if _now.test is not None else None

        def late() -> None:
            if place:
                _now.stop("start", place)
            run()

        self.run = late  # type: ignore[method-assign]
        was, _now.inside.waits = getattr(_now.inside, "waits", False), True
        try:
            start(self)
        finally:
            _now.inside.waits = was
    return starts


def _late_by(argv: Sequence[Any], named: dict[str, Any]) -> float:
    """How late a program begins. One that isn't there fails as ever, so it is looked for first, and so does a file that
    the system doesn't start: a shell takes such a one for a script."""
    if _now.test is None or os.name == "nt" or named.get("shell") or named.get("executable") not in (None, argv[0]):
        return 0.0
    program, path = os.fsdecode(argv[0]), (named.get("env") or os.environ).get("PATH", os.defpath)
    if os.sep in program:
        program = os.path.join(os.fsdecode(named.get("cwd") or ""), program)
    place, found = _place(), shutil.which(program, path=path)
    if place is None or not found or not _is_started_by_the_system(found):
        return 0.0
    return _now.draw("slow program", place) or _now.draw("program", place)


def _is_started_by_the_system(program: str) -> bool:
    """Whether its first bytes are a script's that names its program, or those of a program of Linux or macOS."""
    try:
        with open(program, "rb") as file:
            begins = file.read(4)
    except OSError:
        return False
    return begins[:2] == b"#!" or begins in (b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")


def _program_begins_late(init: Callable[..., None]) -> Callable[..., None]:
    @functools.wraps(init)
    def starts(self: Any, args: Any, *given: Any, **named: Any) -> None:
        argv = [args] if isinstance(args, (str, bytes, os.PathLike)) else list(args)
        seconds = _late_by(argv, named) if argv and not given else 0.0
        if seconds:
            # Whoever ends it early ends the shell alone: the sleep that it leaves holds none of the program's pipes.
            named = {key: value for key, value in named.items() if key != "executable"}
            init(self, ["/bin/sh", "-c", f'/bin/sleep {seconds:.3f} </dev/null >/dev/null 2>&1; exec "$@"', "sh", *argv], **named)
            self.args = args
        else:
            init(self, args, *given, **named)
    return starts


def install() -> None:
    """Before Erudition is imported, which makes some of its locks then. Nothing is held up until a test begins."""
    threading.Lock = _made_by_erudition(threading.Lock)  # type: ignore[misc,assignment]
    threading.RLock = _made_by_erudition(threading.RLock)  # type: ignore[misc,assignment]
    threading.Thread.start = _begins_late(threading.Thread.start)  # type: ignore[method-assign]
    threading.Thread.join = _goes_on_late(threading.Thread.join)  # type: ignore[method-assign]
    threading.Event.wait = _goes_on_late(threading.Event.wait)  # type: ignore[method-assign]
    threading.Condition.wait = _goes_on_late(threading.Condition.wait)  # type: ignore[method-assign]
    queue.Queue.get = _goes_on_late(queue.Queue.get)  # type: ignore[method-assign]
    # Written in C, so it takes no new method.
    queue.SimpleQueue = type("SimpleQueue", (queue.SimpleQueue,), {"get": _goes_on_late(queue.SimpleQueue.get)})  # type: ignore[misc]
    subprocess.Popen.__init__ = _program_begins_late(subprocess.Popen.__init__)  # type: ignore[method-assign]


# --- the walks' own server ----------------------------------------------------------------


def for_a_process(notes: Path) -> dict[str, list[Any]]:
    """What an order to `child.py` carries, so that the server it forks has pauses for the test at work."""
    if _now.test is None:
        return {}
    if notes not in _now.beside:
        _now.beside.append(notes)
    return {"stalls": [_now.seed, _now.test, str(notes), ONE_IN]}


def begins_in_a_process(seed: str, test: str, notes: str, one_in: int) -> None:
    global ONE_IN
    from erudition import vaultscan

    ONE_IN = one_in
    vaultscan._FINE_TICK = vaultscan._COARSE_TICK = 0
    _now.seed, _now.notes = seed, Path(notes)
    _now.begins(test)


# --- the plugin ---------------------------------------------------------------------------


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--stalls", metavar="SEED", help="which pauses the tests get (tests/stalls.py)")
    install()
    os.environ[INSIDE] = "1"


def pytest_configure(config: pytest.Config) -> None:
    if not config.getoption("--stalls"):
        raise pytest.UsageError("-p stalls wants a seed: --stalls=<any word>")
    _now.seed = config.getoption("--stalls")
    if config.rootpath != _ROOT:
        _now.ours = (*_now.ours, (config.rootpath, config.rootpath))
        _named.cache_clear()


def pytest_report_header(config: pytest.Config) -> str:
    return f"stalls: seed {config.getoption('--stalls')}"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if mark := item.get_closest_marker(KNOWN):
            item.add_marker(pytest.mark.skip(reason=f"{KNOWN}: {mark.args[0]}"))


def _id_of(item: pytest.Item) -> str:
    """Without what xdist adds for a group (`--dist=loadgroup`): a test has the same pauses with workers and without."""
    groups = {str(mark.args[0] if mark.args else mark.kwargs.get("name", "default")) for mark in item.iter_markers("xdist_group")}
    return item.nodeid.removesuffix(f"@{'_'.join(sorted(groups))}") if groups else item.nodeid


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item: pytest.Item) -> Iterator[None]:
    if any(item.get_closest_marker(name) for name in (*LEFT_OUT, KNOWN)):
        return (yield)
    from erudition import vaultscan

    before = vaultscan._FINE_TICK, vaultscan._COARSE_TICK
    vaultscan._FINE_TICK = vaultscan._COARSE_TICK = 0
    _now.begins(_id_of(item))
    try:
        return (yield)
    finally:
        _now.begins(None)
        vaultscan._FINE_TICK, vaultscan._COARSE_TICK = before


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item) -> Iterator[None]:
    report: Any = yield
    if report.failed and _now.test:
        beside = [json.loads(line) for notes in _now.beside if notes.exists() for line in notes.read_text(encoding="utf-8").splitlines()]
        had = [*map(str, _now.had), *(f"in the walk's server: {Pause(*pause)}" for test, *pause in beside if test == _now.test)]
        again = f"uv run pytest -p stalls --stalls={shlex.quote(_now.seed)} {shlex.quote(_now.test)}"
        report.sections.append(("Stalls", "\n".join([f"seed {_now.seed}, {len(had)} pauses", *(f"  {one}" for one in had), f"again: {again}"])))
    return report


def pytest_terminal_summary(terminalreporter: Any) -> None:
    known = [one for one in terminalreporter.stats.get("skipped", []) if KNOWN in str(one.longrepr)]
    if known:
        terminalreporter.write_line(f"{len(known)} tests are known to fall when stalled, and weren't run")
