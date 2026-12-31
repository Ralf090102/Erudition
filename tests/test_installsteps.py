"""The record of an upgrade's steps, `steps.json` (`erudition/installsteps.py`),
as the runs of test_versions.py leave it: the real uv, small wheels that stand
in for the releases, and a stand-in for PyPI. A real release's record is held
in test_versions.py, beside the other tests marked `wheels`."""

from __future__ import annotations

import contextlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from erudition import installsteps, upgrade, versions
from erudition.versions import State, Versions
from test_access_runs import really_held
from test_upgrade import _set_pin, posix_only
from test_versions import (  # noqa: F401  (machine, pypi, real, shelf and world are fixtures)
    ABOVE, BACKS, FAILING, NEW, OLD, STEPS, Machine, a_uv_whose_cache_is_damaged, ended_at, machine, moved_on, nothing_left,
    one_whose_dependency_is_damaged, pypi, ran, real, shelf, world,
)


def record(machine: Machine) -> dict | None:  # noqa: F811
    path = machine.home / "steps.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def done(said: dict | None) -> list[str]:
    return [one["key"] for one in said["done"]] if said else []


# --- what is done after each step --------------------------------------------

INSTALL = ["published", "fetched", "installed", "checked", "in use", "page", "tidied"]
HERE = ["published", "fetched", "checked", "in use", "page", "tidied"]
BACK = ["checked", "in use", "page", "tidied"]


def an_install(machine: Machine) -> dict:  # noqa: F811
    machine.install(OLD)
    machine.release(NEW)
    return {}


def one_that_is_there(machine: Machine) -> dict:  # noqa: F811
    machine.install(NEW, OLD)
    return {}


def one_that_is_damaged(machine: Machine) -> dict:  # noqa: F811
    """The run sees it before it begins."""
    one_whose_dependency_is_damaged(machine)
    machine.install(OLD)
    return {}


def one_that_turns_out_to_be_another(machine: Machine) -> dict:  # noqa: F811
    """No file in it is damaged: only next to the wheel is there one too many."""
    machine.install(NEW, OLD)
    [cli] = machine.versions.folder(NEW).glob("**/site-packages/erudition/cli.py")
    (cli.parent / "more.py").write_text("", encoding="utf-8")
    return {}


def a_damaged_cache(machine: Machine) -> dict:  # noqa: F811
    an_install(machine)
    uv, _ = a_uv_whose_cache_is_damaged(machine, "erudition/cli.py")
    return {"which": lambda name: uv}


RUNS: dict[str, tuple[Callable[[Machine], dict], list[tuple[str, list[str], list[str]]]]] = {
    "an install": (an_install, [
        ("begun", INSTALL, INSTALL[:1]), ("fetched", INSTALL, INSTALL[:2]), ("venv", INSTALL, INSTALL[:2]), ("installed", INSTALL, INSTALL[:2]),
        ("compared", INSTALL, INSTALL[:3]), ("checked", INSTALL, INSTALL[:4]), ("renamed", INSTALL, INSTALL[:4]), ("switched", INSTALL, INSTALL[:4]),
        ("launcher", INSTALL, INSTALL[:5]), ("page stopped", INSTALL, INSTALL[:5]), ("page started", INSTALL, INSTALL[:6]), ("told", INSTALL, INSTALL[:6]),
        ("ended", INSTALL, INSTALL)]),
    "one that is there": (one_that_is_there, [
        ("begun", HERE, HERE[:1]), ("fetched", HERE, HERE[:2]), ("checked", HERE, HERE[:3]), ("switched", HERE, HERE[:3]), ("launcher", HERE, HERE[:4]),
        ("page stopped", HERE, HERE[:4]), ("page started", HERE, HERE[:5]), ("told", HERE, HERE[:5]), ("ended", HERE, HERE)]),
    "one that is damaged": (one_that_is_damaged, [
        ("begun", INSTALL, INSTALL[:1]), ("fetched", INSTALL, INSTALL[:2]), ("venv", INSTALL, INSTALL[:2]), ("installed", INSTALL, INSTALL[:2]),
        ("compared", INSTALL, INSTALL[:3]), ("checked", INSTALL, INSTALL[:4]), ("set aside", INSTALL, INSTALL[:4]), ("renamed", INSTALL, INSTALL[:4]),
        ("switched", INSTALL, INSTALL[:4]), ("launcher", INSTALL, INSTALL[:5]), ("page stopped", INSTALL, INSTALL[:5]),
        ("page started", INSTALL, INSTALL[:6]), ("told", INSTALL, INSTALL[:6]), ("ended", INSTALL, INSTALL)]),
    "one that turns out to be another": (one_that_turns_out_to_be_another, [
        ("begun", HERE, HERE[:1]), ("fetched", HERE, HERE[:2]), ("venv", INSTALL, INSTALL[:2]), ("installed", INSTALL, INSTALL[:2]),
        ("compared", INSTALL, INSTALL[:3]), ("checked", INSTALL, INSTALL[:4]), ("set aside", INSTALL, INSTALL[:4]), ("renamed", INSTALL, INSTALL[:4]),
        ("switched", INSTALL, INSTALL[:4]), ("launcher", INSTALL, INSTALL[:5]), ("page stopped", INSTALL, INSTALL[:5]),
        ("page started", INSTALL, INSTALL[:6]), ("told", INSTALL, INSTALL[:6]), ("ended", INSTALL, INSTALL)]),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("prepare, after", RUNS.values(), ids=RUNS)
def test_the_record_names_what_is_done_after_each_step(machine, capsys, prepare, after):  # noqa: F811
    how, seen = prepare(machine), []

    code, out = machine.upgrade(capsys, step=lambda name: seen.append((name, record(machine))), **how)

    assert code == 0, out
    assert seen[:2] == [("locked", None), ("swept", None)], "it isn't this run's yet"
    assert [(name, said["plan"], done(said)) for name, said in seen[2:]] == after
    assert {(said["from"], said["to"], said["back"], said["again"]) for _, said in seen[2:]} == {(OLD, NEW, False, False)}
    assert sorted(seen[-1][1]) == ["again", "at", "back", "done", "from", "plan", "states", "to"]


@pytest.mark.timeout(300)
def test_the_record_names_what_is_done_after_each_step_back(machine, capsys):  # noqa: F811
    moved_on(machine, capsys, OLD, NEW)
    seen, before = [], record(machine)

    assert machine.upgrade(capsys, "--back", step=lambda name: seen.append((name, record(machine))))[0] == 0

    assert seen[:2] == [("locked", before), ("swept", before)]
    assert [(name, done(said)) for name, said in seen[2:]] == [
        ("begun", []), ("checked", BACK[:1]), ("switched", BACK[:1]), ("launcher", BACK[:2]), ("page stopped", BACK[:2]), ("page started", BACK[:3]),
        ("told", BACK[:3]), ("ended", BACK)]
    assert all((said["from"], said["to"], said["back"], said["plan"], said["again"]) == (NEW, OLD, True, BACK, False) for _, said in seen[2:])


@pytest.mark.timeout(300)
def test_a_version_that_is_made_again_without_uvs_cache_is_installed_once_more(machine, capsys):  # noqa: F811
    """What the first try took, with the check it failed, is part of the step."""
    how, seen = a_damaged_cache(machine), []

    assert machine.upgrade(capsys, step=lambda name: seen.append((name, record(machine))), **how)[0] == 0

    steps = [(name, done(said), said["again"]) for name, said in seen[2:]]
    past = [name for name, _, _ in steps].index("past the cache")
    assert steps[past - 1][1:] == (INSTALL[:2], False) and steps[past] == ("past the cache", INSTALL[:2], True)
    assert [(name, keys) for name, keys, _ in steps[past + 1:] if name in ("compared", "checked", "ended")] == [
        ("compared", INSTALL[:3]), ("checked", INSTALL[:4]), ("ended", INSTALL)]
    assert all(again for _, _, again in steps[past:]) and all(said["plan"] == INSTALL for _, said in seen[2:])


@pytest.mark.timeout(300)
def test_a_version_that_was_compared_and_then_fails_its_check_isnt_installed_any_more(machine, capsys, monkeypatch):  # noqa: F811
    """What is damaged in uv's cache can have no hash: then only the check sees it."""
    an_install(machine)
    check, seen = versions.check, []

    def fails_once(*args):
        monkeypatch.setattr(versions, "check", check)
        raise versions.Failed("server", "half of it is missing")

    monkeypatch.setattr(versions, "check", fails_once)
    code, out = machine.upgrade(capsys, step=lambda name: seen.append((name, done(record(machine)))))

    assert code == 0, out
    assert [keys for name, keys in seen if name in ("compared", "past the cache", "checked")] == [INSTALL[:3], INSTALL[:2], INSTALL[:3], INSTALL[:4]]


# --- how long each took ------------------------------------------------------


class Played:
    """A run without its installer, by a clock that the test sets."""

    def __init__(self, tmp_path: Path, monkeypatch) -> None:
        self.clock, self.home = 100.0, tmp_path
        monkeypatch.setattr(installsteps, "time", SimpleNamespace(monotonic=lambda: self.clock, sleep=lambda seconds: time.sleep(seconds)))
        self.versions, self.steps = Versions(tmp_path), installsteps.Steps(lambda name: None)

    def at(self, second: float, *names: str) -> None:
        self.clock = 100.0 + second
        for name in names:
            self.steps.step(name)

    def tells(self, state: State) -> None:
        self.steps.tells(state)
        self.versions.tell(state)

    def record(self) -> dict:
        return json.loads((self.home / "steps.json").read_text(encoding="utf-8"))

    def seconds(self) -> dict[str, float]:
        return {one["key"]: one["seconds"] for one in self.record()["done"]}


def test_the_seconds_of_all_steps_are_the_time_since_the_command_began(tmp_path, monkeypatch):
    """The first try ended with a version that was compared and failed its
    check, and the seconds of both are the step's. An earlier run is finished
    before: its steps are none of these."""
    run = Played(tmp_path, monkeypatch)
    begun = State("installing", OLD, NEW)
    run.at(0.25, "locked", "launcher", "page stopped", "page started", "told", "set aside")
    run.at(0.5, "swept")
    run.at(0.625)
    run.steps.begin(run.versions, begun)
    run.tells(begun)
    for second, name in ((0.75, "begun"), (2, "fetched"), (2.5, "venv"), (3, "installed"), (4, "compared"), (9, "past the cache"), (10, "venv"), (12, "installed"),
                         (13.5, "compared"), (16, "checked"), (16.5, "renamed"), (17, "switched"), (18, "launcher"), (19, "page stopped"), (22, "page started")):
        run.at(second, name)
    run.tells(State("installed", OLD, NEW))
    run.at(22.5, "told")
    run.at(24, "ended")

    assert run.seconds() == {"published": 0.5, "fetched": 1.5, "installed": 11.5, "checked": 2.5, "in use": 2, "page": 4, "tidied": 2}
    assert sum(run.seconds().values()) == 24


def test_a_clock_that_is_set_back_in_the_middle_changes_no_seconds(tmp_path, monkeypatch):
    """Only the time of day is, which `at` and `states` have from the system."""
    run = Played(tmp_path, monkeypatch)
    begun = State("installing", NEW, OLD, previous=NEW, at="2026-12-31T12:00:00+08:00")
    before = datetime.now().astimezone()
    run.at(1, "swept")
    run.steps.begin(run.versions, begun)
    run.tells(begun)
    run.at(3, "checked", "switched")
    run.at(4, "launcher")
    run.at(6, "page started")
    run.tells(State("back", NEW, OLD, previous=NEW, at="2026-12-31T11:00:06+08:00"))
    run.at(7, "told", "ended")

    assert run.seconds() == {"checked": 3, "in use": 1, "page": 2, "tidied": 1}
    assert run.record()["states"] == ["2026-12-31T12:00:00+08:00", "2026-12-31T11:00:06+08:00"]
    assert abs(datetime.fromisoformat(run.record()["at"]) - before) < timedelta(minutes=5)
    assert datetime.fromisoformat(run.record()["at"]).utcoffset() == before.utcoffset()


# --- a run that fails --------------------------------------------------------


def the_launcher_is_refused(machine: Machine, monkeypatch) -> dict:  # noqa: F811
    """Once `current` names the new version, which is then taken back."""
    an_install(machine)
    return {"step": lambda name: monkeypatch.setattr(Versions, "put_launcher", lambda *args: "it is held") if name == "switched" else None}


def the_way_back_is_broken(machine: Machine, monkeypatch) -> dict:  # noqa: F811
    machine.install(OLD, breaks="server")
    machine.install(NEW)
    machine.versions.tell(State("installed", OLD, NEW, previous=OLD))
    return {}


FAILURES: dict[str, tuple[Callable, list[str], str, list[str], list[str]]] = {
    "nobody proves who published it": (lambda machine, monkeypatch: machine.install(OLD) or machine.world["pypi"].answers.clear() or {}, [], "published", INSTALL, []),
    "nor of one that is there": (lambda machine, monkeypatch: machine.install(NEW, OLD) or machine.world["pypi"].answers.clear() or {}, [], "published", HERE, []),
    "uv is missing": (lambda machine, monkeypatch: an_install(machine) | {"which": lambda name: None}, [], "install", INSTALL, INSTALL[:1]),
    "its server doesn't answer": (lambda machine, monkeypatch: machine.install(OLD) or machine.release(NEW, breaks="server") and {}, [], "server",
                                  INSTALL, INSTALL[:3]),
    "the launcher is refused": (the_launcher_is_refused, [], "install", INSTALL, INSTALL[:4]),
    "the version before doesn't work": (the_way_back_is_broken, ["--back"], "server", BACK, []),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("prepare, asked, check, plan, finished", FAILURES.values(), ids=FAILURES)
def test_the_step_that_failed_is_the_first_one_that_isnt_done(machine, capsys, monkeypatch, prepare, asked, check, plan, finished):  # noqa: F811
    code, out = machine.upgrade(capsys, *asked, **prepare(machine, monkeypatch))

    said, state = record(machine), machine.state()
    assert (code, state["result"], state["check"]) == (1, "failed", check), out
    assert (said["plan"], done(said)) == (plan, finished)
    assert (said["to"], said["states"][-1]) == (state["to"], state["at"])


# --- whose record it is ------------------------------------------------------

ENDS_WELL = {"an install": [], "a step back": ["--back"], "one that fails": ["--to", FAILING], "one that nobody published": ["--to", "0.99.9"]}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("asked", ENDS_WELL.values(), ids=ENDS_WELL)
def test_the_record_names_each_state_before_it_is_written(machine, capsys, monkeypatch, asked):  # noqa: F811
    """Looked at before and after each file takes its place, once the run has written `state.json`."""
    moved_on(machine, capsys, "0.10.5", OLD)
    if not asked:
        _set_pin(machine.world, NEW)
    machine.release(NEW)
    machine.release(FAILING, breaks="server")
    replace, seen = os.replace, []

    def look(when: str, name: str) -> None:
        seen.append((when, name, machine.state()["at"] in (record(machine) or {"states": []})["states"]))

    def looked(source, target):
        if (name := Path(target).name) in ("state.json", "steps.json"):
            look("before", name)
            replace(source, target)
            look("after", name)
        else:
            replace(source, target)

    monkeypatch.setattr(os, "replace", looked)
    machine.upgrade(capsys, *asked)

    written = [name for when, name, _ in seen if when == "after"]
    first = seen.index(next(one for one in seen if one[:2] == ("after", "state.json")))
    assert written[:2] == ["steps.json", "state.json"] and all(names for _, _, names in seen[first:]), seen
    assert written.count("state.json") == (1 if asked == ["--to", "0.99.9"] else 2)


@contextlib.contextmanager
def held_lock(machine: Machine) -> Iterator[None]:  # noqa: F811
    with machine.versions.locked():
        yield


LEAVES_IT = {
    "nothing to do": ([], 0, "matches the pin"),
    "--check": (["--check"], 0, "matches the pin"),
    "--check of a newer one": (["--to", NEW, "--check"], 0, f"would install {NEW}"),
    "--back --check": (["--back", "--check"], 0, "would go back"),
    "an older one without --older": (["--to", "0.10.5"], 1, "add --older"),
    "no way to go back": (["--back"], 1, "its folder is gone"),
    "another one runs": (["--to", NEW], 1, "another erudition upgrade is running"),
    "overtaken by another version": (["--to", NEW], 1, "another run has put 0.10.5 in use meanwhile"),
    "overtaken by the same version": (["--to", NEW], 0, "as asked"),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("case", LEAVES_IT)
def test_a_run_that_does_nothing_leaves_the_record_of_the_failure_before_it(machine, capsys, monkeypatch, case):  # noqa: F811
    """The page still tells of that failure, and shows its steps."""
    asked, wanted, says = LEAVES_IT[case]
    machine.install(NEW, "0.10.5", OLD)
    machine.versions.tell(State("installed", "0.10.5", OLD, previous="0.10.5"))
    _set_pin(machine.world, OLD)
    machine.release(FAILING, breaks="server")
    assert machine.upgrade(capsys, "--to", FAILING)[0] == 1
    before, state = (machine.home / "steps.json").read_bytes(), machine.state()
    assert state["at"] in json.loads(before)["states"]
    if case == "no way to go back":
        shutil.rmtree(machine.versions.folder("0.10.5"))
    if case.startswith("overtaken"):
        judged = upgrade.judged
        monkeypatch.setattr(upgrade, "judged", lambda version: machine.versions.switch("0.10.5" if "another" in case else NEW) or judged(version))
    if case == "--check of a newer one":
        shutil.rmtree(machine.versions.folder(NEW))

    monkeypatch.setattr(versions, "LOCK_SECONDS", 0.2)
    with held_lock(machine) if case == "another one runs" else contextlib.nullcontext():
        code, out = machine.upgrade(capsys, *asked)

    assert code == wanted and any(says in line for line in out), out
    assert (machine.home / "steps.json").read_bytes() == before and machine.state()["at"] == state["at"]
    assert sorted(os.listdir(machine.home)) == ["current", "state.json", "steps.json", "upgrade.lock", "versions"]


# --- killed at any step ------------------------------------------------------

DONE_AFTER = {name: keys for name, _, keys in RUNS["an install"][1]} | {"locked": None, "swept": None, "set aside": INSTALL[:6]}
BACK_AFTER = {"locked": INSTALL, "swept": INSTALL, "begun": [], "checked": BACK[:1], "switched": BACK[:1], "launcher": BACK[:2], "page stopped": BACK[:2],
              "page started": BACK[:3], "told": BACK[:3], "ended": BACK}
KILLED = [*(pytest.param([], step, id=step) for step in STEPS), *(pytest.param(["--back"], step, id=f"--back {step}") for step in BACKS)]


@pytest.mark.timeout(300)
@pytest.mark.parametrize("asked, step", KILLED)
def test_a_run_that_is_killed_leaves_the_steps_it_has_done_and_the_next_one_begins_its_own(machine, capsys, asked, step):  # noqa: F811
    if asked:
        moved_on(machine, capsys, "0.10.0", "0.10.5", OLD, NEW)
    else:
        machine.install("0.10.0", "0.10.5", OLD)
        machine.release(NEW)

    ended_at(machine, step, *asked)

    left, after = record(machine), (BACK_AFTER if asked else DONE_AFTER)[step]
    assert (done(left) if left else None) == after
    assert left is None or machine.state()["at"] in left["states"]

    code, out = machine.upgrade(capsys, "--to", "0.99.9")

    said = record(machine)
    assert (code, said["to"], done(said), said["states"]) == (1, "0.99.9", [], [machine.state()["at"]]), out
    assert sorted(os.listdir(machine.home)) == ["current", "state.json", "steps.json", "upgrade.lock", "versions"]


@pytest.mark.timeout(300)
@pytest.mark.parametrize("asked", [[], ["--back"]], ids=["an install", "a step back"])
def test_a_run_that_only_finishes_a_killed_one_writes_no_record(machine, capsys, asked):  # noqa: F811
    """What it does is the end of another run, which has no record of it: then a page shows no steps."""
    moved_on(machine, capsys, "0.10.5", OLD)
    if not asked:
        _set_pin(machine.world, NEW)
    machine.release(NEW)
    ended_at(machine, "switched", *asked)
    before = (machine.home / "steps.json").read_bytes()

    code, out = machine.upgrade(capsys, *asked)

    assert code == 0 and out[0].startswith("↷ upgrade: finished an earlier run"), out
    assert (machine.home / "steps.json").read_bytes() == before and done(json.loads(before)) == (BACK[:1] if asked else INSTALL[:4])


@pytest.mark.timeout(300)
def test_the_steps_with_which_a_run_finishes_a_killed_one_are_none_of_its_own(machine, capsys):  # noqa: F811
    """It puts the launcher and the page in place for that one, and then
    installs a newer version."""
    moved_on(machine, capsys, "0.10.5", OLD)
    machine.release(NEW)
    ended_at(machine, "switched", "--to", NEW)
    machine.release(ABOVE)
    seen: dict[str, dict | None] = {}

    code, out = machine.upgrade(capsys, "--to", ABOVE, step=lambda name: seen.__setitem__(name, record(machine)))

    assert code == 0 and out[0] == f"↷ upgrade: finished an earlier run, which had installed {NEW}", out
    assert (seen["begun"]["from"], seen["begun"]["to"], done(seen["begun"])) == (NEW, ABOVE, INSTALL[:1])
    assert done(record(machine)) == INSTALL and all(one["seconds"] >= 0 for one in record(machine)["done"])


KILLED_AS_IT_WRITES = """
import os, sys
from pathlib import Path
from erudition.installsteps import Steps
from erudition.versions import State, Versions
os.replace = lambda *names: os._exit(9)
steps, begun = Steps(lambda name: None), State("installing", "0.11.0", "0.11.1")
steps.begin(Versions(Path(sys.argv[1])), begun)
steps.tells(begun)
"""


def test_what_a_run_leaves_that_is_killed_as_it_writes_is_deleted_by_the_next(tmp_path):
    there = Versions(tmp_path)
    there.folders.mkdir()
    done = subprocess.run([sys.executable, "-c", KILLED_AS_IT_WRITES, str(tmp_path)], timeout=60, capture_output=True, text=True, encoding="utf-8")
    assert (done.returncode, done.stderr) == (9, "") and len(list(tmp_path.glob(".steps.json-*.new"))) == 1

    there.sweep(None)

    assert os.listdir(tmp_path) == ["versions"]


# --- it can't be written -----------------------------------------------------


@contextlib.contextmanager
def writes_raise(monkeypatch, error: Exception) -> Iterator[None]:
    """Stands in for a disk that is full once the file is there and empty."""
    def full(path, *args, **kwargs):
        open(path, *args, **kwargs).close()
        raise error

    with monkeypatch.context() as patched:
        patched.setattr(installsteps, "open", full, raising=False)
        yield


def a_folder(path: Path) -> None:
    path.unlink(missing_ok=True)
    (path / "mine").mkdir(parents=True)


def read_only(path: Path) -> None:
    path.write_text("mine", encoding="utf-8")
    path.chmod(0o444)


def a_link(path: Path) -> None:
    (path.parent / "elsewhere").write_text("mine", encoding="utf-8")
    path.unlink(missing_ok=True)
    path.symlink_to(path.parent / "elsewhere")


IN_THE_WAY: dict[str, tuple[Callable[[Path], object], Exception | None]] = {
    "the disk is full": (lambda path: None, OSError(28, "No space left on device")),
    "whatever else goes wrong": (lambda path: None, RuntimeError("nobody thought of this")),
    "a folder": (a_folder, None),
    "read-only": (read_only, None),
    "a link": (a_link, None),
}


@pytest.mark.timeout(300)
@pytest.mark.parametrize("asked", [[], ["--to", FAILING]], ids=["an install", "one that fails"])
@pytest.mark.parametrize("case", [pytest.param(name, marks=posix_only) if name == "a link" else name for name in IN_THE_WAY])
def test_a_record_that_cannot_be_written_changes_nothing_of_the_install(machine, capsys, monkeypatch, case, asked):  # noqa: F811
    an_install(machine)
    machine.release(FAILING, breaks="server")
    put_there, error = IN_THE_WAY[case]
    put_there(machine.home / "steps.json")
    before = set(os.listdir(machine.home))

    with writes_raise(monkeypatch, error) if error else contextlib.nullcontext():
        code, out = machine.upgrade(capsys, *asked)

    if asked:
        assert (code, out) == (1, [f"↷ upgrade: installing {FAILING} beside {OLD}",
                                   f"❌ upgrade: {FAILING} wasn't installed: its MCP server doesn't answer (ImportError: no server here); {OLD} is still in use"])
        assert (machine.names(), machine.current(), machine.told()["check"]) == ([OLD], f"{OLD}\n".encode(), "server")
    else:
        assert (code, out) == (0, [f"↷ upgrade: installing {NEW} beside {OLD}",
                                   f"✅ upgrade: {NEW} installed; a session that is open keeps {OLD} until it ends", nothing_left(NEW)])
        assert (machine.names(), machine.current()) == ([OLD, NEW], f"{NEW}\n".encode())
        assert machine.told() == {"result": "installed", "from": OLD, "to": NEW, "check": None, "previous": OLD, "held": None}
    steps = {"steps.json"} & set(os.listdir(machine.home))
    assert set(os.listdir(machine.home)) == before | {"state.json", "upgrade.lock"} | steps and bool(steps) == (error is None)
    if case == "a folder":
        assert os.listdir(machine.home / "steps.json") == ["mine"]
    if case == "read-only":
        (machine.home / "steps.json").chmod(0o644)
    if case == "a link":
        assert (machine.home / "elsewhere").read_text(encoding="utf-8") == "mine" and not (machine.home / "steps.json").is_symlink()


@contextlib.contextmanager
def held_for_good(path: Path, monkeypatch) -> Iterator[list[str]]:
    """Another program has the file open for the whole run. Gives the tries to
    replace it. Elsewhere than on Windows nothing refuses them, so there the
    refusal is a stand-in."""
    tries, replace = [], os.replace

    def counted(source, target):
        if Path(target) == path:
            tries.append(Path(source).name)
            if sys.platform != "win32":
                raise PermissionError(13, "Permission denied")
        replace(source, target)

    with monkeypatch.context() as patched, really_held(path) if sys.platform == "win32" else contextlib.nullcontext():
        patched.setattr(os, "replace", counted)
        yield tries


@pytest.mark.timeout(300)
def test_a_record_that_another_program_holds_is_tried_once_at_each_write(machine, capsys, monkeypatch):  # noqa: F811
    moved_on(machine, capsys, "0.10.5", OLD)
    machine.release(NEW)
    _set_pin(machine.world, NEW)
    before = (machine.home / "steps.json").read_bytes()

    with held_for_good(machine.home / "steps.json", monkeypatch) as tries:
        code, out = machine.upgrade(capsys)

    assert (code, out) == (0, [f"↷ upgrade: installing {NEW} beside {OLD}", f"✅ upgrade: {NEW} installed; a session that is open keeps {OLD} until it ends",
                               nothing_left(NEW)])
    assert len(tries) == len(set(tries)) == 2 + len(RUNS["an install"][1]), "both states, and each step since the first of them"
    assert (machine.home / "steps.json").read_bytes() == before and machine.says() == f"erudition {NEW}"
    assert sorted(os.listdir(machine.home)) == ["current", "state.json", "steps.json", "upgrade.lock", "versions"]


def test_a_write_waits_neither_for_a_program_that_holds_the_file_nor_for_the_disk(tmp_path, monkeypatch):
    """As on Windows, where `state.json` is tried for 2 seconds and is on the disk before it has its name."""
    run, begun, tries = Played(tmp_path, monkeypatch), State("installing", OLD, NEW), []

    def refused(source, target):
        tries.append(Path(target).name)
        raise PermissionError(13, "in use")

    monkeypatch.setattr(versions, "WINDOWS", True)
    monkeypatch.setattr(versions, "HELD_SECONDS", 0.05)
    monkeypatch.setattr(time, "sleep", lambda seconds: tries.append("waits"))
    monkeypatch.setattr(os, "fsync", lambda fd: tries.append("waits for the disk"))
    run.steps.begin(run.versions, begun)
    with monkeypatch.context() as held:
        held.setattr(os, "replace", refused)
        run.steps.tells(begun)
    assert tries == ["steps.json"] and os.listdir(tmp_path) == []
    run.at(2, "fetched")
    assert tries == ["steps.json"] and run.record()["states"] == [begun.at]


def test_a_state_that_a_held_file_couldnt_name_is_named_at_the_next_step(tmp_path, monkeypatch):
    """That step is nothing new to say by itself. Until the record names the
    state's `at` it counts as another run's, and a page shows no steps."""
    run, begun = Played(tmp_path, monkeypatch), State("installing", OLD, NEW, at="2026-03-10T09:00:00+01:00")
    ended = replace(begun, result="installed", at="2026-03-10T09:00:07+01:00")

    def refused(source, target):
        raise PermissionError(13, "in use")

    run.at(0.5, "swept")
    run.steps.begin(run.versions, begun)
    run.tells(begun)
    run.at(6, "page started")
    with monkeypatch.context() as held:
        held.setattr(os, "replace", refused)
        run.steps.tells(ended)
    run.versions.tell(ended)
    assert run.record()["states"] == [begun.at]
    run.at(7, "told")
    assert run.record()["states"] == [begun.at, ended.at]


@pytest.mark.timeout(300)
def test_a_write_after_one_that_failed_says_what_that_one_would_have(machine, capsys, monkeypatch):  # noqa: F811
    an_install(machine)
    seen: dict[str, dict | None] = {}

    def step(name: str) -> None:
        seen[name] = record(machine)
        if name in ("locked", "checked"):
            monkeypatch.setattr(installsteps, "open", refused if name == "locked" else open, raising=False)

    def refused(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    assert machine.upgrade(capsys, step=step)[0] == 0
    assert seen["checked"] is None and done(seen["launcher"]) == INSTALL[:5]
    assert len(seen["launcher"]["states"]) == 1


# --- two runs at once --------------------------------------------------------


def as_the_last_lines_are_said(monkeypatch, do: Callable[[], object]) -> None:
    """The run has let go of the lock by then, and its last step is to come."""
    own = upgrade.left_to_do

    def and_then(*args):
        monkeypatch.setattr(upgrade, "left_to_do", own)
        do()
        return own(*args)

    monkeypatch.setattr(upgrade, "left_to_do", and_then)


@pytest.mark.timeout(300)
def test_a_run_that_says_its_last_lines_leaves_the_record_of_the_one_after_it(machine, capsys, monkeypatch):  # noqa: F811
    an_install(machine)
    machine.release(ABOVE)
    others: list[bytes] = []

    def another() -> None:
        assert machine.upgrade(capsys, "--to", ABOVE)[0] == 0
        others.append((machine.home / "steps.json").read_bytes())

    as_the_last_lines_are_said(monkeypatch, another)
    assert machine.upgrade(capsys)[0] == 0

    said = json.loads(others[0])
    assert (said["from"], said["to"], done(said)) == (NEW, ABOVE, INSTALL)
    assert (machine.home / "steps.json").read_bytes() == others[0] and machine.state()["at"] in said["states"]


@pytest.mark.timeout(300)
@pytest.mark.parametrize("to, seconds", [(NEW, 1), (ABOVE, 0)], ids=["back and forward again to the same version", "another version in the same second"])
def test_a_run_that_says_its_last_lines_knows_its_own_state_by_its_second_and_its_version(machine, capsys, monkeypatch, to, seconds):  # noqa: F811
    """What the run after it has written is its own, whichever of the two is the same."""
    an_install(machine)
    others: list[bytes] = []

    def another() -> None:
        at = datetime.fromisoformat(machine.state()["at"]) + timedelta(seconds=seconds)
        steps, begun = installsteps.Steps(lambda name: None), State("installing", OLD, to, at=at.isoformat())
        with machine.versions.locked():
            steps.begin(machine.versions, begun)
            steps.tells(begun)
            machine.versions.tell(replace(begun, result="installed"))
        others.append((machine.home / "steps.json").read_bytes())

    as_the_last_lines_are_said(monkeypatch, another)
    assert machine.upgrade(capsys)[0] == 0

    assert done(json.loads(others[0])) == [] and (machine.home / "steps.json").read_bytes() == others[0]


@pytest.mark.timeout(300)
def test_a_lock_that_cannot_be_opened_for_the_last_step_costs_that_step_alone(machine, capsys, monkeypatch):  # noqa: F811
    an_install(machine)
    lock = machine.home / "upgrade.lock"

    def in_the_way() -> None:
        lock.unlink()
        lock.mkdir()

    as_the_last_lines_are_said(monkeypatch, in_the_way)
    code, out = machine.upgrade(capsys)

    assert (code, out[-1]) == (0, nothing_left(NEW)) and lock.is_dir()
    assert done(record(machine)) == INSTALL[:6]


@pytest.mark.timeout(300)
def test_a_run_that_says_its_last_lines_waits_for_nobody_who_has_the_lock(machine, capsys, monkeypatch):  # noqa: F811
    """That one has written its record and not yet its state."""
    an_install(machine)
    others: list[bytes] = []

    with contextlib.ExitStack() as until_its_end:
        def another() -> None:
            until_its_end.enter_context(machine.versions.locked())
            steps, begun = installsteps.Steps(lambda name: None), State("installing", NEW, ABOVE)
            steps.begin(machine.versions, begun)
            steps.tells(begun)
            others.append((machine.home / "steps.json").read_bytes())

        as_the_last_lines_are_said(monkeypatch, another)
        monkeypatch.setattr(versions, "LOCK_SECONDS", math.inf)
        assert machine.upgrade(capsys)[0] == 0

    assert json.loads(others[0])["to"] == ABOVE and (machine.home / "steps.json").read_bytes() == others[0]


@pytest.mark.timeout(300)
def test_a_run_that_asked_pypi_while_another_installed_the_same_version_leaves_its_record(machine, capsys, monkeypatch):  # noqa: F811
    an_install(machine)
    judged, others = upgrade.judged, []

    def late(version: str):
        monkeypatch.setattr(upgrade, "judged", judged)
        assert machine.upgrade(capsys)[0] == 0
        others.append((machine.home / "steps.json").read_bytes())
        return judged(version)

    monkeypatch.setattr(upgrade, "judged", late)
    code, out = machine.upgrade(capsys)

    assert (code, out[-1]) == (0, f"✅ upgrade: {NEW} installed (pypi), matches the pin")
    assert done(json.loads(others[0])) == INSTALL and (machine.home / "steps.json").read_bytes() == others[0]


@pytest.mark.timeout(300)
def test_of_two_processes_at_once_the_record_is_the_one_that_the_state_tells_of(machine):  # noqa: F811
    """One of them waits for the lock while the other installs. It may then say that it was overtaken."""
    an_install(machine)
    machine.release(ABOVE)

    with ThreadPoolExecutor(2) as pool:
        codes = [code for code, _, _ in pool.map(lambda version: ran(machine, None, "--to", version, "--older"), (NEW, ABOVE))]

    said, state = record(machine), machine.state()
    assert 0 in codes and set(codes) <= {0, 1}
    assert state["at"] in said["states"] and (said["from"], said["to"]) == (state["from"], state["to"])
    assert said["plan"][:len(said["done"])] == done(said) and set(INSTALL) - set(done(said)) <= {"tidied"}


# --- read again, by any version (v25/02) ------------------------------------

SAID = {"states": ["2026-03-10T09:00:01+01:00", "2026-03-10T09:00:07+01:00"], "from": OLD, "to": NEW, "back": False, "at": "2026-03-10T09:00:00.250+01:00",
        "plan": ["published", "fetched", "checked"], "done": [{"key": "published", "seconds": 0.4}, {"key": "fetched", "seconds": 1}], "again": True}


def read(home: Path, said: object) -> installsteps.Record | None:
    (home / "steps.json").write_text(said if isinstance(said, str) else json.dumps(said), encoding="utf-8")
    return installsteps.read(home)


def test_a_record_is_read_as_it_was_written(tmp_path):
    said = read(tmp_path, SAID)
    assert said is not None
    assert (said.states, said.was, said.to, said.back, said.again) == (tuple(SAID["states"]), OLD, NEW, False, True)
    assert said.at == datetime.fromisoformat("2026-03-10T09:00:00.250+01:00")
    assert said.steps() == [{"key": "published", "done": True, "seconds": 0.4}, {"key": "fetched", "done": True, "seconds": 1},
                            {"key": "checked", "done": False, "seconds": None}]


def test_what_a_run_writes_can_be_read(tmp_path):
    steps, versions_here = installsteps.Steps(lambda name: None), Versions(tmp_path)
    begun = State("installing", OLD, NEW)
    steps.begin(versions_here, begun)
    steps.tells(begun)
    steps.step("swept")
    said = installsteps.read(tmp_path)
    assert said is not None and said.states == (begun.at,) and [one["key"] for one in said.steps()] == INSTALL
    assert [one["done"] for one in said.steps()] == [True, *[False] * 6]


def test_a_later_versions_steps_and_keys_are_left_out(tmp_path):
    more = {**SAID, "plan": ["published", "scanned for luck", "fetched", "checked", "fetched"], "words": {"any": ["thing"]},
            "done": [*SAID["done"], {"key": "scanned for luck", "seconds": "a moment"}, {"key": "checked", "seconds": 2, "by": "whom"}]}
    said = read(tmp_path, more)
    assert said is not None
    assert [(one["key"], one["done"], one["seconds"]) for one in said.steps()] == [("published", True, 0.4), ("fetched", True, 1), ("checked", True, 2)]


def without(name: str) -> dict:
    return {key: value for key, value in SAID.items() if key != name}


OF_ANOTHER_FORM: dict[str, object] = {
    "nothing": "", "cut off": json.dumps(SAID)[:90], "a list": [SAID], "too deep": "[" * 200_000, "a text": '"steps"',
    **{f"no {name}": without(name) for name in SAID},
    "states of one text": {**SAID, "states": SAID["states"][0]}, "a state that is a number": {**SAID, "states": [1]},
    "from a path": {**SAID, "from": "/somewhere"}, "to a word": {**SAID, "to": "<b>"}, "to nothing": {**SAID, "to": None},
    "back in words": {**SAID, "back": "no"}, "again by number": {**SAID, "again": 1},
    "a day for a moment": {**SAID, "at": "yesterday"}, "a moment without a zone": {**SAID, "at": "2026-03-10T09:00:00"},
    "a plan of numbers": {**SAID, "plan": [1, 2]}, "a plan in one text": {**SAID, "plan": "published"},
    "done by name": {**SAID, "done": ["published"]}, "done without seconds": {**SAID, "done": [{"key": "published"}]},
    **{f"{seconds} seconds": {**SAID, "done": [{"key": "published", "seconds": seconds}]} for seconds in ("0.4", True, None, -1, math.nan, math.inf)},
    "more seconds than a number holds": json.dumps(SAID).replace("0.4", "1" + "0" * 400),
}


@pytest.mark.parametrize("case", OF_ANOTHER_FORM)
def test_a_record_with_a_value_of_another_form_counts_as_none(tmp_path, case):
    assert read(tmp_path, SAID) is not None
    assert read(tmp_path, OF_ANOTHER_FORM[case]) is None


def test_no_record_and_a_folder_in_its_place_count_as_none(tmp_path):
    assert installsteps.read(tmp_path) is None
    (tmp_path / "steps.json").mkdir()
    assert installsteps.read(tmp_path) is None
