"""v4/02: every Erudition writer to a vault note takes the one per-vault lock.

Each interleaving test pauses `append_log_line` between its read and its write
of the Daily note (the monkeypatched `dailynote.insert_log_line`), runs an MCP writer on
the same note during the pause, and checks no acknowledged write was lost.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from erudition import dailynote, logline, upgrade
from erudition.manifest import machine_name

# Real processes, locks and timing: never two of this group at once under xdist (v12 D8).
pytestmark = pytest.mark.xdist_group("serial-locks")

INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual"]
"""
DAY = "2026-12-05"
DAILY = "Daily/2026-12/2026-12-05.md"
BODY = "---\ntype: daily\n---\n\n# 2026-12-05\n\n## Log\n- [[Alpha]] first (manual)\n\n## Notes\nmarker\n"
LOCKED = f"Nothing written: {DAILY} is locked by another Erudition writer (.erudition/log.lock). Try again."


def _write(vault, rel, text):
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def daily_server(server, vault_path):
    _write(vault_path, "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n')
    _write(vault_path, "System/note-interface.toml", INTERFACE)
    _write(vault_path, "01-Projects/Alpha/Alpha.md", "---\ntype: project\n---\n")
    _write(vault_path, DAILY, BODY)
    return server


def _daily(vault_path) -> str:
    return (vault_path / DAILY).read_text(encoding="utf-8")


def _during_paused_log(server, monkeypatch, writer):
    """Start append_log_line("paused line"), run `writer` while it sits
    between its read and its write, return (log result, writer result)."""
    real_insert = dailynote.insert_log_line
    reading_done = threading.Event()

    def slow_insert(text, line):
        reading_done.set()
        time.sleep(0.4)
        return real_insert(text, line)

    monkeypatch.setattr(dailynote, "insert_log_line", slow_insert)
    results = {}
    log = threading.Thread(target=lambda: results.setdefault("log", server.append_log_line("Alpha", "paused line", date=DAY)))
    log.start()
    assert reading_done.wait(5)
    results["writer"] = writer()
    log.join(10)
    return results["log"], results["writer"]


def test_append_to_note_and_log_line_both_survive(daily_server, vault_path, monkeypatch):
    log, wrote = _during_paused_log(daily_server, monkeypatch, lambda: daily_server.append_to_note(DAILY, "appended text\n"))

    assert log.startswith("Logged") and wrote.startswith("Written")
    text = _daily(vault_path)
    assert "paused line" in text and "appended text" in text


def test_str_replace_and_log_line_both_survive(daily_server, vault_path, monkeypatch):
    log, wrote = _during_paused_log(
        daily_server, monkeypatch, lambda: daily_server.str_replace_in_note(DAILY, "marker", "replaced marker")
    )

    assert log.startswith("Logged") and wrote.startswith("Written")
    text = _daily(vault_path)
    assert "paused line" in text and "replaced marker" in text


def test_write_note_result_is_a_serial_order(daily_server, vault_path, monkeypatch):
    new = "---\ntype: daily\n---\n\n# 2026-12-05\n\n## Log\n- [[Alpha]] rewritten (manual)\n"
    log, wrote = _during_paused_log(daily_server, monkeypatch, lambda: daily_server.write_note(DAILY, new, overwrite=True))

    assert log.startswith("Logged") and wrote.startswith("Written")
    after_log = dailynote.insert_log_line(new, logline.format_line("Alpha", "paused line"))
    assert _daily(vault_path) in (new, after_log)


@pytest.fixture
def held_lock(vault_path, monkeypatch):
    lock = vault_path / ".erudition" / logline.LOCK_NAME
    lock.parent.mkdir(exist_ok=True)
    lock.write_text("999")
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.05)
    return lock


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.write_note(DAILY, "new\n", overwrite=True),
        lambda s: s.append_to_note(DAILY, "more\n"),
        lambda s: s.str_replace_in_note(DAILY, "marker", "other"),
    ],
    ids=["write_note", "append_to_note", "str_replace_in_note"],
)
def test_a_held_lock_writes_nothing_and_says_so(daily_server, vault_path, held_lock, call):
    assert call(daily_server) == LOCKED
    assert _daily(vault_path) == BODY


def test_resolve_pending_under_a_held_lock_changes_nothing(daily_server, vault_path, held_lock):
    assert daily_server.resolve_pending(approve=["all"]) == f"Nothing changed: Log lock {held_lock} held for over 0s. Try again."
    assert _daily(vault_path) == BODY


def test_dry_run_takes_no_lock(daily_server, held_lock):
    assert daily_server.append_to_note(DAILY, "more\n", dry_run=True).startswith("Dry run")


def test_memory_index_append_waits_for_the_lock(server, vault_path, monkeypatch):
    lock = vault_path / ".erudition" / logline.LOCK_NAME
    lock.parent.mkdir(exist_ok=True)
    lock.write_text("999")
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.05)

    with pytest.raises(TimeoutError):
        server._append_index_entry("Memory/MEMORY.md", "Title", "user_x.md", "hook")
    assert not (vault_path / "Memory/MEMORY.md").exists()


def test_vault_lock_is_reentrant_across_writers(tmp_path):
    with logline.vault_lock(tmp_path):
        with logline.vault_lock(tmp_path):
            assert (tmp_path / ".erudition" / logline.LOCK_NAME).exists()
    assert not (tmp_path / ".erudition" / logline.LOCK_NAME).exists()


def test_a_held_lock_is_refreshed_so_it_never_turns_stale(tmp_path, monkeypatch):
    """A writer that holds the lock past the stale age keeps it: a second
    writer waits and times out instead of taking it over. The lock is made old
    by hand, so a machine that gives the holder's thread no turn for a while
    only takes longer."""
    lock, stale = tmp_path / ".erudition" / logline.LOCK_NAME, logline._STALE_LOCK_SECONDS
    monkeypatch.setattr(logline, "_STALE_LOCK_SECONDS", 0.3)
    held, release = threading.Event(), threading.Event()

    def holder():
        with logline.vault_lock(tmp_path):
            held.set()
            release.wait(120)

    thread = threading.Thread(target=holder, daemon=True)
    thread.start()
    assert held.wait(30)
    try:
        for _ in range(3):
            old, until = time.time() - 2 * stale, time.monotonic() + 30
            os.utime(lock, (old, old))
            while lock.stat().st_mtime < old + stale and time.monotonic() < until:
                time.sleep(0.02)
            assert lock.stat().st_mtime > old + stale
        monkeypatch.setattr(logline, "_STALE_LOCK_SECONDS", stale)
        monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.2)
        with pytest.raises(TimeoutError):
            with logline.vault_lock(tmp_path):
                pass
    finally:
        release.set()
        thread.join(30)
    assert not lock.exists()


def test_a_held_lock_is_refreshed_twice_before_it_would_turn_stale(tmp_path):
    waited: list[float] = []

    class Released(threading.Event):
        def wait(self, timeout=None):
            waited.append(timeout)
            return True

    logline._refresh_while_held(tmp_path / logline.LOCK_NAME, Released())
    assert 0 < 2 * waited[0] < logline._STALE_LOCK_SECONDS


def test_stale_takeover_puts_back_a_lock_that_turned_out_fresh(tmp_path):
    lock = tmp_path / "log.lock"
    lock.write_text("123", encoding="utf-8")
    logline._take_over(lock)
    assert lock.read_text(encoding="utf-8") == "123"
    assert list(tmp_path.iterdir()) == [lock]


def _next_fd() -> int:
    """The fd number the next open gets: the lowest free one, so it moves
    when a call leaves an fd open."""
    fd = os.open(os.devnull, os.O_RDONLY)
    os.close(fd)
    return fd


def test_stale_takeover_removes_a_stale_lock(tmp_path):
    lock = tmp_path / "log.lock"
    lock.write_text("123", encoding="utf-8")
    old = time.time() - logline._STALE_LOCK_SECONDS - 5
    os.utime(lock, (old, old))
    before = _next_fd()
    logline._take_over(lock)
    assert list(tmp_path.iterdir()) == []
    assert _next_fd() == before


def _record_moves_of(lock, monkeypatch):
    moved = []
    real_replace, real_rename, real_unlink = os.replace, os.rename, type(lock).unlink

    def replace(src, dst, *a, **k):
        if os.fspath(src) == os.fspath(lock):
            moved.append("replace")
        return real_replace(src, dst, *a, **k)

    def rename(src, dst, *a, **k):
        if os.fspath(src) == os.fspath(lock):
            moved.append("rename")
        return real_rename(src, dst, *a, **k)

    def unlink(self, *a, **k):
        if os.fspath(self) == os.fspath(lock):
            moved.append("unlink")
        return real_unlink(self, *a, **k)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(os, "rename", rename)
    monkeypatch.setattr(type(lock), "unlink", unlink)
    return moved


def test_stale_takeover_never_moves_or_removes_a_fresh_lock(tmp_path, monkeypatch):
    lock = tmp_path / "log.lock"
    lock.write_text("123", encoding="utf-8")
    moved = _record_moves_of(lock, monkeypatch)
    logline._take_over(lock)
    assert moved == []
    assert lock.read_text(encoding="utf-8") == "123"
    assert list(tmp_path.iterdir()) == [lock]


def test_stale_takeover_leaves_the_lock_to_a_takeover_in_progress(tmp_path):
    lock = tmp_path / "log.lock"
    lock.write_text("123", encoding="utf-8")
    old = time.time() - logline._STALE_LOCK_SECONDS - 5
    os.utime(lock, (old, old))
    guard = tmp_path / "log.lock.takeover"
    guard.write_text("456", encoding="utf-8")
    logline._take_over(lock)
    assert lock.exists() and guard.exists()


def test_an_old_lock_that_cant_be_removed_is_waited_for_with_pauses(tmp_path, monkeypatch):
    """One that a program has open, on Windows; elsewhere that keeps nobody from deleting it, but a folder does. Without
    the pauses there were 13,000 tries a second."""
    lock, tries = tmp_path / "log.lock", []
    lock.touch() if sys.platform == "win32" else lock.mkdir()
    os.utime(lock, (time.time() - 3600,) * 2)
    take_over = logline._take_over
    monkeypatch.setattr(logline, "_take_over", lambda path: (tries.append(1), take_over(path)))
    with lock.open() if sys.platform == "win32" else contextlib.nullcontext(), pytest.raises(TimeoutError), logline.file_lock(lock, 0.5):
        pass
    assert 1 <= len(tries) <= 60


def test_a_short_wait_ends_though_a_takeover_died_too(tmp_path):
    lock = tmp_path / "log.lock"
    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait()
    lock.write_text(f"{ended.pid} {machine_name()}", encoding="utf-8")
    (tmp_path / "log.lock.takeover").write_text("", encoding="utf-8")
    begun = time.monotonic()
    with pytest.raises(TimeoutError), logline.file_lock(lock, wait=0.2):
        pass
    assert time.monotonic() - begun < 8


def test_stale_takeover_clears_a_guard_left_by_a_dead_takeover(tmp_path):
    lock = tmp_path / "log.lock"
    lock.write_text("123", encoding="utf-8")
    old = time.time() - logline._STALE_LOCK_SECONDS - 5
    os.utime(lock, (old, old))
    guard = tmp_path / "log.lock.takeover"
    guard.write_text("456", encoding="utf-8")
    os.utime(guard, (old, old))
    logline._take_over(lock)
    logline._take_over(lock)
    assert list(tmp_path.iterdir()) == []


# --- a lock whose holder died is taken over at once (backlog, from v4/04) ----


def _exited_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait(timeout=30)
    return proc.pid


@pytest.fixture
def sleeper():
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    yield proc.pid
    proc.kill()
    proc.wait(timeout=10)


def _leave_lock(vault, content: str):
    lock = vault / ".erudition" / logline.LOCK_NAME
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(content, encoding="utf-8")
    return lock


def test_the_lock_names_its_holder(tmp_path):
    before = _next_fd()
    with logline.vault_lock(tmp_path):
        content = (tmp_path / ".erudition" / logline.LOCK_NAME).read_text(encoding="utf-8")
    assert content == f"{os.getpid()} {machine_name()}"
    assert _next_fd() == before


def test_releasing_retries_a_refused_delete_and_never_removes_the_next_holders_lock(tmp_path, monkeypatch):
    """The refused delete stands in for Windows, where a waiter reading the
    holder keeps the file open; the re-created file stands in for another
    writer taking the lock right after the release."""
    lock = tmp_path / "log.lock"
    lock.write_text("1 here", encoding="utf-8")
    real_unlink = type(lock).unlink
    calls = []

    def unlink(self, *a, **k):
        calls.append(self)
        if len(calls) == 1:
            raise PermissionError("in use")
        real_unlink(self, *a, **k)
        if len(calls) == 2:
            self.write_text("2 next", encoding="utf-8")

    monkeypatch.setattr(type(lock), "unlink", unlink)
    logline._remove_lock(lock)
    assert len(calls) == 2
    assert lock.read_text(encoding="utf-8") == "2 next"


def test_a_lock_whose_holder_died_is_taken_over_at_once(tmp_path, monkeypatch):
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 20.0)
    _leave_lock(tmp_path, f"{_exited_pid()} {machine_name()}")
    start = time.monotonic()
    with logline.vault_lock(tmp_path):
        pass
    assert time.monotonic() - start < 10


@pytest.mark.parametrize(
    "holder",
    [
        pytest.param(lambda live: f"{live} {machine_name()}", id="live holder"),
        pytest.param(lambda live: f"{_exited_pid()} another-host", id="dead pid on another host"),
        pytest.param(lambda live: f"{_exited_pid()}", id="0.5.3 lock without a host"),
        pytest.param(lambda live: "", id="holder not written yet"),
    ],
)
def test_a_lock_not_known_dead_waits_for_the_stale_age(tmp_path, monkeypatch, sleeper, holder):
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.5)
    lock = _leave_lock(tmp_path, holder(sleeper))
    with pytest.raises(TimeoutError):
        with logline.vault_lock(tmp_path):
            pass
    assert lock.exists()


def test_pid_alive(sleeper):
    assert logline._pid_alive(os.getpid())
    assert logline._pid_alive(sleeper)
    assert not logline._pid_alive(_exited_pid())
    if sys.platform != "win32":  # pid 1 is root's: os.kill refuses a non-root caller, and the holder still counts
        assert logline._pid_alive(1)


@pytest.mark.skipif(sys.platform != "win32", reason="elsewhere a child counts until it is waited for")
@pytest.mark.parametrize("alive", [logline._pid_alive, upgrade._alive])
def test_a_process_counts_until_it_let_go_of_everything(alive):
    """Windows knows a process's exit code while it still holds its files, its
    port and its memory. `poll` asks for its real end."""
    for _ in range(3):
        process = subprocess.Popen([sys.executable, "-c", "held = b'x' * 400_000_000"])
        while alive(process.pid):
            pass
        assert process.poll() == 0


def test_windows_refusals_are_retried_then_surface(tmp_path, monkeypatch):
    """PermissionError stands in for Windows refusing an O_EXCL create while
    the last holder's delete is pending, a delete while a waiter holds the
    lock open, and a read while a rename is in flight. It proves the retry
    and the give-up, not that Windows raises exactly there."""
    path = tmp_path / "log.lock"
    real_open = os.open
    refusals = [1]

    def refusing_open(file, *args, **kwargs):
        if str(file) == str(path) and refusals[0]:
            refusals[0] -= 1
            raise PermissionError(13, "delete pending")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(os, "open", refusing_open)
    with logline.file_lock(path):
        assert path.exists() and refusals == [0]
    monkeypatch.setattr(logline, "_LOCK_TIMEOUT_SECONDS", 0.0)
    refusals[0] = 10**6
    with pytest.raises(PermissionError):
        with logline.file_lock(path):
            pass

    lock = tmp_path / "held.lock"
    lock.write_text("1 here", encoding="utf-8")
    monkeypatch.setattr(logline, "_REMOVE_RETRY_SECONDS", 0.0)
    monkeypatch.setattr(type(lock), "unlink", lambda self, *a, **k: (_ for _ in ()).throw(PermissionError("in use")))
    logline._remove_lock(lock)
    assert lock.exists()

    monkeypatch.setattr(dailynote, "_REPLACE_RETRY_SECONDS", 0.0)
    monkeypatch.setattr(type(lock), "open", lambda self, *a, **k: (_ for _ in ()).throw(PermissionError("renaming")))
    with pytest.raises(PermissionError, match="renaming"):
        dailynote.read(lock)


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_stale_lock_is_taken_over(tmp_path):
    path = write(tmp_path / "x.lock", "999999")
    old = time.time() - 3600
    os.utime(path, (old, old))
    with logline.file_lock(path):
        assert path.read_text() != "999999"
    assert not path.exists() and list(tmp_path.iterdir()) == []
