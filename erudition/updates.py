"""What the page says of a newer Erudition on this machine, and the click that
installs it. `erudition upgrade` does the work (erudition/upgrade.py); this
starts it and says what came of it.

`row` gives one line and at most one button, from the vault's pin, the version
in use here (erudition/versions.py) and how the last upgrade ended. What it
says names no path and no account, but for the reason of a run that refused,
which only the personal account gets.

`begin` starts the command in a process that outlives the server, since the
command stops the server and starts the new version's. It writes down which
process that is (`upgrade-run.json`), so that any server of the vault can tell
that it runs, and has its output in `upgrade.log`: a run that refuses leaves
`state.json` as it was, and the log alone says why.

`DailyLook` asks PyPI for the newest version once a day while a page is open,
and keeps the answer in `latest.json`. A request says what package it is about
and nothing of who asks.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import functools
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import erudition
from erudition import access, dailynote, doctor, launch, logline, pins, threadpage, versions
from erudition.changes import Sources
from erudition.dailynote import WORKDIR, json_to_change, read_json
from erudition.pins import is_version, older

LATEST = "latest.json"
RUN = "upgrade-run.json"
RUN_LOG = "upgrade.log"
WAIT = ("ready", "failed")
"""The states of `row` that wait on a person too, on Home."""
RUNS_AT_MOST = dt.timedelta(hours=1)
"""A run that is still there after that has got stuck."""
GOING_BACK_SAID_FOR = dt.timedelta(days=1)
FROM_SOURCE = "Runs from source; update it there."
NOT_UVS = "Not installed with uv; update it where it was installed."
LOOKED_EVERY = dt.timedelta(days=1)
TRIED_AGAIN_AFTER = dt.timedelta(hours=1)
SETTING = "new_versions"
_REFUSED = "❌ upgrade: "
_CUT_SHORT = "the run was cut short"


class NotOffered(Exception):
    """No button of the page is for this version."""


class PersonalOnly(Exception):
    """A work login asked for what is the personal account's alone."""


@dataclass(frozen=True)
class Install:
    """What this Erudition runs from: `home`, the folder of this machine's
    versions, or `why_not` it can be updated from the page."""

    home: Path | None
    why_not: str = ""


def this_install() -> Install:
    return _install_in(Path(sys.prefix), versions.home_folder())


@functools.lru_cache(maxsize=4)
def _install_in(prefix: Path, home: Path) -> Install:
    """It is as it was at the start for as long as the program runs. An
    install of uv's moves into `home` with its first upgrade."""
    from erudition import upgrade

    if (own := versions.home_of(prefix)) is not None:
        return Install(own)
    try:
        source = upgrade._source(prefix)
    except upgrade.Refusal:
        return Install(None, NOT_UVS)
    if source == "pypi":
        return Install(Path(os.path.realpath(home)))
    infos = upgrade.dist_infos(prefix)
    from_source = source is not None or not infos or any((info / "direct_url.json").is_file() for info in infos)
    return Install(None, FROM_SOURCE if from_source else NOT_UVS)


@dataclass(frozen=True)
class Run:
    """An upgrade that a click began: its process and when the system says
    that one `began`, the version it is for, and what `state.json` held
    `before` it."""

    pid: int
    began: str | None
    to: str
    at: dt.datetime
    before: str | None

    @classmethod
    def read(cls, vault: Path) -> Run | None:
        said = read_json(vault / WORKDIR / RUN)
        try:
            run = cls(said["pid"], said["began"], said["to"], dt.datetime.fromisoformat(said["at"]), said["before"])
        except (KeyError, TypeError, ValueError):
            return None
        return run if type(run.pid) is int and 0 < run.pid < 2**31 and is_version(run.to) and run.at.tzinfo else None

    def write(self, vault: Path) -> None:
        said = {"pid": self.pid, "began": self.began, "to": self.to, "at": self.at.isoformat(), "before": self.before}
        dailynote.write_atomic(vault, vault / WORKDIR / RUN, json.dumps(said) + "\n")

    @property
    def last(self) -> dt.datetime:
        """From then on it counts as stuck, whatever its process does."""
        return self.at + RUNS_AT_MOST

    def goes_on(self) -> bool:
        """The system gives the number of a process that ended to another one,
        which began later."""
        return logline._pid_alive(self.pid) and (self.began is None or process_began(self.pid) in (self.began, None))

    def told_nothing(self, state: versions.State | None) -> bool:
        """Whether `state.json` says nothing of how it ended. That a run
        before it was cut short is written by the next one, whatever that
        comes to."""
        if state is None or state.text() == self.before:
            return True
        return state.result == "failed" and state.check is None


@dataclass(frozen=True)
class Looked:
    """What is known of PyPI: the newest `version` when it was looked `at`
    last, when that was `tried` last, and whether that `failed`."""

    version: str | None = None
    at: dt.datetime | None = None
    tried: dt.datetime | None = None
    failed: bool = False

    @classmethod
    def read(cls, vault: Path, sources: Sources) -> Looked:
        path = vault / WORKDIR / LATEST
        sources.file(path)
        return cls._of(read_json(path))

    @classmethod
    def to_change(cls, vault: Path) -> Looked:
        """For whoever asks PyPI by it. Raises `Held` when it can't be read."""
        return cls._of(json_to_change(vault / WORKDIR / LATEST))

    @classmethod
    def _of(cls, said: dict[str, Any]) -> Looked:
        version = said.get("version")
        return cls(version if isinstance(version, str) and is_version(version) else None, _moment(said.get("looked_at")),
                   _moment(said.get("tried_at")), said.get("failed") is True)

    def write(self, vault: Path) -> None:
        said = {"version": self.version, "looked_at": self.at and self.at.isoformat(), "tried_at": self.tried and self.tried.isoformat(),
                "failed": self.failed}
        dailynote.write_atomic(vault, vault / WORKDIR / LATEST, json.dumps(said) + "\n")

    def is_due(self, now: dt.datetime) -> bool:
        """A time ahead is from before the clock was set back."""
        return not any(at and dt.timedelta(0) <= now - at < again for at, again in ((self.at, LOOKED_EVERY), (self.tried, TRIED_AGAIN_AFTER)))


def _moment(said: object) -> dt.datetime | None:
    try:
        moment = dt.datetime.fromisoformat(said) if isinstance(said, str) else None
    except ValueError:
        return None
    return moment if moment and moment.tzinfo else None


def looks_are_off(vault: Path, sources: Sources, read: Callable[[Path], dict[str, Any]] = read_json) -> bool:
    """Whether an account has the look switched off, which is one for all of
    them. An account that left the lock has no say, as far as the lock can be
    read."""
    path = vault / WORKDIR / threadpage.SETTINGS
    sources.file(path)
    lock = sources.lock or access.load_lock(vault)
    gone = (lambda name: name != access.PERSONAL and name not in lock.accounts) if isinstance(lock, access.AccessTable) else lambda name: False
    kept = read(path)
    return any(threadpage.settings_in(kept, name)[SETTING] == "off" for name in kept if not gone(name))


class DailyLook:
    """Looks for the newest version once a day, beside the server. Whoever
    asks first writes down that it does: another server of the vault, or this
    one after a crash, then waits an hour before it tries."""

    def __init__(self, vault: Path, every: float):
        self.vault, self.every = vault, every
        self.lock, self.wanted_at = threading.Lock(), float("-inf")

    def wanted(self) -> None:
        """A page is open, which says so every second."""
        with self.lock:
            if time.monotonic() - self.wanted_at < self.every:
                return
            self.wanted_at = time.monotonic()
        if this_install().home is not None and Looked.read(self.vault, Sources()).is_due(_now()) and not looks_are_off(self.vault, Sources()):
            threading.Thread(target=self._look, name="newest version", daemon=True).start()

    def _look(self) -> None:
        with contextlib.suppress(OSError):
            with logline.file_lock(self.vault / WORKDIR / f"{LATEST}.lock"):
                known = Looked.to_change(self.vault)
                if not known.is_due(_now()) or looks_are_off(self.vault, Sources(), json_to_change):
                    return
                before = dataclasses.replace(known, tried=_now())
                before.write(self.vault)
            newest = _newest()
            found = Looked(newest, _now(), before.tried) if newest else dataclasses.replace(before, failed=True)
            found.write(self.vault)


def _newest() -> str | None:
    """The newest version that PyPI has, None when it doesn't tell."""
    try:
        info = (pins.ask(f"/pypi/{pins.PACKAGE}/json") or {})["info"]
        return info["version"] if info["name"] == pins.PACKAGE and is_version(info["version"]) else None
    except Exception:  # noqa: BLE001
        return None


def _now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def at_work(vault: Path) -> bool:
    """Whether an install goes on here now: one that a click in this vault's
    page began, or any other that holds the lock of the versions."""
    if (home := this_install().home) is None:
        return False
    run = Run.read(vault)
    return (run is not None and _now() < run.last and run.goes_on()) or versions.Versions(home).is_busy()


class Failure(NamedTuple):
    """The last run didn't come to the version `to`."""

    to: str
    why: str
    at: dt.datetime


class Here:
    """This machine's versions as they are now, for one viewer. Each file that
    tells it is named on `sources`."""

    def __init__(self, vault: Path, home: Path, pin: str | None, personal: bool, sources: Sources):
        self.vault, self.pin, self.personal, self.sources = vault, pin, personal, sources
        self.versions = versions.Versions(home)
        for path in (home / "current", home / "state.json", vault / WORKDIR / RUN):
            sources.file(path)
        self.state, self.run = self.versions.state(), Run.read(vault)
        self.installed = doctor.in_use(home)
        self.installing = self._installing()
        self.before = sources.value("version before", self._version_before)
        self.looked = Looked() if looks_are_off(vault, sources) else Looked.read(vault, sources)

    def _installing(self) -> str | None:
        """The version that is being installed now: by a click, or by the
        command in a terminal, which holds the lock."""
        if self.run is not None:
            self.sources.changes_at(self.run.last)
            if self.sources.now < self.run.last and self.sources.value(("upgrade runs", self.run.pid), self.run.goes_on):
                return self.run.to
        begun = self.state is not None and self.state.result == "installing"
        if self.state and begun and self.sources.value("an upgrade has the lock", self.versions.is_busy):
            return self.state.to
        return None

    def _version_before(self) -> str | None:
        """The older version that `erudition upgrade --back` takes. It ends a
        run first that was cut short after it had switched."""
        switched = self.state is not None and self.state.result == "installing" and self.state.to == self.installed
        before = (self.state.was if switched else self.state.previous) if self.state else None
        if before is None or not older(before, self.installed) or versions.is_link(self.versions.folder(before)):
            return None
        return before if self.versions.is_whole(before) else None

    @property
    def wanted(self) -> str | None:
        """The pin, when it is above what is in use."""
        return self.pin if self.pin is not None and older(self.installed, self.pin) else None

    def failure(self) -> Failure | None:
        if self.run is not None and self.run.told_nothing(self.state):
            return Failure(self.run.to, self._last_word(), self.run.at)
        if self.state is None or self.state.result not in ("failed", "installing"):
            return None
        why = self._with_its_reason(self.state.to, versions.WORDS[self.state.check]) if self.state.check else _CUT_SHORT
        return Failure(self.state.to, why, dt.datetime.fromisoformat(self.state.at).astimezone())

    def _refused(self) -> str | None:
        """The last thing that the click's run refused with."""
        log = self.vault / WORKDIR / RUN_LOG
        self.sources.file(log)
        with contextlib.suppress(OSError):
            for line in reversed(log.read_text(encoding="utf-8", errors="replace").splitlines()):
                if line.startswith(_REFUSED):
                    return line.removeprefix(_REFUSED)
        return None

    def _last_word(self) -> str:
        """Why the run refused. The words can hold a path of the personal
        account's, so another is told only that it did."""
        if (refused := self._refused()) is None:
            return _CUT_SHORT
        return refused.rstrip(". ") if self.personal else "it couldn't begin"

    def _with_its_reason(self, to: str, words: str) -> str:
        """The `words` of the check that failed and, for the personal account,
        what the command said beside them: a check fails without an answer
        too. The log has it when a click began the run."""
        said = re.match(rf"{re.escape(to)} .*?: ({re.escape(words)} \(.*\)); ", self._refused() or "") if self.personal else None
        return said[1] if said else words


def row(vault: Path, pin: str | None, personal: bool, sources: Sources) -> dict[str, Any]:
    """This machine's row: its `state`, the `line` that says it, and the
    `button` with the version it is for and what it asks first."""
    install = this_install()
    if install.home is None:
        return _row("source", install.why_not, erudition.__version__)
    here = Here(vault, install.home, pin, personal, sources)
    said = functools.partial(_row, installed=here.installed, looked=here.looked)
    kept = "Running sessions keep the version they began with until they end."
    if here.installing:
        return said("installing", f"Installing {here.installing}. This page comes back by itself.", to=here.installing)
    failed = here.failure()
    if to := here.wanted:
        if failed and failed.to == to:
            return said("failed", f"{to} wasn't installed: {failed.why}. {here.installed} is still in use.", to=to,
                        button=("Try again", f"Install {to}? {kept}"))
        held = versions.held_back(to)
        return said("held" if held else "ready", f"{held} is held back on this machine." if held else f"Erudition {to} is ready to install.",
                    to=to, button=("Install", f"Install {to}? {kept}"))
    back = here.before if personal else None
    if failed and failed.to == here.before:
        until = failed.at + GOING_BACK_SAID_FOR
        sources.changes_at(until)
        if sources.now < until:
            return said("not back", f"{failed.to} isn't in use again: {failed.why}. {here.installed} is still in use.", to=back,
                        button=("Try again", f"Go back to {back}? {kept}") if back else None)
    latest = here.looked.version
    if latest and older(here.installed, latest) and (pin is None or older(pin, latest)):
        return said("out", f"{latest} is out, not pinned yet.")
    is_newest = any(one and not older(one, here.installed) for one in (pin, latest))
    return said("level", f"{here.installed}{', up to date' if is_newest else ' is in use'}.", to=back, button=(f"Go back to {back}", f"Go back to {back}? {kept}") if back else None)


def _row(state: str, line: str, installed: str, to: str | None = None, button: tuple[str, str] | None = None,
         looked: Looked | None = None) -> dict[str, Any]:
    """`looked`: when PyPI last told the newest version, for a look that
    failed since, else None."""
    return {"state": state, "line": line, "installed": installed, "to": to,
            "button": {"label": button[0], "to": to, "ask": button[1]} if button else None,
            "looked": {"at": looked.at.isoformat() if looked.at else None} if looked and looked.failed else None}


def begin(vault: Path, pin: str | None, to: str, personal: bool, env: Mapping[str, str], look_again: Callable[[], object]) -> None:
    """Start `erudition upgrade` for the version `to` that a button named. It
    changes nothing while an upgrade runs. Raises NotOffered for a version
    that no button is for, and PersonalOnly for a work login that would go
    back. `env` names no account: the command is the personal account's.
    `look_again` raises when who clicked has no access any more: a click can
    wait here for another one."""
    install = this_install()
    if install.home is None:
        raise NotOffered(install.why_not)
    with logline.file_lock(vault / WORKDIR / f"{RUN}.lock"):
        look_again()
        here = Here(vault, install.home, pin, personal, Sources())
        if to == here.before and not personal:
            raise PersonalOnly
        if to not in (here.pin, here.before, here.installing):
            raise NotOffered("Only the version that the vault pins can be installed here, or the one before it.")
        if here.installing:
            return
        if to not in (here.wanted, here.before):
            raise NotOffered(f"{to} is in use already.")
        how = ["--back"] if to == here.before else ["--to", to]
        (dailynote.ensure_workdir(vault / WORKDIR) / RUN_LOG).write_text("", encoding="utf-8")
        process = launch.launch_detached([*launch._this_install(), "upgrade", "--vault", str(vault), *how], vault, dict(env), RUN_LOG, vault)
        run = Run(process.pid, process_began(process.pid), to, _now(), here.state.text() if here.state else None)
        # platform: on macOS and Linux a process that ended counts as running until its parent has asked how it ended, and its number is its own until then
        threading.Thread(target=process.wait, name="upgrade", daemon=True).start()
        run.write(vault)


NOT_OURS = "another account's"
"""Of a process on Windows that this one may not open: it is another account's,
or was started with more rights."""


def process_began(pid: int) -> str | None:
    """When the process with this number began, in words that no other one
    with the same number gets, also after a restart of the machine; None when
    the system doesn't tell, and NOT_OURS."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE, *[ctypes.POINTER(wintypes.FILETIME)] * 4]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        query_limited_information = 0x1000
        handle = kernel32.OpenProcess(query_limited_information, False, pid)
        if not handle:
            return NOT_OURS
        try:
            times = [wintypes.FILETIME() for _ in range(4)]
            told = kernel32.GetProcessTimes(handle, *map(ctypes.byref, times))
            return f"{times[0].dwHighDateTime}.{times[0].dwLowDateTime}" if told else None
        finally:
            kernel32.CloseHandle(handle)
    with contextlib.suppress(OSError, IndexError):
        # platform: field 22 of Linux's `stat` counts from the start of the machine; the second field is a name in brackets that can hold spaces
        ticks = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()[19]
        return f"{ticks} {Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()}"
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        told = subprocess.run(["/bin/ps", "-o", "lstart=", "-p", str(pid)], env={"LC_ALL": "C", "TZ": "UTC"}, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        return told.stdout.strip() or None if told.returncode == 0 else None
    return None
