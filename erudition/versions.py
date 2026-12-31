"""Each version of Erudition in a folder of its own, and which one is in use.

    ~/.local/share/erudition/    (%LOCALAPPDATA%\\erudition\\ on Windows)
        versions/0.23.0/         a relocatable virtual environment
        versions/.new-0.23.0-…   one that isn't finished, `.old-…` one on its way out
        current                  the version in use and a line break
        state.json               what the last upgrade came to (`State`)
        steps.json               which steps it has done, for a page to show
                                 (`erudition/installsteps.py`)
        page.json                the page's server that an upgrade has stopped and not
                                 started again yet; else it isn't there
        upgrade.lock             held by the upgrade that runs

A folder whose name is a version is whole and checked, always: it is made
under a `.new-` name, its files are compared with the judged wheel, the
program in it is tried (`check`), and only then is it renamed. It leaves the
same way, renamed to `.old-` and then deleted, so a run that is killed leaves
nothing that looks like a version. The launcher (`erudition.launcher`) runs
what `current` names and never looks at the other two names.

An upgrade changes `current` and nothing else that a session uses, so nothing
has to be closed: a session keeps the folder it was started from until it
ends. That is why a folder is deleted only once no process runs from it.

The `erudition` on the PATH is the launcher, which `put_launcher` puts in the
place of uv's program in one step, so that there is one at each moment. On
Windows a session that was started before that keeps uv's `erudition.exe` open.
One that only runs lets the launcher in once that program has a second name,
`.erudition.exe-<8 hex>.old` beside it, which a later upgrade deletes. Where it
is read as well, uv's program stays and is bridged (`erudition.launcher`).

`erudition upgrade` puts the steps together (`erudition/upgrade.py`).
"""

from __future__ import annotations

import base64
import contextlib
import csv
import hashlib
import io
import itertools
import json
import os
import re
import secrets
import shutil
import stat
import sys
import tempfile
import time
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, NamedTuple, get_args

from erudition.launcher.windows import has, named, rank, read

if TYPE_CHECKING:
    from erudition.pins import Wheel
    from erudition.upgrade import Refusal

Result = Literal["installing", "installed", "failed", "back"]
OnThePath = Literal["launcher", "bridge", "another", "unread", "nothing"]
Check = Literal["published", "install", "files", "version", "server", "doctor"]
WORDS: dict[Check, str] = {
    "published": "PyPI didn't prove who published it",
    "install": "it couldn't be installed",
    "files": "its files aren't what was judged",
    "version": "its --version doesn't say it",
    "server": "its MCP server doesn't answer",
    "doctor": "its doctor fails what the version before didn't",
}
FIRST = "0.22.0"
"""The first version that knows of these folders. An older one would run from
one and then say of each upgrade that it is no uv tool install."""
WINDOWS = sys.platform == "win32"
PYTHON, PROGRAM = ("Scripts/python.exe", "Scripts/erudition.exe") if WINDOWS else ("bin/python", "bin/erudition")
NEW, OLD = ".new-", ".old-"
UNFINISHED = re.compile(r"\.new-([0-9.]+)-[0-9a-f]{8}(\.wheel)?|\.old-([0-9.]+)-[0-9a-f]{8}")
CHECK_SECONDS = 120.0
LOCK_SECONDS = 10.0
REPLACE_TRIES, REPLACE_PAUSE = 200, 0.002
# platform: on Windows a virus scanner or an editor holds a file for a moment, and it can't be renamed or deleted meanwhile.
HELD_SECONDS = 2.0 if WINDOWS else 0.0
KEPT_BEFORE = 2
NAMES = {"current": "the version in use", "state.json": "the version to go back to", "page.json": "the page's server that was stopped"}


class Failed(Exception):
    """A version that isn't taken into use: the `check` it failed and why."""

    def __init__(self, check: Check, why: str) -> None:
        super().__init__(why)
        self.check = check


class Busy(Exception):
    """Another upgrade holds the lock."""


class NoLock(Exception):
    """What lies in the lock's place can't be one."""


@dataclass(frozen=True)
class State:
    """What `state.json` says: how the last upgrade `result`ed, `was` (its
    `from`) the version in use before it and `to` the one it was for, the
    `check` that failed, `previous` the version to go back to, `held` the one
    this machine went back from. `installing` with nobody holding the lock is
    a run that was cut short, as is `failed` without a `check`. While a run
    goes back (`goes_back`), `previous` is the version in use, which it is
    once the run has ended."""

    result: Result
    was: str | None
    to: str
    check: Check | None = None
    previous: str | None = None
    held: str | None = None
    at: str = field(default_factory=lambda: State.now())

    @property
    def in_use(self) -> str | None:
        """The version that was in use once this was written."""
        return self.to if self.result in ("installed", "back") else self.was

    @property
    def goes_back(self) -> bool:
        """Whether this is what `--back` writes when it begins, and no upgrade."""
        return self.result == "installing" and self.previous is not None and self.previous == self.was

    def failed(self, check: Check | None) -> State:
        """What a run that has written this says when it changed nothing."""
        return replace(self, result="failed", check=check, previous=self.to if self.goes_back else self.previous, at=State.now())

    def done(self, before: str | None) -> State:
        """What it says once `to` is in use; `before`: the version to go back to."""
        result: Result = "back" if self.goes_back else "installed"
        return replace(self, result=result, previous=before, held=self.was if self.goes_back else None, at=State.now())

    @staticmethod
    def now() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

    def text(self) -> str:
        return json.dumps({"result": self.result, "from": self.was, "to": self.to, "check": self.check, "at": self.at,
                           "previous": self.previous, "held": self.held}) + "\n"

    @classmethod
    def of(cls, data: bytes | None) -> State | None:
        """None for a file that isn't there or says anything else: its values are shown on a page."""
        try:
            said = json.loads(data or b"")
            state = cls(said["result"], said["from"], said["to"], said["check"], said["previous"], said["held"], said["at"])
            datetime.fromisoformat(state.at)
            good = (state.result in get_args(Result) and state.check in (None, *get_args(Check)) and rank(state.to)
                    and all(one is None or rank(one) for one in (state.was, state.previous, state.held)))
        except (ValueError, KeyError, TypeError, RecursionError):
            return None
        return state if good else None


def home_folder() -> Path:
    """Where the versions of this machine are. `ERUDITION_HOME` moves it for
    tests; the launcher never reads it, since its folder is written into it."""
    if os.path.isabs(moved := os.environ.get("ERUDITION_HOME", "")):
        return Path(moved)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "erudition"
    return Path.home() / ".local" / "share" / "erudition"


def home_of(prefix: Path) -> Path | None:
    """The folder of the versions that the program with this `sys.prefix`
    runs from, None for any other install. The folder has the number of the
    Erudition in it: pyenv keeps each Python in a `versions/<x.y.z>` too, and
    an upgrade there would delete the older ones. By its real path, since a
    launcher keeps it: a link that the program was started by can go."""
    prefix = Path(os.path.realpath(prefix))
    ours = prefix.parent.name == "versions" and rank(prefix.name) and _info(prefix, prefix.name).is_dir()
    return prefix.parent.parent if ours else None


def held_back(pinned: str) -> str | None:
    """The version that this machine went back from, while the vault pins no
    newer one: whoever would ask for the pin says that instead. Only for a
    program that runs from a version's folder, and by that folder."""
    home = home_of(Path(sys.prefix))
    state = Versions(home).state() if home is not None else None
    return state.held if state and state.held and rank(pinned) <= rank(state.held) else None


def command(folder: Path) -> list[str]:
    """How the version in `folder` is started without the launcher. By the
    path of its program where `ps` has to tell which version runs."""
    return [str(folder / PYTHON), "-P", *(["-m", "erudition"] if WINDOWS else [str(folder / PROGRAM)])]


@contextlib.contextmanager
def _written_beside(path: Path, data: bytes, mode: int) -> Iterator[Path]:
    """A file with this `data` that is on the disk and can take the place of
    the one at `path`. What is left of it is deleted."""
    temp = path.with_name(f".{path.name}-{secrets.token_hex(4)}.new")
    try:
        with open(temp, "xb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        temp.chmod(mode)
        yield temp
    finally:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)


def put(path: Path, data: bytes, mode: int = 0o644) -> None:
    """Replace the file at `path` in one step: `current`, `state.json`, the
    launcher and the bridge have no other writer, but for a launcher on
    Windows, which may take the place of a program that runs (`_take_the_place`)."""
    with _written_beside(path, data, mode) as temp:
        until = time.monotonic() + HELD_SECONDS
        for tried in itertools.count(1):
            try:
                os.replace(temp, path)
                return
            except PermissionError:
                # platform: Windows refuses to replace a file that a reader has open; elsewhere it is no use to try again.
                if not WINDOWS or (tried >= REPLACE_TRIES and time.monotonic() >= until):
                    raise
                time.sleep(REPLACE_PAUSE)


def is_link(path: Path) -> bool:
    """A link, or on Windows a junction."""
    try:
        found = os.lstat(path)
    except OSError:
        return False
    # platform: a junction is a folder to Windows' own tests, told apart by the tag of a mount point.
    return stat.S_ISLNK(found.st_mode) or getattr(found, "st_reparse_tag", 0) == 0xA0000003


def _patiently(do: Callable[[], object]) -> None:
    until = time.monotonic() + HELD_SECONDS
    while True:
        try:
            do()
            return
        except OSError:
            if time.monotonic() >= until:
                raise
            time.sleep(0.05)


class Versions:
    """The versions under `home`. `step` is told each step that is done, so
    that a test can end the process there. `problems`: what couldn't be
    written or deleted and stops no upgrade. `damaged`: the versions that
    count as ones that can't run, and why (`look_for_damage`)."""

    def __init__(self, home: Path, step: Callable[[str], None] = lambda name: None) -> None:
        self.home, self.folders, self.step = home, home / "versions", step
        self.problems: list[str] = []
        self.damaged: dict[str, str] = {}

    def folder(self, version: str) -> Path:
        return self.folders / version

    def is_whole(self, version: str) -> bool:
        python, program = (str(self.folder(version) / name) for name in (PYTHON, PROGRAM))
        return version not in self.damaged and has(python) and os.access(python, os.X_OK) and has(program)

    def look_for_damage(self) -> None:
        """Have the version in use count as one that can't run when it is
        damaged, and then each other one that is: they can share a file, as
        uv links all of them to its cache."""
        current = self.current()
        for version in dict.fromkeys([current, *self.names()]) if current else ():
            why = damage(self.folder(version), self.problems.append) or self._doesnt_start(version)
            if why:
                self.damaged[version] = why
            elif version == current:
                return

    def _doesnt_start(self, version: str) -> str | None:
        said = _ask([*command(self.folder(version)), "--version"], CHECK_SECONDS, self.home)
        return None if said.out.strip() == f"erudition {version}" else f"it doesn't start ({said.out.strip() or said.why})"

    def names(self) -> list[str]:
        """The versions that are there and can run, the oldest first."""
        return [name for name in self._folders() if self.is_whole(name)]

    def newest(self) -> str | None:
        """The version that a start takes while `current` names none."""
        there, state = self.names(), self.state()
        left = state.held if state else None
        return next((name for name in reversed(there) if name != left or len(there) == 1), None)

    def _folders(self) -> list[str]:
        """What has a version's name, the oldest first."""
        try:
            return sorted(filter(rank, os.listdir(self.folders)), key=rank)
        except OSError:
            return []

    def current(self) -> str | None:
        """The version in use, None when there is no `current` or it names
        none that can run: the launcher then runs the newest."""
        version = self.named()
        return version if version is not None and self.is_whole(version) else None

    def named(self) -> str | None:
        """What `current` names, whether that can run or not. One that can't be
        read may name any: Refusal, where the launcher can't wait as long."""
        return named(self._holds("current"))

    def switch(self, version: str) -> None:
        """Have `current` name `version`. A `state.json` that can't be read
        stops a run (`state_before`), and so before it has changed anything."""
        self.state_before()
        put(self.home / "current", f"{version}\n".encode("ascii"))

    def switch_off(self) -> None:
        """Have no `current`, as before the first move: only while what is on
        the PATH isn't the launcher."""
        _patiently(lambda: (self.home / "current").unlink(missing_ok=True))

    def state(self) -> State | None:
        return State.of(read(str(self.home / "state.json")))

    def state_before(self) -> State | None:
        """The state that a run goes on from, None only when there is no file.
        Raises Refusal for one that can't be read or says anything else."""
        data = self._holds("state.json")
        state = State.of(data)
        if data is not None and state is None:
            raise _unread(self.home / "state.json")
        return state

    def _holds(self, name: str) -> bytes | None:
        """What this file holds, None only when it isn't there. What it names
        isn't known while it is there and can't be read: Refusal, after as long
        as a write would wait for it."""
        path = self.home / name
        until = time.monotonic() + HELD_SECONDS
        while (data := read(str(path))) is None and os.path.lexists(path):
            if time.monotonic() >= until:
                raise _unread(path, held=os.path.isfile(path))
            time.sleep(0.05)
        return data

    def tell(self, state: State) -> bool:
        return self._write("state.json", state.text())

    def _write(self, name: str, text: str) -> bool:
        try:
            put(self.home / name, text.encode())
        except OSError as exc:
            self.problems.append(f"couldn't write {self.home / name} ({_why(exc)})")
            return False
        return True

    def keep_page(self, vault: Path, account: object) -> None:
        """Have the next run know that `vault`'s page server was stopped for
        this one, and for which account it ran."""
        self._write("page.json", json.dumps({"vault": str(vault), "account": account}))

    def page_left(self) -> tuple[Path, object] | None:
        """The page's server that a run stopped which was then cut short."""
        from erudition.upgrade import Refusal

        try:
            data = self._holds("page.json")
        except Refusal:
            self.problems.append(f"{self.home / 'page.json'} can't be read, and it names {NAMES['page.json']}, which stays so; erudition ui starts one")
            return None
        try:
            said = json.loads(data or b"")
            return (Path(said["vault"]), said["account"]) if os.path.isabs(said["vault"]) else None
        except (ValueError, KeyError, TypeError, RecursionError):
            return None

    def forget_page(self) -> None:
        try:
            _patiently(lambda: (self.home / "page.json").unlink(missing_ok=True))
        except OSError as exc:
            self.problems.append(f"couldn't delete {self.home / 'page.json'} ({_why(exc)})")

    @contextlib.contextmanager
    def locked(self, wait: float | None = None) -> Iterator[None]:
        """Hold the lock that lets one upgrade run at a time; the system lets
        go of it when the process ends in whatever way. Raises Busy after
        `wait` seconds, else after LOCK_SECONDS, and NoLock when there can't
        be one. An upgrade reads what it goes by, and writes, under this lock."""
        try:
            self.folders.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise NoLock(f"nothing can be written in {self.home} ({_why(exc)})") from exc
        until = time.monotonic() + (LOCK_SECONDS if wait is None else wait)
        fd = self._lock_file(os.O_CREAT)
        try:
            while not _lock(fd):
                if time.monotonic() >= until:
                    raise Busy
                time.sleep(0.05)
            yield
        finally:
            os.close(fd)

    def _lock_file(self, how: int = 0) -> int:
        place = self.home / "upgrade.lock"
        if place.is_dir():
            raise NoLock(f"{place} is a folder and no file; delete it and try again")
        if place.exists() and not place.is_file():
            raise NoLock(f"{place} is no plain file; delete it and try again")
        try:
            return os.open(place, os.O_RDWR | how, 0o600)
        except OSError as exc:
            if how and not os.path.lexists(place):
                raise NoLock(f"nothing can be written in {self.home} ({_why(exc)})") from exc
            raise NoLock(f"{place} can't be opened ({_why(exc)}); delete it and try again") from exc

    def no_lock(self) -> str | None:
        """Why no upgrade can begin here, as far as that is seen without
        changing anything."""
        if os.path.lexists(self.home / "upgrade.lock"):
            try:
                os.close(self._lock_file())
            except NoLock as why:
                return str(why)
            return None
        there = next(path for path in (self.home, *self.home.parents) if path.exists())
        return None if os.access(there, os.W_OK) else f"nothing can be written in {there}"

    def is_busy(self) -> bool:
        """Whether an upgrade runs now."""
        try:
            fd = self._lock_file()
        except NoLock:
            return False
        try:
            return not _lock(fd)
        finally:
            os.close(fd)

    def take(self, wheel: Wheel, uv: str, old: Sequence[str], vault: Path | None, accounts: Sequence[str]) -> None:
        """Have `wheel.version` in its folder, compared with the wheel and
        checked. One that is there already is compared and checked again, and
        made anew when it fails either. `old` starts the version in use.
        Raises Failed, and then nothing of a new folder is left.

        A new one that fails is made once more past uv's cache, whose files
        can be damaged: uv compares none of them with anything. That takes the
        network for the dependencies too. The cache stays as it is, since
        other programs use it, and is named in `problems`."""
        version, folder = wheel.version, self.folder(wheel.version)
        new, again = (self.folders / f"{NEW}{version}-{secrets.token_hex(4)}" for _ in range(2))
        holder = new.with_name(f"{new.name}.wheel")

        def tried(place: Path) -> None:
            self.problems.extend(check(version, command(place), old, vault, accounts, self.home))

        _load_mcp()
        try:
            data = self._judged(wheel, holder)
            there = self._stays(version, data, tried)
            if there is True:
                self.step("checked")
                return
            try:
                self._install(uv, wheel, data, holder, new)
                tried(new)
            except Failed as failed:
                self.step("past the cache")
                self._install_past_the_cache(failed, uv, wheel, data, holder, again)
                tried(again)
                new, again = again, new
                if _believe(new) != str(failed):
                    self.problems.append(f"with uv's cache {version} came to this: {WORDS[failed.check]} ({failed}). Made without it, it is good, "
                                         "so that cache may be damaged, for other programs too; uv cache clean empties it")
            self.step("checked")
            _on_the_disk(new)
            if there is not None and not self._set_aside(version):
                raise Failed(there.check, f"{there}; {_close(folder)}")
            _patiently(lambda: os.rename(new, folder))
            self.step("renamed")
        except OSError as exc:
            raise Failed("install", str(exc)) from exc
        finally:
            for left in (new, again, holder):
                if os.path.lexists(left):
                    self._delete(left)

    def _judged(self, wheel: Wheel, holder: Path) -> bytes:
        """The judged wheel's bytes, which lie under its name in `holder`."""
        from erudition import pins, upgrade

        holder.mkdir()
        try:
            path = pins.fetch(wheel, holder)
        except pins.Unproven as why:
            raise Failed("install", str(why)) from why
        data = _held_to(wheel, path)
        if odd := upgrade.odd(data):
            raise Failed("files", odd)
        self.step("fetched")
        return data

    def _stays(self, version: str, data: bytes, tried: Callable[[Path], None]) -> Failed | Literal[True] | None:
        """Whether the version's folder is there, an install of this wheel and
        good. None when there is none. Else what is wrong with it: it stays
        until there is another."""
        folder = self.folder(version)
        if not os.path.lexists(folder):
            return None
        if is_link(folder):
            raise Failed("files", no_folder(folder))
        try:
            if version in self.damaged:
                raise Failed("install", self.damaged[version])
            if why := self._differs(version, data):
                raise Failed("files", why)
            tried(folder)
        except Failed as failed:
            if self.is_in_use(version):
                raise Failed(failed.check, f"{failed}; {_close(folder)}") from failed
            return failed
        return True

    def _differs(self, version: str, data: bytes) -> str | None:
        """Why the version's folder isn't whole as it was packed, else None. A
        file that nobody could read at first can be free once the folder was
        compared with the wheel: then it is judged as the others are."""
        folder, unread = self.folder(version), list[str]()
        why = damage(folder, unread.append) or self._unlike(version, data)
        if unread and why is None:
            unread.clear()
            why = damage(folder, unread.append)
        self.problems.extend(unread)
        return why

    def _unlike(self, version: str, data: bytes) -> str | None:
        """Why the version's folder is no install of this wheel, else None. One
        whose files another program holds seems to be none for that moment."""
        from erudition import upgrade

        until = time.monotonic() + HELD_SECONDS
        while True:
            whole = self.is_whole(version)
            why = upgrade.unlike(data, _info(self.folder(version), version), by_path=True) if whole else "it isn't whole"
            if why is None or time.monotonic() >= until:
                return why
            time.sleep(0.05)

    def _install_past_the_cache(self, failed: Failed, *what: Any) -> None:
        """Raises Failed for what `failed` before when uv can't do it: the
        network that it takes says nothing about the version."""
        try:
            self._install(*what, "--no-cache")
        except Failed as again:
            if again.check != "install" or str(again) == str(failed):
                raise
            raise Failed(failed.check, f"{failed}; without uv's cache, which needs the network, it couldn't be installed: {again}") from again

    def _install(self, uv: str, wheel: Wheel, data: bytes, holder: Path, new: Path, *how: str) -> None:
        """Make the folder `new` with uv and compare it with the wheel. Given
        by its path, the wheel is what uv takes: no index is asked for this
        package. That doesn't keep uv's cache out: since 0.14 uv knows a wheel
        there by its hash, whatever its path. A file in the cache is the same
        one as in each folder that uv linked to it, damaged when that is, so
        the dependencies are compared with their own records too. With
        `--no-cache` they come from the index, and a record that is wrong
        there is no damage.
        uv gets the wheel's hash, since it runs the new folder's Python before
        anything can be compared (one from before 0.5.3 looks at it only when
        it is told to). The file is read again once uv has read it,
        and what uv made of it is compared with the bytes that were judged."""
        from erudition import upgrade

        # platform: uv takes the first Python it finds, and macOS' own 3.9 often is that; the wheel would then be refused.
        wanted = None if "UV_PYTHON" in os.environ else upgrade.python_wanted(data)
        asked = ["--python", wanted] if wanted else []
        self._uv([uv, "venv", "--relocatable", *how, "--no-project", "--no-config", *asked, str(new)])
        self.step("venv")
        given = holder / "judged.txt"
        given.write_text(f"{upgrade.PACKAGE} @ {(holder / wheel.name).as_uri()} --hash=sha256:{wheel.sha256}\n", encoding="utf-8")
        try:
            self._uv([uv, "pip", "install", *how, "--compile-bytecode", "--no-config", "--default-index", upgrade.PYPI_INDEX,
                      "--python", str(new / PYTHON), "--verify-hashes", "-r", str(given)])
        except Failed:
            _held_to(wheel, holder / wheel.name)
            raise
        self.step("installed")
        _held_to(wheel, holder / wheel.name)
        if why := upgrade.unlike(data, _info(new, wheel.version), by_path=True) or (None if how else damage(new, self.problems.append)):
            raise Failed("files", why)
        self.step("compared")

    def _uv(self, argv: list[str]) -> None:
        """uv may link a version's files to its cache in each way but one: with
        symbolic links the version would end with the cache."""
        from erudition import upgrade

        env = upgrade.uv_env()
        if env.get("UV_LINK_MODE") not in ("clone", "copy", "hardlink"):
            env.pop("UV_LINK_MODE", None)
        if why := upgrade.uv_failure(argv, self.home, env):
            raise Failed("install", why)

    def sweep(self, place: Path | None) -> None:
        """Delete what runs that were cut short left here and beside the
        launcher at `place`. An `.old-` folder that a session still runs from
        gets its name back while its program is there, which is what a delete
        takes first (`_delete`). The second name of the program that the
        launcher took the place of (`_take_the_place`) goes once no session
        runs from it; it is the first one again where that is gone."""
        for path in sorted(self.folders.iterdir()):
            ours = UNFINISHED.fullmatch(path.name)
            if ours is None or not rank(ours[1] or ours[3]) or not (path.is_dir() or is_link(path)):
                continue
            version = ours[3]
            if version and not is_link(path) and self.is_in_use(version, path):
                if has(str(path / PROGRAM)) and not os.path.lexists(self.folder(version)):
                    self._rename(path, self.folder(version))
            else:
                self._delete(path)
        for file in filter(None, (self.home / "current", self.home / "state.json", self.home / "steps.json", place)):
            for path in file.parent.glob(f".{file.name}-{'[0-9a-f]' * 8}.new"):
                with contextlib.suppress(OSError):
                    path.unlink()
        if place is None:
            return
        for path in place.parent.glob(f".{place.name}-{'[0-9a-f]' * 8}.old"):
            with contextlib.suppress(OSError):
                if os.path.lexists(place):
                    path.unlink()
                else:
                    os.rename(path, place)

    def prune(self, pinned: Collection[str] | None = ()) -> None:
        """Delete the versions older than the one in use but for the two
        before it, those `pinned`, those that `state.json` names and any that
        something runs from. One that can't run any more counts like the
        others. With `pinned` None nobody knows what the vault pins, and with
        a file that can't be read not what is in use: then none is deleted."""
        from erudition.upgrade import Refusal

        try:
            current, state = self.current(), self.state_before()
        except Refusal as why:
            self.problems.append(str(why))
            return
        keep = {state.was, state.to, state.previous, state.held} if state else set()
        older = [name for name in self._folders() if current is not None and rank(name) < rank(current)]
        gone = [name for name in older[:-KEPT_BEFORE] if name not in keep.union(pinned or ())]
        if gone and pinned is None:
            self.problems.append(f"kept {', '.join(gone)}: what the vault pins can't be told")
            return
        for version in gone:
            if not self.is_in_use(version):
                self._set_aside(version)

    def _set_aside(self, version: str) -> bool:
        """Take a version's folder away, unless something runs from it. It is
        renamed first, since one whose delete is cut short can look whole."""
        folder, old = self.folder(version), self.folders / f"{OLD}{version}-{secrets.token_hex(4)}"
        if is_link(folder):
            self.problems.append(no_folder(folder))
            return False
        if not self._rename(folder, old):
            return False
        self.step("set aside")
        if self.is_in_use(version, old):
            self._rename(old, folder)
            return False
        self._delete(old)
        return True

    def _rename(self, path: Path, to: Path) -> bool:
        try:
            _patiently(lambda: os.rename(path, to))
        except OSError as exc:
            self.problems.append(f"couldn't rename {path} ({_why(exc)}); the next upgrade tries again")
            return False
        return True

    def _delete(self, folder: Path) -> None:
        if is_link(folder):
            self.problems.append(no_folder(folder))
            return
        try:
            _patiently(lambda: (folder / PROGRAM).unlink(missing_ok=True))
            _patiently(lambda: shutil.rmtree(folder))
        except OSError as exc:
            self.problems.append(f"couldn't delete {folder} ({exc}); the next upgrade tries again")

    def is_in_use(self, version: str, folder: Path | None = None) -> bool:
        """Whether something runs from the version, whose folder is `folder`
        now; also when that can't be told."""
        folder = folder or self.folder(version)
        if WINDOWS:
            from erudition.upgrade import held_by_a_process

            return held_by_a_process(folder)
        commands = _commands()
        return commands is None or _is_named(commands, self.folders, version, folder)

    def on_the_path(self, place: Path, tool: Path | None = None) -> OnThePath:
        """What the program at `place` is: the launcher of these versions,
        uv's program of the install in `tool` with the bridge, another one."""
        from erudition import launcher

        if launcher.leads_to(there := _bytes_of(place), self.home):
            return "launcher"
        if not there:
            return "nothing" if not os.path.lexists(place) else "unread" if _is_shut(place) else "another"
        package = _package(tool) if WINDOWS else None
        return "bridge" if package is not None and launcher.is_bridged(package, self.home) else "another"

    def put_launcher(self, place: Path | None, tool: Path | None = None) -> str | None:
        """Have the launcher at `place`, the `erudition` on the PATH, when that
        is known, and else there, on Windows, the bridge in uv's install in
        `tool`. Why `place` doesn't run the version in use, else None; what was
        there is there then as before. A launcher that is right already isn't
        touched, and an older one that can't be replaced stays: it runs any
        version, as long as it is there and can be started."""
        from erudition import launcher

        if place is None or (current := self.current()) is None:
            return None
        there = self.on_the_path(place, tool)
        wanted = self._launcher(launcher.python_of(_bytes_of(place)))
        if there == "unread":
            return f"couldn't read {place}"
        if there == "launcher":
            starts = os.access(place, os.X_OK)
            try:
                if not starts or _bytes_of(place) != wanted:
                    self._take_the_place(place, wanted)
            except OSError as exc:
                refused = f"couldn't write the launcher {place} ({_why(exc)})"
                if not starts or self.on_the_path(place, tool) != "launcher":
                    return refused
                self.problems.append(refused)
            return None
        try:
            put_back = self._as_it_is(place)
            self._take_the_place(place, wanted)
        except OSError as exc:
            refused = f"couldn't write the launcher {place} ({_why(exc)})"
            if not WINDOWS or tool is None:
                return refused
            if there == "bridge":
                return None if self.on_the_path(place, tool) == "bridge" else refused
            return self._put_bridge(place, tool, current, refused)
        return self._put_back_unless_it_runs(place, current, put_back)

    def _take_the_place(self, place: Path, program: bytes) -> None:
        """Have this `program` at `place`, where another one may run. There is
        one at each moment, whatever ends this: that one is never renamed, and
        a new one that is refused its place leaves it alone."""
        place.parent.mkdir(parents=True, exist_ok=True)
        if not WINDOWS:
            put(place, program, 0o755)
            return
        with _written_beside(place, program, 0o755) as new:
            try:
                _patiently(lambda: os.replace(new, place))
            except PermissionError:
                self._take_its_name(new, place)

    def _take_its_name(self, new: Path, place: Path) -> None:
        # platform: Windows deletes no program that runs, and so replaces none (error 5), unless the file has another name
        # platform: left. One that a process has open as a zip file too, as Python does that imported `mcp`, stays (error 32).
        second = place.with_name(f".{place.name}-{secrets.token_hex(4)}.old")
        os.link(place, second)
        self.step("second name")
        try:
            _patiently(lambda: os.replace(new, place))
        except OSError:
            with contextlib.suppress(OSError):
                second.unlink()
            raise

    def _as_it_is(self, place: Path) -> Callable[[], object]:
        """What puts back the file or the link that is at `place` now, or that
        there is none."""
        if not os.path.lexists(place):
            return lambda: place.unlink(missing_ok=True)
        if not place.is_symlink():
            program = place.read_bytes()
            return lambda: self._take_the_place(place, program)
        target = os.readlink(place)

        def link() -> None:
            beside = place.with_name(f".{place.name}-{secrets.token_hex(4)}.new")
            os.symlink(target, beside)
            os.replace(beside, place)

        return link

    def _put_bridge(self, place: Path, tool: Path, current: str, refused: str) -> str | None:
        """Have uv's program at `place` run the version in use, by what it
        imports from `tool`."""
        from erudition import launcher

        package = _package(tool)
        if package is None:
            return refused
        cli = package / "cli.py"

        def put_back() -> None:
            if cli.read_bytes() != launcher.without_bridge(was):
                put(cli, launcher.without_bridge(was))
            (package / launcher.BRIDGE).unlink(missing_ok=True)

        was = b""
        try:
            was = cli.read_bytes()
            put(package / launcher.BRIDGE, launcher.bridge(self.home))
            self.step("bridge beside")
            # platform: each file of a uv tool install is a hard link into uv's cache, so it is replaced and never written into.
            put(cli, launcher.with_bridge(was))
        except OSError as exc:
            if was:
                with contextlib.suppress(OSError):
                    _patiently(put_back)
            return f"{refused}, nor the bridge {cli} ({_why(exc)})"
        self.step("bridge")
        return self._put_back_unless_it_runs(place, current, put_back)

    def _put_back_unless_it_runs(self, place: Path, version: str, put_back: Callable[[], object]) -> str | None:
        """Try what is at `place` now. Why it doesn't run `version`, else None."""
        said = self.said_by(place)
        if said.out.strip() == f"erudition {version}":
            return None
        why = f"{place} didn't run {version} ({said.out.strip() or said.why})"
        try:
            _patiently(put_back)
        except OSError as exc:
            return f"{why}, and what was there couldn't be put back ({_why(exc)})"
        return why

    def said_by(self, program: Path) -> _Said:
        """What this program answers to `--version`."""
        return _ask([str(program), "--version"], CHECK_SECONDS, self.home)

    def _launcher(self, python: Path | None) -> bytes:
        """The launcher's bytes. On Windows it names a Python: the one it
        named so far, `python`, while that is there, else the version's."""
        from erudition import launcher

        if not WINDOWS:
            return launcher.for_posix(self.home)
        if python is None or not python.is_file():
            from erudition.upgrade import base_interpreter

            python = Path(base_interpreter(self.folder(self.current() or "")))
        return launcher.for_windows(self.home, python)


def _bytes_of(path: Path, patience: float | None = None) -> bytes:
    """What the file at `path` holds, nothing for what can't be read: one
    that another program holds is waited for, `patience` seconds or as long as
    a write would be."""
    until = time.monotonic() + (HELD_SECONDS if patience is None else patience)
    while True:
        try:
            return path.read_bytes()
        except PermissionError:
            if time.monotonic() >= until:
                return b""
            time.sleep(0.05)
        except OSError:
            return b""


def _is_shut(path: Path) -> bool:
    """Whether the file at `path` is there and nobody lets it be read."""
    try:
        with open(path, "rb"):
            return False
    except PermissionError:
        return True
    except OSError:
        return False


def _package(tool: Path | None) -> Path | None:
    """The `erudition` that uv's install in `tool` holds itself. One that is
    reached there but lies elsewhere may be uv's cache or a person's repo."""
    from erudition.upgrade import dist_infos

    package = next((info.parent / "erudition" for info in dist_infos(tool)), None) if tool is not None else None
    if tool is None or package is None or not (package / "cli.py").is_file():
        return None
    return package if Path(os.path.realpath(package)).is_relative_to(os.path.realpath(tool)) else None


def _unread(path: Path, held: bool = False) -> Refusal:
    """`held`: another program may have the file open, and let go of it."""
    from erudition.upgrade import Refusal

    to_do = "try again, and delete it if that doesn't help" if held else "delete it and try again"
    return Refusal(f"{path} can't be read, and it names {NAMES[path.name]}; {to_do}")


def _why(exc: OSError) -> str:
    """Without the names of the files: one of the two is a new one each time,
    and what is tried twice in a run is said once."""
    return str(OSError(exc.errno, exc.strerror)) if exc.strerror else str(exc)


def no_folder(link: Path) -> str:
    return f"{link} is a link and no folder of Erudition's; delete the link"


def _close(folder: Path) -> str:
    return f"close the sessions and pages that run from {folder} (a page's server ends ten minutes after its last tab) and try again"


def _held_to(wheel: Wheel, path: Path) -> bytes:
    """The bytes of the file at `path`, which are those that PyPI names."""
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != wheel.sha256:
        raise Failed("files", f"{path.name} isn't the file any more that PyPI names (its SHA-256 differs)")
    return data


def damage(folder: Path, unread: Callable[[str], object] = lambda why: None) -> str | None:
    """Which file in this environment isn't the one that its package's record
    has the hash of, else None. What has no hash there, as what Python
    compiled, isn't looked at. A file that can't be read is no damage:
    `unread` is told of it, and only the first one is waited for."""
    patience = HELD_SECONDS
    for record in _records(folder):
        rows = _rows(record, patience)
        for name, wanted in [(row[0], row[1]) for row in rows if row[1].startswith("sha256=")] if rows else [(f"{record.parent.name}/{record.name}", "")]:
            path = record.parent.parent / name
            if not path.is_file():
                return f"{name} is missing"
            if _hash(path, patience) == wanted:
                continue
            if not _is_shut(path):
                return f"{name} isn't as it was packed"
            patience = 0
            unread(f"{path} can't be read, so nobody can tell whether it is damaged; another program may have it open")
    return None


def _believe(folder: Path) -> str | None:
    """Take this environment for whole, which came from the index as it is
    and works: a record that is wrong about a file there, as where two packages
    have the same one, loses the hash of it. What `damage` said before."""
    found = damage(folder)
    for record in _records(folder) if found else ():
        rows = _rows(record)
        right = [[row[0], "", ""] if row[1] and _hash(record.parent.parent / row[0]) != row[1] else row for row in rows]
        if right != rows:
            text = io.StringIO()
            csv.writer(text, lineterminator="\n").writerows(right)
            put(record, text.getvalue().encode())
    return found


def _records(folder: Path) -> list[Path]:
    return sorted(path for layout in ("Lib", "lib/python*") for path in folder.glob(f"{layout}/site-packages/*.dist-info/RECORD"))


def _rows(record: Path, patience: float | None = None) -> list[list[str]]:
    """Each file of a package, its hash and its size; none for what is no record."""
    try:
        return [row for row in csv.reader(_bytes_of(record, patience).decode().splitlines()) if len(row) > 1]
    except (ValueError, csv.Error):
        return []


def _hash(path: Path, patience: float | None = None) -> str:
    """As a record writes it."""
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(_bytes_of(path, patience)).digest()).decode().rstrip("=")


def _on_the_disk(folder: Path) -> None:
    """Have the system write what it still holds in memory, before the folder
    gets a name that says it is whole. Windows has no call for that but one
    for each file, so there it is Erudition's own files and the two programs."""
    if hasattr(os, "sync"):
        os.sync()
        return
    for path in (folder / PYTHON, folder / PROGRAM, *folder.glob("Lib/site-packages/erudition/**/*.py")):
        with contextlib.suppress(OSError), open(path, "r+b") as file:
            os.fsync(file.fileno())


def _info(folder: Path, version: str) -> Path:
    from erudition.upgrade import DIST, dist_infos

    name = f"{DIST}-{version}.dist-info"
    return next((info for info in dist_infos(folder) if info.name == name), folder / name)


def _lock(fd: int) -> bool:
    """Take the lock on an open file if it is free."""
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


# platform: a Mac's Python of python.org, Homebrew or Apple runs as its Python.app; only its environment names what started it.
_OWN_APP = re.compile(r"(?m)^(\s*(\d+)\s+)\S[^\n]*?/Python\.app/Contents/MacOS/Python(?!\S)")
_STARTED_BY = re.compile(r"(?<!\S)__PYVENV_LAUNCHER__=(.*?)(?=\s\w+=|$)")


def _commands() -> str | None:
    """The command line of every process, each with the program that it was
    started by, None when it can't be told. `lsof` would miss the page's
    server, which holds no file of its version."""
    from erudition import upgrade

    ps = next((path for path in ("/bin/ps", "/usr/bin/ps") if os.path.isfile(path)), None)
    if ps is None:
        return None
    try:
        listed = upgrade._run([ps, "-axww", "-o", "pid=,command="], 30)
        if listed.returncode != 0 or not listed.stdout.strip():
            return None
        if not (pids := [found[2] for found in _OWN_APP.finditer(listed.stdout)]):
            return listed.stdout
        told = upgrade._run([ps, "-Eww", "-o", "pid=,command=", "-p", ",".join(pids)], 30).stdout
    except (OSError, ValueError, upgrade.subprocess.SubprocessError):
        return None
    started_by = {line.split()[0]: found[-1] for line in told.splitlines() if (found := _STARTED_BY.findall(line))}
    return _OWN_APP.sub(lambda found: found[1] + started_by[found[2]] if found[2] in started_by else found[0], listed.stdout)


# platform: without a UTF-8 locale `ps` writes ü as \\M-C\\M-< on macOS and as ?? on Linux, and a backslash as two.
_CHANGED = re.compile(r"[\\?\ufffd]")
_SAME = re.compile(r"/(?:\.?/)+")
_STARTED = re.compile(r"(?:/|(?<!\S))bin/(?:python|erudition)", re.IGNORECASE)
_BESIDE = re.compile(r"(?<!\S)(?:\./python[\d.]*|(?:\./)?erudition)(?!\S)", re.IGNORECASE)
_BY_NAME = re.compile(r"\s-[a-zA-Z]*m\s*erudition(?!\S)")
LONGEST_PATH, MOST_STARTS = 4096, 32


def _is_named(commands: str, folders: Path, version: str, place: Path) -> bool:
    """Whether a command line starts the version, whose folder is `place` now,
    by any path that leads there; also when that can't be told. What stands
    before `/bin/python` or `/bin/erudition` is the folder that a program was
    started from; a path that doesn't begin at the root begins where its
    process stands. A command that starts the module by a Python without such
    a path could be any version's. A Python found by its name alone that does
    something else isn't seen."""
    commands = _SAME.sub("/", commands)
    if f"{os.path.realpath(folders)}/{version}/" in commands:
        return True
    known: dict[str, bool | None] = {}

    def leads_here(path: str) -> bool | None:
        if path not in known:
            known[path] = _leads_to(path, folders, version, place)
        return known[path]

    from_where_it_stands: dict[str, set[str]] = {}
    for line in commands.splitlines():
        pid, _, line = line.strip().partition(" ")
        ends = 0
        for found in _STARTED.finditer(line):
            begin, ends = max(ends, found.start() - LONGEST_PATH), found.end()
            before = line[begin : found.start()]
            here = _starts_here(before, found[0].startswith("/"), begin == 0, leads_here)
            if here:
                return True
            if here is None:
                words = [word.start() for word in re.finditer(r"(?<!\S)[^\s/]", before)] if found[0].startswith("/") else []
                from_where_it_stands.setdefault(pid, set()).update([before[start:] for start in words[-MOST_STARTS:]] or ["."])
        if _BESIDE.search(line):
            from_where_it_stands.setdefault(pid, set()).add("..")
        if not ends and _BY_NAME.search(line):
            return True
    stands = _where_they_stand(from_where_it_stands)
    return any(pid not in stands or _CHANGED.search(stands[pid]) or any(
        leads_here(os.path.join(stands[pid], path)) for path in paths) for pid, paths in from_where_it_stands.items())


def _where_they_stand(pids: Collection[str]) -> dict[str, str]:
    """The folder that each of these processes stands in, without those of
    which the system doesn't tell it."""
    from erudition import upgrade

    if not pids:
        return {}
    found: dict[str, str] = {}
    if os.path.isdir("/proc/self"):
        for pid in pids:
            with contextlib.suppress(OSError):
                found[pid] = os.readlink(f"/proc/{pid}/cwd")
        return found
    try:
        listed = upgrade._run(["/usr/sbin/lsof", "-w", "-a", "-d", "cwd", "-p", ",".join(pids), "-Fpn"], 30).stdout
    except (OSError, ValueError, upgrade.subprocess.SubprocessError):
        return {}
    pid = ""
    for line in listed.splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif line.startswith("n"):
            found[pid] = line[1:]
    return found


def _starts_here(before: str, has_folder: bool, is_all: bool, leads_here: Callable[[str], bool | None]) -> bool | None:
    """Whether the path that ends with `before` is the version's folder, or
    can't be told; None when only the folder that its process stands in tells.
    A path can hold spaces, so it may begin with each word that begins at the
    root. When none of those is there, the last word tells: a path from the
    root is gone, and any other one begins elsewhere."""
    if not has_folder:
        return None
    starts = [found.start() for found in re.finditer(r"(?<!\S)/", before)]
    if len(starts) > MOST_STARTS:
        return True
    there = [leads_here(before[start:]) for start in starts]
    if any(there) or False in there:
        return any(there)
    if _CHANGED.search(before):
        return True
    word = re.split(r"\s", before)[-1]
    at_the_root = word.startswith("/") or (not word and (is_all or before != ""))
    return False if at_the_root else None


def _leads_to(path: str, folders: Path, version: str, place: Path) -> bool | None:
    """Whether a path is the version's folder, None when nothing is there.
    Also by the name the folder had when a process was started from it."""
    real = os.path.realpath(path or "/")
    above, name = os.path.split(real)
    try:
        if name == version and os.path.isdir(above) and os.path.samefile(above, folders):
            return True
        return os.path.samefile(real, place) if os.path.isdir(real) else None
    except OSError:
        return True


def check(version: str, new: Sequence[str], old: Sequence[str], vault: Path | None, accounts: Sequence[str], folder: Path) -> list[str]:
    """Try the version that `new` starts, in `folder` and not where the
    person stands. Raises Failed for the first of: `--version` says it, its
    MCP server lists its tools, its doctor fails nothing, for each account
    here, that the `old` version's doesn't fail too. What the new one's doctor
    fails and the old one's gives no answer about."""
    until = time.monotonic() + CHECK_SECONDS

    def left(what: Check) -> float:
        if (seconds := until - time.monotonic()) <= 0:
            raise Failed(what, f"the check took more than {CHECK_SECONDS:.0f} s")
        return seconds

    said = _ask([*new, "--version"], left("version"), folder)
    if said.out.strip() != f"erudition {version}":
        raise Failed("version", said.out.strip() or said.why)
    if problem := _ask_server(new, vault, left("server"), folder):
        raise Failed("server", problem)
    return [f"{version}'s {fails}" for fails in _compare_doctors(version, new, old, vault, accounts, left, until, folder)]


class _Said(NamedTuple):
    """What a program printed, a line on why that may be nothing, and its exit code."""

    out: str
    why: str
    code: int | None = None


def _ask(argv: Sequence[str], seconds: float, folder: Path) -> _Said:
    from erudition import upgrade

    if seconds <= 0:
        return _Said("", "no time was left to ask it")
    try:
        done = upgrade._run(list(argv), seconds, cwd=folder)
    except upgrade.subprocess.TimeoutExpired:
        return _Said("", f"no answer in {seconds:.0f} s")
    except OSError as exc:
        return _Said("", str(exc))
    return _Said(done.stdout, upgrade._last_line(done.stderr) or f"exit {done.returncode}", done.returncode)


def _load_mcp() -> None:
    """What asks a version's server. Raises Failed when it can't be loaded:
    that is damage here, whatever the other version is like."""
    if WINDOWS:
        # platform: uv's program is a zip file at its end and stands on the `sys.path` of what it starts. What `mcp` imports
        # platform: keeps each zip file there open, and Windows then neither replaces nor renames the program (error 32).
        sys.path[:] = [entry for entry in sys.path if not entry.lower().endswith(".exe")]
    try:
        import anyio  # noqa: F401
        import mcp.client.stdio  # noqa: F401
    except Exception as exc:
        from erudition.upgrade import MEND

        raise Failed("server", f"this erudition can't ask it, since it is damaged itself ({type(exc).__name__}: {exc}); "
                               f"close every session, then run {MEND}") from exc


def _ask_server(new: Sequence[str], vault: Path | None, seconds: float, folder: Path) -> str | None:
    """Why the MCP server doesn't answer `initialize` and list its tools, else
    None. Without a vault it gets an empty one: it doesn't start without."""
    _load_mcp()
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def tools(vault: str, errors: Any) -> int:
        server = StdioServerParameters(command=new[0], args=list(new[1:]), env=os.environ | {"ERUDITION_VAULT_PATH": vault}, cwd=folder)
        with anyio.fail_after(seconds):
            async with stdio_client(server, errlog=errors) as (reads, writes), ClientSession(reads, writes) as session:
                await session.initialize()
                return len((await session.list_tools()).tools)

    with tempfile.TemporaryDirectory() as empty, tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as errors:
        try:
            return None if anyio.run(tools, str(vault or empty), errors) else "it lists no tools"
        except TimeoutError:
            return f"no answer in {seconds:.0f} s"
        except Exception as exc:  # noqa: BLE001
            errors.seek(0)
            lines = errors.read().strip().splitlines()
            return lines[-1] if lines else f"{type(exc).__name__}: {exc}"


KNOWS_THE_NET = (0, 25, 0)


def _the_net_is_new_to(version: str, account: str | None) -> tuple[str, ...]:
    """What the doctor of a version from before the net under git-guard and
    thread-filter says of an account whose hooks have it: it calls them
    missing. They run in that version all the same, and the doctor of the
    version in use, which knows them, says whether they are there."""
    if rank(version) >= KNOWS_THE_NET:
        return ()
    return (f"hooks: settings.json lacks the --scope {account} hooks",
            f"reach: the settings don't run the thread filter, so {account} can read every account's threads")


def _compare_doctors(
    version: str, new: Sequence[str], old: Sequence[str], vault: Path | None, accounts: Sequence[str], left: Callable[[Check], float], until: float, folder: Path,
) -> list[str]:
    """The version in use is asked only when the new one fails something, and
    then for each account: a doctor's run leaves its result for the page's
    Health, which so is that of the version in use whenever the new one isn't
    taken. When it is taken, the new one's results are left there. A version
    in use whose doctor gives no answer keeps nobody on it: what the new one
    fails is then said."""
    whose = {account: f"doctor --scope {account}" if account else "doctor" for account in (None, *accounts)}

    def argv(program: Sequence[str], account: str | None) -> list[str]:
        return [*program, "doctor", "--json", *(["--scope", account] if account else []), *(["--vault", str(vault)] if vault else [])]

    said = {account: _ask(argv(new, account), left("doctor"), folder) for account in whose}
    found = {account: _failing(one) for account, one in said.items()}
    if not any(one is None or one for one in found.values()):
        return []
    before = {account: _failing(_ask(argv(old, account), until - time.monotonic(), folder)) for account in whose}
    alone = []
    for account, failing in found.items():
        name, known = whose[account], before[account]
        if failing is None:
            raise Failed("doctor", f"{name} gives no result: {said[account].why}")
        if known is None and failing:
            alone.append(f"{name} fails this, and that of the version before gives no result to compare: {'; '.join(failing.values())}")
        excused = _the_net_is_new_to(version, account)
        if known is not None and (more := [text for key, text in failing.items() if key not in known and text not in excused]):
            raise Failed("doctor", f"{name}: {'; '.join(more)}")
    for account, one in said.items():
        _keep_result(vault, account, one.out)
    return alone


def _failing(said: _Said) -> dict[tuple[str, str | None], str] | None:
    """What a doctor's document says is broken, but for the line on the
    version. None when it is no such document, or when the doctor ended as
    one that fails and names nothing that does."""
    try:
        failing = [one for one in json.loads(said.out)["checks"] if one["status"] == "fail"]
        named = {(one["id"], one["subject"]): f"{one['id']}: {one['detail']}" for one in failing if one["id"] != "version"}
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    return None if said.code and not failing else named


def _keep_result(vault: Path | None, account: str | None, said: str) -> None:
    from erudition import doctor

    if vault is not None and (name := doctor.cache_account(vault, account)) is not None:
        with contextlib.suppress(OSError):
            doctor.write_cache(vault, name, json.loads(said))
