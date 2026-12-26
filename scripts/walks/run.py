"""Walk through the page at random, play a saved path, or test the walker itself.

  python scripts/walks/run.py --minutes 60 --walkers 4     a random walk; ends 1 when it found something new
  python scripts/walks/run.py --path <file> [--shots <folder>]     one path, with a picture after each step
  python scripts/walks/run.py --saved                      every path in paths/, as CI does; ends 1 when one fails
  python scripts/walks/run.py --teeth                      pages broken on purpose: each rule has to find its own
  python scripts/walks/run.py --server --minutes 5         a random walk of the server alone, without a browser

A sixth of a random walk's time goes to the server alone (`--page` leaves it
out): a document that it keeps too long looks the same in each tab, and only a
new server tells.

Run it with the playwright package beside this repo:

  env -u CLAUDE_CONFIG_DIR uv run --with playwright==1.66.1 python scripts/walks/run.py …

`--seed` takes the same steps again, `--walks` ends after so many walks instead
of minutes, `--first` at the first new failure, `--log` keeps every step. A new
failure is written to `found/`, and to `found/now-and-then/` when it didn't
fail each time it was played again; one that is known has its path in
`paths/open/`, and is counted under it.

Everything runs in one temporary folder, with its own home. A small process
beside this one, the sweeper, waits for the run's end, however it comes, and
then ends what is left and removes the folder."""

from __future__ import annotations

import argparse
import gc
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[0] = str(HERE.parent)

from walks.mapping import Map, pattern, title  # noqa: E402

PATHS, FOUND = HERE / "paths", HERE / "found"
"""Saved paths: `paths/*.json` have to hold, `paths/open/*.json` are known to
fail, and `paths/server/` has the same two for the server's walker."""
FOLDER = "erudition-walk-"
MOST_MB, MOST_PROCESSES, LEAST_FREE_GB = 2000, 40, 3
"""For one walker: its memory with its browser's and its server's, and how many
processes. Above that it is ended and another one begins."""
LANES, PORTS = range(14000, 24000, 1000), 25
"""Where a run's ports may begin, and how many of them one server chooses from."""
LOOK_EVERY = 3.0
AT_MOST = 900.0
"""Seconds for the saved paths, or for one."""
SILENT = 45.0
"""A walker that says nothing for so long is stuck, and another one begins."""
CHROMIUM = ["--disable-frame-rate-limit", "--disable-gpu-vsync", "--renderer-process-limit=2", "--lang=en-GB"]
Known = list[tuple[str, tuple[str, str, str]]]


# --- the sweeper ------------------------------------------------------------------------


def processes() -> list[tuple[int, int, int, int, str]]:
    """Every process: its number, its parent's, its group's, its memory in KB, its command."""
    said = subprocess.run(["ps", "-axo", "pid=,ppid=,pgid=,rss=,command="], capture_output=True, text=True, errors="replace", check=False).stdout
    found = [line.split(None, 4) for line in said.splitlines()]
    return [(int(one[0]), int(one[1]), int(one[2]), int(one[3]), one[4]) for one in found if len(one) == 5]


def family(them: list[tuple[int, int, int, int, str]], top: int) -> list[tuple[int, int, int, int, str]]:
    """A process with all that it started."""
    inside = {top}
    while more := {one[0] for one in them if one[1] in inside} - inside:
        inside |= more
    return [one for one in them if one[0] in inside]


def end_all(folder: str, groups: list[int]) -> None:
    """End these groups and whatever else runs in the folder."""
    for _ in range(50):
        for group in groups:
            try:
                os.killpg(group, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        left = [one[0] for one in processes() if folder in one[4] and one[0] not in (os.getpid(), os.getppid())]
        if not left:
            return
        for pid in left:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        time.sleep(0.1)


def sweep(folder: str) -> None:
    """The sweeper: told of each group on a line, it waits until the run is
    over, also when that was killed, and leaves nothing of it."""
    for name in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(name, signal.SIG_IGN)
    groups = [int(line) for line in sys.stdin]
    assert Path(folder).name.startswith(FOLDER)
    for _ in range(20):
        end_all(folder, groups)
        for root, names, _files in os.walk(folder):
            for name in [root, *(os.path.join(root, name) for name in names)]:
                if not os.path.islink(name):
                    os.chmod(name, 0o700)
        shutil.rmtree(folder, ignore_errors=True)
        if not os.path.exists(folder):
            return
        time.sleep(0.2)


@contextmanager
def a_lane() -> Iterator[int]:
    """The first of a thousand ports for this run alone: it holds the one
    before it, by which another run on this machine sees that they are taken."""
    for first in LANES:
        with socket.socket() as held:
            try:
                held.bind(("127.0.0.1", first))
            except OSError:
                continue
            yield first + 1
            return
    raise SystemExit(f"{len(LANES)} runs are under way on this machine")


@contextmanager
def a_run() -> Iterator[tuple[Path, Callable[[int], None]]]:
    """The run's folder, and how to tell the sweeper of a group."""
    folder = Path(tempfile.mkdtemp(prefix=FOLDER)).resolve()
    sweeper = subprocess.Popen([sys.executable, str(HERE / "run.py"), "--sweep", str(folder)], stdin=subprocess.PIPE, text=True, start_new_session=True)
    assert sweeper.stdin

    def tell(group: int) -> None:
        sweeper.stdin.write(f"{group}\n")  # type: ignore[union-attr]
        sweeper.stdin.flush()  # type: ignore[union-attr]

    try:
        yield folder, tell
    finally:
        sweeper.stdin.close()
        while True:
            try:
                sweeper.wait()
                break
            except KeyboardInterrupt:
                continue


# --- one walker, in a process of its own ----------------------------------------------------


def environment(folder: Path) -> dict[str, str]:
    """What a walker's process gets: nothing of an account, and a place for
    its temporary files in the run's folder."""
    browsers = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(
        Path.home() / ("Library/Caches/ms-playwright" if sys.platform == "darwin" else ".cache/ms-playwright"))
    kept = {name: value for name, value in os.environ.items() if not name.startswith(("ERUDITION", "CLAUDE", "T3"))}
    (folder / "tmp").mkdir(parents=True, exist_ok=True)
    return {**kept, "PLAYWRIGHT_BROWSERS_PATH": browsers, "TMPDIR": str(folder / "tmp"), "PYTHONDONTWRITEBYTECODE": "1", "TZ": "Europe/Paris"}


def known_ones(folder: Path = PATHS) -> Known:
    """What is known to both walkers, each with its file. A `*` in a name stands for anything."""
    found = []
    for path in sorted([*(folder / "open").glob("*.json"), *(folder / "server/open").glob("*.json")]):
        held = json.loads(path.read_text(encoding="utf-8"))
        found += [(path.relative_to(folder).as_posix(), tuple(name)) for name in [held["name"], *held.get("also", [])]]
    return found


def spare(minutes: float) -> float:
    """Seconds after the time is over in which what was found last is still
    made shorter."""
    return min(25 + 10 * minutes, 150)


def which(known: Known, name: tuple[str, str, str]) -> str | None:
    """The file of the path that this finding is known by."""
    return next((file for file, one in known if all(pattern(said).fullmatch(part) for said, part in zip(one, name, strict=True))), None)


@contextmanager
def a_stage(folder: Path, port: int) -> Iterator[Callable[[], Any]]:
    """Makes stages, one after another, in one browser."""
    from playwright.sync_api import sync_playwright

    from walks import world
    from walks.stage import Stage

    world.build(folder)
    with sync_playwright() as playwright:
        browsers: list[Any] = []

        def make() -> Stage:
            for old in browsers:
                with suppress(Exception):
                    old.close()
            browsers[:] = [playwright.chromium.launch(args=CHROMIUM)]
            return Stage(folder, browsers[0], port)

        try:
            yield make
        finally:
            for one in browsers:
                one.close()


def where_it_waits(*_: Any) -> None:
    """Playwright waits in a loop of its own and leaves the walk's own calls in
    a greenlet, where no traceback shows them."""
    for one in gc.get_objects():
        if type(one).__name__ == "greenlet" and (frame := one.gr_frame):
            traceback.print_stack(frame)
    sys.stderr.flush()


def as_walker(given: argparse.Namespace) -> None:
    """Walk until the time is over, and tell the runner of each step on a line."""
    if hasattr(signal, "SIGUSR1"):
        signal.signal(signal.SIGUSR1, where_it_waits)
    folder, port = Path(given.folder), given.port
    until = time.monotonic() + given.minutes * 60 if given.minutes else float("inf")
    known = known_ones()

    def say(one: dict[str, Any]) -> None:
        sys.stdout.write(json.dumps(one, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    def is_over() -> bool:
        return time.monotonic() > until or bool(given.walks) and walker.number >= given.walks

    rest: Any = (given.seed, lambda name: which(known, name), say, is_over, lambda: time.monotonic() > until + spare(given.minutes))
    walker: Any
    if given.server:
        from walks import server, world

        world.build(folder)
        walker = server.Walker(lambda: server.Asks(folder, port), *rest)
        walker.run()
        return
    from walks.walker import Walker

    with a_stage(folder, port) as make:
        walker = Walker(make, *rest, share=(given.share, given.walkers))
        walker.run()


# --- the runner -------------------------------------------------------------------------------


class Report:
    """What the walks of one kind did: through the page, or with the server alone."""

    def __init__(self, is_server: bool) -> None:
        self.is_server, self.began = is_server, time.monotonic()
        self.paths = known_ones()
        self.steps, self.walks, self.peak, self.restarts = 0, 0, 0, 0
        self.took = self.walked = 0.0
        """Seconds: of the steps alone, and of all its walkers' time."""
        self.done: dict[Any, Counter[tuple[str, str]]] = {}
        self.how: dict[Any, Counter[tuple[str, str]]] = {}
        self.known: Counter[str] = Counter()
        self.new: dict[tuple[str, str, str], dict[str, Any]] = {}
        self.unsteady: list[dict[str, Any]] = []
        self.lost: list[str] = []
        self.is_found = False
        self.last: dict[Any, tuple[float, dict[str, Any]]] = {}

    def hear(self, who: Any, one: dict[str, Any]) -> None:
        self.last[who[0]] = time.monotonic(), one
        if "step" in one:
            self.steps += 1
            self.took += one["took"]
        if "done" in one:
            self.walks += 1
            self.done[who] = Counter({(name, account): count for name, account, count in one["done"]})
            self.how[who] = Counter({(name, how): count for name, how, count in one["how"]})
        if "lost" in one:
            self.lost.append(one["lost"])
        if "again" in one:
            name = tuple(one["again"])
            file = which(self.paths, name)  # type: ignore[arg-type]
            if file:
                self.known[file] += 1
            elif name in self.new:
                self.new[name]["count"] += 1  # type: ignore[index]
        if "new" in one:
            from walks.finding import Finding

            found = Finding(**one["new"])
            if found.name in self.new:
                self.new[found.name]["count"] += 1
            elif one["held"] < 3:
                self.unsteady.append(one)
            else:
                self.new[found.name] = {"found": found, "steps": one["steps"], "count": 1}
                self.is_found = True
                print(f"  {time.monotonic() - self.began:6.0f} s  new: {' | '.join(found.name)}, {len(one['steps'])} steps", flush=True)
        if "once" in one:
            self.unsteady.append(one)

    def tell(self) -> bool:
        """Print it all. Returns whether something new was found."""
        from walks.finding import Finding, save

        rows = ways(self.is_server)
        done: Counter[tuple[str, str]] = sum(self.done.values(), Counter())
        how: Counter[tuple[str, str]] = sum(self.how.values(), Counter())
        print(f"\n{'the server alone' if self.is_server else 'the page'}: {self.steps} steps in {self.walks} whole walks, {self.steps / max(self.walked, 1) * 60:.0f} a minute for each walker; {self.peak} MB at most; {self.restarts} walkers begun again, {len(self.lost)} walks broke off")
        accounts = ("", "acme")
        print("\nways walked, the owner's and the work account's:")
        for name, part, is_owners in sorted(rows, key=lambda row: (row[1], sum(done[row[0], account] for account in accounts))):
            counts = [done[name, account] for account in accounts]
            hows = ", ".join(f"{way} {count}" for (one, way), count in how.most_common() if one == name)
            print(f"  {part:9} {name:52} {counts[0]:6} {'     –' if is_owners else f'{counts[1]:6}'}  {hows}")
        never = [name for name, _, is_owners in rows for account in accounts if not done[name, account] and not (is_owners and account)]
        print(f"\n{len(never)} ways not walked by one of them" + (": " + ", ".join(sorted(set(never))) if never else ""))
        for text in dict.fromkeys("\n  ".join([line.split("\n")[0], *(one.strip() for one in line.split("\n") if "/walks/" in one)][:1] + [one.strip() for one in line.split("\n") if "/walks/" in one][-2:])
                                  if "was stuck" in line else line.strip().split("\n")[-1] for line in self.lost):
            print(f"\na walk broke off: {text}")
        print(f"\nknown failures: {sum(self.known.values())}")
        for file, count in self.known.most_common():
            print(f"  {count:6}  {(PATHS / file).relative_to(HERE.parent.parent)}")
        if self.unsteady:
            print(f"\nseen, and not each time on the same steps: {len(self.unsteady)}")
            for one in self.unsteady:
                found = Finding(**(one.get("new") or one["once"]))
                print(f"  {' | '.join(found.name)}\n          {save(FOUND / 'now-and-then', found, one['steps']).relative_to(HERE.parent.parent)}")
        print(f"\nnew failures: {len(self.new)}")
        for one in self.new.values():
            path = save(FOUND, one["found"], one["steps"])
            print(f"  {one['count']:6}  {' | '.join(one['found'].name)}\n          {path.relative_to(HERE.parent.parent)}\n          expected: {one['found'].expected}\n          seen: {one['found'].seen}")
        return bool(self.new)


def ways(is_server: bool) -> list[tuple[str, str, bool]]:
    """Every way there is to go: its name, its part, and whether only the
    owner has it."""
    whole = Map.load()

    if is_server:
        from walks.server import READS, WRITES

        rows = [(f"read {name}", "reads", name == "access") for name in READS] + [(f"write {name}", "writes", name == "keep-memory") for name in WRITES]
        return rows + [(title(one), "around", False) for one in whole.around if one["do"] in ("outside", "server", "night", "bind")]
    rows = [(one.k, one.part, one.more.get("who") == "owner") for one in whole.controls if not one.more.get("generic")]
    return rows + [(title(one), "around", False) for one in whole.around] + [(title(one), "moves", False) for one in whole.moves]


def server_share(given: argparse.Namespace) -> float:
    """How many minutes the last walker begins with the server alone: a sixth
    of all there are. What a server keeps too long shows in no other tab of it."""
    return 0.0 if given.page or given.walks else min(given.minutes * given.walkers / 6, given.minutes / 2, 15)


def walk(given: argparse.Namespace) -> int:
    seed = given.seed or str(int(time.time()))
    print(f"seed {seed}, {given.walkers} walkers, {f'{given.walks} walks each' if given.walks else f'{given.minutes} minutes'}", flush=True)
    log = open(given.log, "w", buffering=1, encoding="utf-8") if given.log else None
    until, share, reports = time.monotonic() + given.minutes * 60, server_share(given), {}
    lock = threading.Lock()
    with a_lane() as port, a_run() as (folder, tell):
        running: dict[int, tuple[subprocess.Popen[str], threading.Thread, Report, float]] = {}

        def start(number: int, turn: int) -> None:
            own = folder / f"{number}-{turn}"
            own.mkdir()
            is_server = given.server or bool(share) and number == given.walkers - 1 and time.monotonic() < until - (given.minutes - share) * 60 - 10
            report = reports.setdefault(is_server, Report(is_server))
            words = ["--as-walker", "--folder", str(own), "--port", str(port + 2 * PORTS * number + PORTS * (turn % 2)), "--seed", f"{seed}/{number}/{turn}", "--share", str(number), "--walkers", str(given.walkers)]
            words += ["--server"] if is_server else []
            words += ["--walks", str(given.walks)] if given.walks else ["--minutes", str((until - time.monotonic()) / 60 - (given.minutes - share if is_server and not given.server else 0))]
            errors = open(own / "errors.log", "w", encoding="utf-8")
            process = subprocess.Popen([sys.executable, str(HERE / "run.py"), *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
                                       text=True, encoding="utf-8", env=environment(own), start_new_session=True)
            tell(process.pid)

            def listen() -> None:
                assert process.stdout
                for line in process.stdout:
                    with lock:
                        report.hear((number, turn), json.loads(line))
                        if log:
                            log.write(json.dumps({"walker": number, "turn": turn, **json.loads(line)}, ensure_ascii=False) + "\n")

            thread = threading.Thread(target=listen, daemon=True)
            thread.start()
            running[number] = process, thread, report, time.monotonic()
            report.last[number] = time.monotonic(), {"begins": "its first walk"}

        turns = Counter[int]()
        try:
            for number in range(given.walkers):
                start(number, 0)
            while running and not (given.first and any(report.is_found for report in reports.values())):
                time.sleep(LOOK_EVERY)
                them = processes()
                families = {number: family(them, one[0].pid) for number, one in running.items()}
                for report in reports.values():
                    report.peak = max(report.peak, sum(one[3] for each in families.values() for one in each) // 1024)
                for number, (process, thread, report, began) in list(running.items()):
                    megabytes = sum(one[3] for one in families[number]) // 1024
                    is_too_much = megabytes > MOST_MB or len(families[number]) > MOST_PROCESSES or shutil.disk_usage(folder).free < LEAST_FREE_GB << 30
                    is_late = not given.walks and time.monotonic() > until + spare(given.minutes) + 35
                    is_stuck = time.monotonic() - report.last.get(number, (time.monotonic(),))[0] > SILENT
                    if process.poll() is None and not is_too_much and not is_late and not is_stuck:
                        continue
                    if is_stuck and process.poll() is None:
                        process.send_signal(signal.SIGUSR1)
                        time.sleep(0.5)
                    end_all(str(folder / f"{number}-{turns[number]}"), [process.pid])
                    process.wait()
                    thread.join(5)
                    report.walked += time.monotonic() - began
                    del running[number]
                    is_lost = bool(process.returncode) and not is_late
                    if is_lost:
                        said = (folder / f"{number}-{turns[number]}" / "errors.log").read_text(encoding="utf-8")[-1500:]
                        if log:
                            log.write(json.dumps({"walker": number, "errors": said}) + "\n")
                        report.lost.append(f"walker {number} took {megabytes} MB in {len(families[number])} processes" if is_too_much
                                           else f"walker {number} was stuck at {json.dumps(report.last[number][1], ensure_ascii=False)}\n{said}" if is_stuck else said or f"walker {number} ended with {process.returncode}")
                    if not given.walks and until - time.monotonic() > 20 and report.restarts < 40:
                        report.restarts += is_lost
                        shutil.rmtree(folder / f"{number}-{turns[number]}", ignore_errors=True)
                        turns[number] += 1
                        start(number, turns[number])
        except KeyboardInterrupt:
            print("\nended early", flush=True)
        for _, _, report, began in running.values():
            report.walked += time.monotonic() - began
    return int(any([report.tell() for _, report in sorted(reports.items())]))


# --- saved paths --------------------------------------------------------------------------------


def in_children(given: argparse.Namespace) -> int:
    """Run this same command in groups of their own, each with a folder and a
    share of the paths, and pass on what they say."""
    began, ends = time.monotonic(), []
    with a_lane() as port, a_run() as (folder, tell):
        children = []
        for number in range(given.walkers if given.saved else 1):
            own = folder / str(number)
            own.mkdir()
            children.append(subprocess.Popen([sys.executable, str(HERE / "run.py"), *sys.argv[1:], "--walkers", str(given.walkers), "--share", str(number), "--port", str(port + PORTS * number), "--folder", str(own)],
                                             env=environment(own), start_new_session=True, stdin=subprocess.DEVNULL))
            tell(children[-1].pid)
        try:
            ends = [child.wait(timeout=max(0.1, began + AT_MOST - time.monotonic())) for child in children]
        except subprocess.TimeoutExpired:
            print("it took too long")
            return 1
        except KeyboardInterrupt:
            return 130
    if given.saved:
        print(f"all played in {time.monotonic() - began:.0f} s, {'and one has failed' if any(ends) else 'as it should be'}")
    return int(any(ends))


@contextmanager
def a_player(given: argparse.Namespace, is_server: bool) -> Iterator[Callable[..., Any]]:
    """What plays steps: `(steps, wanted, is_known)` to the finding and the try."""
    shots = Path(given.shots) if given.shots else None
    if is_server:
        from walks import server, world

        world.build(Path(given.folder))
        asks = server.Asks(Path(given.folder), given.port)
        try:
            yield lambda steps, wanted, is_known: server.play(asks, steps, wanted, is_known)
        finally:
            asks.close()
        return
    from walks.play import play

    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    whole = Map.load()
    with a_stage(Path(given.folder), given.port) as make:
        stage = make()
        yield lambda steps, wanted, is_known: play(stage, whole, steps, wanted, shots, is_known)
        stage.close()


def play_saved(given: argparse.Namespace) -> int:
    """Play one path, or all: those in paths/ have to hold, and those in
    paths/open/ are known to fail."""
    folder = PATHS / "server" if given.server else PATHS
    files, failed = [Path(given.path)] if given.path else [*sorted(folder.glob("*.json")), *sorted((folder / "open").glob("*.json"))][given.share::given.walkers], 0
    is_server = given.server or bool(given.path) and json.loads(files[0].read_text(encoding="utf-8")).get("walker") == "server"
    known = known_ones()
    began = time.monotonic()
    with a_player(given, is_server) as play:
        for file in files:
            held = json.loads(file.read_text(encoding="utf-8"))
            is_open = isinstance(held["name"], list)
            """Whether it was named as a failure: what has to hold says in a sentence what happens in it."""
            passed: set[str] = set()

            def is_known(name: tuple[str, str, str], passed: set[str] = passed) -> str | None:
                if by := which(known, name):
                    passed.add(by)
                return by

            found, one = play(held["steps"], tuple(held["name"]) if is_open else None, None if is_open else is_known)
            say = []
            over = f"; passed over what is known by {', '.join(sorted(passed))}" if passed else ""
            taken = f"{len(one.steps)} of {len(held['steps'])} steps"
            if found is None:
                is_whole = len(one.steps) >= len(held["steps"])
                say.append(f"{'FAILS' if not is_whole else 'holds now, so it can move up' if is_open else 'holds'}: {file.name}, {held['name'] if isinstance(held['name'], str) else ' | '.join(held['name'])} ({taken}{over})")
                if not is_whole:
                    left = iter(one.steps)
                    missing = next(step for step in held["steps"] if step != next(left, None))
                    say.append(f"  this step can't be taken any more: {json.dumps(missing, ensure_ascii=False)}. Say the path anew")
                    failed += 1
            else:
                failed += not is_open or bool(given.path)
                say.append(f"{'fails, as is known' if is_open and not given.path else 'FAILS'}: {file.name} after {taken}\n  {' | '.join(found.name)}\n  expected: {found.expected}\n  seen: {found.seen}")
            sys.stdout.write("\n".join([*say, ""]))
            sys.stdout.flush()
    print(f"{len(files)} paths in {time.monotonic() - began:.0f} s, {failed} failed")
    return int(failed > 0)


def main() -> int:
    told = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    told.add_argument("--minutes", type=float, default=0)
    told.add_argument("--walkers", type=int, default=2)
    told.add_argument("--walks", type=int, default=0)
    told.add_argument("--seed", default="")
    told.add_argument("--log", default="")
    told.add_argument("--path", default="")
    told.add_argument("--shots", default="")
    for name in ("--saved", "--teeth", "--server", "--page", "--first", "--as-walker"):
        told.add_argument(name, action="store_true")
    told.add_argument("--sweep", default="", help=argparse.SUPPRESS)
    told.add_argument("--folder", default="", help=argparse.SUPPRESS)
    told.add_argument("--port", type=int, default=0, help=argparse.SUPPRESS)
    told.add_argument("--share", type=int, default=0, help=argparse.SUPPRESS)
    given = told.parse_args()
    if given.sweep:
        sweep(given.sweep)
        return 0
    if given.as_walker:
        as_walker(given)
        return 0
    if not given.folder:
        # A shell starts what it runs with `&` with Ctrl-C ignored, and that is handed on.
        signal.signal(signal.SIGINT, signal.default_int_handler)
    if given.path or given.saved or given.teeth:
        if not given.folder:
            return in_children(given)
        if given.teeth:
            from walks.teeth import teeth

            with a_stage(Path(given.folder), given.port) as make:
                return teeth(make)
        return play_saved(given)
    if not given.minutes and not given.walks:
        told.error("say how long: --minutes, or --walks")
    return walk(given)


if __name__ == "__main__":
    sys.exit(main())
