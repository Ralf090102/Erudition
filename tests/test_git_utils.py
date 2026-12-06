"""Unit tests for erudition/git_utils.py's best-effort commit-after-write."""

import subprocess

import pytest

from erudition.git_utils import commit_write


def _init_repo(path):
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True)


def test_commit_write_succeeds_in_a_real_git_repo(tmp_path):
    _init_repo(tmp_path)
    (tmp_path / "note.md").write_text("hello\n", encoding="utf-8")

    warning = commit_write(tmp_path, "note.md", "write")
    assert warning is None

    log = subprocess.run(
        ["git", "log", "--oneline", "-1"], cwd=tmp_path, capture_output=True, text=True
    ).stdout
    assert "erudition: write note.md" in log


@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
def test_commit_write_decodes_git_output_as_utf8(tmp_path):
    # "あ" is E3 81 82 in UTF-8; 0x81 is undefined in cp1252, Windows' default.
    _init_repo(tmp_path)
    (tmp_path / "あ.md").write_text("hello\n", encoding="utf-8")

    assert commit_write(tmp_path, "あ.md", "write") is None


def test_commit_write_tags_the_action_label(tmp_path):
    _init_repo(tmp_path)
    (tmp_path / "note.md").write_text("hello\n", encoding="utf-8")

    commit_write(tmp_path, "note.md", "append")

    log = subprocess.run(
        ["git", "log", "--oneline", "-1"], cwd=tmp_path, capture_output=True, text=True
    ).stdout
    assert "erudition: append note.md" in log


def test_commit_write_never_raises_when_not_a_git_repo(tmp_path):
    # tmp_path has no .git — this is the "vault isn't a repo" case from the
    # write-safety design debate: it must degrade to a warning, not blow up.
    (tmp_path / "note.md").write_text("hello\n", encoding="utf-8")

    warning = commit_write(tmp_path, "note.md", "write")

    assert warning is not None
    assert "auto-commit skipped" in warning


def test_commit_write_never_raises_when_git_is_missing(tmp_path, monkeypatch):
    def _raise_not_found(*args, **kwargs):
        raise FileNotFoundError("git not found")

    monkeypatch.setattr("erudition.git_utils.subprocess.run", _raise_not_found)

    warning = commit_write(tmp_path, "note.md", "write")

    assert warning is not None
    assert "not installed" in warning
