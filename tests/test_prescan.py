"""The pre-share scan (v6 ticket 05): `zone add shared/…` and `zone grant` on a
shared zone scan what they would share for personal content first."""

from __future__ import annotations

import os
import sys

import pytest
from access_world import WITHOUT_KESTREL, build, cli, git

from erudition import access_cli
from erudition.manifest import load_manifest

ADD_KESTREL = ("zone", "add", "shared/kestrel", "--notes", "01-Projects/Kestrel", "--repos", "Kestrel")


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ERUDITION_HOST", "testbox")
    return build(tmp_path, WITHOUT_KESTREL)


def _dirty(world) -> None:
    note = world.vault / "01-Projects/Kestrel/Kestrel.md"
    note.write_text(note.read_text(encoding="utf-8")
                    + "\nAsk someone@example.com about it.\nSee the Fitness plan.\n", encoding="utf-8")


def test_a_clean_kestrel_is_shared_without_a_prompt(world):
    result = cli(world, *ADD_KESTREL)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "shared/kestrel" in load_manifest(world.vault).access.zones


def test_hits_are_listed_and_nothing_changes_without_a_terminal(world):
    _dirty(world)
    before = world.manifest.read_bytes()
    result = cli(world, *ADD_KESTREL)
    assert result.returncode == 2 and "rerun with --yes" in result.stdout
    assert "01-Projects/Kestrel/Kestrel.md:9: email: someone@example.com" in result.stdout
    assert "01-Projects/Kestrel/Kestrel.md:10: personal note: Fitness" in result.stdout
    assert world.manifest.read_bytes() == before


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="needs a file system that ignores case")
def test_a_file_under_two_spellings_of_its_folder_is_listed_once(world):
    _dirty(world)
    result = cli(world, "zone", "add", "shared/kestrel", "--notes", "01-Projects/Kestrel", "01-projects/kestrel")
    assert result.returncode == 2 and result.stdout.count("email: someone@example.com") == 1


def test_hits_with_yes_are_written(world):
    _dirty(world)
    result = cli(world, *ADD_KESTREL, "--yes")
    assert result.returncode == 0, result.stdout
    assert "email: someone@example.com" in result.stdout
    assert "shared/kestrel" in load_manifest(world.vault).access.zones


def _answered(world, answer: bytes) -> tuple[int, str]:
    """The exit code and output of adding the zone at a terminal, with
    `answer` typed at its question."""
    import pty
    import subprocess

    from access_world import env

    leader, follower = pty.openpty()
    proc = subprocess.Popen([sys.executable, "-m", "erudition", *ADD_KESTREL, "--vault", str(world.vault)],
                            stdin=follower, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env(world))
    os.close(follower)
    os.write(leader, answer)
    out, _ = proc.communicate(timeout=120)
    os.close(leader)
    return proc.returncode, out.decode("utf-8")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX pseudo-terminal")
def test_hits_declined_at_the_prompt_exit_1(world):
    _dirty(world)
    before = world.manifest.read_bytes()
    code, out = _answered(world, b"n\n")
    assert code == 1, out
    assert "Not shared: 2 hit(s); nothing changed." in out
    assert world.manifest.read_bytes() == before


def test_grant_on_a_shared_zone_scans_too(world):
    _dirty(world)
    assert cli(world, *ADD_KESTREL, "--yes").returncode == 0
    before = world.manifest.read_bytes()
    result = cli(world, "zone", "grant", "tundra", "shared/kestrel", "read")
    assert result.returncode == 2 and "email: someone@example.com" in result.stdout
    assert world.manifest.read_bytes() == before


def test_grant_on_a_professional_zone_is_not_scanned(world):
    note = world.vault / "01-Projects/Tundra/Tundra.md"
    note.write_text(note.read_text(encoding="utf-8") + "\nsomeone@example.com\n", encoding="utf-8")
    result = cli(world, "zone", "add", "professional/side", "--notes", "01-Projects/Orion")
    assert result.returncode == 0 and "email" not in result.stdout


def _scan(world, terms=("Exampleco",)) -> list[str]:
    text = WITHOUT_KESTREL.format(code=world.code.as_posix()) + '\n[zones."shared/kestrel"]\nnotes = ["01-Projects/Kestrel"]\nrepos = ["Kestrel"]\n'
    table = access_cli.table_of(text)
    return access_cli.prescan(world.vault, table, "shared/kestrel", terms).lines


def test_the_shared_notes_repo_names_and_account_ids_are_not_personal_terms(world):
    assert _scan(world) == []
    kestrel = world.vault / "01-Projects/Kestrel"
    (kestrel / "build.md").write_text("Build 12345678 done.\n", encoding="utf-8")
    assert _scan(world) == []


def _unreadable_files(world) -> list[str]:
    """Adds files the scan can't judge (too large, not text, tracked in the
    repo but gone from its folder) and gives the line each should get."""
    kestrel, repo = world.vault / "01-Projects/Kestrel", world.code / "Kestrel"
    (kestrel / "big.md").write_text("someone@example.com\n" + "x\n" * 500_001, encoding="utf-8")
    (repo / "gone.md").write_text("plain\n", encoding="utf-8")
    (repo / "logo.png").write_bytes(b"\x89PNG\x00\x00")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "files")
    (repo / "gone.md").unlink()
    return ["01-Projects/Kestrel/big.md: not scanned: larger than 1 MB",
            "Kestrel/gone.md: not scanned: can't be read (FileNotFoundError)",
            "Kestrel/logo.png: not scanned: not text"]


def test_files_the_scan_couldnt_read_are_named_and_need_a_yes(world):
    """Nothing is known of them, so a share without a single hit still asks."""
    unread, before = _unreadable_files(world), world.manifest.read_bytes()
    assert _scan(world) == unread
    result = cli(world, *ADD_KESTREL)
    assert result.returncode == 2 and "rerun with --yes" in result.stdout, result.stdout
    assert set(unread) <= set(result.stdout.splitlines()), result.stdout
    assert world.manifest.read_bytes() == before
    result = cli(world, *ADD_KESTREL, "--yes")
    assert result.returncode == 0, result.stdout
    assert set(unread) <= set(result.stdout.splitlines()), result.stdout


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX pseudo-terminal")
def test_the_question_counts_unread_files_apart_from_hits(world):
    _unreadable_files(world)
    _dirty(world)
    code, out = _answered(world, b"n\n")
    assert code == 1, out
    assert "2 hit(s) and 3 file(s) not scanned in what shared/kestrel would share. Share anyway?" in out
    assert "Not shared: 2 hit(s) and 3 file(s) not scanned; nothing changed." in out


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a file its own user can't read")
def test_a_note_and_a_folder_that_cant_be_opened_are_named(world):
    kestrel = world.vault / "01-Projects/Kestrel"
    closed, locked = kestrel / "closed", kestrel / "locked.md"
    closed.mkdir()
    for note in (closed / "inside.md", locked):
        note.write_text("someone@example.com\n", encoding="utf-8")
    try:
        closed.chmod(0)
        locked.chmod(0)
        assert _scan(world) == ["01-Projects/Kestrel/closed: not scanned: can't be read (PermissionError)",
                                "01-Projects/Kestrel/locked.md: not scanned: can't be read (PermissionError)"]
    finally:
        closed.chmod(0o700)


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a folder its own user can't read")
@pytest.mark.parametrize("mode", [0, 0o444, 0o111], ids=["closed", "listed only", "entered only"])
@pytest.mark.parametrize("folder", ["01-Projects", "01-Projects/Kestrel"])
def test_a_folder_that_cant_be_opened_is_named_itself(world, folder, mode):
    """The one the zone's notes are in too, and the repo is scanned all the
    same."""
    repo = world.code / "Kestrel"
    (repo / "docs.md").write_text("Write to someone@example.com\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "docs")
    try:
        (world.vault / folder).chmod(mode)
        said = _scan(world)
    finally:
        (world.vault / folder).chmod(0o700)
    assert f"{folder}: not scanned: can't be read (PermissionError)" in said
    assert len({line for line in said if ": not scanned: " in line and line.startswith("01-Projects")}) == 1, said
    assert any(line.startswith("Kestrel/docs.md:1: email") for line in said), said


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a folder its own user can't read")
@pytest.mark.parametrize("mode", [0, 0o444, 0o111], ids=["closed", "listed only", "entered only"])
@pytest.mark.parametrize("folder", ["02-Areas", "02-Areas/Fitness", "05-Self/Old", "00-Inbox", "01-Projects/Orion/Sub"])
def test_a_folder_whose_titles_cant_be_looked_for_is_named_and_needs_a_yes(world, folder, mode):
    """A note in there may lend its name to a line of what is shared, and
    nobody would know."""
    (world.vault / folder / "Deep").mkdir(parents=True, exist_ok=True)
    assert _scan(world) == []
    try:
        (world.vault / folder).chmod(mode)
        assert _scan(world) == [f"{folder}: not scanned: can't be read (PermissionError)"]
        result = cli(world, *ADD_KESTREL)
    finally:
        (world.vault / folder).chmod(0o700)
    assert result.returncode == 2, result.stdout
    assert f"{folder}: not scanned: " in result.stdout and "rerun with --yes" in result.stdout, result.stdout


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a folder its own user can't read")
def test_a_closed_folder_in_the_inbox_hides_no_title(world):
    """Only the notes at the inbox's top level are looked for."""
    closed = world.vault / "00-Inbox/Old"
    closed.mkdir(parents=True)
    try:
        closed.chmod(0)
        assert _scan(world) == []
    finally:
        closed.chmod(0o700)


def test_the_title_of_a_note_whose_ending_is_in_capitals_is_looked_for(world):
    (world.vault / "02-Areas/KAYAK.MD").write_text("# Kayak\n", encoding="utf-8")
    (world.vault / "01-Projects/Kestrel/plan.md").write_text("After the Kayak trip.\n", encoding="utf-8")
    assert _scan(world) == ["01-Projects/Kestrel/plan.md:1: personal note: Kayak"]


def test_repo_commit_messages_are_scanned(world):
    repo = world.code / "Kestrel"
    (repo / "notes.txt").write_text("plain\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Port the Exampleco importer")
    sha = git(repo, "rev-parse", "--short", "HEAD").strip()
    assert f"Kestrel@{sha}:1: deny term: Exampleco" in _scan(world)


def test_repo_tracked_files_and_secret_names_are_scanned(world):
    repo = world.code / "Kestrel"
    (repo / ".env").write_text("TOKEN=x\n", encoding="utf-8")
    (repo / "docs.md").write_text("Call +63 912 345 6789 on 2026-12-09.\nBuilt for Amber.\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "docs")
    hits = _scan(world)
    assert "Kestrel/.env:0: secret file: .env" in hits
    assert "Kestrel/docs.md:1: phone: +63 912 345 6789" in hits
    assert "Kestrel/docs.md:2: personal note: Amber" in hits
    assert not any("2026-12-09" in hit for hit in hits)


def test_a_secret_named_note_in_the_zone_is_a_hit(world):
    (world.vault / "01-Projects/Kestrel/id_rsa.md").write_text("x\n", encoding="utf-8")
    assert "01-Projects/Kestrel/id_rsa.md:0: secret file: id_rsa.md" in _scan(world)


def test_a_missing_repo_is_reported_not_skipped(world):
    import shutil
    import stat

    def writable_then_retry(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)

    shutil.rmtree(world.code / "Kestrel" / ".git", onerror=writable_then_retry)
    assert _scan(world) == ["Kestrel:0: repo: not a git repository; not scanned"]
    shutil.rmtree(world.code / "Kestrel", onerror=writable_then_retry)
    assert _scan(world) == ["Kestrel:0: repo: not found under projects_root; not scanned"]
