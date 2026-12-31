"""A machine with versions of Erudition in a temp folder, and a stand-in for
`erudition upgrade` that runs from one of them (v21/10). Nothing is installed:
the stand-in writes `state.json`, `current` and a folder with the new number,
as erudition/versions.py's own `Versions` writes them, and holds its lock.
tests/test_versions.py says what the real command does."""

from __future__ import annotations

import datetime as dt
import json
import os
import time
import venv
from pathlib import Path

import own_temp
import ui_world
from erudition import updates, versions
from erudition.versions import State

SITE = "Lib/site-packages" if versions.WINDOWS else "lib/python3.12/site-packages"
OLD, NOW, NEXT, LATER = "0.21.0", "0.22.0", "0.23.0", "0.24.0"
BEGAN = "2026-03-10T08:59:58.250+01:00"
"""When the command of a recorded run began."""

SECONDS = {"published": 0.412, "fetched": 1.103, "installed": 2.31, "checked": 1.908, "in use": 0.067, "page": 1.64, "tidied": 0.204}
INSTALL, BACK = list(SECONDS), ["checked", "in use", "page", "tidied"]
"""The steps that `steps.json` has, by the version that wrote it (tests/test_installsteps.py says what the real command writes)."""

STAND_IN = '''\
"""Stands in for `erudition upgrade`; `plan.json` says what it comes to. Its
steps are written down by the code that does it for the command."""
import datetime, json, os, sys, time
from pathlib import Path

sys.modules.pop("erudition", None)
sys.path[:0] = {path!r}
if (Path({home!r}) / "late").exists():
    late, real = datetime.timedelta(seconds=float((Path({home!r}) / "late").read_text())), datetime.datetime
    datetime.datetime = type("Shifted", (real,), {{"now": classmethod(lambda cls, tz=None: real.now(tz) - late)}})
from erudition.installsteps import Steps
from erudition.versions import WORDS, State, Versions

home, args, steps = Path({home!r}), sys.argv[1:], Steps(lambda name: None)
plan = json.loads((home / "plan.json").read_text(encoding="utf-8"))
sys.stdout.reconfigure(encoding="utf-8")
with open(home / "runs.jsonl", "a", encoding="utf-8") as log:
    names = sorted(name for name in os.environ if name.startswith(("CLAUDE_", "ERUDITION_")))
    log.write(json.dumps({{"args": args, "env": names, "cwd": os.getcwd(), "pid": os.getpid(), "parent": os.getppid()}}) + "\\n")


def wait_for(name):
    until = time.monotonic() + 60
    while name in plan["waits"] and not (home / name).exists():
        if time.monotonic() > until:
            sys.exit("nobody said go")
        time.sleep(0.02)


def tell(state):
    steps.tells(state)
    here.tell(state)


def ends(name, step):
    """The step of the window that `name` is, unless it is where the check fails."""
    wait_for(name)
    if plan["check"] and plan["at"] == name:
        fails()
    time.sleep(plan["takes"].get(name, 0))
    steps.step(step)


def fails():
    tell(begun.failed(plan["check"]))
    what = "isn't in use again" if back else "wasn't installed"
    sys.exit(print(f"❌ upgrade: {{to}} {{what}}: {{WORDS[plan['check']]}} ({{plan['why']}}); {{was}} is still in use") or 1)


wait_for("begin")
if plan["refuses"]:
    sys.exit(print("❌ upgrade: " + plan["refuses"]) or 1)
here, back = Versions(home), "--back" in args
with here.locked():
    was, before = here.current(), here.state()
    to = before.previous if back else args[args.index("--to") + 1]
    begun = State("installing", was, to, previous=was if back else before and before.previous)
    steps.begin(here, begun)
    tell(begun)
    if not back:
        ends("published", "swept")
        ends("fetched", "fetched")
    wait_for("install")
    if plan["check"] and plan["at"] is None:
        fails()
    if not here.folder(to).exists():
        {make}
    if not back:
        ends("installed", "compared")
    ends("checked", "checked")
    wait_for("in use")
    if plan["check"] and plan["at"] == "in use":
        fails()
    here.switch(to)
    ends("in use", "launcher")
    ends("page", "page started")
    tell(begun.done(was))
ends("tidied", "ended")
print("✅ upgrade: " + to + " installed")
'''
_MAKE = '''\
for name in ("{python}", "{program}"):
            (here.folder(to) / name).parent.mkdir(parents=True, exist_ok=True)
            (here.folder(to) / name).write_bytes(b"a program")
            (here.folder(to) / name).chmod(0o755)'''.format(python=versions.PYTHON, program=versions.PROGRAM)


class Machine:
    """A machine whose Erudition runs from the folder of the version `runs`,
    with the versions that are `kept` beside it."""

    def __init__(self, tmp: Path, vault: Path, runs: str = NOW, kept: tuple[str, ...] = (OLD, NOW)):
        self.home, self.vault, self.runs_from = tmp / "share" / "erudition", vault, runs
        assert own_temp.BASE not in os.environ or own_temp.holds(self.home, vault)
        self.versions = versions.Versions(self.home)
        for version in kept:
            self.has(version)
        self.uses(runs)

    @property
    def prefix(self) -> Path:
        """`sys.prefix` of the Erudition that runs here."""
        return self.versions.folder(self.runs_from)

    def has(self, version: str) -> Path:
        folder = self.versions.folder(version)
        (folder / SITE / f"erudition_mcp-{version}.dist-info").mkdir(parents=True, exist_ok=True)
        for name in (versions.PYTHON, versions.PROGRAM):
            (folder / name).parent.mkdir(exist_ok=True)
            (folder / name).write_bytes(b"a program")
            (folder / name).chmod(0o755)
        return folder

    def uses(self, version: str) -> None:
        (self.home / "current").write_text(f"{version}\n", encoding="ascii", newline="\n")

    def pins(self, version: str | None) -> None:
        ui_world.write(self.vault, "System/pins.toml", f'[erudition]\nversion = "{version}"\n' if version else "")

    def says(self, **said: object) -> State:
        state = State(**{"result": "installed", "was": OLD, "to": NOW, "previous": OLD, **said})  # type: ignore[arg-type]
        assert self.versions.tell(state)
        return state

    def stepped(self, state: State, done: int | list[dict] | None = None, **said: object) -> dict:
        """The record of the run that wrote `state`, with this many steps done
        or these, all without either; `said` in place of what it would say."""
        back = state.result == "back" or state.goes_back or state.result == "failed" and state.previous == state.to
        plan = BACK if back else INSTALL
        record = {"states": [state.at], "from": state.was, "to": state.to, "back": back, "at": BEGAN, "plan": plan, "again": False,
                  "done": done if isinstance(done, list) else [{"key": key, "seconds": SECONDS[key]} for key in plan[:done]], **said}
        (self.home / "steps.json").write_text(json.dumps(record) + "\n", encoding="utf-8")
        return record

    def clicked(self, to: str, before: State | None = None, goes_on: bool = True, at: str | None = None) -> str:
        """What a click left: its run is this process while it `goes_on`, and
        found the state `before`. When it began."""
        at = at or dt.datetime.now().astimezone().isoformat(timespec="milliseconds")
        pid = os.getpid() if goes_on else 2**31 - 1
        note = {"pid": pid, "began": updates.process_began(pid) if goes_on else None, "to": to, "at": at, "before": before and before.text()}
        ui_world.write(self.vault, ".erudition/upgrade-run.json", json.dumps(note))
        return at

    def looked(self, version: str | None, hours_ago: float = 1, **more: object) -> None:
        at = (dt.datetime.now().astimezone() - dt.timedelta(hours=hours_ago)).isoformat(timespec="seconds")
        kept = {"version": version, "looked_at": at, "tried_at": at, "failed": False, **more}
        ui_world.write(self.vault, ".erudition/latest.json", json.dumps(kept))

    def upgrades(self, refuses: str | None = None, check: str | None = None, why: str = "it said so", waits: tuple[str, ...] = (),
                 at: str | None = None, takes: dict[str, float] | None = None) -> None:
        """What the stand-in comes to from now on: it `refuses` before it has
        written anything, or a `check` fails, `at` a step of the window if one
        is named, and it says `why`. It is the program of the version that
        runs. Before "begin", "install" and each step of the window that is in
        `waits` it stops until `go(step)`, and a step `takes` that many seconds."""
        plan = {"refuses": refuses, "check": check, "why": why, "waits": waits, "at": at, "takes": takes or {}}
        (self.home / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        for step in ("begin", "install", *INSTALL):
            (self.home / step).unlink(missing_ok=True)
        if (self.prefix / "pyvenv.cfg").exists():
            return
        (self.prefix / versions.PYTHON).unlink()
        venv.create(self.prefix, symlinks=not versions.WINDOWS, with_pip=False)
        here = Path(__file__).resolve().parent
        text = STAND_IN.format(path=[str(here.parent)], home=str(self.home), make=_MAKE)
        if versions.WINDOWS:
            package = self.prefix / SITE / "erudition"
            package.mkdir()
            (package / "__init__.py").write_text("", encoding="utf-8")
            (package / "__main__.py").write_text(text, encoding="utf-8")
        else:
            (self.prefix / versions.PROGRAM).write_text(text, encoding="utf-8")

    def clock_is(self, late: float) -> None:
        """The stand-in's clock is so many seconds behind the real one, as the page's is in its checks."""
        (self.home / "late").write_text(str(late), encoding="ascii")

    def go(self, *steps: str) -> None:
        for step in steps:
            (self.home / step).write_text("", encoding="utf-8")

    def ran(self) -> list[dict]:
        """The runs that began: `args`, the names of the `env` that tell an account, `cwd`, `pid` and the
        `parent`'s, which on Windows is the program of the version: its own Python runs as a child of it."""
        log = self.home / "runs.jsonl"
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


def until(met, within: float = 20):
    """What `met` gives once that is true."""
    end = time.monotonic() + within
    while not (found := met()):
        assert time.monotonic() < end, "it never came to that"
        time.sleep(0.02)
    return found
