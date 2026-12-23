"""The vault as a page server keeps it (`vaultscan.Kept`, v21/02), held to a
fresh `lint.scan_vault` after every change."""

from __future__ import annotations

import dataclasses
import os
import random
import shutil
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import page_world
import ui_world
from erudition import access, lint, logline, memories, objectives, pending, reader, threadpage, vaultscan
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
