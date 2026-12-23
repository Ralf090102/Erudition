"""The vault as a page server keeps it (`vaultscan.Kept`, v21/02), held to a
fresh `lint.scan_vault` after every change."""

from __future__ import annotations

import os
import random
import shutil
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from erudition import lint, vaultscan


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
        return sorted(path for path in self.vault.rglob("*") if path.is_file())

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

    def take(self) -> str:
        step = self.random.choice([self.write, self.write, self.rename, self.delete, self.edit_same_size, self.edit_same_size, self.move_folder])
        step()
        return step.__name__


def test_it_is_a_fresh_scan_after_each_of_500_random_changes(vault):
    kept, steps = vaultscan.Kept(vault), Steps(vault, 21)
    for n in range(500):
        step = steps.take()
        assert told(kept.scan()) == told(lint.scan_vault(vault)), f"step {n}: {step}"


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


@pytest.mark.parametrize("tick, waits", [(2.0, 2.1), (0.0156, 0.06)])
def test_a_second_write_of_the_same_size_in_the_same_tick_is_seen(vault, monkeypatch, tick, waits):
    """A file system whose times move in steps of 2 s (FAT) or 15.6 ms
    (Windows), and that has no time of the last change of any kind (Windows'
    is the file's creation). `lint._walk` stands in for it: it gives this
    machine's files with their times rounded down."""
    walk, step = lint._walk, int(tick * 1e9)

    def coarse(folder):
        for rel, full, stat in walk(folder):
            at = stat.st_mtime_ns // step * step
            yield rel, full, SimpleNamespace(st_mtime=at / 1e9, st_mtime_ns=at, st_size=stat.st_size, st_ctime_ns=0)

    monkeypatch.setattr(lint, "_walk", coarse)
    kept, n, until = vaultscan.Kept(vault), 0, time.monotonic() + 2 * tick
    while n < 20 or time.monotonic() < until:
        n += 1
        write(vault, "a.md", f"{n:06}")
        assert kept.scan().notes["a.md"].text == f"{n:06}"
    time.sleep(waits)
    kept.scan()
    read = kept.files_read
    assert kept.scan().notes["a.md"].text == f"{n:06}" and kept.files_read == read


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
        os.replace(write(vault, f".{name}.tmp", str(n)), vault / f"{name}.md")

    def ask() -> None:
        while not done.is_set():
            before = written[0]
            scan = kept.scan()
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
