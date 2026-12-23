"""Regression tests for the v4 bug sweep (findings on the v4 diff)."""

from __future__ import annotations

import contextlib
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from erudition import bootstrap, dailynote, logline, pending, state
from erudition.interface import load_interface
from erudition.logline import Draft
from erudition.manifest import load_manifest

INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:*"]
"""


def _write(vault: Path, rel: str, text: str) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_index_holds_the_newest_text_when_another_write_lands_after_the_lock(server, vault_path, monkeypatch):
    """Writer A releases the lock, writer B rewrites the note, then A updates
    the search index: the index must not pair A's text with B's mtime."""
    _write(vault_path, "03-Resources/X.md", "# X\n\nfirst version\n")
    real_lock = logline.vault_lock

    @contextlib.contextmanager
    def lock_then_other_writer(vault):
        with real_lock(vault):
            yield
        (vault_path / "03-Resources/X.md").write_text("# X\n\nwombat from writer B\n", encoding="utf-8")

    monkeypatch.setattr(logline, "vault_lock", lock_then_other_writer)
    server.write_note("03-Resources/X.md", "# X\n\nquokka from writer A\n", overwrite=True)
    monkeypatch.setattr(logline, "vault_lock", real_lock)

    assert "03-Resources/X.md" in server.search_notes("wombat")


def test_dailynote_read_retries_while_a_rename_is_in_flight(tmp_path, monkeypatch):
    note = tmp_path / "a.md"
    note.write_bytes(b"one\r\ntwo\r\n")
    real_open = Path.open
    calls = {"n": 0}

    def flaky_open(self, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise PermissionError(13, "in use")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", flaky_open)
    assert dailynote.read(note) == ("one\ntwo\n", "\r\n")


def test_resolve_pending_keeps_what_it_wrote_when_a_later_file_fails(vault_path, monkeypatch):
    _write(vault_path, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')
    _write(vault_path, "System/note-interface.toml", INTERFACE)
    _write(vault_path, "01-Projects/Alpha/Alpha.md", "---\ntype: project\n---\n")
    interface = load_interface(vault_path, load_manifest(vault_path))
    pending.add_pending(vault_path, interface, Draft("Alpha", "first", source="auto:x", id="a1", date="2026-12-04"))
    pending.add_pending(vault_path, interface, Draft("Alpha", "second", source="auto:x", id="b2", date="2026-12-05"))
    import datetime as dt

    real_write = pending._write

    def fail_on_second(vault, target, text, newline):
        if target.name == "2026-12-05.md":
            raise PermissionError(13, "held open by another program")
        real_write(vault, target, text, newline)

    monkeypatch.setattr(pending, "_write", fail_on_second)
    report = pending.resolve_pending(vault_path, interface, discard=["all"], today=dt.date(2026, 12, 6))

    assert report.discarded == ["a1"]
    assert any("2026-12-05" in u for u in report.unreadable), report.unreadable
    assert state.load(vault_path)["sessions"]["a1"]["status"] == "discarded"


def test_write_atomic_keeps_a_symlinked_note_a_symlink(tmp_path):
    real = _write(tmp_path, "elsewhere/real.md", "old\n")
    link = tmp_path / "vault" / "note.md"
    link.parent.mkdir()
    try:
        os.symlink(real, link)
    except OSError:
        pytest.skip("this OS user can't create symlinks")
    dailynote.write_atomic(tmp_path / "vault", link, "new\n", newline="")
    assert link.is_symlink()
    assert real.read_text(encoding="utf-8") == "new\n"


def test_a_permission_error_is_not_reported_as_the_writer_lock(server, vault_path, monkeypatch):
    _write(vault_path, "03-Resources/X.md", "# X\n")

    def denied(*args, **kwargs):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(dailynote, "write_atomic", denied)
    result = server.write_note("03-Resources/X.md", "# X\n\nnew\n", overwrite=True)
    assert "locked by another Erudition writer" not in result, result
    assert result.startswith("Nothing written: 03-Resources/X.md") and "Access is denied" in result, result


def test_a_stalled_mklink_is_an_oserror(tmp_path, monkeypatch):
    def stalled(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 30)

    monkeypatch.setattr(bootstrap, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(bootstrap.programs, "require", lambda name, path=None: name)
    monkeypatch.setattr(subprocess, "run", stalled)
    with pytest.raises(OSError, match="mklink /J timed out"):
        bootstrap._make_link(tmp_path / "link", tmp_path)
