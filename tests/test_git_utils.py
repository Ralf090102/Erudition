"""Unit tests for erudition/git_utils.py's best-effort commit-after-write."""

import os
import subprocess
from pathlib import Path

import pytest

from erudition.git_utils import commit_write, git_output
from erudition.interface import load_interface
from erudition.manifest import Manifest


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
    assert commit_write(tmp_path, "note.md", "append").startswith("auto-commit skipped: git commit failed")


def test_commit_write_never_raises_when_not_a_git_repo(tmp_path):
    # tmp_path has no .git — this is the "vault isn't a repo" case from the
    # write-safety design debate: it must degrade to a warning, not blow up.
    (tmp_path / "note.md").write_text("hello\n", encoding="utf-8")

    warning = commit_write(tmp_path, "note.md", "write")

    assert warning is not None
    assert "auto-commit skipped" in warning
    assert warning.startswith("auto-commit skipped: git add failed")


def test_commit_write_never_raises_when_git_is_missing(tmp_path, monkeypatch):
    def _raise_not_found(*args, **kwargs):
        raise FileNotFoundError("git not found")

    monkeypatch.setattr("erudition.git_utils.subprocess.run", _raise_not_found)

    warning = commit_write(tmp_path, "note.md", "write")

    assert warning is not None
    assert "not installed" in warning


# --- v11 fallback fix 1: a Daily scan that can't run says so ----------------------------


@pytest.fixture
def interface(tmp_path):
    from erudition.interface import load_interface
    from erudition.manifest import Manifest

    (tmp_path / "System").mkdir()
    (tmp_path / "System/note-interface.toml").write_text(
        '[folders]\ndaily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"\n'
        '[log]\nsources = ["manual", "auto:session@*"]\n',
        encoding="utf-8",
    )
    return load_interface(tmp_path, Manifest(notes_interface="System/note-interface.toml"))


UNSAFE_DAILY = "Daily/2026-12/2026-12-05.md"


def _unsafe_daily(vault):
    (vault / "Daily/2026-12").mkdir(parents=True)
    (vault / UNSAFE_DAILY).write_text(
        "## Log\n- [[A]] mailed me@example.com (auto:session@win) ^a1\n", encoding="utf-8"
    )


def test_daily_scan_raises_when_git_status_fails(tmp_path, interface):
    from erudition.git_utils import ScanFailed, unsafe_daily_lines

    _unsafe_daily(tmp_path)  # tmp_path is not a repo: `git status` exits 128

    with pytest.raises(ScanFailed, match=r"git status failed: fatal: not a git repository"):
        unsafe_daily_lines(tmp_path, interface)


def test_daily_scan_raises_when_the_diff_of_a_changed_daily_fails(tmp_path, interface, monkeypatch):
    """The failing `git diff` is faked (exit 128 with git's wording); every
    other git call is the real one."""
    from erudition import git_utils

    _init_repo(tmp_path)
    _unsafe_daily(tmp_path)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "seed"], cwd=tmp_path, check=True)
    with (tmp_path / UNSAFE_DAILY).open("a", encoding="utf-8") as f:
        f.write("- [[A]] mailed you@example.com (auto:session@win) ^b2\n")
    real = git_utils.run_git

    def broken_diff(repo, *args, **kwargs):
        if args[0] == "diff":
            return subprocess.CompletedProcess(args, 128, "", "fatal: unable to read tree\nhint: x\n")
        return real(repo, *args, **kwargs)

    monkeypatch.setattr(git_utils, "run_git", broken_diff)

    with pytest.raises(git_utils.ScanFailed, match=r"^git diff failed: fatal: unable to read tree$"):
        git_utils.unsafe_daily_lines(tmp_path, interface)


def test_daily_scan_raises_when_git_cannot_run(tmp_path, interface, monkeypatch):
    from erudition import git_utils

    def no_git(*args, **kwargs):
        raise FileNotFoundError("git not found")

    monkeypatch.setattr(git_utils.subprocess, "run", no_git)

    with pytest.raises(git_utils.ScanFailed, match="git not found"):
        git_utils.unsafe_daily_lines(tmp_path, interface)


def test_daily_scan_reads_an_untracked_daily_in_a_repo_with_no_commit(tmp_path, interface):
    from erudition.git_utils import unsafe_daily_lines

    _init_repo(tmp_path)
    _unsafe_daily(tmp_path)
    (tmp_path / "Project.md").write_text((tmp_path / UNSAFE_DAILY).read_text(encoding="utf-8"), encoding="utf-8")

    assert unsafe_daily_lines(tmp_path, interface) == [f"{UNSAFE_DAILY}: line(s) match email"]


def test_a_new_daily_is_read_without_a_question_for_the_last_commit(tmp_path, interface, monkeypatch):
    from erudition import git_utils

    _init_repo(tmp_path)
    _unsafe_daily(tmp_path)
    run_git, asked = git_utils.run_git, []
    monkeypatch.setattr(git_utils, "run_git", lambda repo, *args, **how: asked.append(args[0]) or run_git(repo, *args, **how))
    assert git_utils.unsafe_daily_lines(tmp_path, interface) == [f"{UNSAFE_DAILY}: line(s) match email"]
    assert asked == ["status"]


def test_daily_scan_reads_a_staged_daily_whole_in_a_repo_with_no_commit(tmp_path, interface):
    from erudition.git_utils import unsafe_daily_lines

    _init_repo(tmp_path)
    _unsafe_daily(tmp_path)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    assert unsafe_daily_lines(tmp_path, interface) == [f"{UNSAFE_DAILY}: line(s) match email"]


# --- v11 fallback fix 8: a failed conflict-marker search skips the sync -----------------


def test_conflicted_files_is_empty_when_git_grep_finds_nothing(tmp_path):
    from erudition.git_utils import conflicted_files

    _init_repo(tmp_path)
    (tmp_path / "note.md").write_text("=======\nplain\n", encoding="utf-8")

    assert conflicted_files(tmp_path) == []


def test_conflicted_files_raises_when_git_grep_fails(tmp_path):
    from erudition.git_utils import conflicted_files

    with pytest.raises(OSError, match=r"^git grep failed: fatal: not a git repository"):
        conflicted_files(tmp_path)  # not a repo: `git grep` exits 128


def test_both_syncs_skip_with_a_warning_when_the_marker_search_fails(tmp_path):
    from erudition.git_utils import sync_at_session_start, sync_at_stop

    (tmp_path / "note.md").write_text("hello\n", encoding="utf-8")

    for sync in (sync_at_stop, sync_at_session_start):
        (warning,) = sync(tmp_path)
        assert warning.startswith("⚠️ git sync skipped: git grep failed: fatal: not a git repository")


def test_a_git_grep_killed_by_a_signal_is_a_failed_search(tmp_path, monkeypatch):
    import subprocess

    from erudition import git_utils

    killed = subprocess.CompletedProcess(["git"], -9, stdout="partial.md\n", stderr="")
    monkeypatch.setattr(git_utils, "run_git", lambda *a, **k: killed)
    with pytest.raises(OSError, match=r"^git grep failed"):
        git_utils.conflicted_files(tmp_path)


@pytest.mark.parametrize("shape", ["linked worktree", "submodule", "worktree of a bare repo", "corrupt .git file"])
def test_only_a_linked_worktree_of_a_main_checkout_is_found(tmp_path, shape):
    """`linked_worktree` on repos git built: a submodule's gitdir has no
    `commondir`, a bare repo's shared folder isn't a `.git`, and a `.git`
    file must start with `gitdir:`."""
    from erudition.git_utils import linked_worktree

    def git(cwd, *args):
        subprocess.run(["git", "-c", "protocol.file.allow=always", *args], cwd=cwd, check=True, capture_output=True)

    main = tmp_path / "main"
    main.mkdir()
    _init_repo(main)
    (main / "a.txt").write_text("a\n", encoding="utf-8")
    git(main, "add", "-A")
    git(main, "commit", "-q", "-m", "init")
    if shape == "submodule":
        git(main, "submodule", "add", "-q", str(main), "sub")
        folder = main / "sub"
    elif shape == "worktree of a bare repo":
        git(tmp_path, "clone", "-q", "--bare", str(main), "bare.git")
        git(tmp_path / "bare.git", "worktree", "add", "-q", "--detach", str(tmp_path / "wt"))
        folder = tmp_path / "wt"
    else:
        git(main, "worktree", "add", "-q", "--detach", str(tmp_path / "wt"))
        folder = tmp_path / "wt"
    if shape == "corrupt .git file":
        dotgit = folder / ".git"
        text = dotgit.read_text(encoding="utf-8")
        # platform: git for Windows marks a worktree's .git file hidden, and Windows refuses to open a hidden file for writing.
        dotgit.unlink()
        dotgit.write_text(text.replace("gitdir:", "garbage"), encoding="utf-8")

    found = linked_worktree(folder / "a.txt")
    assert found == ((folder, main) if shape == "linked worktree" else None)


def _seeded(repo):
    """A repo whose one commit holds `Notes/a.md` and `Notes/b.md`."""
    _init_repo(repo)
    (repo / "Notes").mkdir()
    for name in ("a.md", "b.md"):
        (repo / "Notes" / name).write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "seed"], cwd=repo, check=True)


def test_a_vault_is_in_a_repo_when_it_lies_in_its_work_tree(tmp_path):
    from erudition.git_utils import git_folder, is_git_repo

    repo, bare, plain = (tmp_path / name for name in ("repo", "bare.git", "plain"))
    for folder in (repo, plain):
        folder.mkdir()
    _seeded(repo)
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    for inside in (repo, repo / "Notes"):
        found = git_folder(inside)
        assert found is not None and found.samefile(repo / ".git") and is_git_repo(inside)
    for outside in (bare, repo / ".git", plain, tmp_path / "nowhere"):
        assert git_folder(outside) is None and not is_git_repo(outside), outside


def _with_a_remote(tmp_path) -> Path:
    """A seeded repo whose commit was pushed."""
    repo, remote = tmp_path / "repo", tmp_path / "remote.git"
    repo.mkdir()
    _seeded(repo)
    for args in (("init", "-q", "--bare", str(remote)), ("remote", "add", "origin", str(remote)), ("config", "push.default", "upstream"),
                 ("push", "-q", "-u", "origin", "HEAD:main")):
        subprocess.run(["git", *args], cwd=repo, check=True)
    return repo


def test_a_push_whose_upstream_is_gone_says_so(tmp_path):
    """Nothing tells how many commits it lacks: that is no "nothing to send"."""
    from erudition.git_utils import push_ahead, tip

    repo = _with_a_remote(tmp_path)
    subprocess.run(["git", "update-ref", "-d", "refs/remotes/origin/main"], cwd=repo, check=True)
    with pytest.raises(OSError, match="git rev-list failed"):
        push_ahead(repo, tip(repo))


def test_what_the_remote_has_is_not_pushed_again(tmp_path, monkeypatch):
    from erudition import git_utils

    repo = _with_a_remote(tmp_path)
    run_git, asked = git_utils.run_git, []
    monkeypatch.setattr(git_utils, "run_git", lambda repo, *args, **how: asked.append(args[0]) or run_git(repo, *args, **how))
    assert git_utils.push_ahead(repo, git_utils.tip(repo)) == (0, None) and asked == ["for-each-ref", "rev-list"]
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "one more"], cwd=repo, check=True)
    assert git_utils.push_ahead(repo, git_utils.tip(repo)) == (1, None) and asked[-1] == "push"


def _last(repo) -> list[str]:
    return (git_output(repo, "-c", "core.quotePath=off", "show", "--format=", "--name-status", "HEAD") or "").splitlines()


def test_a_commit_holds_the_note_and_not_what_was_staged_beside_it(tmp_path):
    _seeded(tmp_path)
    for name in ("a.md", "b.md"):
        (tmp_path / "Notes" / name).write_text("two\n", encoding="utf-8")
    subprocess.run(["git", "add", "Notes/b.md"], cwd=tmp_path, check=True)

    assert commit_write(tmp_path, "Notes/a.md", "edit") is None
    assert _last(tmp_path) == ["M\tNotes/a.md"]
    assert git_output(tmp_path, "status", "--porcelain") == "M  Notes/b.md\n"


def test_a_note_with_brackets_in_its_name_is_not_taken_for_a_pattern(tmp_path):
    _seeded(tmp_path)
    for name in ("Plan [a].md", "Plan a.md"):
        (tmp_path / name).write_text("x\n", encoding="utf-8")

    assert commit_write(tmp_path, "Plan [a].md", "write") is None
    assert _last(tmp_path) == ["A\tPlan [a].md"]
    assert git_output(tmp_path, "status", "--porcelain") == '?? "Plan a.md"\n'


@pytest.mark.parametrize("rel", ["Notes/new.md", str(Path("Notes/new.md")), "./Notes//new.md"])
def test_a_new_note_is_committed_however_its_path_is_written(tmp_path, rel):
    _seeded(tmp_path)
    (tmp_path / "Notes/new.md").write_text("x\n", encoding="utf-8")

    assert commit_write(tmp_path, rel, "write") is None
    assert _last(tmp_path) == ["A\tNotes/new.md"]


@pytest.mark.parametrize(("rel", "status"), [("notes/NEW.md", "A\tNotes/NEW.md"), ("notes/A.md", "M\tNotes/a.md")])
def test_a_path_in_another_case_is_the_note_where_the_disk_says_so(tmp_path, rel, status):
    _seeded(tmp_path)
    if not (tmp_path / "NOTES").exists():
        pytest.skip("this disk tells names apart by case")
    (tmp_path / rel).write_text("two\n", encoding="utf-8")

    assert commit_write(tmp_path, rel, "write") is None
    assert _last(tmp_path) == [status]


@pytest.mark.parametrize("ignorecase", ["true", "false"])
@pytest.mark.parametrize(("rel", "status"), [
    ("übungen/äpfel.md", "M\tÜbungen/Äpfel.md"), ("ÜBUNGEN/neu.md", "A\tÜbungen/neu.md"),
    ("straßen/plan.md", "M\tStraßen/Plan.md"), ("straßen/fresh.md", "A\tStraßen/fresh.md"), ("notes/a.md", "M\tNotes/a.md")])
def test_a_path_in_another_case_is_committed_as_the_disk_has_it(tmp_path, rel, status, ignorecase):
    """git takes no `ä` for `Ä`, whatever the disk does, and only `core.ignorecase` has it take `a` for `A`."""
    _seeded(tmp_path)
    if not (tmp_path / "NOTES").exists():
        pytest.skip("this disk tells names apart by case")
    for note in ("Übungen/Äpfel.md", "Straßen/Plan.md"):
        (tmp_path / note).parent.mkdir()
        (tmp_path / note).write_text("one\n", encoding="utf-8")
        assert commit_write(tmp_path, note, "write") is None
    subprocess.run(["git", "config", "core.ignorecase", ignorecase], cwd=tmp_path, check=True)
    (tmp_path / rel).write_text("two\n", encoding="utf-8")

    assert commit_write(tmp_path, rel, "write") is None
    assert _last(tmp_path) == [status]
    assert git_output(tmp_path, "status", "--porcelain") == ""


@pytest.mark.parametrize("folder", ["Notes", "Straßen"])
def test_a_note_renamed_to_another_case_on_disk_is_committed_as_git_has_it(tmp_path, folder):
    """The one in `Straßen` failed on Windows alone: a Mac's disk takes `SS` for `ß`."""
    _seeded(tmp_path)
    if not (tmp_path / "NOTES").exists():
        pytest.skip("this disk tells names apart by case")
    (tmp_path / folder).mkdir(exist_ok=True)
    (tmp_path / folder / "Plan.md").write_text("one\n", encoding="utf-8")
    assert commit_write(tmp_path, f"{folder}/Plan.md", "write") is None
    (tmp_path / folder / "Plan.md").rename(tmp_path / folder / "plan.md")
    (tmp_path / folder / "plan.md").write_text("two\n", encoding="utf-8")

    assert commit_write(tmp_path, f"{folder}/plan.md", "write") is None
    assert _last(tmp_path) == [f"M\t{folder}/Plan.md"]


def test_a_vault_inside_a_larger_repo_commits_its_own_note(tmp_path):
    """The path is the vault's, and another folder may hold one like it."""
    _seeded(tmp_path)
    (tmp_path / "vault/Notes").mkdir(parents=True)
    (tmp_path / "vault/Notes/a.md").write_text("one\n", encoding="utf-8")
    assert commit_write(tmp_path / "vault", "Notes/a.md", "write") is None
    for note in ("vault/Notes/a.md", "Notes/a.md"):
        (tmp_path / note).write_text("two\n", encoding="utf-8")
    rel = "notes/a.md" if (tmp_path / "NOTES").exists() else "Notes/a.md"

    assert commit_write(tmp_path / "vault", rel, "write") is None
    assert _last(tmp_path) == ["M\tvault/Notes/a.md"]


def test_a_deleted_note_is_committed_as_gone(tmp_path):
    _seeded(tmp_path)
    (tmp_path / "Notes/a.md").unlink()

    assert commit_write(tmp_path, "Notes/a.md", "drop") is None
    assert _last(tmp_path) == ["D\tNotes/a.md"]


def test_without_quoting_a_warning_holds_none_of_gits_words(tmp_path, monkeypatch):
    """git lists every changed note of the vault when it has nothing to commit."""
    _seeded(tmp_path)
    (tmp_path / "Notes/b.md").write_text("two\n", encoding="utf-8")
    assert "Notes/b.md" in (commit_write(tmp_path, "Notes/a.md", "edit") or "")
    assert commit_write(tmp_path, "Notes/a.md", "edit", quoting=False) == "auto-commit skipped: git commit failed"
    assert commit_write(tmp_path, "Notes/none.md", "edit", quoting=False) == "auto-commit skipped: git add failed"

    def refused(*args, **kwargs):
        raise OSError(5, "Input/output error", os.fspath(tmp_path / "Notes/b.md"))
    monkeypatch.setattr("erudition.git_utils.run_git", refused)
    assert "b.md" in (commit_write(tmp_path, "Notes/a.md", "edit") or "")
    assert commit_write(tmp_path, "Notes/a.md", "edit", quoting=False) == "auto-commit skipped: git could not run"


INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:session@*", "auto:git"]
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def vault(tmp_path):
    write(tmp_path / "System/note-interface.toml", INTERFACE)
    write(tmp_path / "Templates/Daily.md", "---\ntype: daily\n---\n\n## Log\n-\n\n## Notes\n")
    return tmp_path


@pytest.fixture
def vault_interface(vault):
    return load_interface(vault, Manifest(notes_interface="System/note-interface.toml"))


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


def test_unsafe_daily_lines_reads_emoji(vault, vault_interface):
    from erudition.git_utils import unsafe_daily_lines

    git(vault, "init", "-q", "-b", "main")
    git(vault, "config", "user.email", "t@example.com")
    git(vault, "config", "user.name", "T")
    git(vault, "config", "commit.gpgsign", "false")
    daily = write(vault / "Daily/2026-12/2026-12-05.md", "## Log\n- [[A]] ⚠️ 📝 old (manual)\n")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "seed")
    daily.write_text(
        daily.read_text(encoding="utf-8") + "- [[A]] 📝 mailed me@example.com ⚠️ (auto:session@win) ^a1\n",
        encoding="utf-8",
    )
    assert unsafe_daily_lines(vault, vault_interface) == ["Daily/2026-12/2026-12-05.md: line(s) match email"]


def test_unsafe_daily_lines_sees_an_untracked_daily_in_a_new_folder(vault, vault_interface):
    from erudition.git_utils import unsafe_daily_lines

    git(vault, "init", "-q", "-b", "main")
    git(vault, "config", "user.email", "t@example.com")
    git(vault, "config", "user.name", "T")
    git(vault, "config", "commit.gpgsign", "false")
    write(vault / "seed.md", "seed\n")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "seed")
    write(vault / "Daily/2026-12/2026-12-05.md", "## Log\n- [[A]] mailed me@example.com (auto:session@win) ^a1\n")
    assert unsafe_daily_lines(vault, vault_interface) == ["Daily/2026-12/2026-12-05.md: line(s) match email"]


def test_unsafe_daily_lines_ignores_lines_already_committed(vault, vault_interface):
    from erudition.git_utils import unsafe_daily_lines

    git(vault, "init", "-q", "-b", "main")
    git(vault, "config", "user.email", "t@example.com")
    git(vault, "config", "user.name", "T")
    git(vault, "config", "commit.gpgsign", "false")
    daily = write(vault / "Daily/2026-12/2026-12-05.md", "## Log\n- [[A]] mailed me@example.com (auto:session@win) ^a1\n")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "seed")
    daily.write_text(daily.read_text(encoding="utf-8") + "- [[A]] clean line (auto:session@win) ^b2\n", encoding="utf-8")
    assert unsafe_daily_lines(vault, vault_interface) == []
