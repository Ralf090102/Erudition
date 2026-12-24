"""v4/08: notes are replaced in one rename, so a reader never sees a torn file."""

from __future__ import annotations

import os
import threading
import time

import pytest

from erudition import dailynote


def test_the_note_holds_old_or_new_text_at_every_moment(tmp_path, monkeypatch):
    target = tmp_path / "Daily" / "note.md"
    target.parent.mkdir()
    target.write_text("old text\n", encoding="utf-8")
    seen = []
    real_replace = os.replace

    def watching_replace(src, dst):
        seen.append((target.read_text(encoding="utf-8"), open(src, encoding="utf-8").read()))
        real_replace(src, dst)

    monkeypatch.setattr(dailynote.os, "replace", watching_replace)
    dailynote.write_atomic(tmp_path, target, "new text\n", newline="")

    assert seen == [("old text\n", "new text\n")]
    assert target.read_text(encoding="utf-8") == "new text\n"
    assert [p.name for p in target.parent.iterdir()] == ["note.md"]
    assert [p.name for p in (tmp_path / ".erudition").iterdir()] == [".gitignore"]


def test_newlines_round_trip(tmp_path):
    target = tmp_path / "n.md"
    target.write_bytes(b"a\r\nb\r\n")
    text, newline = dailynote.read(target)
    assert (text, newline) == ("a\nb\n", "\r\n")
    dailynote.write_atomic(tmp_path, target, (text + "c\n").replace("\n", newline), newline="")
    assert target.read_bytes() == b"a\r\nb\r\nc\r\n"


def test_a_failed_write_leaves_the_note_and_no_temp_file(tmp_path, monkeypatch):
    target = tmp_path / "n.md"
    target.write_text("kept\n", encoding="utf-8")

    def refuse(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(dailynote.os, "replace", refuse)
    with pytest.raises(OSError):
        dailynote.write_atomic(tmp_path, target, "lost\n")
    assert target.read_text(encoding="utf-8") == "kept\n"
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == [".gitignore", "n.md"]


def test_a_write_removes_what_a_killed_one_left_an_hour_ago_and_nothing_else(tmp_path):
    """By the clock of the disk they are on, which stamps the write as well."""
    workdir = dailynote.ensure_workdir(tmp_path / ".erudition")
    ages = {".write-1-1.erudition.tmp": 3700, ".write-2-1.erudition.tmp": 3500, ".mirror-3-1.erudition.tmp": 3700,
            "deny-acme.json": 3700, ".write-notes.md": 3700}
    for name, age in ages.items():
        (workdir / name).write_text("left", encoding="utf-8")
        os.utime(workdir / name, (time.time() - age,) * 2)
    dailynote.write_atomic(tmp_path, tmp_path / "Note.md", "new\n")
    assert {p.name for p in workdir.iterdir()} == {".gitignore", *ages} - {".write-1-1.erudition.tmp"}
    assert (tmp_path / "Note.md").read_text(encoding="utf-8") == "new\n"


def test_a_leftover_that_cant_be_removed_costs_no_write(tmp_path, monkeypatch):
    """Another program has it open, or another session removed it first."""
    left = dailynote.ensure_workdir(tmp_path / ".erudition") / ".write-1-1.erudition.tmp"
    left.write_text("left", encoding="utf-8")
    os.utime(left, (0, 0))
    unlink = type(left).unlink

    def held(self, missing_ok=False):
        if self == left:
            raise PermissionError(13, "Permission denied", str(self))
        unlink(self, missing_ok)

    monkeypatch.setattr(type(left), "unlink", held)
    dailynote.write_atomic(tmp_path, tmp_path / "Note.md", "new\n")
    assert (tmp_path / "Note.md").read_text(encoding="utf-8") == "new\n" and left.exists()


def test_a_reader_looping_during_rewrites_never_sees_a_torn_note(tmp_path):
    target = tmp_path / "n.md"
    full = "---\ntype: daily\n---\n" + "line\n" * 2000
    target.write_text(full, encoding="utf-8")
    stop = threading.Event()
    torn = []

    def read():
        while not stop.is_set():
            try:
                text = target.read_text(encoding="utf-8")
            except PermissionError:
                continue  # platform: Windows, the rename in progress
            if text not in (full, full + "x\n"):
                torn.append(len(text))

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        for i in range(200):
            dailynote.write_atomic(tmp_path, target, full + ("x\n" if i % 2 else ""), newline="")
    finally:
        stop.set()
        reader.join(10)
    assert torn == []


@pytest.mark.parametrize("text", ["", "[]", "{torn", "[" * 200_000, '{"a":' * 200_000])
def test_a_file_without_a_json_object_reads_as_empty(tmp_path, text):
    path = tmp_path / "record.json"
    path.write_text(text, encoding="utf-8")
    assert dailynote.read_json(path) == {}
