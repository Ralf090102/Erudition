"""A merge that ended half-way through its checkout (its time limit, a crash, a
kill) leaves notes missing or cut off, and no MERGE_HEAD. The next commit must
not hold that, and nothing somebody typed may go with it."""

from __future__ import annotations

import subprocess
import sys

import pytest

from test_git_sync import _commit_all, _write, git, machines  # noqa: F401
from test_syncing import MANIFEST, _head, _merging, session, world  # noqa: F401
from test_sync_safety import _vault_hook

from erudition import catchup, git_utils, syncing

OLD = {name: "".join(f"{name} {n}\n" for n in range(1, 11)) for name in ("missing", "cut", "whole", "gone", "both")}
THEIRS = {name: OLD[name].replace(" 2\n", " two\n") for name in ("missing", "cut", "whole", "both")}
NEW = {name: f"{name} one\n{name} two\n" for name in ("new", "new-cut", "new-empty")}
MINE = OLD["both"].replace(" 9\n", " nine\n")
MERGED = THEIRS["both"].replace(" 9\n", " nine\n")


def _note(name):
    return f"Notes/{name}.md"


def _read(repo, name):
    path = repo / _note(name)
    return path.read_bytes().decode().replace("\r\n", "\n") if path.exists() else None


@pytest.fixture
def behind(world):  # noqa: F811
    """Vault `b` pushed changes that `a`, with a commit of its own, lacks."""
    a, b = world["a"], world["b"]
    for name, text in OLD.items():
        _write(b, _note(name), text)
    _commit_all(b, "old")
    git(b, "push", "-q")
    git(a, "pull", "-q")
    for name, text in {**THEIRS, **NEW}.items():
        _write(b, _note(name), text)
    (b / _note("gone")).unlink()
    _commit_all(b, "theirs")
    git(b, "push", "-q")
    _write(a, _note("both"), MINE)
    _commit_all(a, "mine")
    return world


def _half_checked_out(a):
    """What a killed `git merge` leaves in the work tree, every case at once."""
    (a / _note("missing")).unlink()
    (a / _note("gone")).unlink()
    for name, text in (("cut", THEIRS["cut"][:21]), ("whole", THEIRS["whole"]), ("both", MERGED[:-5]),
                       ("new", NEW["new"]), ("new-cut", NEW["new-cut"][:9]), ("new-empty", "")):
        (a / _note(name)).write_bytes(text.encode())


class Killed(BaseException):
    """Stands in for the whole process dying: no handler of ours runs."""


@pytest.fixture
def cut_off(behind, monkeypatch):
    """`cut_off(died, then)` makes the next merge end half-way: past its limit,
    or with the process. Stands in for git's own kill; `then` runs after it."""
    def arrange(died=False, then=lambda: None):
        a, real, left = behind["a"], git_utils.run_git, [1]

        def run(repo, *args, **more):
            if "merge" in args and "--abort" not in args and left:
                left.clear()
                _half_checked_out(a)
                then()
                raise Killed if died else subprocess.TimeoutExpired("git", 60)
            return real(repo, *args, **more)

        monkeypatch.setattr(git_utils, "run_git", run)
        if died:
            with pytest.raises(Killed):
                syncing.sync(behind["A"])
    return arrange


def _all_came_in(world):  # noqa: F811
    a = world["a"]
    assert {name: _read(a, name) for name in (*THEIRS, *NEW, "gone")} == {**THEIRS, **NEW, "both": MERGED, "gone": None}
    assert git(a, "status", "--porcelain").stdout == "" and _head(a) == _head(world["remote"], "main")


def _as_before_the_merge(a):
    assert git(a, "status", "--porcelain").stdout == ""
    assert {name: _read(a, name) for name in (*OLD, *NEW)} == {**OLD, "both": MINE, **dict.fromkeys(NEW)}


def test_a_merge_past_its_limit_is_undone_and_the_next_sync_brings_it_in(behind, cut_off):
    cut_off()

    result = syncing.sync(behind["A"])

    assert result.state == "failed" and "it timed out" in result.lines[0]
    _as_before_the_merge(behind["a"])
    assert syncing.sync(behind["A"]).state == "synced"
    _all_came_in(behind)


def test_it_is_undone_too_when_git_had_already_replaced_its_index(behind, cut_off):
    a = behind["a"]
    cut_off(then=lambda: git(a, "read-tree", "origin/main"))

    syncing.sync(behind["A"])

    _as_before_the_merge(a)


@pytest.mark.parametrize("entry", ["sync", "catch-up", "repo-start", "repo-stop", "session-start", "stop"])
def test_whatever_runs_first_after_a_crash_undoes_the_half_merge(behind, cut_off, session, monkeypatch, capsys, behind_the_start, entry):  # noqa: F811
    """None of them commits a deletion nobody made, whoever comes first."""
    a, mine = behind["a"], _head(behind["a"])
    cut_off(died=True)

    if entry == "sync":
        syncing.sync(behind["A"])
    elif entry == "catch-up":
        catchup._wish(a)
        behind_the_start.append((a, None))
        assert behind_the_start.play() == 1
    elif entry.startswith("repo"):
        assert session(entry) == {}
    else:
        said = _vault_hook(behind, monkeypatch, capsys, entry)
        assert "\u26a0" not in said or "git push failed" in said

    changed = git(a, "log", "--first-parent", "--no-merges", "--name-status", "--format=", f"{mine}..HEAD", "--not", "origin/main")
    assert changed.stdout == ""
    assert syncing.sync(behind["A"]).state == "synced"
    _all_came_in(behind)


def test_nothing_is_committed_while_the_half_merge_cant_be_undone(behind, cut_off, monkeypatch, capsys):
    a, mine = behind["a"], _head(behind["a"])
    lock = a / ".git" / "index.lock"
    monkeypatch.setattr(git_utils, "_LOCK_RETRY_SECONDS", 0.2)
    cut_off(then=lambda: lock.write_text("", encoding="utf-8"))

    first = syncing.sync(behind["A"])
    assert first.state == "failed" and "index.lock" in first.lines[0]
    (a / _note("cut")).touch()
    again = syncing.sync(behind["A"])
    assert again.state == "failed" and "cut off" in again.lines[0] and "index.lock" in again.lines[0]
    for hook in ("stop", "session-start"):
        assert "index.lock" in _vault_hook(behind, monkeypatch, capsys, hook)
    assert _head(a) == mine

    lock.unlink()
    assert syncing.sync(behind["A"]).state == "synced"
    _all_came_in(behind)


def test_what_somebody_typed_meanwhile_stays_and_is_named(behind, cut_off):
    a, typed = behind["a"], {"cut": THEIRS["cut"][:21] + "typed here\n", "new-cut": "a note of mine\n"}

    def typing():
        for name, text in typed.items():
            (a / _note(name)).write_bytes(text.encode())

    cut_off(then=typing)
    result = syncing.sync(behind["A"])

    assert result.state == "failed" and all(_note(name) in result.lines[0] for name in typed)
    assert _note("missing") not in result.lines[0]
    assert {name: _read(a, name) for name in typed} == typed
    assert [_read(a, name) for name in ("missing", "whole", "both")] == [OLD["missing"], OLD["whole"], MINE]
    syncing.sync(behind["A"])
    assert {name: git(a, "show", f"HEAD:{_note(name)}").stdout for name in typed} == typed


def test_a_note_saved_while_the_half_merge_is_undone_stays(behind, cut_off, monkeypatch):
    """An editor saves two notes after git was asked what differs: one that
    was complete, and one that was missing."""
    a = behind["a"]
    cut_off(died=True)
    real, waiting = git_utils.run_git, [1]

    def run(repo, *args, **more):
        done = real(repo, *args, **more)
        if args[0] == "cat-file" and waiting:
            waiting.clear()
            for name in ("whole", "missing"):
                _write(a, _note(name), "typed just now\n")
        return done

    monkeypatch.setattr(git_utils, "run_git", run)
    left = git_utils.undo_cut_off_merge(a)

    assert not waiting and [_read(a, name) for name in ("whole", "missing")] == ["typed just now\n"] * 2
    assert _note("whole") in left[0] and _read(a, "gone") == OLD["gone"]


def test_a_half_merge_another_program_committed_is_made_good(behind, cut_off):
    """obsidian-git commits the deletions before we can undo them."""
    a = behind["a"]
    cut_off(then=lambda: _commit_all(a, "vault backup"))

    syncing.sync(behind["A"])
    syncing.sync(behind["A"])

    _all_came_in(behind)


def test_a_merge_the_user_finished_by_hand_is_not_undone(behind, cut_off):
    a = behind["a"]
    cut_off(died=True)
    git(a, "reset", "-q", "--hard")
    git(a, "clean", "-q", "-f", "-d", "Notes")
    git(a, "merge", "-q", "--no-edit", "origin/main")
    (a / _note("missing")).unlink()

    assert syncing.sync(behind["A"]).state == "synced"
    assert _read(a, "missing") is None and _read(a, "whole") == THEIRS["whole"]


def test_a_note_deleted_after_a_good_merge_stays_deleted(behind):
    a = behind["a"]
    assert syncing.sync(behind["A"]).state == "synced"
    (a / _note("whole")).unlink()

    assert syncing.sync(behind["A"]).state == "synced"
    assert _read(a, "whole") is None and _read(behind["a"], "cut") == THEIRS["cut"]


def test_a_held_sync_undoes_the_half_merge_too(behind, cut_off):
    a = behind["a"]
    cut_off()
    _write(a, MANIFEST, "[git_sync]\nenabled = true\n# one\n")

    assert syncing.sync(behind["A"]).state == "held"

    assert git(a, "status", "--porcelain").stdout.split() == ["M", MANIFEST]


@pytest.mark.parametrize("stored", ["", "{half", "[]", '{"head": 1}', '{"head": "--output=x", "upstream": "y", "result": "z"}',
                                    '{"head": "' + "0" * 40 + '", "upstream": "' + "1" * 40 + '", "result": "' + "2" * 40 + '"}'])
def test_a_broken_note_about_a_merge_stops_nothing(behind, stored):
    path = git_utils.cut_off_path(behind["a"])
    path.parent.mkdir(exist_ok=True)
    path.write_text(stored, encoding="utf-8")

    assert syncing.sync(behind["A"]).state == "synced"
    assert not path.exists()
    _all_came_in(behind)


def test_windows_line_ends_dont_hide_a_cut_off_note(behind, cut_off):
    a = behind["a"]
    git(a, "config", "core.autocrlf", "true")

    def crlf():
        (a / _note("cut")).write_bytes(THEIRS["cut"].replace("\n", "\r\n").encode()[:23])
        (a / _note("new")).write_bytes(NEW["new"].replace("\n", "\r\n").encode())

    cut_off(then=crlf)
    result = syncing.sync(behind["A"])

    assert _note("cut") not in result.lines[0] and _note("new") not in result.lines[0]
    assert _read(a, "cut") == OLD["cut"] and _read(a, "new") is None


@pytest.mark.parametrize("grace", [git_utils._GRACE_SECONDS, 0], ids=["asked to end", "killed"])
def test_a_really_ended_merge_of_many_notes_loses_none(world, monkeypatch, grace):  # noqa: F811
    """Real git, really ended at moments all through its checkout. A killed
    one leaves its locks, as on Windows: the test removes them as a user would.
    On Windows the merge may end before the kill reaches it; then this proves only that it counts as merged.
    The first limit, 2 ms, is shorter than any merge of these notes, so a fast runner still cuts one off.
    With 150 notes the merge had written nothing yet when it was ended on Linux, and the test proved nothing there."""
    a, b, notes = world["a"], world["b"], 300
    monkeypatch.setattr(git_utils, "_LOCK_RETRY_SECONDS", 0.1)
    for number, text in enumerate(("one", "two")):
        for i in range(notes):
            _write(b, f"Big/{i % 50}/n{i}.md", f"{text} {i}\n" * 300)
        _commit_all(b, text)
        git(b, "push", "-q")
        if number == 0:
            assert syncing.sync(world["A"]).state == "synced"
    git(a, "fetch", "-q")
    base, half = _head(a), 0
    for k in range(40):
        with monkeypatch.context() as short:
            short.setattr(git_utils, "MERGE_TIMEOUT_SECONDS", 0.002 + 0.008 * k)
            short.setattr(git_utils, "_GRACE_SECONDS", grace)
            if git_utils.merge_upstream(a).outcome == "merged":
                break
        half += 1
        for lock in (a / ".git").rglob("*.lock"):
            lock.unlink()
        assert git_utils.undo_cut_off_merge(a) == []
        assert (_head(a), git(a, "status", "--porcelain").stdout) == (base, "")

    last = syncing.sync(world["A"])
    assert last.state == "synced" and (half or sys.platform == "win32"), last
    assert git(a, "diff", "--stat", "origin/main").stdout == "" and not _merging(a)
    assert sys.platform == "win32" or not (a / ".git" / "index.lock").exists()
