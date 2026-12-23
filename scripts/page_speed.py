"""How fast the page is, measured on the server that runs for this account's
vault (v21 D7):

    python scripts/page_speed.py
    python scripts/page_speed.py --only inputs
    python scripts/page_speed.py --built VAULT      # a vault that was built for this, never a real one

It needs only Python and an installed `erudition`. It gets a login link from
`erudition ui --link`, asks what the page asks, and signs out. One line says
for each target whether it was met, with its number:

    questions  20 s in which nothing changed: no vault file read, no document sent
    home       Home after one note's change: under 50 ms (`--built` alone; else the median of ten polls, without a limit)
    project    the largest of the project pages: under 45 KB
    inputs     Inputs of the project with most sessions, asked again: under 200 ms

It writes nothing to the vault. With `--built` it changes one note for `home`
and for `inputs`, and puts it back; the vault must hold the file `MARKER`. It
prints numbers and no name of a note, a thread or a project, so its output
can be passed on. Exit 1 when a target was missed, 2 when it couldn't measure.
However it ends, Ctrl-C and a signal among it, the note is put back and the
login is closed first.
"""

from __future__ import annotations

import argparse
import contextlib
import http.client
import json
import os
import re
import secrets
import signal
import statistics
import subprocess
import sys
import time
import traceback
from collections.abc import Callable, Iterator, Sequence
from functools import cached_property, partial
from pathlib import Path
from typing import Any

MARKER = "built-for-page-speed.txt"
LINK = re.compile(r"http://127\.0\.0\.1:(\d+)/#login=(\S+)")
RUNS, POLLS, AGAIN = 5, 10, 5
HOME_MS, INPUTS_MS, PROJECT_BYTES = 50, 200, 45_000
READY_WITHIN = 300.0
SIGNED_OUT_WITHIN = 10.0
ENDS = [getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, name)]


class CantMeasure(Exception):
    """There is no number; the text says why and names nothing."""


class Ended(BaseException):
    """The signal `number` asked the script to end."""

    def __init__(self, number: int):
        super().__init__(number)
        self.number = number


@contextlib.contextmanager
def ends_in_order() -> Iterator[None]:
    """The first signal is raised as `Ended` where the script is, so that all
    is put back on the way out. Later ones don't break in on that."""
    def end(number: int, _frame: object) -> None:
        for one in before:
            signal.signal(one, signal.SIG_IGN)
        raise Ended(number)

    before = {one: signal.getsignal(one) for one in ENDS}
    try:
        for one, was in before.items():
            if was != signal.SIG_IGN:
                signal.signal(one, end)
        yield
    finally:
        for one, was in before.items():
            signal.signal(one, was)


def to_its_end(step: Callable[[], object]) -> None:
    """A step on the way out: done again when the first signal cut it short."""
    try:
        step()
    except Ended:
        step()
        raise


def erudition_says(program: Sequence[str], asked: str) -> str:
    """What `erudition ui <asked>` prints. In a T3 Code thread it would log in
    the thread's own page: this login is no page of a thread."""
    outside = {name: value for name, value in os.environ.items() if name != "T3CODE_THREAD_ID"}
    try:
        done = subprocess.run([*program, "ui", asked], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=outside, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        raise CantMeasure(f"`erudition ui {asked}` didn't run") from None
    if done.returncode:
        raise CantMeasure(f"`erudition ui {asked}` failed. Run it to see why")
    return done.stdout


class Page:
    """What a tab of the page asks, once it is logged in with a link."""

    def __init__(self) -> None:
        self.port, self.id, self.key = 0, secrets.token_hex(8), ""

    def log_in(self, link: str) -> None:
        found = LINK.search(link)
        if found is None:
            raise CantMeasure("`erudition ui --link` gave no link")
        self.port = int(found[1])
        self.key = self.load("/api/login", {"token": found[2]})[0]["key"]

    def ask(self, path: str, body: object = None, within: float = 120) -> tuple[int, str, bytes]:
        """The status, the document's tag and the answer."""
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=within)
        headers = {"Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json",
                   **({"X-Erudition-Key": self.key} if self.key else {})}
        try:
            connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
            answer = connection.getresponse()
            return answer.status, answer.getheader("X-Erudition-Tag") or "", answer.read()
        except (OSError, http.client.HTTPException):
            raise CantMeasure("the page's server stopped answering") from None
        finally:
            connection.close()

    def load(self, path: str, body: object = None) -> tuple[dict[str, Any], str, int]:
        """The document, its tag and its bytes."""
        status, tag, answer = self.ask(path, body)
        if status != 200:
            raise CantMeasure(f"the page's server answered {path.partition('?')[0]} with {status}")
        return json.loads(answer), tag, len(answer)

    def topic(self, topic: str) -> str:
        """Load what the page shows of a topic; its tag."""
        kind, _, about = topic.partition(":")
        return self.load("/api/home?poll=1" if kind == "home" else f"/api/{kind}",
                         {"home": None, "active": {}, "project": {"path": about}}[kind])[1]

    def changed(self, tags: dict[str, str]) -> list[str]:
        """Which topics have another tag by now, as the page asks it."""
        now = self.load("/api/changes", {"page": self.id, "thread": None, "have": tags})[0]["tags"]
        return [topic for topic, tag in tags.items() if now[topic] != tag]

    def sign_out(self) -> None:
        """A server that doesn't answer keeps nobody waiting."""
        with contextlib.suppress(CantMeasure):
            if self.key:
                self.ask("/api/bye", {"page": self.id, "thread": None, "sign_out": True}, SIGNED_OUT_WITHIN)


class Speed:
    """The targets, each a method that gives whether it was met, None for one
    without a limit, and the line that says so."""

    def __init__(self, page: Page, program: Sequence[str], seconds: float, slower: float, clock: Callable[[], float], built: Path | None):
        self.page, self.program, self.seconds, self.slower, self.clock, self.built = page, program, seconds, slower, clock, built

    @cached_property
    def projects(self) -> list[tuple[int, str]]:
        """Each of the viewer's projects with the bytes of its page, the
        largest first."""
        paths = [entry["path"] for entry in (self.page.load("/api/home?poll=1")[0].get("rail") or {}).get("projects") or []]
        if not paths:
            raise CantMeasure("this account has no project")
        return sorted(((self.page.load("/api/project", {"path": path})[2], path) for path in paths), reverse=True)

    def counted(self) -> tuple[int, int]:
        """The vault files read and the documents sent since the server started."""
        try:
            said = json.loads(erudition_says(self.program, "--stats"))
            return said["vault files read"], said["documents sent"]
        except (ValueError, KeyError, TypeError):
            raise CantMeasure("`erudition ui --stats` gave no numbers") from None

    def questions(self) -> tuple[bool | None, str]:
        """The page's question once a second. As the page does, it loads what
        changed. A run in which the server read or sent anything says nothing
        yet: another program may have written to the vault."""
        topics, length = ["home", "active", f"project:{self.projects[0][1]}"], f"{self.seconds:g} s"
        for run in range(RUNS):
            tags = {topic: self.page.topic(topic) for topic in topics}
            before, until = self.counted(), time.monotonic() + self.seconds
            while time.monotonic() < until:
                time.sleep(1)
                for topic in self.page.changed(tags):
                    tags[topic] = self.page.topic(topic)
            read, sent = (now - was for now, was in zip(self.counted(), before, strict=True))
            if not read and not sent or run == RUNS - 1:
                break
            print(f"  Something changed in these {length}: vault files read {read}, documents sent {sent}. Asking again.", flush=True)
        return not read and not sent, f"{length} of questions: vault files read {read}, documents sent {sent}"

    def home(self) -> tuple[bool | None, str]:
        self.page.topic("home")
        if self.built is None:
            took = self.median(POLLS, lambda: self.page.topic("home"))
            return None, f"Home, the median of {POLLS} polls: {took:.0f} ms"
        with self.a_note_that_changes() as change:
            took = self.median(POLLS, lambda: self.page.topic("home"), change)
        return self.within(took, HOME_MS, "Home after one note's change")

    def project(self) -> tuple[bool | None, str]:
        size = self.projects[0][0]
        return size < PROJECT_BYTES, (f"The largest of {len(self.projects)} project pages: {size / 1000:.1f} KB, "
                                      f"under {PROJECT_BYTES / 1000:.0f} KB")

    def inputs(self) -> tuple[bool | None, str]:
        """The first question has the sessions read; the page asks until they
        are. With `--built` a note changes before each that is timed."""
        sessions, path = max((self.sessions_of(path), path) for _, path in self.projects)
        with self.a_note_that_changes() as change:
            took = self.median(AGAIN, lambda: self.sessions_of(path), change)
        return self.within(took, INPUTS_MS, f"Inputs of the project with most sessions ({sessions}), asked again")

    def sessions_of(self, path: str) -> int:
        until = time.monotonic() + READY_WITHIN
        while time.monotonic() < until:
            inputs = self.page.load("/api/inputs", {"path": path})[0]["inputs"]
            if not inputs or inputs["state"] != "reading":
                return inputs["of"] if inputs else 0
            time.sleep(0.1)
        raise CantMeasure("the sessions weren't read in time")

    def median(self, times: int, work: Callable[[], object], before: Callable[[], object] = lambda: None) -> float:
        """The milliseconds `work` takes, after `before` each time."""
        took = []
        for _ in range(times):
            before()
            began = self.clock()
            work()
            took.append((self.clock() - began) * 1000)
        return statistics.median(took)

    def within(self, took: float, limit: float, what: str) -> tuple[bool, str]:
        return took < limit * self.slower, f"{what}: {took:.0f} ms, under {limit * self.slower:.0f} ms"

    @contextlib.contextmanager
    def a_note_that_changes(self) -> Iterator[Callable[[], object]]:
        """How to change one note of the built vault, which is as it was
        afterwards; nothing for a vault that wasn't built."""
        if self.built is None:
            yield lambda: None
            return
        try:
            note = min(path for path in self.built.rglob("*.md") if not any(part.startswith(".") for part in path.relative_to(self.built).parts))
            whole = note.read_bytes()
        except (OSError, ValueError):
            raise CantMeasure("the built vault has no note that can be read") from None
        try:
            read = self.counted()[0]
            one_line_more(note)
            self.page.topic("home")
            if self.counted()[0] == read:
                raise CantMeasure("the server doesn't read the vault that --built names")
            yield lambda: one_line_more(note)
        finally:
            to_its_end(partial(put_back, note, whole))


def one_line_more(note: Path) -> None:
    """Added at the end, so that a write that fails loses nothing."""
    try:
        with note.open("ab") as file:
            file.write(b"\n")
    except OSError:
        raise CantMeasure("a note of the built vault couldn't be written") from None


def put_back(note: Path, whole: bytes) -> None:
    try:
        if note.read_bytes() != whole:
            os.truncate(note, len(whole))
    except OSError:
        raise CantMeasure("the note of the built vault that was changed couldn't be put back: it has empty lines more at its end") from None


TARGETS: dict[str, Callable[[Speed], tuple[bool | None, str]]] = {
    "questions": Speed.questions, "home": Speed.home, "project": Speed.project, "inputs": Speed.inputs}


def main(argv: Sequence[str], program: Sequence[str] = (), clock: Callable[[], float] = time.perf_counter) -> int:
    """`program` starts `erudition`, instead of the one `--erudition` names;
    `clock` takes the times."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n\n")[0])
    parser.add_argument("--erudition", default="erudition", metavar="PATH", help="the program to ask for the link")
    parser.add_argument("--built", type=Path, metavar="VAULT", help="a vault built for this: one of its notes is changed and put back")
    parser.add_argument("--only", choices=list(TARGETS), help="measure one target")
    parser.add_argument("--seconds", type=float, default=20, help="how long to ask whether anything changed")
    parser.add_argument("--slower", type=float, default=1, help="how many times as long as the reference this machine may take")
    args = parser.parse_args(argv)
    try:
        with ends_in_order():
            met = measured(args, program or (args.erudition,), clock)
    except CantMeasure as exc:
        print(f"Not measured: {exc}.")
        return 2
    except Exception as exc:  # noqa: BLE001
        line = [frame.lineno for frame in traceback.extract_tb(exc.__traceback__) if frame.filename == __file__][-1]
        print(f"Not measured: a {type(exc).__name__} in line {line} of the script.")
        return 2
    return 0 if all(met) else 1


def measured(args: argparse.Namespace, program: Sequence[str], clock: Callable[[], float]) -> list[bool]:
    """Print a line for each target; whether each was met."""
    if args.built and not (args.built / MARKER).is_file():
        raise CantMeasure(f"--built is for a vault that was built for this, with the file {MARKER}")
    met, page = [], Page()
    try:
        page.log_in(erudition_says(program, "--link"))
        speed = Speed(page, program, args.seconds, args.slower, clock, args.built)
        for name in [args.only] if args.only else TARGETS:
            is_met, said = TARGETS[name](speed)
            met.append(is_met is not False)
            print(f"{'' if is_met is None else 'met' if is_met else 'missed':<7} {said}", flush=True)
    finally:
        to_its_end(page.sign_out)
    return met


if __name__ == "__main__":
    try:
        code = main(sys.argv[1:])
    except Ended as ended:
        signal.signal(ended.number, signal.SIG_DFL)
        signal.raise_signal(ended.number)
        code = 2
    sys.exit(code)
