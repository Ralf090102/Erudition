"""The vault as a page server keeps it (`vaultscan.Kept`, v21/02), held to a
fresh `lint.scan_vault` after every change."""

from __future__ import annotations

import contextlib
import dataclasses
import os
import random
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from stat import S_ISREG
from typing import Any

import pytest

import page_world
import ui_world
from erudition import access, dailynote, lint, logline, memories, objectives, pending, projectnote, reader, threadpage, vaultscan
from erudition.vault import Vault


@pytest.fixture
def vault(tmp_path) -> Path:
    vault = tmp_path / "my-vault"
    (vault / "System").mkdir(parents=True)
    return vault


def write(vault: Path, rel: str, text: str | bytes) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    return path


def told(scan: lint.VaultScan) -> dict[str, object]:
    """All a reader can see of a scan, the order of its files included."""
    return {"files": list(scan.files.items()), "notes": list(scan.notes.items()), "resolver": vars(scan.resolver)}


TEXTS = ["# A\n\nSee [[b]] and [c](c.md).\n", "---\ntype: project\n---\n\n## Objectives\n- [ ] One\n", "```\n[[no link]]\n```\n",
         "one\r\ntwo\r\n", "\ufeff# Marked\n", ""]


class Steps:
    """Random changes another program makes to the vault."""

    def __init__(self, vault: Path, seed: int):
        self.vault, self.random = vault, random.Random(seed)

    def _files(self) -> list[Path]:
        """Looked for through no link: those lead in circles."""
        found, folders = [], [self.vault]
        while folders:
            for path in folders.pop().iterdir():
                if path.is_file():
                    found.append(path)
                elif path.is_dir() and not ui_world.is_link(path):
                    folders.append(path)
        return sorted(found)

    def _place(self) -> str:
        folder = self.random.choice(["", "A/", "A/B/", "C/", ".hidden/"])
        return f"{folder}{self.random.choice('abcdefgh')}{self.random.choice(['.md', '.md', '.md', '.txt', '.MD'])}"

    def write(self) -> None:
        write(self.vault, self._place(), self.random.choice([*TEXTS, b"\xff\xfe not text"]))

    def rename(self) -> None:
        if files := self._files():
            target = self.vault / self._place()
            target.parent.mkdir(exist_ok=True, parents=True)
            os.replace(self.random.choice(files), target)

    def delete(self) -> None:
        if files := self._files():
            self.random.choice(files).unlink()

    def edit_same_size(self) -> None:
        if files := self._files():
            path = self.random.choice(files)
            path.write_bytes(bytes(self.random.choices(b"abc \n", k=path.stat().st_size)))

    def move_folder(self) -> None:
        folders = sorted(path for path in self.vault.iterdir() if path.is_dir())
        source, target = self.random.choice(folders), self.vault / self.random.choice(["C", "D", "E", ".hidden"])
        if not target.exists():
            shutil.move(source, target)

    def link(self) -> None:
        """A folder of the vault leads out of it or back to one it lies in,
        and where a file may be linked, a note leads to another one or to
        nowhere."""
        outside = self.vault.parent / "outside"
        write(outside, "far.md", self.random.choice(TEXTS))
        path = self.vault / self._place()
        targets = [outside, self.vault, path.parent]
        if sys.platform != "win32":
            targets += [outside / "far.md", outside / "nowhere.md", *self._files()]
        if not os.path.lexists(path):
            path.parent.mkdir(exist_ok=True, parents=True)
            ui_world.link(path, self.random.choice(targets))

    def take(self) -> str:
        step = self.random.choice([self.write, self.write, self.rename, self.delete, self.edit_same_size, self.edit_same_size, self.move_folder, self.link])
        # Windows says "permission denied" of a file that would take a folder's place.
        with contextlib.suppress(FileExistsError, IsADirectoryError, *([PermissionError] if sys.platform == "win32" else [])):
            step()
        return step.__name__


def test_it_is_a_fresh_scan_after_each_of_500_random_changes(vault):
    kept, steps = vaultscan.Kept(vault), Steps(vault, 21)
    for n in range(500):
        step = steps.take()
        assert told(kept.scan()) == told(lint.scan_vault(vault)), f"step {n}: {step}"


class Listed:
    """`os.scandir`, but its entries say of a file or folder what `said(the
    entry, whether links are followed, the real answer)` gives. Stands in for
    what a file system's list of a folder can say."""

    def __init__(self, monkeypatch, said: Callable[[os.DirEntry[str], bool, os.stat_result], Any]):
        real = os.scandir

        class Entry:
            def __init__(self, entry: os.DirEntry[str]):
                self._entry = entry

            def __getattr__(self, name: str) -> Any:
                return getattr(self._entry, name)

            def stat(self, *, follow_symlinks: bool = True) -> Any:
                return said(self._entry, follow_symlinks, self._entry.stat(follow_symlinks=follow_symlinks))

        class Entries:
            def __init__(self, path: Any = "."):
                self._found = real(path)

            def __enter__(self) -> Entries:
                return self

            def __exit__(self, *_: object) -> None:
                self._found.close()

            def __iter__(self) -> Entries:
                return self

            def __next__(self) -> Entry:
                return Entry(next(self._found))

        monkeypatch.setattr(os, "scandir", Entries)


LINKED = {
    "to its own folder": {"A/on": "A"},
    "to the vault": {"A/on": "."},
    "to a sibling": {"A/on": "B"},
    "out of the vault": {"A/on": "../outside"},
    "from two folders to each other": {"A/on": "B", "B/back": "A"},
    "twice to its own folder": {"A/on": "A", "A/on too": "A"},
}
"""Folders linked into a vault: where each link lies, and where it leads."""


@pytest.mark.parametrize("way", list(LINKED))
def test_no_walk_goes_through_a_linked_folder_and_what_is_behind_it_is_found_by_name(vault, way):
    for rel in ("A/a.md", "B/b.md", "../outside/far.md"):
        settled(write(vault, rel, "# One\n"))
    for rel, to in LINKED[way].items():
        ui_world.link(vault / rel, (vault / to).resolve())
    kept = vaultscan.Kept(vault)
    scan = kept.scan()
    assert list(scan.files) == list(scan.notes) == ["A/a.md", "B/b.md"]
    assert told(scan) == told(lint.scan_vault(vault)) and lint.file_mtimes(vault) == scan.files
    assert [rel for rel, _ in access._notes(vault)] == [rel for rel, _ in access._notes(vault, scan)] == ["A/a.md", "B/b.md"]
    assert {rel: place for rel, place in scan.links.items() if rel} == {
        rel: os.path.realpath(vault / to) for rel, to in LINKED[way].items()}
    behind = {"A": "a.md", "B": "b.md", ".": "A/a.md", "../outside": "far.md"}
    for n, (rel, to) in enumerate(LINKED[way].items()):
        folder, name = rel.split("/")
        note = f"{rel}/{behind[to]}"
        assert name in scan.folders[folder].folders and rel not in scan.folders
        assert scan.has(note) and not scan.has(f"{rel}/none.md") and scan.text(note) == kept.scan().text(note)
        assert scan.folders_in(rel) == tuple(sorted(path.name for path in (vault / to).iterdir() if path.is_dir()))
        settled(write(vault / to, behind[to], f"# Another {n}\n"), 50 - n)
        assert kept.scan().text(note) == f"# Another {n}\n"


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows marks folders so")
def test_a_folder_a_cloud_drive_keeps_is_walked(vault, monkeypatch):
    """Windows marks it with a tag, as it marks a junction with another one.
    OneDrive's tag is made up here: no test can have a folder of its own."""
    write(vault, "Cloud/a.md", "# a\n")
    real = os.lstat
    onedrive = os.stat_result(tuple(real(vault / "Cloud"))[:10], {"st_reparse_tag": 0x9000001A})
    monkeypatch.setattr(os, "lstat", lambda path, **kwargs: onedrive if str(path) == str(vault / "Cloud") else real(path, **kwargs))
    Listed(monkeypatch, lambda entry, follows, found: onedrive if entry.name == "Cloud" and not follows else found)
    scan = vaultscan.Kept(vault).scan()
    assert list(scan.files) == list(lint.file_mtimes(vault)) == [rel for rel, _ in access._notes(vault)] == ["Cloud/a.md"]


def test_two_links_that_lead_to_each_other_hold_nothing(vault):
    write(vault, "A/a.md", "# a\n")
    ui_world.link_in_a_circle(vault / "A/one", vault / "A/two")
    scan = vaultscan.Kept(vault).scan()
    assert told(scan) == told(lint.scan_vault(vault)) and list(scan.files) == ["A/a.md"]
    assert {"A/one", "A/two"} <= scan.links.keys() and not scan.has("A/one/a.md") and scan.folders_in("A/one") == ()


def settled(path: Path, seconds_ago: float = 60) -> Path:
    """Dated so long ago that no later write can hide behind its time."""
    at = time.time() - seconds_ago
    os.utime(path, (at, at))
    return path


def test_only_what_changed_is_opened_and_an_unchanged_vault_is_the_same_scan(vault):
    for name in "abc":
        settled(write(vault, f"{name}.md", f"# {name}\n"))
    kept = vaultscan.Kept(vault)
    first = kept.scan()
    assert (kept.files_read, kept.scan() is first, kept.files_read) == (3, True, 3)
    settled(write(vault, "b.md", "# Another\n"), 50)
    second = kept.scan()
    assert (kept.files_read, second.version != first.version) == (4, True)
    assert second.notes["a.md"] is first.notes["a.md"] and first.notes["b.md"].text == "# b\n"
    settled(vault / "b.md", 40)
    assert kept.scan().files["b.md"] != second.files["b.md"] and kept.scan().notes["b.md"] is second.notes["b.md"]


class Dated:
    """A file system that dates the files of a folder with `time_of(path,
    the real time)`, in nanoseconds, and has no time of the last change of
    any kind (Windows' is the file's creation). The list of the folder says
    the same."""

    def __init__(self, monkeypatch, folder: Path, time_of: Callable[[str, int], int]):
        real = os.stat

        def dated(path: str | os.PathLike[str], found: os.stat_result) -> os.stat_result:
            if Path(path).parent != folder or not S_ISREG(found.st_mode):
                return found
            at = time_of(os.path.basename(path), found.st_mtime_ns)
            return os.stat_result(tuple(found)[:7] + (0, at // 10**9, 0), {
                "st_atime": 0.0, "st_mtime": at / 1e9, "st_ctime": 0.0, "st_atime_ns": 0, "st_mtime_ns": at, "st_ctime_ns": 0})

        def stat(path, *args, **kwargs):
            found = real(path, *args, **kwargs)
            return dated(path, found) if isinstance(path, str | os.PathLike) else found

        monkeypatch.setattr(os, "stat", stat)
        Listed(monkeypatch, lambda entry, follows, found: dated(entry.path, found) if follows else found)


# --- by the list of a folder ---------------------------------------------------------------------


@pytest.fixture(params=["asks each file", "goes by the list"])
def lists_tell(request, monkeypatch) -> bool:
    """Whether a look takes a file's time and size from the list of its
    folder, as on Windows, or asks each file, as elsewhere: both work on
    every system."""
    tell = request.param == "goes by the list"
    monkeypatch.setattr(vaultscan, "_LISTS_TELL", tell)
    return tell


class Clock:
    """`time.monotonic()`, run on from now and moved by a test."""

    def __init__(self, monkeypatch):
        real, self.ahead = time.monotonic, 0.0
        monkeypatch.setattr(time, "monotonic", lambda: real() + self.ahead)


def in_folder(folder: Path) -> dict[str, tuple[int, int]]:
    """Each file's time and size as a document's look finds them now."""
    return {name: (stamp.mtime, stamp.size) for name, stamp in vaultscan.Disk().at("folder", str(folder)).entries}


def on_disk(folder: Path) -> dict[str, tuple[int, int]]:
    return {path.name: (path.stat().st_mtime_ns, path.stat().st_size) for path in sorted(folder.iterdir())}


def renamed_over(path: Path, n: int) -> None:
    beside = path.parent.parent / "beside.md"
    beside.write_bytes(b"%04d" % n)
    os.replace(beside, path)


WRITES: dict[str, Callable[[Path, int], object]] = {
    "another file renamed over it": renamed_over,
    "written in place, longer": lambda path, n: path.write_bytes(b"x" * (n + 5)),
    "written in place, the same size": lambda path, n: path.write_bytes(b"%04d" % n),
    "dated anew": lambda path, n: settled(path, 1000 + n),
    "deleted and written": lambda path, n: (path.unlink(), path.write_bytes(b"%04d" % n)),
}


@pytest.mark.parametrize("how", list(WRITES))
def test_a_change_of_any_kind_is_seen_at_the_very_next_look(vault, lists_tell, how):
    note = settled(write(vault, "a.md", "0000"))
    kept = vaultscan.Kept(vault)
    for n in range(30):
        assert told(kept.scan()) == told(lint.scan_vault(vault)) and in_folder(vault) == on_disk(vault), n
        WRITES[how](note, n)
    assert told(kept.scan()) == told(lint.scan_vault(vault)) and in_folder(vault) == on_disk(vault)


def test_a_folder_in_a_folder_is_as_new_as_what_was_last_put_into_it(vault, monkeypatch, lists_tell):
    """Nobody closes a folder, so Windows' list can keep an old entry of it:
    here it always does."""
    (vault / "A").mkdir()
    old = settled(vault / "A").stat()
    Listed(monkeypatch, lambda entry, follows, found: old if follows and entry.name == "A" else found)
    for n in range(3):
        assert in_folder(vault) == on_disk(vault), n
        write(vault, f"A/{n}.md", "# a\n")
    assert in_folder(vault) == on_disk(vault)


def test_what_another_program_wrote_is_seen_once_it_closed_the_file(vault, lists_tell):
    note = settled(write(vault, "a.md", "One.\n"))
    kept = vaultscan.Kept(vault)
    kept.scan(), in_folder(vault)
    program = ("import sys\nwith open(sys.argv[1], 'ab') as note:\n note.write(b'Two.\\n')\n note.flush()\n print('wrote', flush=True)\n"
               " sys.stdin.readline()\nprint('closed', flush=True)\nsys.stdin.readline()\n")
    with subprocess.Popen([sys.executable, "-c", program, str(note)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as other:
        assert other.stdin and other.stdout and other.stdout.readline() == "wrote\n"
        kept.scan(), in_folder(vault)
        other.stdin.write("\n")
        other.stdin.flush()
        assert other.stdout.readline() == "closed\n"
        assert kept.scan().text("a.md") == "One.\nTwo.\n" and in_folder(vault) == on_disk(vault)
        other.communicate("\n", timeout=20)


def test_a_note_changed_under_its_second_name_is_seen_after_fifteen_seconds(vault, tmp_path, monkeypatch, lists_tell):
    """Windows brings only the entry of the name it was changed by up to
    date, and says no word of the other one's. The clock moves by a little
    more: 1010 s and 15 more, less 1010 s, can be less than 15 in floats."""
    clock, note = Clock(monkeypatch), settled(write(vault, "a.md", "One.\n"))
    os.link(note, tmp_path / "second-name.md")
    kept = vaultscan.Kept(vault)
    kept.scan(), in_folder(vault)
    for n in range(5):
        (tmp_path / "second-name.md").write_bytes(b"Another.\n" * (n + 1))
        clock.ahead += 15.1
        assert kept.scan().text("a.md") == "Another.\n" * (n + 1) and in_folder(vault) == on_disk(vault)


@pytest.mark.parametrize("of", ["the vault", "a folder"])
def test_a_list_that_stays_behind_misleads_for_fifteen_seconds_and_once(vault, monkeypatch, of):
    """The list is made to be behind here, whatever the system's own says.
    A file found to be newer than its entry is asked at each look from then
    on: else the next one would find the old state again."""
    monkeypatch.setattr(vaultscan, "_LISTS_TELL", True)
    clock, note, behind = Clock(monkeypatch), settled(write(vault, "a.md", "One.\n")), []
    Listed(monkeypatch, lambda entry, follows, found: behind[0] if behind and entry.name == "a.md" else found)
    kept = vaultscan.Kept(vault)

    def looks() -> object:
        return kept.scan().version if of == "the vault" else in_folder(vault)

    first = looks()
    behind.append(note.stat())
    settled(write(vault, "a.md", "Another.\n"), 50)
    clock.ahead = 14.5
    assert looks() == first
    clock.ahead = 15.5
    second = looks()
    assert second != first and [looks() for _ in range(3)] == [second] * 3
    settled(write(vault, "a.md", "A third.\n"), 40)
    third = looks()
    assert third != second and looks() == third
    clock.ahead = 31
    assert looks() == third
    behind.clear()
    assert looks() == third
    clock.ahead = 47
    assert looks() == third and looks() == third


@pytest.mark.parametrize("of", ["the vault", "a folder"])
def test_a_second_write_in_the_same_tick_is_seen_though_the_first_look_was_slow(vault, monkeypatch, of):
    """`z.md` is written just before its folder is listed, and the look comes
    to it long after. The second write leaves it the same time and size."""
    monkeypatch.setattr(vaultscan, "_LISTS_TELL", True)
    slow, kept = [False], vaultscan.Kept(vault)

    def said(entry: os.DirEntry[str], follows: bool, found: os.stat_result) -> os.stat_result:
        if slow[0] and entry.name == "a.md" and follows:
            slow[0] = bool(time.sleep(0.12))
        return found

    def look() -> object:
        return kept.scan().notes["z.md"].text if of == "the vault" else dict(vaultscan.Disk().at("folder", str(vault)).entries)["z.md"]

    Listed(monkeypatch, said)
    for name in ("a", "z"):
        settled(write(vault, f"{name}.md", "one"))
    look()
    at = write(vault, "z.md", "two").stat().st_mtime_ns
    slow[0] = True
    first = look()
    os.utime(write(vault, "z.md", "six"), ns=(at, at))
    assert not slow[0] and look() != first


def test_a_look_asks_no_file_the_list_tells_of_but_links_and_every_fifteen_seconds_all(vault, monkeypatch):
    """Asking each of a thousand takes Windows 30 ms in Python 3.11, and
    their lists 1."""
    monkeypatch.setattr(vaultscan, "_LISTS_TELL", True)
    for rel in ("a.md", "A/b.md", "A/plan.txt"):
        settled(write(vault, rel, "One.\n"))
    linked = "A/linked.md"
    if sys.platform == "win32":
        write(vault, linked, "One.\n")
        Listed(monkeypatch, lambda entry, follows, found: found if follows or entry.name != "linked.md" else os.stat_result(
            tuple(found)[:10], {"st_reparse_tag": 0x9000001A}))
    else:
        ui_world.link(vault / linked, vault / "a.md")
    clock, asked, real = Clock(monkeypatch), [], os.stat

    def stat(path, *args, **kwargs):
        if isinstance(path, str) and path.startswith(str(vault)):
            asked.append(Path(path).relative_to(vault).as_posix())
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", stat)
    kept, every = vaultscan.Kept(vault), [linked, "A/b.md", "A/plan.txt", "a.md"]
    for ahead, those in ((0, every), (1, [linked]), (14, [linked]), (15.5, every), (16, [linked]), (31, every)):
        clock.ahead = ahead
        asked.clear()
        kept.scan()
        assert sorted(asked) == sorted(those), ahead


@pytest.mark.own_clock("it is about two writes in one tick of the disk's clock, and a run with pauses has no ticks")
@pytest.mark.parametrize("tick, behind, waits", [(2.0, 0, 2.1), (2.0, 0.0156, 2.1), (0.0156, 0, 0.06)])
def test_a_second_write_of_the_same_size_in_the_same_tick_is_seen(vault, monkeypatch, lists_tell, tick, behind, waits):
    """A file system whose times move in steps of 2 s (FAT) or 15.6 ms
    (Windows), by a clock that is a little `behind` Python's. Only the first
    dates a file at a whole second, which is how the two are told apart."""
    step, late, off = int(tick * 1e9), int(behind * 1e9), int(tick < 1)
    Dated(monkeypatch, vault, lambda name, at: (at - late) // step * step + off)
    kept, n, until = vaultscan.Kept(vault), 0, time.monotonic() + 2 * tick
    while n < 20 or time.monotonic() < until:
        n += 1
        write(vault, "a.md", f"{n:06}")
        assert kept.scan().notes["a.md"].text == f"{n:06}"
    time.sleep(waits)
    kept.scan()
    read = kept.files_read
    assert kept.scan().notes["a.md"].text == f"{n:06}" and kept.files_read == read


def test_a_second_write_in_the_same_tick_is_seen_after_a_long_walk(vault, monkeypatch, lists_tell):
    """The walk comes to `z.md` long after it began, just as that is
    written, and the next write has the same time and size."""
    times: dict[str, int] = {}

    def time_of(name: str, at: int) -> int:
        if name == "a.md" and not times:
            time.sleep(0.12)
        return times.setdefault(name, time.time_ns()) if name == "z.md" else at

    for name in ("a", "z"):
        write(vault, f"{name}.md", "one")
    Dated(monkeypatch, vault, time_of)
    kept = vaultscan.Kept(vault)
    assert kept.scan().notes["z.md"].text == "one"
    write(vault, "z.md", "two")
    time.sleep(0.1)
    assert kept.scan().notes["z.md"].text == "two"


def test_a_change_is_seen_though_the_clock_didnt_move_since_the_last_walk(vault, monkeypatch):
    """Windows' clock moves in steps of 15.6 ms (Python 3.11 and 3.12)."""
    monkeypatch.setattr(time, "monotonic", lambda: 5.0)
    kept = vaultscan.Kept(vault)
    for text, seconds_ago in (("one", 60), ("two", 50)):
        settled(write(vault, "a.md", text), seconds_ago)
        assert kept.scan().notes["a.md"].text == text
    assert (kept.scan(max_age=1), kept.walks) == (kept.scan(max_age=1), 2)


def test_a_note_that_cant_be_read_is_tried_again(vault, monkeypatch):
    settled(write(vault, "a.md", "# a\n"))
    read_bytes, held = Path.read_bytes, [True]

    def refuse(path):
        if held[0] and path.name == "a.md":
            raise PermissionError("in use")
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", refuse)
    kept = vaultscan.Kept(vault)
    found = kept.scan()
    assert (list(found.files), found.notes) == (["a.md"], {})
    with pytest.raises(OSError):
        found.text("a.md")
    held[0] = False
    assert kept.scan().text("a.md") == "# a\n"


class InUse:
    """Notes another program replaces, which Windows opens for nobody
    meanwhile. `left`: how many more times each is refused, by name."""

    def __init__(self, monkeypatch):
        self.left: dict[str, float] = {}
        self.tried: Counter[str] = Counter()
        read_bytes = Path.read_bytes

        def read(path):
            self.tried[path.name] += 1
            if self.left.get(path.name, 0) > 0:
                self.left[path.name] -= 1
                raise PermissionError(13, "in use", path.name)
            return read_bytes(path)

        monkeypatch.setattr(Path, "read_bytes", read)
        monkeypatch.setattr(vaultscan, "_REPLACED_WITHIN", 0.3)


@pytest.mark.parametrize("rel", ["a.md", ".hidden/a.md"])
def test_a_note_that_is_just_being_replaced_is_waited_for(vault, monkeypatch, rel):
    write(vault, rel, "# a\n")
    InUse(monkeypatch).left["a.md"] = 3
    assert vaultscan.Kept(vault).scan().text(rel) == "# a\n"


def test_notes_that_stay_in_use_are_waited_for_together_and_once(vault, monkeypatch):
    """The first of them takes the whole wait: each later one is tried once."""
    names = ("a.md", "b.md", "c.md")
    for name in names:
        write(vault, name, "# One\n")
    kept, in_use = vaultscan.Kept(vault), InUse(monkeypatch)
    in_use.left = dict.fromkeys(names, float("inf"))
    began = time.perf_counter()
    assert kept.scan().notes == {} and time.perf_counter() - began > 0.25
    assert sorted(in_use.tried.values())[:2] == [1, 1], in_use.tried
    for in_use.left["b.md"], found in ((float("inf"), []), (0, ["b.md"])):
        in_use.tried.clear()
        assert list(kept.scan().notes) == found and in_use.tried == dict.fromkeys(names, 1)
    in_use.left["b.md"] = 3
    assert "b.md" in kept.scan().notes


def test_the_manifest_is_read_again_only_when_a_file_that_is_no_note_changed(vault):
    settled(write(vault, "System/machines.toml", 'erudition_version = "1.0.0"\n'))
    kept = vaultscan.Kept(vault)
    first = kept.scan().setup
    assert first.declared.manifest.erudition_version == "1.0.0"
    settled(write(vault, "a.md", "# a\n"))
    assert kept.scan().setup is first
    settled(write(vault, "System/machines.toml", 'erudition_version = "2.0.0"\n'), 50)
    assert kept.scan().setup.declared.manifest.erudition_version == "2.0.0"


def test_threads_that_ask_while_files_change_get_a_state_no_older_than_their_question(vault):
    """Each number is written to `a.md` and then to `b.md`."""
    for name in ("a", "b"):
        write(vault, f"{name}.md", "0")
    kept, done, wrong, written = vaultscan.Kept(vault), threading.Event(), [], [0]

    def replace(name: str, n: int) -> None:
        dailynote.write_atomic(vault, vault / f"{name}.md", str(n))

    def ask() -> None:
        while not done.is_set():
            before = written[0]
            scan = kept.scan()
            if sys.platform == "win32" and len(scan.notes) < 2:
                continue  # Windows opens no file while another is renamed onto it.
            a, b = (int(scan.notes[f"{name}.md"].text) for name in ("a", "b"))
            if min(a, b) < before or set(scan.data) != set(scan.notes) or scan.data["a.md"] != str(a).encode():
                wrong.append((before, a, b))

    askers = [threading.Thread(target=ask) for _ in range(8)]
    for one in askers:
        one.start()
    for n in range(1, 150):
        replace("a", n)
        replace("b", n)
        written[0] = n
    done.set()
    for one in askers:
        one.join(20)
    assert wrong == [] and told(kept.scan()) == told(lint.scan_vault(vault))


def test_those_who_ask_at_once_share_a_walk(vault):
    for n in range(50):
        settled(write(vault, f"{n}.md", "# a\n"))
    kept, together = vaultscan.Kept(vault), threading.Barrier(10)

    def ask() -> None:
        together.wait(10)
        kept.scan(max_age=5)

    askers = [threading.Thread(target=ask) for _ in range(10)]
    for one in askers:
        one.start()
    for one in askers:
        one.join(20)
    assert (kept.walks, kept.files_read) == (1, 50)


# --- the readers -----------------------------------------------------------------------------


@pytest.fixture
def world(tmp_path, monkeypatch) -> Path:
    """`page_world` with files of every odd kind beside its own."""
    vault = page_world.build(tmp_path, monkeypatch)
    project = "---\ntype: project\nrepo: {repo}\n---\n\n## State\nGrowing.\n\n## Objectives\n- [ ] Order seeds\r\n- [x] Dig ✅ 2026-03-09\n"
    write(vault, "01-Projects/Garden/Shed/Shed.md", project.format(repo="https://example.com/me/Tool-Shed.git"))
    write(vault, "01-Projects/Garden/Pond/Pond.md", project.format(repo="Pond"))
    write(vault, "01-Projects/Garden-2/Garden-2.md", project.format(repo="Garden"))
    write(vault, "01-Projects/Bakery/Tart/Tart.md", project.format(repo="Tart"))
    write(vault, "02-Areas/Tart.md", "# A note with a project's name in no zone\n")
    write(vault, "01-Projects/Lower/lower.md", project.format(repo="Lower"))
    write(vault, "01-Projects/Garbled/Garbled.md", b"---\ntype: project\n---\n\xff\n")
    write(vault, "01-Projects/Loose/other.md", project.format(repo="Loose"))
    write(vault, "01-Projects/No-Note/plan.txt", "x")
    write(vault, "Daily/2026-03-09.md", "## Log\r\n- [[Bakery]] Windows wrote this (manual) ^w1\r\n\r\n## Log (pending)\r\n"
                                       "- [[Bakery]] And this (auto:session, acme) ^w2\r\n")
    write(vault, "Daily/2026-03-07.md", b"## Log\n- [[Bakery]] Not UTF-8 \xff (manual)\n")
    write(vault, "Memory/latin.md", b"# Caf\xe9\n")
    write(vault, "Memory/windows.md", "# Two\r\nlines\r\n")
    return vault


def views(vault: Path) -> dict[str, access.AccountView | None]:
    lock = access.load_lock(vault)
    assert isinstance(lock, access.AccessTable)
    return {"personal": None, "acme": access.AccountView("acme", lock, vault)}


def notes_read(vault: Path, view: access.AccountView | None, scan: lint.VaultScan | None) -> dict[str, object]:
    """What each reader of notes says, with the notes from `scan` or, with
    None, read from the disk."""
    config, interface = ui_world.config(), Vault(vault).interface
    view = dataclasses.replace(view, scan=scan) if view else None
    assert interface is not None
    dirs = threadpage.config_dirs(vault, view)
    files = reader._Files(vault, view, scan)
    folders = ["Garden", "Shop-Site", "Tool-Shed", "Pond", "Tart", "Loose", "Lower", "Nowhere"]
    return {
        "projects": access._project_notes(vault, "01-Projects", scan),
        "own projects": view.projects() if view else None,
        "one project": view.project_named("BAKERY") if view else None,
        "log": logline.read_log_lines(vault, interface, None, 14, today=ui_world.NOW.date(), scan=scan),
        "whole log": logline.read_log_lines(vault, interface, {"bakery"}, None, scan=scan),
        "drafts": pending.list_pending(vault, interface, 60, ui_world.NOW.date(), scan),
        "files": (list(files.known.items()), [files.text(rel) for rel in files.known if rel.endswith(".md")]),
        "objectives": [objectives.read(vault, rel, view, scan) for rel in files.known
                       if rel.endswith(".md") and files.readable(rel)],
        "memories": memories.Memories(config, dirs, view, scan=scan).listing(),
        "a folder's project": [getattr(threadpage.project_of(config, str(vault.parent / "code" / name), view, scan), "rel", None)
                               for name in folders],
    }


@pytest.mark.parametrize("viewer", ["personal", "acme"])
def test_each_reader_says_the_same_from_the_kept_notes_as_from_the_disk(world, viewer):
    for name in ("Tool-Shed", "Pond", "Tart", "Loose", "Lower", "Nowhere"):
        (world.parent / "code" / name).mkdir()
    kept, view = vaultscan.Kept(world), views(world)[viewer]
    fresh = notes_read(world, view, None)
    assert notes_read(world, view, kept.scan()) == fresh
    told_of = fresh["a folder's project"]
    assert told_of == (["01-Projects/Garden-2/Garden-2.md", "01-Projects/Bakery/Bakery.md", "01-Projects/Garden/Shed/Shed.md",
                        "01-Projects/Garden/Pond/Pond.md", "01-Projects/Bakery/Tart/Tart.md", None, told_of[6], None] if viewer == "personal"
                       else [None, "01-Projects/Bakery/Bakery.md", None, None, None, None, None, None])


@pytest.mark.parametrize("viewer, bakery", [("personal", None), ("acme", "Bakery")])
@pytest.mark.parametrize("way", list(LINKED))
def test_an_account_may_see_the_same_beside_a_linked_folder_with_the_kept_notes_as_from_the_disk(tmp_path, monkeypatch, way, viewer, bakery):
    """A is a project of the personal account and B is acme's. A note behind
    a link is no second one of its name, which would hide both."""
    vault = page_world.build(tmp_path, monkeypatch)
    write(vault, "../outside/Bakery.md", "# Another\n")
    projects = {"A": "01-Projects/Garden", "B": "01-Projects/Bakery"}
    for rel, to in LINKED[way].items():
        folder, name = rel.split("/")
        ui_world.link(vault / projects[folder] / name, (vault / projects.get(to, to)).resolve())
    view = views(vault)[viewer]

    def seen(scan: vaultscan.Scan | None) -> dict[str, object]:
        account = dataclasses.replace(view, scan=scan) if view else None
        files = reader._Files(vault, account, scan)
        return {"project notes": access._project_notes(vault, "01-Projects", scan), "projects": account and account.projects(),
                "bakery": account and account.project_named("BAKERY"), "notes": [(rel, files.readable(rel)) for rel in files.known]}

    found = seen(None)
    assert seen(vaultscan.Kept(vault).scan()) == found and found["bakery"] == bakery
    assert found["project notes"] == ["01-Projects/Bakery/Bakery.md", "01-Projects/Garden/Garden.md"]
    assert not any("/on" in rel or "/back" in rel for rel, _ in found["notes"])


# --- what access decides ------------------------------------------------------------------------


class Projects:
    """Random project folders of every kind: one or two levels down, in a dot
    folder, behind a link that leads to another zone or out of the vault,
    empty, one name in two zones and one name in several spellings."""

    NAMES = ("Bakery", "bakery", "Garden", "Tart", "Caf\u00e9", "Cafe\u0301", ".Shed", "Stra\u00dfe", "STRASSE")
    NOTES = ("---\ntype: project\n---\n", "---\r\ntype: project\r\n---\r\n", "\ufeff---\ntype: project\n---\n", "---\ntype: note\n---\n", "# None\n")

    def __init__(self, vault: Path, seed: int):
        self.vault, self.random, self.made = vault, random.Random(seed), 0

    def _some(self, *of: str) -> str:
        return self.random.choice(of or self.NAMES)

    def _folder(self) -> Path:
        top = self._some("01-Projects", "01-Projects", "01-Projects", "02-Areas", ".elsewhere", "../outside")
        return self.vault / top / "/".join(self._some() for _ in range(self.random.choice([1, 1, 2])))

    def note(self) -> None:
        folder = self._folder()
        write(folder, f"{folder.name}.md", self.random.choice([*(note.encode() for note in self.NOTES), b"---\ntype: project\n---\n\xff"]))

    def note_of_the_name(self) -> None:
        write(self._folder(), f"{self._some()}.md", "# Another\n")

    def empty_folder(self) -> None:
        self._folder().mkdir(parents=True, exist_ok=True)

    def link(self) -> None:
        """A folder, a note or a name that leads nowhere."""
        self.made += 1
        place, target = self._folder(), self._folder()
        kind = self._some("folder", "folder", "note", "nowhere")
        if kind != "folder" and sys.platform == "win32":
            return
        if kind != "folder":
            place, target = place / f"{place.name}.md", target / f"{target.name}.md" if kind == "note" else target / f"none-{self.made}.md"
        if os.path.lexists(place) or (kind != "nowhere" and not target.exists()) or place.resolve().is_relative_to(target.resolve()):
            return
        place.parent.mkdir(parents=True, exist_ok=True)
        ui_world.link(place, target)

    def gone(self) -> None:
        folder = self._folder()
        if folder.is_symlink():
            folder.unlink()
        elif folder.is_dir():
            shutil.rmtree(folder)

    def other_zones_gone(self) -> None:
        """Else every name is soon in two zones, and none is a project."""
        for top in ("02-Areas", ".elsewhere", "../outside"):
            shutil.rmtree(self.vault / top, ignore_errors=True)

    def take(self) -> str:
        step = self.random.choice([self.note, self.note, self.note, self.link, self.link, self.note_of_the_name, self.empty_folder, self.gone,
                                   self.other_zones_gone])
        with contextlib.suppress(FileExistsError, FileNotFoundError, NotADirectoryError):
            step()
        return step.__name__


def with_more_projects(view: access.AccountView) -> access.AccountView:
    """acme's zone claims projects of several names, each in one spelling."""
    zones = {id: dataclasses.replace(zone, notes=tuple(f"01-Projects/{name}" for name in ("Bakery", "Garden", "Tart", "Caf\u00e9", ".Shed", "STRASSE")))
             if id == "professional/acme" else zone for id, zone in view.table.zones.items()}
    return dataclasses.replace(view, table=dataclasses.replace(view.table, zones=zones))


@pytest.mark.parametrize("seed", range(6))
def test_access_decides_the_same_with_a_kept_scan_as_from_the_disk(tmp_path, monkeypatch, seed):
    """After each of many changes under one `Kept`: which notes are projects,
    which an account may log to, and which note a project's name means."""
    vault = page_world.build(tmp_path, monkeypatch)
    kept, steps, acme = vaultscan.Kept(vault), Projects(vault, seed), views(vault)["acme"]
    assert acme is not None
    view, answers, names = with_more_projects(acme), Counter(), ("Bakery", "Garden", "Tart", "Cafe\u0301", ".Shed", "STRASSE", "Nowhere")

    def decided(scan: vaultscan.Scan | None) -> dict[str, object]:
        seeing = dataclasses.replace(view, scan=scan)
        notes = {name: (threadpage._project_note(scan, viewer, "01-Projects", name) if scan
                        else projectnote.project_note(vault, viewer, "01-Projects", name)) for viewer in (view, None) for name in names}
        return {"project notes": [access._project_notes(vault, root, scan) for root in ("01-Projects", "/01-Projects/", "01-projects", "Nowhere")],
                "projects": seeing.projects(), "named": [seeing.project_named(name) for name in names],
                "notes": {name: note and (note.rel, note.frontmatter) for name, note in notes.items()}}

    for n in range(60):
        step, scan = steps.take(), kept.scan()
        fresh = decided(None)
        assert decided(scan) == fresh, f"step {n}: {step}"
        answers.update([tuple(fresh["projects"])])
    assert len(answers) >= 3, answers
