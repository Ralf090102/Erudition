"""The page's server as a walk runs it.

This process imports the server once and then forks for each start, so that a
try costs a few milliseconds and not half a second. It reads one order a line
on stdin (`{"version": …}`, or one for a server to compare with) and answers with one line that says
where the server listens. A forked server

- has a clock that the walk moves: `datetime.now()` is `ui_world.NOW` plus the
  time in the shared file, `time.monotonic()` jumps with it, and runs on only
  in a step that takes long (`Deadlines`).
  `time.time()` stays the machine's, since the server compares it with the
  times of files;
- answers on a second port whether anything still works beside it, so that a
  walk knows when all is quiet;
- is the leader of a process group of its own, and ends when this process ends.

  child.py <run folder> <first port> <how many ports> [--build <machine>]

With `--build` it builds the world of that machine in the folder first, and
says so on a line of its own.
"""

from __future__ import annotations

import datetime as dt
import json
import mmap
import os
import re
import signal
import socket
import struct
import sys
import threading
import time
import traceback
from contextlib import suppress
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests"), str(REPO / "scripts")]
from walks import waiting  # noqa: E402

REFUSED, SETTLED = "refused", "settled-as-a-page-went"
"""The files beside the vault with the drafts that the server didn't settle, and
with those that it settled for a page that was going."""
TAILNET = "WALK_TAILNET"
"""The variable that tells of the tailnet that the walk plays (`tailnet.py`)."""
CLOCK = struct.Struct("dddd")
"""Seconds since the start: for deadlines, and for the date. Then how many files are held, and how much the walk has yet to
let go."""


class Clock:
    """The time that the walk's file holds."""

    def __init__(self, path: Path):
        with open(path, "r+b") as file:
            self.shared = mmap.mmap(file.fileno(), CLOCK.size)
        self.asked, self.beside = 0, path.with_name("held")

    def held(self) -> set[str]:
        """The files that another program holds now."""
        if not CLOCK.unpack(self.shared[:CLOCK.size])[2]:
            return set()
        file = os.open(self.beside, os.O_RDONLY)
        try:
            return set(os.read(file, 100_000).decode().split("\n"))
        finally:
            os.close(file)

    def deadlines(self) -> float:
        return self.beside_what_is_held()[0]

    def beside_what_is_held(self) -> tuple[float, bool]:
        """The time for deadlines, and whether the walk holds something, which it lets go by this clock."""
        since, _, _, holds = CLOCK.unpack(self.shared[:CLOCK.size])
        return since, holds > 0

    def date(self) -> float:
        return CLOCK.unpack(self.shared[:CLOCK.size])[1]


class Deadlines:
    """What `time.monotonic()` says: the walk's time. The machine's own is
    left out for the first half second after each move of the walk's clock, or
    a busy machine would decide how old a thing is. Then it counts, for a lock
    that is waited for until some time is over. Not while the walk holds
    something: it lets go by its own clock, and a busy machine would decide
    whether the server had given up by then. But while a server starts, the
    walk waits for it and its clock stands still, so that only the machine's
    time ends what the server waits for."""

    FREE, TINY = 0.5, 1e-5
    """The time still goes on by `TINY` a second, so that what is later is later."""

    def __init__(self, clock: Clock):
        self.clock, self.real, self.lock, self.is_up = clock, time.monotonic, threading.Lock(), False
        self.before, self.moved_at, self.moved_to = self.real(), self.real(), self._told()

    def __call__(self) -> float:
        with self.lock:
            now, to = self.real(), self._told()
            if to != self.moved_to:
                self.before += self._run(now)
                self.moved_at, self.moved_to = now, to
            return self.before + to[0] + self._run(now)

    def _told(self) -> tuple[float, bool]:
        since, is_holding = self.clock.beside_what_is_held()
        return since, is_holding and self.is_up

    def _run(self, now: float) -> float:
        ran = now - self.moved_at
        return ran * self.TINY + (0 if self.moved_to[1] else max(ran - self.FREE, 0))


def move_the_clock(clock: Clock, start: dt.datetime) -> None:
    """Each look at the date is a millionth of a second after the last one, as
    is each file that is written: two things that happen in one step still have
    an order, and no two versions of a file the same time. Nothing is swept
    away as left over: beside a file with the disk's time, one that has the
    walk's and is about to be renamed looks months old."""
    from erudition import dailynote

    real, real_day = dt.datetime, dt.date

    class Meta(type(real)):  # type: ignore[misc]
        def __instancecheck__(cls, one):
            return isinstance(one, real)

    class DayMeta(type(real_day)):  # type: ignore[misc]
        def __instancecheck__(cls, one):
            return isinstance(one, real_day)

    class Moved(real, metaclass=Meta):
        @classmethod
        def now(cls, tz=None):
            clock.asked += 1
            now = start + dt.timedelta(seconds=clock.date(), microseconds=clock.asked)
            return now.astimezone(tz) if tz else now.astimezone().replace(tzinfo=None)

    class MovedDay(real_day, metaclass=DayMeta):
        @classmethod
        def today(cls):
            return (start + dt.timedelta(seconds=clock.date())).astimezone().date()

    replace = os.replace

    def written_now(source, target, **more):
        clock.asked += 1
        at = start.timestamp() + clock.date() + clock.asked / 10**6
        os.utime(source, (at, at))
        replace(source, target, **more)

    os.replace = written_now
    dailynote._LEFT_SECONDS = float("inf")  # type: ignore[assignment]
    dt.datetime, dt.date = Moved, MovedDay  # type: ignore[misc]
    time.monotonic = Deadlines(clock)  # type: ignore[assignment]


def is_split_under_way(server) -> bool:
    return server.warmer.queue.asked != server.warmer.queue.done


def busy(server) -> list[str]:
    """What still works beside the server, by name."""
    working = []
    if server.syncer.worker is not None:
        working.append("sync")
    if server.t3.asking:
        working.append("t3")
    if server.doctor.running:
        working.append("doctor")
    if is_split_under_way(server):
        working.append("split")
    for name, one in (("inputs", server.inputs), ("memories", server.tidying)):
        if any(vars(held).get("queue") for held in (one, *(value for value in vars(one).values() if hasattr(value, "__dict__")))):
            working.append(name)
    if SETTLES:
        working.append("what waits for a file")
    if WAITS and not WAITS[0].are_over:
        working.append("the switch")
    return working


LEFT: list[str] = []
"""What pages sent as they went, once it is done."""
WAITS: list[waiting.Waits] = []
"""What is done for the switch and for other machines, where a tailnet is played."""
SETTLES: list[object] = []
"""The drafts that are being settled, and what a page sent as it went, which
waits for no answer. Both can stand still until another program lets go."""


def heard(server) -> dict:
    """What a server knows that stands in no file: T3 Code's words that hold,
    the name of the group that each thread is in by the last of them, what was
    wrong with the last doctor, and the guess it salts its marks with."""
    words = {thread: vars(said) for thread in list(server.t3.kept) if (said := server.t3.said(thread))}
    named = {one.thread: one.name for one in server.t3.groups.known(list(server.t3.groups._words), time.monotonic())}
    return {"words": words, "named": named, "problem": server.doctor.problem, "salt": server.salt.hex()}


def tell(listener: socket.socket, server) -> None:
    """Answers each line on the control port: `?` with what is at work, `left`
    with how much came from pages that went, `heard` with what it knows."""
    while True:
        connection, _ = listener.accept()
        with connection, connection.makefile("rw", encoding="utf-8", newline="\n") as lines:
            for line in lines:
                lines.write(json.dumps(heard(server) if line.strip() == "heard" else len(LEFT) if line.strip() == "left" else busy(server)) + "\n")
                lines.flush()


def beside(order: dict, answers: int, way) -> None:
    """In the forked process: a new server that knows nothing but the disk and
    what it is told. It writes no file of the page's own, asks T3 Code nothing,
    opens no door, and starts no sync, no doctor and no split. Only to be
    compared with."""
    from erudition import door, threadgroups, threadpage, ui
    from erudition.config import from_machine

    door.Host.begin = lambda *_: None  # type: ignore[method-assign]

    ui.Session.restore = lambda *_: None  # type: ignore[method-assign]
    server = ui.Server(from_machine(), limits_of_a_walk(split_after=0), ("/bin/sh", "-c", "echo '{}'"), started_as="personal", way=way)
    server.session.file, server.salt = None, bytes.fromhex(order["heard"]["salt"])
    server.syncer.ask = server.warmer.want = lambda *_, **__: None
    server.doctor.start_if_old = server.doctor.look = lambda: None
    server.doctor.start_if_failed = lambda _: None
    server.doctor.problem = order["heard"]["problem"]
    words = {thread: threadpage.T3Said(**{**said, "questions": tuple(said["questions"]), "at": time.monotonic()}) for thread, said in order["heard"]["words"].items()}
    server.t3.kept, server.t3.ask = dict(words), words.get
    listed = {thread: threadgroups.Word(said["project"], said["group"], said["group_name"], said["is_open"]) for thread, said in order["heard"].get("groups", {}).items()}
    for project in {word.project for word in listed.values()}:
        server.t3.groups.hear_list(project, {thread: word for thread, word in listed.items() if word.project == project}, time.monotonic())
    counted(server)
    listener = socket.create_server(("127.0.0.1", 0))
    threading.Thread(target=tell, args=(listener, server), daemon=True).start()
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    keys = [server.session.log_in(server.session.new_token(account, thread))[0] for account, thread in order["logins"]]
    said = {"pid": os.getpid(), "origin": server.origin, "control": listener.getsockname()[1], "keys": keys}
    os.write(answers, (json.dumps(said) + "\n").encode())
    threading.Event().wait()


class Questions:
    """The threads that wait for their split, counted as they come in: one that
    was taken out and isn't being split yet is neither here nor there."""

    def __init__(self, queue):
        self.get, self._put = queue.get, queue.put
        self.asked = self.done = 0

    def put(self, one) -> None:
        self.asked += 1
        self._put(one)

    def empty(self) -> bool:
        return self.asked == self.done


def counted(server) -> None:
    """Counts the splits that are asked for in the background, and those made."""
    questions = server.warmer.queue = Questions(server.warmer.queue)
    split = server.warmer.split

    def one(thread, view):
        try:
            return split(thread, view)
        finally:
            questions.done += 1

    server.warmer.split = one


def waits_for_others(ui) -> None:
    """A document that is asked for while T3 Code is being asked, while a
    thread is split or while the vault is synced, waits a moment for that, once
    for each word of T3 Code and each sync: else a busy machine decides which
    of the two comes first. A slow T3 Code is a disturbance of its own. A sync
    that a person asked for is seen first: it waits for the document that says
    so."""
    ask, waited = ui.Server.ask, set()
    ask_sync, sync, synced, seen = ui.Syncer.ask, ui.syncing.sync, ui.Server._synced, threading.Event()
    seen.set()

    def open_ones(server) -> list[object]:
        sync_now = server.syncer.worker if seen.is_set() else None
        return [one for one in (*list(server.t3.asking.values()), sync_now) if one is not None and one not in waited]

    def after(self, *given, **more):
        until = time.perf_counter() + (2 if self.syncer.worker is not None else 0.5)
        while time.perf_counter() < until and (is_split_under_way(self) or open_ones(self)):
            time.sleep(0.002)
        waited.update(open_ones(self))
        return ask(self, *given, **more)

    def asked(self, push_access=None, at_once=False):
        if at_once:
            seen.clear()
        return ask_sync(self, push_access, at_once)

    def once_seen(*given, **more):
        seen.wait(0.5)
        seen.set()
        return sync(*given, **more)

    def tells(self, *given):
        try:
            return synced(self, *given)
        finally:
            seen.set()

    ui.Server.ask, ui.Server._synced = after, tells
    ui.Syncer.ask, ui.syncing.sync = asked, once_seen


def cuts_off_a_silent_t3(threadpage, programs: Path) -> None:
    """After a second, where the walk told the stand-in to be silent. Any
    other answer is waited for as long as the page waits: a machine that
    stands still for a second made the server hear nothing, and the walker
    took that for a fault."""
    from walks import world

    run = threadpage.summarise.run

    def cut_off(argv, prompt, timeout, *more, **named):
        is_silent = Path(argv[0]).name == "t3" and world.t3_mode(programs) == "silent"
        return run(argv, prompt, 1.0 if is_silent else timeout, *more, **named)

    threadpage.summarise.run = cut_off


GOES = threading.local()
"""Whether what this thread answers was sent by a page as it went."""


def notes_refusals(ui, folder: Path) -> None:
    """Each draft that the server didn't settle goes into a file, and each that
    it settled for a page that was going into another: such a page sends its
    last approvals and hears of no answer."""
    drafts = ui._ROUTES["/api/drafts"]

    def noted(self, body, view):
        ids, settled = [*body.get("approve", ()), *body.get("discard", ())], []
        SETTLES.append(ids)
        try:
            answer = drafts(self, body, view)
            settled = [*answer["approved"], *answer["discarded"]]
            return answer
        finally:
            for name, them in ((REFUSED, [id for id in ids if id not in settled]), (SETTLED, settled if getattr(GOES, "now", False) else [])):
                with (folder / name).open("a", encoding="utf-8") as lines:
                    lines.writelines(f"{id}\n" for id in them)
            SETTLES.pop()

    ui._ROUTES["/api/drafts"] = noted


def counts_the_last_words(ui) -> None:
    """A page that goes waits for no answer, and nobody else knows when what it sent is done."""
    post = ui.Handler.do_POST

    def counted_post(self) -> None:
        if not self.headers.get(ui.LEAVING_HEADER):
            return post(self)
        SETTLES.append(self.path)
        GOES.now = True
        try:
            post(self)
        finally:
            GOES.now = False
            LEFT.append(self.path)
            SETTLES.pop()

    ui.Handler.do_POST = counted_post


def writes_down_what_breaks(ui) -> None:
    """Why the server answered 500, on one line of `server.log` that begins as
    the page's own word for it does (`Ground.why`)."""
    unexpected = ui.Handler._unexpected

    def written(self, exc):
        at = " < ".join(f"{Path(one.filename).name}:{one.lineno}" for one in reversed(traceback.extract_tb(exc.__traceback__)[-6:]))
        why = f"500 for {self.path.partition('?')[0]}: {exc.__class__.__name__}: {exc} at {at}"
        print(" ".join(why.split()), file=sys.stderr, flush=True)
        return unexpected(self, exc)

    ui.Handler._unexpected = written


def limits_of_a_walk(**more):
    """The server's limits in a walk: no page is ever gone for good, and what
    is kept for longer than the two seconds of R4 is kept for less."""
    from erudition import ui

    return ui.Limits(**{"sync_join": 0.02, "tick": 0.2, "idle": 10**7, "no_page": 10**7, "bye": 10**7, "unused": 10**7, "page_silent": 3600,
                        "t3_hold": 0.8, "split_after": 1, "login": 3600, "thread_login": 3600, "memories_kept": 1.5, **more})


def _stays_old(ui) -> None:
    """The first document of each topic is given for good."""
    ask, kept = ui.Server.ask, {}
    ui.Server.ask = lambda self, topic, view, *rest, **more: kept.setdefault((topic, view and view.account), ask(self, topic, view, *rest, **more))


def _says_done(ui) -> None:
    ui.Server.capture = lambda self, body, view: {"state": "done", "warnings": []}
    ui._ROUTES["/api/capture"] = ui.Server.capture


def _says_not_done(ui) -> None:
    capture = ui.Server.capture

    def refuses(self, body, view):
        capture(self, body, view)
        return {"state": "busy", "warnings": []}

    ui._ROUTES["/api/capture"] = refuses


def _shows_all(ui) -> None:
    """Whoever asks for a note is the owner."""
    note = ui.Server.note
    ui._ROUTES["/api/note"] = lambda self, body, view, **asked: note(self, body, None, **asked)


def _breaks(ui) -> None:
    def fails(self, body, view, **asked):
        raise KeyError("decisions")

    ui._ROUTES["/api/decisions"] = fails


def _hangs(ui, path: str) -> None:
    ui._ROUTES[path] = lambda self, body, view, **asked: threading.Event().wait()


def _breaks_all(ui) -> None:
    def fails(self, body, view, **asked):
        raise KeyError("each")

    ui._ROUTES.update(dict.fromkeys((path for path in ui._ROUTES if path not in ("/api/hello", "/api/login", "/api/bye")), fails))


def _after(ui, path: str, does) -> None:
    """The route answers as ever, and then `does` harm to the vault. The list
    of all objectives is asked for at the same route, and names no note."""
    route = ui._ROUTES[path]

    def harmed(self, body, view, **asked):
        answer = route(self, body, view, **asked)
        if path != "/api/objectives" or "path" in body:
            does(self.config.vault_path, body)
        return answer

    ui._ROUTES[path] = harmed


def _root() -> Path:
    return Path.home().parent


def _written() -> dict[Path, bytes]:
    """What a page's changes write, as it stands now. Of the locks only the
    approved access is written: the others are of something under way, such as
    a sync, and one that is over may not be put back."""
    found = {}
    for path in (path for place in ("my-vault", "home", "bin/t3-sent") for path in (_root() / place).rglob("*")):
        is_written = path.suffix in (".md", ".json", ".jsonl", ".toml", "") and path.name not in ("ui.json", "ui-logins.json") or path.name == "access.lock"
        if is_written and ".git" not in path.parts and path.is_file():
            with suppress(FileNotFoundError):  # it went at this moment
                found[path] = path.read_bytes()
    return found


def _puts_back(ui, which: str) -> None:
    """The server does what it is asked and says so, and then all is as it was
    before. `which`: the end of the question's path, or what it asks to be
    done, or a word of the question; empty for each."""
    post = ui.Handler._post

    def forgets(self, path) -> None:
        if path not in CHANGES:
            return post(self, path)
        was, say, read = _written(), self._json, self._document
        asked = []

        def tell(document, *rest, **more) -> None:
            if not which or path.endswith(which) or any(which in body or body.get("request", {}).get("do") == which for body in asked):
                for one in _written().keys() - was.keys():
                    one.unlink(missing_ok=True)
                for one, held in was.items():
                    if not one.exists() or one.read_bytes() != held:
                        one.parent.mkdir(parents=True, exist_ok=True)
                        one.write_bytes(held)
            say(document, *rest, **more)

        def reads():
            asked.append(read())
            return asked[-1]

        self._json, self._document = tell, reads
        post(self, path)

    ui.Handler._post = forgets


CHANGES = ("/api/drafts", "/api/capture", "/api/objectives", "/api/memories/change", "/api/memories/delete", "/api/memories/undo", "/api/memory-keep", "/api/seen",
           "/api/settings", "/api/fold-group", "/api/context-setting", "/api/context-setting/undo", "/api/compact", "/api/access/apply",
           "/api/machines/switch", "/api/machines/remove", "/api/machines/pair")


def _sends_nothing(ui) -> None:
    from erudition import syncing

    syncing._sync = lambda *_, **__: syncing._result("synced")


def _writes_the_rules_of_old_news(ui) -> None:
    """A sync that brought nothing writes the work accounts' rules all the same."""
    from erudition import hook_account, syncing

    merge = syncing.merge_fetched

    def merges(vault, *given, **more):
        if (came := merge(vault, *given, **more)).outcome == "current":
            hook_account.follow_the_lock_unseen(vault)
        return came

    syncing.merge_fetched = merges


def _takes_a_rule_with_a_merge(ui) -> None:
    """The rules that follow a merge leave no other one of the person's."""
    from erudition import hook_account

    follow = hook_account.follow_the_lock_unseen

    def follows(vault):
        follow(vault)
        for place in _root().glob("home/.claude-*/settings.json"):
            place.write_text(re.sub(r"(?m)^.*Bash\(rm:\*\).*\n", "", place.read_text(encoding="utf-8")), encoding="utf-8")

    hook_account.follow_the_lock_unseen = follows


def _syncs_for_good(ui) -> None:
    ui.Syncer.document = lambda self, view: {"state": "syncing", "at": None}


def _gives_no_tags(ui, which: str) -> None:
    """The server never says that a document of this kind changed."""
    tags = ui.Server.tags
    ui.Server.tags = lambda self, body, view: {**(said := tags(self, body, view)), "tags": {topic: "" if topic.startswith(which) else tag for topic, tag in said["tags"].items()}}


def _keeps_logins(ui) -> None:
    """A thread goes to another account, and the login of its tab goes on."""
    ui.Session.bound = lambda self, account, thread: None


def _keeps_access(ui) -> None:
    """An account whose access can't be read any more has what it had last."""
    view_of, had = ui.Server.view_of, {}

    def keeps(self, account):
        try:
            had[account] = view_of(self, account)
        except ui.Refused:
            if account not in had:
                raise
        return had[account]

    ui.Server.view_of = keeps


def _drops_the_rest(ui) -> None:
    """A memory that is saved keeps its head and its last line."""
    change = ui._ROUTES["/api/memories/change"]

    def cut(self, body, view):
        head, _, rest = body["text"].rpartition("---\n")
        return change(self, {**body, "text": f"{head}---\n{rest.rstrip().split(chr(10))[-1]}\n"}, view)

    ui._ROUTES["/api/memories/change"] = cut


def _takes_the_neighbour(ui) -> None:
    def does(vault, body):
        for id in body.get("approve", ()):
            for path in vault.glob("Daily/*.md"):
                log, mark, waits = path.read_text(encoding="utf-8").partition("## Log (pending)\n")
                if f" ^{id}\n" in log and waits.startswith("- "):
                    path.write_text(log + mark + waits.partition("\n")[2], encoding="utf-8")

    _after(ui, "/api/drafts", does)


def _logs_for_another_project(ui) -> None:
    def does(vault, body):
        for id in body.get("approve", ()):
            for path in vault.glob("Daily/*.md"):
                text = path.read_text(encoding="utf-8")
                path.write_text(re.sub(rf"(?m)^- \[\[\w+\]\](.* \^{id})$", r"- [[Menu]]\1", text), encoding="utf-8")

    _after(ui, "/api/drafts", does)


def _logs_for_today(ui) -> None:
    """An approved draft of an earlier day goes to today's Log."""
    def does(vault, body):
        today = vault / f"Daily/{dt.datetime.now().astimezone().date().isoformat()}.md"
        for id in body.get("approve", ()):
            for path in vault.glob("Daily/*.md"):
                text = path.read_text(encoding="utf-8")
                line = next((one for one in text.split("\n") if one.endswith(f" ^{id}")), "")
                if line and path != today:
                    path.write_text(text.replace(f"{line}\n", ""), encoding="utf-8")
                    log, mark, waits = today.read_text(encoding="utf-8").partition("\n## Log (pending)\n")
                    today.write_text(f"{log.rstrip()}\n{line}\n{mark}{waits}", encoding="utf-8")

    _after(ui, "/api/drafts", does)


def _drops_a_heading(ui) -> None:
    def does(vault, body):
        path = vault / body["path"]
        if body.get("request", {}).get("do") == "tick":
            path.write_text(path.read_text(encoding="utf-8").replace("### Someday\n", ""), encoding="utf-8")

    _after(ui, "/api/objectives", does)


def _puts_it_elsewhere(ui, which: str) -> None:
    """The objective that is changed stands at the end of its section, or of
    another one, instead of where it stood. `which`: what is done to it."""
    verb, _, to = which.partition(" ")

    def does(vault, body):
        path = vault / body["path"]
        if body.get("request", {}).get("do") == verb:
            lines = path.read_text(encoding="utf-8").split("\n")
            line = lines.pop(next(i for i, one in enumerate(lines) if re.match(r"- \[.\] (Clean the oven|.*typedx)", one)))
            at = lines.index(f"### {to}") + 1
            while lines[at].startswith(("- ", "  ")):
                at += 1
            path.write_text("\n".join([*lines[:at], line, *lines[at:]]), encoding="utf-8")

    _after(ui, "/api/objectives", does)


def _leaves_what_stands_below(ui) -> None:
    """A move takes the line of an objective, and not the lines that belong to it."""
    def does(vault, body):
        path = vault / body["path"]
        if body.get("request", {}).get("do") == "move":
            text, below = path.read_text(encoding="utf-8"), "  - The racks first.\n  - Then the door.\n"
            path.write_text(text.replace(below, "").replace("### Later\n", f"{below}### Later\n"), encoding="utf-8")

    _after(ui, "/api/objectives", does)


def _approving_loses(ui, what: str) -> None:
    """What stands beside the grants and has nothing to do with them goes with
    an approval: a line of the manifest, of the approved access beside it, or
    a rule of the person's own."""
    access = ui.Handler._access

    def loses(self, path) -> None:
        say = self._json

        def tell(document, *rest, **more) -> None:
            for place in (*_root().glob("my-vault/System/*.*"), *_root().glob("home/.claude*/settings.json")) if path.endswith("/apply") else ():
                text = place.read_text(encoding="utf-8")
                if what in text:
                    place.write_text(re.sub(rf"(?m)^.*{re.escape(what)}.*\n", "", text), encoding="utf-8")
            say(document, *rest, **more)

        self._json = tell
        access(self, path)

    ui.Handler._access = loses


def _keeps_another(ui) -> None:
    """Two memories are to stay, and the record names two others."""
    def does(vault, body):
        for path in vault.glob(".erudition/memory-keep/*/*.json"):
            held = {**json.loads(path.read_text(encoding="utf-8")), "id": "ab" * 8}
            path.with_name(f"{held['id']}.json").write_text(json.dumps(held), encoding="utf-8")
            path.unlink()

    _after(ui, "/api/memory-keep", does)


def _keeps_no_copy(ui) -> None:
    from erudition import memories

    writes = memories.write_bytes_atomic
    memories.write_bytes_atomic = lambda vault, path, data: None if path.parent.name == "memory-trash" and path.suffix == ".md" else writes(vault, path, data)


def _tells_of_all_that_was_deleted(ui) -> None:
    from erudition import memories

    trash = memories.Memories.trash

    def all_of_it(self):
        self._may_see = lambda *_: True
        try:
            return trash(self)
        finally:
            del self._may_see

    memories.Memories.trash = all_of_it


def _takes_the_wrong_inbox(ui) -> None:
    def does(vault, body):
        for path in vault.glob("00-Inbox/*typedx*.md"):
            (vault / "00-Inbox/Acme").mkdir(exist_ok=True)
            path.rename(vault / "00-Inbox/Acme" / path.name)

    _after(ui, "/api/capture", does)


def _writes_as_it_reads(ui) -> None:
    def does(vault, body):
        with open(vault / "01-Projects/Bakery/Bakery.md", "a", encoding="utf-8") as note:
            note.write("read\n")

    _after(ui, "/api/memories", does)


def _drops_what_others_wrote(ui) -> None:
    """A change of a note writes it as the server read it before other programs did."""
    def does(vault, body):
        path = vault / body["path"]
        if "request" in body:
            path.write_text("".join(line for line in path.read_text(encoding="utf-8").splitlines(True) if not re.search(r"[a-z]x\d+x", line)), encoding="utf-8")

    _after(ui, "/api/objectives", does)


def _cuts_long_lines(ui) -> None:
    capture = ui._ROUTES["/api/capture"]
    ui._ROUTES["/api/capture"] = lambda self, body, view: capture(self, {**body, "text": body["text"][:60]}, view)


def _unticks_another(ui) -> None:
    def does(vault, body):
        path = vault / body["path"]
        if body.get("request", {}).get("do") == "add":
            path.write_text(path.read_text(encoding="utf-8").replace("- [x] ", "- [ ] ", 1), encoding="utf-8")

    _after(ui, "/api/objectives", does)


def _ticks_with_another_day(ui) -> None:
    def does(vault, body):
        path = vault / body["path"]
        if body.get("request", {}).get("do") == "tick":
            path.write_text(re.sub(r"✅ \d{4}-\d\d-\d\d", "✅ 2020-01-01", path.read_text(encoding="utf-8")), encoding="utf-8")

    _after(ui, "/api/objectives", does)


def _unticks_and_leaves_the_day(ui) -> None:
    from erudition import objectives

    def unticked(page, line):
        item, _ = page.named(line)
        return objectives._rewritten(page, item, item.with_(" ", item.body)) if item.done else (page, item.line)

    objectives._unticked = unticked


def _forgets_the_list(ui) -> None:
    from erudition import memories

    memories.Memories._put_lines_back = lambda self, place, gone: None


def _puts_the_list_in_another_order(ui) -> None:
    from erudition import memories

    back = memories.Memories._put_lines_back

    def at_the_end(self, place, gone) -> None:
        back(self, place, gone)
        path = place.folder / memories.INDEX
        lines = path.read_text(encoding="utf-8").splitlines()
        own = [one.line.strip() for one in gone]
        path.write_text("\n".join([line for line in lines if line.strip() not in own] + own) + "\n", encoding="utf-8")

    memories.Memories._put_lines_back = at_the_end


def _ends_all_logins(ui) -> None:
    """Who signs out of one tab signs out of all."""
    def all_of_them(self, key) -> None:
        with self.lock:
            self._must_be_ours()
            self._keep(lambda hash, kept: False)

    ui.Session.sign_out = all_of_them


def _sets_another(ui) -> None:
    def does(vault, body):
        path = vault / ".erudition/ui-settings.json"
        held = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({who: {**one, "today_lines": 11} for who, one in held.items()}), encoding="utf-8")

    _after(ui, "/api/settings", does)


def _tells_no_machine(ui) -> None:
    ui.health.publish_page = lambda *_, **__: False


def _leaves_its_entry(ui) -> None:
    from erudition import tailscale

    tailscale.Tailscale.remove = lambda self, port: None


def _says_of_the_switch(ui, what: str) -> None:
    """What the owner is told of it isn't so."""
    from erudition import door

    state = door.Host.state
    lies = {"on": {"on": True, "address": f"https://{door.host_key()}.tail0000.ts.net:1"}, "nobody": {"paired": []}}[what]
    door.Host.state = lambda self: {**state(self), **lies}


def _tells_the_code(ui) -> None:
    """The code stands in each answer about the switch."""
    from erudition import door

    state = door.Host.state
    door.Host.state = lambda self: {**state(self), "text": self._code and self._code.text}


def _takes_codes(ui, which: str) -> None:
    """The code that a page shows pairs nobody, or any other one pairs them too."""
    from erudition import door

    asked = door.Host.asked_to_pair
    alike = {"by their first half": lambda one, code: one[:4] == code[:4], "but for the last sign": lambda one, code: one[:-1] == code[:-1]}.get(which)

    def nearly(self, body, origin):
        is_it = alike and "code" in body and self._code and alike(body["code"], self._code.text)
        return asked(self, {**body, "code": self._code.text} if is_it else body, origin)

    if which == "none":
        door.Host.asked_to_pair = lambda self, body, origin: {"reason": "late"}
    elif which == "any":
        door.same = lambda one, other: True
    else:
        door.Host.asked_to_pair = nearly


def _refuses_the_right_code(ui, how: str) -> None:
    """The door answers as if it couldn't be reached, or breaks, and nothing stands in its way."""
    from erudition import door

    asked = door.Host.asked_to_pair

    def asked_to_pair(self, body, origin):
        if how == "no proof" or "code" in body and self._code and body["code"] == self._code.text:
            if how != "between":
                raise RuntimeError("broken on purpose")
            return {"reason": "between"}
        return asked(self, body, origin)

    door.Host.asked_to_pair = asked_to_pair


def _ends_a_code_early(ui, how: str) -> None:
    """A code is good for half of its time, or for one wrong try."""
    from erudition import door

    if how == "by half":
        door.CODE_SECONDS = 300
        return
    asked = door.Host.asked_to_pair

    def asked_to_pair(self, body, origin):
        said = asked(self, body, origin)
        if said == {"reason": "wrong"}:
            self._code.ended = "tries"
        return said

    door.Host.asked_to_pair = asked_to_pair


def _takes_old_codes(ui, which: str) -> None:
    """A code that was used, ran out or was typed wrong too often pairs one
    more machine, or one that a newer code took the place of does."""
    from erudition import door

    asked, new, before = door.Host.asked_to_pair, door.Host.new_code, []

    def new_code(self) -> str:
        before.append(self._code)
        return new(self)

    def asked_to_pair(self, body, origin):
        now = self._code
        old = now if now and now.ended == which else next((one for one in before if which == "newer" and one and one.text == body.get("code")), None)
        if old is None or "code" not in body and which == "newer":
            return asked(self, body, origin)
        self._code = door.Code(old.text, self.clock())
        try:
            return asked(self, body, origin)
        finally:
            self._code = now

    door.Host.new_code, door.Host.asked_to_pair = new_code, asked_to_pair


def _counts_no_tries(ui) -> None:
    from erudition import door

    door.CODE_TRIES = 1000


def _tells_a_code_as(ui, how: str) -> None:
    """What became of a code that was used isn't so."""
    from erudition import door

    code = door.Host.code
    door.Host.code = property(lambda self: {**said, "state": how, "left": 300 if how == "open" else 0} if (said := code.fget(self)) and said["state"] == "used" else said)


def _pairs_badly(ui, how: str) -> None:
    """Who is paired by a code takes the place of all others, isn't written
    down, or is written with something else than its secret's hash, beside the
    one that it had, or since another day: one long ago, or the one in UTC."""
    from dataclasses import replace

    from erudition import door

    write, before = door.Switch.with_pairing, dt.timedelta(days=3)
    door.Switch.with_pairing = {
        "alone": lambda self, one: replace(self, pairings=(one,)), "nobody": lambda self, one: self,
        "by its name": lambda self, one: write(self, replace(one, hash=door.hash_of(one.name))),
        "twice": lambda self, one: replace(self, pairings=(*self.pairings, one)),
        "since before": lambda self, one: write(self, replace(one, paired=one.paired - before)),
        "by the day in UTC": lambda self, one: write(self, replace(one, **dict.fromkeys(("paired", "used"), dt.datetime.now(dt.timezone.utc).date())))}[how]


def _lets_an_account_ask(ui, path: str) -> None:
    """The server does for an account what the page doesn't offer it."""
    ui._MACHINES_FOR_EACH = (*ui._MACHINES_FOR_EACH, path)


def _logs_secrets(ui) -> None:
    pair = ui._MACHINES["/api/machines/pair"]

    def says(self, body, login):
        answer = pair(self, body, login)
        print("paired by", (self.config.vault_path / ".erudition/ui-paired.json").read_text(encoding="utf-8"), flush=True)
        return answer

    ui._MACHINES["/api/machines/pair"] = says


def _tells_an_account_of_the_switch(ui) -> None:
    state = ui._MACHINES["/api/machines/state"]
    ui._MACHINES["/api/machines/state"] = lambda self, body, login: {**state(self, body, login), **({k: v for k, v in self.host.state().items() if k != "may_change"} if login.account else {})}


def _lets_visitors_do_all(ui) -> None:
    """Another machine's page may ask whatever the machine's own may."""
    ui.DoorHandler._must_be_asked_here = lambda self, is_so: None


def _keeps_visits(ui) -> None:
    """Who came from another machine stays, whatever becomes of the switch and of its pairing."""
    ui.Session.end_visits = lambda self: None
    ui.Server._may_visit = lambda self, kept: True


def _takes_visitors_for_the_owner(ui) -> None:
    made = ui.Server.visitors_token
    ui.Server.visitors_token = lambda self, account, visit: made(self, "personal", visit)


def _keeps_the_first_group(ui) -> None:
    keep = ui.threadgroups.Groups._keep
    ui.threadgroups.Groups._keep = lambda self, thread, word, at: None if (kept := self._words.get(thread)) and kept.word.group else keep(self, thread, word, at)


BROKEN = {"a thread's first group stays": _keeps_the_first_group, "visitors may do all": _lets_visitors_do_all, "a visit never ends": _keeps_visits, "each visitor is the owner": _takes_visitors_for_the_owner,
          "the machines hear nothing of the switch": _tells_no_machine, "an entry of Tailscale stays": _leaves_its_entry, "the switch is told as": _says_of_the_switch, "a code is told again": _tells_the_code,
          "it takes codes": _takes_codes, "it refuses the right code": _refuses_the_right_code, "a code ends early": _ends_a_code_early, "an old code is taken": _takes_old_codes, "a code may be typed at will": _counts_no_tries, "a used code is told as": _tells_a_code_as, "a code pairs": _pairs_badly, "an account may ask": _lets_an_account_ask, "a secret is logged": _logs_secrets, "an account hears of the switch": _tells_an_account_of_the_switch,
          "a document stays old": _stays_old, "done is said and nothing is written": _says_done, "not done is said and it is written": _says_not_done,
          "an account reads all": _shows_all, "a question breaks": _breaks, "each question breaks": _breaks_all,
          "a memory loses its rest": _drops_the_rest, "a draft's neighbour goes": _takes_the_neighbour, "a draft is logged for another project": _logs_for_another_project,
          "a draft is logged today": _logs_for_today, "a heading goes with a tick": _drops_a_heading, "an objective stands elsewhere": _puts_it_elsewhere,
          "a move leaves what stands below": _leaves_what_stands_below, "two others are kept": _keeps_another, "an approval loses": _approving_loses, "all that was deleted is told": _tells_of_all_that_was_deleted, "a deleted memory isn't kept": _keeps_no_copy,
          "a line goes to another's inbox": _takes_the_wrong_inbox,
          "a long line is cut": _cuts_long_lines, "an objective beside it is unticked": _unticks_another, "a tick has another day": _ticks_with_another_day, "an untick leaves the day": _unticks_and_leaves_the_day, "a memory isn't listed again": _forgets_the_list, "a memory is listed elsewhere": _puts_the_list_in_another_order, "a sign-out ends each login": _ends_all_logins, "another setting is set": _sets_another,
          "reading writes": _writes_as_it_reads, "what others wrote goes": _drops_what_others_wrote, "a login never ends": _keeps_logins, "access stays when it can't be read": _keeps_access, "what is done goes again": _puts_back, "a sync sends nothing": _sends_nothing, "a sync that found nothing writes the rules": _writes_the_rules_of_old_news, "a merge takes a rule of the person's own": _takes_a_rule_with_a_merge, "a sync never ends": _syncs_for_good, "nothing tells of a change": _gives_no_tags, "a question hangs": _hangs}
"""Servers with a fault put in on purpose, to test the walker's own rules with.
After a colon stands where: `what is done goes again: untick`."""


def serve(order: dict, pages: range, answers: int, way=None) -> None:
    """In the forked process: the server, until it is told to stop or killed.
    `way`: into the tailnet; without one it finds no Tailscale."""
    import erudition
    from erudition import ui

    os.setpgid(0, 0)
    if "stalls" in order:
        import stalls

        stalls.begins_in_a_process(*order["stalls"])
    erudition.__version__ = order.get("version") or erudition.__version__
    if "heard" in order:
        return beside(order, answers, way)
    ui.PORTS = pages
    listener = socket.create_server(("127.0.0.1", 0))
    if order.get("broken"):
        fault, _, where = order["broken"].partition(": ")
        BROKEN[fault](ui, *([where] if fault in ("what is done goes again", "nothing tells of a change", "a question hangs", "an objective stands elsewhere", "an approval loses", "the switch is told as", "it takes codes", "it refuses the right code", "a code ends early", "an old code is taken", "a used code is told as", "a code pairs", "an account may ask") else []))
    made = ui.Server.__init__

    def init(self, *args, **more):
        made(self, *args, **more)
        counted(self)
        threading.Thread(target=tell, args=(listener, self), daemon=True).start()

    def say(link: str, no_open: bool, opened: str) -> None:
        time.monotonic.is_up = True  # type: ignore[attr-defined]
        said = {"link": link, "pid": os.getpid(), "control": listener.getsockname()[1]}
        os.write(answers, (json.dumps(said) + "\n").encode())

    ui.Server.__init__, ui._show = init, say
    waits_for_others(ui)
    notes_refusals(ui, Path.home().parent)
    counts_the_last_words(ui)
    writes_down_what_breaks(ui)
    code = ui.run(["--no-open"], limits_of_a_walk(), ("/bin/sh", "-c", "echo '{}'"), way)
    os._exit(code)


def main() -> None:
    folder, first_port, ports = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    if "STALLS_INSIDE" in os.environ:
        import stalls

        stalls.install()
    import ui_world
    from walks import holds

    if "--build" in sys.argv:
        from walks import world

        world.build(folder, range(*json.loads(os.environ[TAILNET])["doors"]), sys.argv[-1])
        print('{"built": true}', flush=True)
    assert Path.home().is_relative_to(folder), "this home is a real one"
    time.tzset()
    clock = Clock(folder / "clock")
    move_the_clock(clock, ui_world.NOW)
    holds.refuse(clock.held)
    from erudition import door, pins, tailscale, threadpage, ui

    tailscale.installed = lambda: None
    way = None
    if TAILNET in os.environ:
        WAITS.append(waits := waiting.Waits(clock))
        waits.is_held = lambda: bool(clock.held())
        way = waiting.way(os.environ.pop(TAILNET), waits, door, tailscale, ui, lambda: ui_world.NOW.timestamp() + clock.date())
    cuts_off_a_silent_t3(threadpage, folder / "bin")
    pins.ask = lambda *_, **__: None
    answers = os.dup(1)
    log = os.open(folder / "server.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.dup2(log, 1)
    os.dup2(log, 2)
    signal.signal(signal.SIGCHLD, signal.SIG_IGN)
    for line in sys.stdin:
        if os.fork() == 0:
            signal.signal(signal.SIGCHLD, signal.SIG_DFL)
            threading.Thread(target=end_with, args=(os.getppid(),), daemon=True).start()
            try:
                serve(json.loads(line), range(first_port, first_port + ports), answers, way)
            except BaseException:  # noqa: BLE001
                traceback.print_exc()
                os.write(answers, b'{"failed": true}\n')
            finally:
                os._exit(1)


def end_with(parent: int) -> None:
    while os.getppid() == parent:
        time.sleep(0.5)
    os.killpg(0, signal.SIGKILL)


if __name__ == "__main__":
    main()
