"""v4/08: notes are replaced in one rename, so a reader never sees a torn file."""

from __future__ import annotations

import contextlib
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

import access_world
from erudition import dailynote, state


def test_the_note_holds_old_or_new_text_at_every_moment(tmp_path, monkeypatch):
    target = tmp_path / "Daily" / "note.md"
    target.parent.mkdir()
    target.write_text("old text\n", encoding="utf-8")
    dailynote.ensure_workdir(tmp_path / ".erudition")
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
    dailynote.ensure_workdir(tmp_path / ".erudition")

    def refuse(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(dailynote.os, "replace", refuse)
    with pytest.raises(OSError):
        dailynote.write_atomic(tmp_path, target, "lost\n")
    assert target.read_text(encoding="utf-8") == "kept\n"
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == [".gitignore", "n.md"]


@pytest.mark.skipif(os.name == "nt", reason="a file there has no such mode")
@pytest.mark.parametrize("mode", [0o600, 0o640, 0o664, 0o444])
def test_a_file_that_is_replaced_keeps_its_mode_and_is_never_wider_meanwhile(tmp_path, monkeypatch, mode):
    """A settings file with a token in it is 0600 for a reason."""
    target, seen = tmp_path / "settings.json", []
    target.write_text("old\n", encoding="utf-8")
    target.chmod(mode)
    for step in ("fchmod", "fsync"):
        does = getattr(os, step)
        monkeypatch.setattr(dailynote.os, step, lambda f, *to, does=does: (seen.append(os.fstat(f).st_mode & 0o777), does(f, *to)))
    dailynote.write_atomic(tmp_path, target, "new\n")
    assert target.read_text(encoding="utf-8") == "new\n" and target.stat().st_mode & 0o777 == mode
    assert len(seen) == 2 and not any(was & ~mode for was in seen)


@pytest.mark.skipif(os.name == "nt", reason="a file there has no such mode")
def test_a_file_that_nobody_may_read_can_be_read_by_its_owner_once_it_is_written_anew(tmp_path):
    """What is kept in it would be lost to the next run too."""
    target = tmp_path / "lint.json"
    target.write_text("old\n", encoding="utf-8")
    target.chmod(0)
    dailynote.write_atomic(tmp_path, target, "new\n")
    assert target.read_text(encoding="utf-8") == "new\n" and target.stat().st_mode & 0o777 == 0o400


@pytest.mark.skipif(os.name == "nt", reason="a link to a file needs a privilege there")
def test_a_new_file_gets_the_mode_that_any_new_file_gets(tmp_path):
    (tmp_path / "any").write_text("", encoding="utf-8")
    dailynote.write_atomic(tmp_path, tmp_path / "new", "new\n")
    assert (tmp_path / "new").stat().st_mode == (tmp_path / "any").stat().st_mode


@pytest.mark.skipif(os.name == "nt", reason="a link to a file needs a privilege there")
@pytest.mark.parametrize("guessed", [False, True], ids=["the name of an older release", "the very name"])
def test_a_link_laid_where_the_temp_file_goes_is_never_written_through(tmp_path, monkeypatch, guessed):
    """On another volume than the vault that is the target's own folder, and
    in an account's config folder anything may lie."""
    victim, target = tmp_path / "victim", tmp_path / "settings.json"
    for path in (victim, target):
        path.write_text("kept\n", encoding="utf-8")
    workdir = dailynote.ensure_workdir(tmp_path / ".erudition")
    if guessed:
        monkeypatch.setattr(dailynote.secrets, "token_hex", lambda *_: "guessed")
    link = workdir / f".write-{'guessed' if guessed else f'{os.getpid()}-{threading.get_ident()}'}.erudition.tmp"
    link.symlink_to(victim)
    with pytest.raises(FileExistsError) if guessed else contextlib.nullcontext():
        dailynote.write_atomic(tmp_path, target, "new\n")
    assert victim.read_text(encoding="utf-8") == "kept\n" and link.is_symlink()
    assert target.read_text(encoding="utf-8") == ("kept\n" if guessed else "new\n")


def test_a_write_removes_what_a_killed_one_left_an_hour_ago_and_nothing_else(tmp_path):
    """By the clock of the disk they are on, which stamps the write as well."""
    workdir = dailynote.ensure_workdir(tmp_path / ".erudition")
    left = {f".{kind}-1-1.erudition.tmp" for kind in ("write", "mirror", "memory")}
    ages = {**dict.fromkeys(left, 3700), **{name.replace("-1-1", "-2-1"): 3500 for name in left},
            "deny-acme.json": 3700, ".write-notes.md": 3700, ".other-1-1.erudition.tmp": 3700}
    for name, age in ages.items():
        (workdir / name).write_text("left", encoding="utf-8")
        os.utime(workdir / name, (time.time() - age,) * 2)
    dailynote.write_atomic(tmp_path, tmp_path / "Note.md", "new\n")
    assert {p.name for p in workdir.iterdir()} == {".gitignore", *ages} - left
    assert (tmp_path / "Note.md").read_text(encoding="utf-8") == "new\n"


OF_A_KILLED_RUN = [".ui-4711.tmp", ".ui-logins-4711.tmp", ".ui-machines-4711.tmp", ".ui-paired-4711.tmp", "hotspots.json.tmp",
                   "sessions/split-0123456789abcdef01234567.4711-8350.tmp", "sessions/window-0123456789abcdef01234567.4711-8350.tmp"]
"""Names that releases since 0.25 gave beside the files of `.erudition/`; the writes' own are in the test above."""


def test_a_write_removes_each_kind_of_temp_file_from_where_it_was_made_and_from_nowhere_else(tmp_path):
    workdir, notes = dailynote.ensure_workdir(tmp_path / ".erudition"), tmp_path / "Notes"
    others = ["ui.json", ".ui-mine.tmp", "sessions/split-0123456789abcdef01234567.json", "sessions/mine.tmp"]
    for path in [*(folder / name for folder in (workdir, notes) for name in OF_A_KILLED_RUN), *(workdir / name for name in others), workdir / ".ui-4712.tmp"]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("left", encoding="utf-8")
        os.utime(path, (time.time() - 3700,) * 2)
    os.utime(workdir / ".ui-4712.tmp")
    dailynote.write_atomic(tmp_path, notes / "Note.md", "new\n")
    found = {path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*") if path.is_file()}
    assert found == {"Notes/Note.md", ".erudition/.gitignore", ".erudition/.ui-4712.tmp", *(f".erudition/{name}" for name in others), *(f"Notes/{name}" for name in OF_A_KILLED_RUN)}


def test_beside_a_note_on_another_disk_only_a_writes_own_temp_files_go(tmp_path, monkeypatch):
    """Such a note's temp file lies beside it, in a folder that is a person's. The disks are played."""
    notes = tmp_path / "Notes"
    notes.mkdir()
    for name in [*OF_A_KILLED_RUN[:5], ".write-1-1.erudition.tmp"]:
        (notes / name).write_text("left", encoding="utf-8")
        os.utime(notes / name, (time.time() - 3700,) * 2)
    stat_of = os.stat

    def on_two_disks(path, *args, **more):
        found = stat_of(path, *args, **more)
        return os.stat_result((*found[:2], 4711, *found[3:10])) if not isinstance(path, int) and Path(path) == notes else found

    monkeypatch.setattr(dailynote.os, "stat", on_two_disks)
    dailynote.write_atomic(tmp_path, notes / "Note.md", "new\n")
    monkeypatch.undo()
    assert {path.name for path in notes.iterdir()} == {"Note.md", *OF_A_KILLED_RUN[:5]}


@pytest.mark.skipif(os.name == "nt", reason="a file there has no such mode")
@pytest.mark.parametrize("was", [None, 0o644], ids=["a new file", "one that others could read"])
def test_a_private_file_is_its_owners_from_the_first_byte_on(tmp_path, monkeypatch, was):
    target, seen = tmp_path / ".erudition" / "ui.json", []
    if was:
        dailynote.write_atomic(tmp_path, target, "old\n")
        target.chmod(was)
    for step in ("fchmod", "fsync"):
        does = getattr(os, step)
        monkeypatch.setattr(dailynote.os, step, lambda f, *to, does=does: (seen.append(os.fstat(f).st_mode & 0o777), does(f, *to)))
    dailynote.write_atomic(tmp_path, target, "new\n", private=True)
    assert (target.read_text(encoding="utf-8"), target.stat().st_mode & 0o777) == ("new\n", 0o600)
    assert seen and set(seen) == {0o600}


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


def test_a_json_file_with_a_byte_order_mark_is_read(tmp_path):
    """PowerShell 5 writes the mark with `Set-Content -Encoding utf8`."""
    path = tmp_path / "settings.json"
    path.write_text('{"name": "Günter"}', encoding="utf-8-sig")
    assert dailynote.read_json(path) == {"name": "Günter"}


def test_a_daily_whose_pending_lines_were_all_purged_still_ends_in_a_line_break(tmp_path):
    """Nor does it get one that it hadn't."""
    world = access_world.build(tmp_path)
    ends, plain, merged = (world.vault / f"Daily/2026-01-0{day}.md" for day in (5, 6, 7))
    text = "## Log\n- [[Fitness]] swam (manual)\n\n## Log (pending)\n- [[Amber]] draft (auto:session, tundra)"
    ends.write_text(text + "\n", encoding="utf-8")
    plain.write_text(text, encoding="utf-8")
    merged.write_text(text + "\n\n## Log (pending)\n- [[Amber]] stuck (manual, tundra)\n", encoding="utf-8")
    for args in (("approve",), ("purge", "tundra", "--apply")):
        done = access_world.cli(world, "access", *args, "--yes")
        assert done.returncode == 0, done.stdout + done.stderr
    assert ends.read_text(encoding="utf-8") == "## Log\n- [[Fitness]] swam (manual)\n\n## Log (pending)\n"
    assert plain.read_text(encoding="utf-8") == "## Log\n- [[Fitness]] swam (manual)\n\n## Log (pending)"
    assert merged.read_text(encoding="utf-8") == ends.read_text(encoding="utf-8")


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


def _write(vault: Path, rel: str, text: str) -> Path:
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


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


def test_workdir_ignores_itself(tmp_path):
    from erudition.dailynote import ensure_workdir as ensure

    ensure(tmp_path / ".erudition")
    assert (tmp_path / ".erudition" / ".gitignore").read_text(encoding="utf-8").splitlines()[-1] == "*"
    ensure(tmp_path / "other")
    assert not (tmp_path / "other" / ".gitignore").exists()


@pytest.mark.parametrize("held, is_made_anew", [("", True), ("# Derived, per mach", True), ("# Derived, per machine: never commit.\n", True), ("*.log\n", True),
                                                ("# mine\r\n*\r\n!lint.json\r\n", False), ("/*\n", False), ("**\n", False), ("/**", False), ("**/* \n", False), ("*/\n", True)])
def test_the_workdir_is_ignored_by_a_line_that_says_so(tmp_path, held, is_made_anew):
    """A kill left a part of the file, or somebody wrote their own. Git says whether it does."""
    ignore = dailynote.ensure_workdir(tmp_path / ".erudition") / ".gitignore"
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)

    def is_ignored():
        return subprocess.run(["git", "check-ignore", "-q", "--", ".erudition/search.db"], cwd=tmp_path, check=False).returncode == 0

    ignore.write_bytes(held.encode())
    assert is_ignored() is not is_made_anew
    dailynote.ensure_workdir(ignore.parent)
    assert (ignore.read_bytes() != held.encode()) is is_made_anew and is_ignored()
    assert [path.name for path in ignore.parent.iterdir()] == [".gitignore"]


def test_the_workdirs_ignore_file_is_never_away_while_it_is_made_anew(tmp_path, monkeypatch):
    """Else a write that fails there leaves `.erudition/` open to git."""
    ignore = dailynote.ensure_workdir(tmp_path / ".erudition") / ".gitignore"
    ignore.write_bytes(b"lint.json\n")

    def fails(*_):
        raise OSError(28, "No space left on device")

    for name in ("replace", "rename"):
        monkeypatch.setattr(dailynote.os, name, fails)
        monkeypatch.setattr(Path, name, fails)
    dailynote.ensure_workdir(ignore.parent)
    assert ignore.read_bytes() == b"lint.json\n" and [path.name for path in ignore.parent.iterdir()] == [".gitignore"]


def test_an_ignore_file_that_is_held_is_left_as_it_is(tmp_path, monkeypatch):
    """What it says isn't known, and it may be somebody's own."""
    ignore = dailynote.ensure_workdir(tmp_path / ".erudition") / ".gitignore"
    ignore.write_bytes(b"lint.json\n")
    was = Path.read_bytes

    def held(path):
        if path == ignore:
            raise PermissionError(13, "held", str(path))
        return was(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", held)
        dailynote.ensure_workdir(ignore.parent)
    assert ignore.read_bytes() == b"lint.json\n"


def test_state_save_creates_ignored_workdir(tmp_path):
    state.save(tmp_path, {"last_run": None, "sessions": {}})
    assert (tmp_path / ".erudition" / ".gitignore").exists()


# --- a vault that isn't at its place -------------------------------------------------------


def _moved(vault):
    """The vault's new place, as when a person moves it while Erudition is at work."""
    elsewhere = vault.with_name("elsewhere")
    vault.rename(elsewhere)
    return elsewhere


@pytest.fixture
def vault(tmp_path):
    vault = tmp_path / "my-vault"
    (vault / "01-Projects").mkdir(parents=True)
    dailynote.write_atomic(vault, vault / "01-Projects/Oven.md", "old\n")
    return vault


@pytest.mark.parametrize("name", ["Oven.md", "01-Projects/Oven.md", "02-Areas/Garden/Beds.md"])
def test_a_vault_that_was_moved_is_never_made_again(vault, name):
    elsewhere = _moved(vault)
    with pytest.raises(dailynote.VaultGone, match="isn't at its place"):
        dailynote.write_atomic(vault, vault / name, "new\n")
    assert not vault.exists()
    assert (elsewhere / "01-Projects/Oven.md").read_text(encoding="utf-8") == "old\n"


@pytest.mark.parametrize("below", ["", "locks", "a/b"])
def test_a_folder_below_the_vaults_own_never_makes_the_vault(vault, below):
    folder = vault / ".erudition" / below
    assert dailynote.ensure_workdir(folder).is_dir() and (vault / ".erudition/.gitignore").read_text(encoding="utf-8").endswith("*\n")
    _moved(vault)
    with pytest.raises(dailynote.VaultGone):
        dailynote.ensure_workdir(folder)
    assert not vault.exists()


MOMENTS = ["the folder of its own files", "the note's folder", "the temp file", "the rename"]


@pytest.mark.parametrize("moment", MOMENTS)
def test_a_vault_that_goes_during_a_write_is_never_made_again(vault, monkeypatch, moment):
    """Whatever the write had begun went with the vault."""
    module, name = {"the folder of its own files": (dailynote, "ensure_workdir"), "the note's folder": (os, "mkdir"),
                    "the temp file": (dailynote, "_opened_anew"), "the rename": (os, "replace")}[moment]
    was, moves = getattr(module, name), []

    def goes(*args, **kwargs):
        if not moves:
            moves.append(_moved(vault))
        return was(*args, **kwargs)

    monkeypatch.setattr(module, name, goes)
    with pytest.raises(dailynote.VaultGone):
        dailynote.write_atomic(vault, vault / "02-Areas/Beds.md", "new\n")
    assert moves and not vault.exists()


def test_a_new_note_gets_its_folders(vault):
    dailynote.write_atomic(vault, vault / "02-Areas/Garden/Beds.md", "new\n", newline="")
    assert (vault / "02-Areas/Garden/Beds.md").read_bytes() == b"new\n"


def test_a_file_outside_the_vault_gets_its_folders(vault):
    outside = vault.with_name("home") / ".claude/skills/tidy/SKILL.md"
    dailynote.write_bytes_atomic(vault, outside, b"tidy")
    assert outside.read_bytes() == b"tidy"


def test_a_vault_reached_through_a_link_gets_a_new_notes_folders_and_is_never_made_again(vault):
    link = vault.with_name("link")
    try:
        link.symlink_to(vault, target_is_directory=True)
    except OSError:
        pytest.skip("this account may not create symlinks")
    dailynote.write_atomic(link, link / "02-Areas/Beds.md", "new\n", newline="")
    assert (vault / "02-Areas/Beds.md").read_bytes() == b"new\n"
    _moved(vault)
    with pytest.raises(dailynote.VaultGone):
        dailynote.write_atomic(link, link / "03-Resources/Oven.md", "new\n")
    assert not vault.exists()


class TestPlace:
    """What isn't seen from the tools and the page: how a folder is told from the one that was there."""

    @pytest.fixture
    def vault(self, tmp_path):
        vault = tmp_path / "vault"
        (vault / ".erudition").mkdir(parents=True)
        (vault / ".git").mkdir()
        return vault

    def numbered(self, monkeypatch, vault: Path, disk: int, number: int) -> None:
        asked = os.stat

        def told(path, *args, **kwargs):
            found = asked(path, *args, **kwargs)
            return os.stat_result((found.st_mode, number, disk, *found[3:10])) if path == vault else found

        monkeypatch.setattr(os, "stat", told)

    @pytest.mark.parametrize("stands", [".erudition", ""], ids=["one that a hook wrote into", "an empty one"])
    @pytest.mark.parametrize("number", [(1, 2), (2, 2), (1, 3)], ids=["the same number", "another disk", "another number"])
    def test_another_folder_is_known_by_its_number_or_by_what_it_lacks(self, vault, monkeypatch, number, stands):
        """Some file systems give the number of a folder that went to the next one that is made. The number on another
        disk is another one, however alike: a disk's topmost folder often has the same. What was under way at the move
        writes into it, as every hook does that starts later, so a `.erudition/` there says nothing by its name."""
        self.numbered(monkeypatch, vault, 1, 2)
        place = dailynote.Place(vault, "System/machines.toml")
        vault.rename(vault.with_name("elsewhere"))
        (vault / stands).mkdir(parents=True)
        self.numbered(monkeypatch, vault, *number)
        assert place.is_left()

    @pytest.mark.parametrize("number, stands", [((1, 2), ""), ((1, 3), ".erudition")], ids=["the same number, empty", "another number"])
    def test_another_folder_is_known_too_when_the_vault_had_no_folder_of_ours_yet(self, vault, monkeypatch, number, stands):
        (vault / ".erudition").rmdir()
        self.numbered(monkeypatch, vault, 1, 2)
        place = dailynote.Place(vault, "System/machines.toml")
        vault.rename(vault.with_name("elsewhere"))
        (vault / stands).mkdir(parents=True)
        self.numbered(monkeypatch, vault, *number)
        assert place.is_left()

    @pytest.mark.parametrize("has", ["git", "neither"])
    def test_a_file_at_its_place_is_no_vault(self, vault, has):
        if has == "neither":
            (vault / ".git").rmdir()
        place = dailynote.Place(vault, "System/machines.toml")
        vault.rename(vault.with_name("elsewhere"))
        vault.write_text("", encoding="utf-8")
        assert place.is_left()

    @pytest.mark.parametrize("lies", ["absolute", "beside"])
    def test_a_manifest_outside_the_vault_is_no_sign_of_it(self, vault, lies):
        """It is there wherever the vault is."""
        manifest = vault.with_name("machines.toml")
        manifest.write_text("", encoding="utf-8")
        place = dailynote.Place(vault, str(manifest) if lies == "absolute" else "../machines.toml")
        vault.rename(vault.with_name("elsewhere"))
        vault.mkdir()
        assert place.is_left()

    @pytest.mark.parametrize("made", ["before", "later"])
    def test_its_own_folder_may_lose_its_manifest_and_git(self, vault, made):
        """`.erudition/` is often made by the first tool that needs it, after its server began."""
        if made == "later":
            (vault / ".erudition").rmdir()
        (vault / "System").mkdir()
        (vault / "System/machines.toml").write_text("", encoding="utf-8")
        place = dailynote.Place(vault, "System/machines.toml")
        (vault / ".erudition").mkdir(exist_ok=True)
        (vault / "System/machines.toml").unlink()
        (vault / ".git").rmdir()
        assert not place.is_left()
