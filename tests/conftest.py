"""Shared pytest fixtures for Erudition's test suite.

erudition/server.py resolves its config at *import* time (VAULT_PATH,
_config, and every @mcp.tool() are all module-level), which is what makes it
simple as an MCP entry point — but it means a test needs a fresh reload of
the module, with the right env vars set first, to get a server bound to a
throwaway vault instead of whatever's on the real machine.
"""

from __future__ import annotations

import contextlib
import ctypes
import importlib
import io
import math
import os
import shutil
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from hypothesis import settings

import own_end
import own_temp
import pace
from erudition import dailynote, hooks, launch, lint, tailscale
from erudition.access import write_lock
from erudition.manifest import load_manifest
from within import Within

# The model test (test_model_concurrency.py): `ci` by default, `deep` for a
# long local run (HYPOTHESIS_PROFILE=deep).
settings.register_profile("ci", max_examples=50, deadline=None)
settings.register_profile("deep", max_examples=500, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))


def far_from_midnight(now: float) -> str:
    """The time zone for a run that begins at `now`, as `TZ` spells it: UTC, or eight hours east of it, where it is morning,
    when the day in UTC ends within four hours. Only these two: tests with a fixed time in UTC fail in some others. The
    name has three letters, since Windows reads no other."""
    return "UTC0" if now % 86400 < 20 * 3600 else "EST-08"


def take_zone(zone: str) -> None:
    """The zone of this process from now on, and of what it starts. Python has no `tzset` on Windows, but the library there
    that tells it the time has one."""
    os.environ["TZ"] = zone
    if sys.platform == "win32":
        ctypes.CDLL("ucrtbase")._tzset()
    else:
        time.tzset()


# Tests read the day when they are loaded, and what Erudition writes later has the day of then: a run that crossed midnight
# failed (CI, 2026-12-26 and 28). The workers take over the zone that the first process chose.
if "PYTEST_XDIST_WORKER" not in os.environ:
    take_zone(far_from_midnight(time.time()))


def pytest_addoption(parser):
    """What `test_moments.py` plays of Erudition's own operations; without one of these it holds the tool alone to its rules."""
    group = parser.getgroup("moments", "interrupted operations (tests/moments.py)")
    if group.options:
        return  # A run that gets this file as a plugin and has tests from here loads it twice (`runs` in test_suite_runs.py).
    group.addoption("--moments", metavar="WHICH", help="all; third-<n>: each kill, and of the other ways every third moment from the n-th on; ends: the first, the middle and the last of each way")
    group.addoption("--moment", metavar="NAME", help='one moment and nothing else, as a red play names it: "discard a draft/killed/7". What is known is red too')
    group.addoption("--moments-log", metavar="FILE", help="each play as a line of JSON at the end of this file, with its time and what it found")
    group.addoption("--write-seen", action="store_true", help="write tests/operations/<area>.seen by what the operations write when nobody interrupts")


@pytest.fixture
def in_zone() -> Iterator[Callable[[str], None]]:
    """Sets a zone for one test, which plays a day that isn't UTC's: most runs are in UTC, where the two are the same.
    Such a test leaves `TZ` alone: `monkeypatch` is undone after this and would put the test's zone back."""
    of_the_run = os.environ["TZ"]
    yield take_zone
    take_zone(of_the_run)


@pytest.fixture
def within(record_property) -> Within:
    return Within(record_property)


def pytest_configure():
    own_end.watch()


@pytest.hookimpl(hookwrapper=True)
def pytest_collection_modifyitems(config, items):
    """In a CI shard (`--splits`), the slowest tests come first, so xdist starts them at once and a
    long test can't start last and keep the shard open after the other workers finish. Runs after
    pytest-split has picked the shard; durations come from the same `.test_durations` it reads.
    With `--moment` nothing else runs."""
    if config.getoption("--moment"):
        items[:] = [item for item in items if item.name.startswith("test_every_moment")]
    yield
    if not getattr(config.option, "splits", None):
        return
    import json

    with open(config.option.durations_path, encoding="utf-8") as file:
        durations = json.load(file)
    items.sort(key=lambda item: -durations.get(item.nodeid, 0.0))


_ENV_VARS = (
    "ERUDITION_VAULT_PATH",
    "ERUDITION_CONFIG",
    "ERUDITION_AUTO_COMMIT",
    "ERUDITION_MEMORY_FOLDER",
    "ERUDITION_LOCAL_MEMORY_DIR",
    "ERUDITION_MEMORY_MIRROR",
    "ERUDITION_SESSION_START_NOTE",
    "ERUDITION_HOST",
    "ERUDITION_SCOPE",
    "CLAUDE_CONFIG_DIR",
)


@pytest.fixture(autouse=True, scope="session")
def _the_guards_time_is_its_own():
    """git-guard counts the processor time of its process, which has just
    started where it is a hook. Here thousands of tests ran in it before:
    with Python's look for unused objects a harmless command took more than
    the 0.6 s there are (CI, 2026-12-25)."""
    from erudition import hook_guard

    real = hook_guard._in_time

    def in_time(*args, **kwargs):
        with pace.no_tidying():
            return real(*args, **kwargs)

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(hook_guard, "_in_time", in_time)
        yield


@pytest.fixture(autouse=True)
def _the_guards_turn_ends_with_the_test():
    """The hook's process ends with its answer, so the guard leaves the interpreter as it set it."""
    pythons_own = sys.getswitchinterval()
    yield
    sys.setswitchinterval(pythons_own)


@pytest.fixture(autouse=True, scope="session")
def _this_runs_temp(tmp_path_factory):
    os.environ[own_temp.BASE] = str(tmp_path_factory.getbasetemp())


@pytest.fixture(autouse=True, scope="session")
def _ctrl_c_reaches_what_a_test_starts():
    """A shell that puts the suite in the background (`&`) has it ignore
    Ctrl-C. Every program a test starts would take that over, and so would
    the test's own process: the tests that press it waited in vain."""
    before = signal.getsignal(signal.SIGINT)
    if before is signal.SIG_IGN:
        signal.signal(signal.SIGINT, signal.default_int_handler)
    yield
    signal.signal(signal.SIGINT, before)


FAILED = pytest.StashKey[bool]()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    item.stash[FAILED] = item.stash.get(FAILED, False) or report.failed


def deleted(folder: Path) -> None:
    """Deletes a folder of this run, as far as that is possible: what a
    process still holds stays, and goes with the run's own folder. It goes
    through no link, which can lead out, or in a circle that has no end."""
    # platform: Windows deletes no read-only file, as git's objects are, and pytest leaves those; elsewhere it is the folder that has to be writable.
    def is_our_own(path: str) -> bool:
        if os.path.islink(path) or lint.is_junction(path):
            return False
        with contextlib.suppress(OSError):
            os.chmod(path, 0o700)
        return True

    is_our_own(str(folder))
    for place, folders, files in os.walk(folder):
        folders[:] = [name for name in folders if is_our_own(os.path.join(place, name))]
        for name in files:
            is_our_own(os.path.join(place, name))
    shutil.rmtree(folder, ignore_errors=True)


OVER: list[tuple[float, Path]] = []
"""The folders of the tests that passed, each with the time it is emptied."""
STILL_AT_WORK = 60.0


def _empty_those_over(now: float) -> None:
    """Their names stay taken until the run ends: the next test would get the
    same paths, and Erudition knows what it has read by its path."""
    while OVER and OVER[0][0] <= now:
        _, folder = OVER.pop(0)
        deleted(folder)
        folder.mkdir(exist_ok=True)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    """What tests share is in the run's folder until its end, and pytest
    keeps the folders of the last three runs: only a failed one is looked at.
    A worker's folder is in that of the run which started it."""
    made = session.config._tmp_path_factory
    if made._basetemp is None:
        return
    if exitstatus == 0 and made._given_basetemp is None:
        deleted(made._basetemp)
        return
    _empty_those_over(math.inf)
    for folder in made._basetemp.iterdir():
        with contextlib.suppress(OSError):
            folder.rmdir()


@pytest.fixture(autouse=True)
def _no_real_home(request, tmp_path_factory, monkeypatch):
    """Every test starts with HOME in a temp folder: an approved lock names
    config folders like `~/.claude-work/.claude`, and `denyrules.regenerate`
    rewrites the settings.json in each one that exists, and an upgrade writes
    into the folder of this machine's versions, which Windows names by
    LOCALAPPDATA. A test that needs its own home sets HOME again.

    What is in its folders is deleted unless it failed, `STILL_AT_WORK` seconds
    later: a server that it started can still ask one of its programs, and
    takes no answer for a failed one. pytest's own `tmp_path_retention_policy`
    does it at once, before what the test changed is undone (what deletes can
    be among that), and gives the path away again."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.delenv("ERUDITION_HOME", raising=False)
    yield
    monkeypatch.undo()
    if not request.node.stash.get(FAILED, False):
        given = request.node.funcargs or {}  # platform: pytest has let go of them where Ctrl-C ends a run
        folders = (home, *(given.get(name) for name in ("tmp_path", "short_path")))
        OVER.extend((time.monotonic() + STILL_AT_WORK, folder) for folder in folders if folder)
    _empty_those_over(time.monotonic())


@pytest.fixture
def short_path(tmp_path_factory):
    """As `tmp_path`, but its name doesn't hold the test's: for paths that
    hold it more than once, or that a program on Windows has to open."""
    return tmp_path_factory.mktemp("t")


THREAD_VARS = ("T3CODE_THREAD_ID", "CLAUDE_CODE_EXECPATH", "CLAUDE_EFFORT")


@pytest.fixture(autouse=True)
def _no_real_thread(monkeypatch):
    """The suite may run inside a T3 Code thread, where a hook under test
    would start the page's server and bind that thread."""
    for name in THREAD_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _no_options_of_this_run(monkeypatch):
    """A test may start a pytest of its own. CI's Windows jobs name this run's
    temp folder here, which that one refuses, or empties."""
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)


@pytest.fixture(autouse=True)
def _no_real_tailscale(monkeypatch):
    """A page's server under test may be told to open its door, and the machine
    may have the real one. `ui_world.Tailnet` stands in where a test needs it;
    the servers in processes of their own begin with the same line."""
    monkeypatch.setattr(tailscale, "installed", lambda: None)


class Behind(list):
    """The programs that the starts under test would have begun, each by its
    vault and its account."""

    def play(self) -> int:
        """Run each to its end as the hook command does, in the vault's folder,
        but in this process; how many there were."""
        begun = self[:]
        self.clear()
        for vault, account in begun:
            with pytest.MonkeyPatch.context() as there, contextlib.redirect_stdout(io.StringIO()):
                there.setenv("ERUDITION_VAULT_PATH", str(vault))
                there.chdir(vault)
                assert hooks.run_hook_cli(["hook", "catch-up", *(["--scope", account] if account else [])], stdin_text="") == 0
        return len(begun)


@pytest.fixture(autouse=True)
def behind_the_start(monkeypatch) -> Behind:
    """No start under test leaves a program behind that outlives the test and
    still asks its remote: what it would have begun is kept here."""
    begun = Behind()
    monkeypatch.setattr(launch, "launch_catch_up", lambda vault, account: begun.append((Path(vault), account)))
    return begun


GIT_BACKGROUND_OFF = (("maintenance.auto", "false"), ("gc.auto", "0"))


def with_git_background_off(environ):
    """`environ` plus GIT_CONFIG_* entries that turn git's background
    maintenance off, appended after any entries already there."""
    out = dict(environ)
    count = int(out.get("GIT_CONFIG_COUNT") or 0)
    for key, value in GIT_BACKGROUND_OFF:
        out[f"GIT_CONFIG_KEY_{count}"] = key
        out[f"GIT_CONFIG_VALUE_{count}"] = value
        count += 1
    out["GIT_CONFIG_COUNT"] = str(count)
    return out


@pytest.fixture(autouse=True)
def _git_background_maintenance_off(monkeypatch):
    """git detaches `maintenance`/`gc` after commits and writes into
    `.git/objects`, which races removing a throwaway repo (macOS CI). Every
    git process a test starts inherits these settings. A test that sets
    GIT_CONFIG_COUNT itself must build its environment with
    `with_git_background_off`, or its count replaces ours."""
    env = with_git_background_off(os.environ)
    for name, value in env.items():
        if name.startswith("GIT_CONFIG_") and os.environ.get(name) != value:
            monkeypatch.setenv(name, value)


class Holds(dict[str, float]):
    """The names of the files that another program holds, and how many more
    times each can't be read."""

    def add(self, name: str, reads: float = float("inf")) -> None:
        self[name] = reads


class Waits(threading.local):
    """The clock by which `dailynote` waits for a held file: only waiting moves
    it, and a look a hair, so a busy machine takes no try away. Each thread
    has its own."""

    now = 0.0

    def monotonic(self) -> float:
        self.now += 1e-6
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def held(monkeypatch) -> Holds:
    """Whoever waits for a file has waited its whole time after a few tries."""
    names = Holds()

    def reader(reads: Callable) -> Callable:
        def read(path: Path, *given, **more):
            if names.get(path.name, 0) > 0:
                names[path.name] -= 1
                raise PermissionError(13, "It is being used by another process", str(path))
            return reads(path, *given, **more)
        return read

    monkeypatch.setattr(Path, "read_bytes", reader(Path.read_bytes))
    monkeypatch.setattr(Path, "read_text", reader(Path.read_text))
    monkeypatch.setattr(dailynote, "_REPLACE_RETRY_SECONDS", 0.02)
    monkeypatch.setattr(dailynote, "time", Waits())
    return names


@pytest.fixture
def vault_path(tmp_path):
    """An empty temp directory standing in for a vault. Never Eru."""
    return tmp_path


@pytest.fixture
def reload_server(vault_path, monkeypatch):
    """Factory fixture: reload_server(**extra_env) reloads erudition.server
    bound to vault_path, plus any extra env vars given (e.g.
    ERUDITION_AUTO_COMMIT="true"). Every Erudition env var is cleared first
    so a test never accidentally inherits config from the real environment.
    """

    def _reload(**extra_env):
        for name in _ENV_VARS:
            monkeypatch.delenv(name, raising=False)
        # Keep a real ~/.config/erudition/erudition.toml out of every test.
        home = vault_path.parent / f"{vault_path.name}-home"
        home.mkdir(exist_ok=True)
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setenv("USERPROFILE", str(home))
        monkeypatch.setenv("ERUDITION_VAULT_PATH", str(vault_path))
        for key, value in extra_env.items():
            monkeypatch.setenv(key, value)

        import erudition.server as server_module

        importlib.reload(server_module)
        return server_module

    return _reload


@pytest.fixture
def server(reload_server):
    """A fresh erudition.server module, reloaded and bound to vault_path,
    with default config (no auto-commit, default taxonomy/memory folder).
    """
    return reload_server()


def approve(vault):
    """Approve the vault's live access table into System/access.lock, as
    `erudition access approve` does after a v6 upgrade. Call it with the
    personal account (no CLAUDE_CONFIG_DIR set)."""
    return write_lock(vault, load_manifest(vault).access)
